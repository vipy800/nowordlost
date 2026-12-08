"""全局配置：路径、默认参数、读写 config.json。"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
SPEAKER_DIR = MODELS_DIR / "speaker"
OUTPUT_DIR = ROOT / "output"
LOGS_DIR = ROOT / "logs"
CONFIG_FILE = ROOT / "config.json"

LANGS: list[tuple[str, str]] = [
    ("自动检测", "auto"), ("汉语", "zh"), ("粤语", "yue"), ("英语", "en"), ("日语", "ja"),
    ("韩语", "ko"), ("俄语", "ru"), ("德语", "de"), ("法语", "fr"), ("西班牙语", "es"),
    ("意大利语", "it"), ("葡萄牙语", "pt"), ("越南语", "vi"), ("泰语", "th"),
    ("印尼语", "id"), ("马来语", "ms"), ("阿拉伯语", "ar"), ("土耳其语", "tr"),
    ("荷兰语", "nl"), ("波兰语", "pl"), ("乌克兰语", "uk"), ("捷克语", "cs"),
    ("瑞典语", "sv"), ("芬兰语", "fi"), ("丹麦语", "da"), ("挪威语", "no"),
    ("希腊语", "el"), ("希伯来语", "he"), ("印地语", "hi"), ("匈牙利语", "hu"),
    ("罗马尼亚语", "ro"), ("保加利亚语", "bg"), ("泰米尔语", "ta"), ("波斯语", "fa"),
]

LANG_NAME = {code: name for name, code in LANGS}

MEDIA_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma",
              ".mp4", ".mkv", ".avi", ".flv", ".mov", ".wmv", ".ts", ".webm", ".m4v"}


@dataclass
class Settings:
    # 引擎
    model_dir: str = ""                 # 留空则用 models/ 下第一个可用模型
    device: str = "cuda"                # cuda / cpu
    compute_type: str = "float16"       # float16 / int8 / float32
    language: str = "zh"                # auto 表示自动检测
    beam_size: int = 5
    vad_filter: bool = True
    vad_min_silence_ms: int = 500
    condition_on_previous_text: bool = False
    initial_prompt: str = ""            # 热词 / 领域提示
    word_timestamps: bool = True
    cpu_threads: int = 0

    # 断句与输出
    max_chars: int = 18                 # 中文单行字数上限（英文按词折算）
    max_duration: float = 6.0           # 单条字幕最长时长（秒）
    min_duration: float = 0.8
    out_formats: list[str] = field(default_factory=lambda: ["txt", "srt", "vtt", "json"])
    timestamp_txt: bool = True
    traditional_to_simple: bool = True  # 繁转简
    replace_rules: str = ""             # 每行 旧=>新

    # 翻译（双语字幕）
    translate_enabled: bool = False
    translate_provider: str = "openai"  # openai / none
    translate_base_url: str = "https://api.siliconflow.cn/v1"
    translate_api_key: str = ""
    translate_model: str = "Qwen/Qwen3-8B"
    translate_target: str = "zh"        # 译文语言
    translate_style: str = "bilingual"  # bilingual(原文+译文) / only(只留译文)

    # 说话人分离
    diarize_enabled: bool = False
    diarize_dir: str = ""              # 留空用 models/speaker
    diarize_max_speakers: int = 0      # 0 = 自动判断人数
    diarize_threshold: float = 0.5     # 越小越容易分成更多人
    diarize_prefix: bool = True        # 字幕里加「说话人1：」
    diarize_threads: int = 4

    # 其他
    output_dir: str = ""
    burn_in: bool = False               # 生成压制字幕的视频
    burn_font_size: int = 20
    open_output_when_done: bool = False
    skin: str = "night"                 # night / bento
    last_input_dir: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_settings() -> Settings:
    s = Settings()
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            for k, v in data.items():
                if hasattr(s, k):
                    setattr(s, k, v)
        except Exception:
            pass
    if not s.output_dir:
        s.output_dir = str(OUTPUT_DIR)
    if not s.model_dir:
        s.model_dir = str(default_model_path() or "")
    return s


def save_settings(s: Settings) -> None:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(s.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def scan_models() -> list[dict[str, Any]]:
    """扫描 models/ 目录下所有可用的 faster-whisper 模型。"""
    found: list[dict[str, Any]] = []
    if not MODELS_DIR.exists():
        return found
    for p in sorted(MODELS_DIR.iterdir()):
        if not p.is_dir():
            continue
        if (p / "model.bin").exists() and (p / "config.json").exists():
            size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            found.append({"name": p.name, "path": str(p), "size": size})
    return found


def default_model_path() -> Path | None:
    models = scan_models()
    if not models:
        return None
    order = ["turbo", "v3", "medium", "small"]
    for key in order:
        for m in models:
            if key in m["name"].lower():
                return Path(m["path"])
    return Path(models[0]["path"])