"""模型管理：本地扫描、下载（HF 镜像）、删除。"""
from __future__ import annotations

import os
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import MODELS_DIR, scan_models

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

ALLOW = ["config.json", "model.bin", "tokenizer.json", "vocabulary.json",
         "vocabulary.txt", "preprocessor_config.json"]


@dataclass
class ModelSpec:
    key: str
    name: str
    repo: str
    size_gb: float
    note: str


REGISTRY: list[ModelSpec] = [
    ModelSpec("turbo", "large-v3-turbo", "deepdml/faster-whisper-large-v3-turbo-ct2", 1.6,
              "速度最快，约 large-v3 的 4 倍，日常首选"),
    ModelSpec("v3", "large-v3", "Systran/faster-whisper-large-v3", 3.0,
              "准确率最高，支持粤语，适合难啃的音轨"),
    ModelSpec("medium", "medium", "Systran/faster-whisper-medium", 1.5,
              "均衡选项，显存占用小"),
    ModelSpec("small", "small", "Systran/faster-whisper-small", 0.5,
              "轻量，老显卡 / 纯 CPU 也能跑"),
]


def installed() -> dict[str, dict]:
    return {Path(m["path"]).name: m for m in scan_models()}


def delete_model(name: str) -> bool:
    p = MODELS_DIR / name
    if p.exists() and p.is_dir():
        shutil.rmtree(p, ignore_errors=True)
        return True
    return False


SPEAKER_BASE = "https://modelscope.cn/models/himyworld/videotrans/resolve/master/onnx"
SPEAKER_FILES = [
    ("seg_model.onnx", f"{SPEAKER_BASE}/seg_model.onnx", 6.0),
    ("3dspeaker_eres2net_large_zh.onnx",
     f"{SPEAKER_BASE}/3dspeaker_speech_eres2net_large_sv_zh-cn_3dspeaker_16k.onnx", 110.7),
]


def speaker_models_ready() -> bool:
    from .diarize import find_speaker_models
    seg, emb = find_speaker_models()
    return seg is not None and emb is not None


def download_speaker(progress: Callable[[float, str], None] = lambda p, m: None,
                     cancelled: Callable[[], bool] = lambda: False) -> None:
    """从魔搭拉取说话人分离的两个 ONNX 模型（约 117 MB）。"""
    import urllib.request

    from .config import SPEAKER_DIR

    SPEAKER_DIR.mkdir(parents=True, exist_ok=True)
    total_mb = sum(f[2] for f in SPEAKER_FILES)
    done_mb = 0.0
    for name, url, size_mb in SPEAKER_FILES:
        target = SPEAKER_DIR / name
        if target.exists() and target.stat().st_size > size_mb * 0.8 * 1e6:
            done_mb += size_mb
            continue
        tmp = target.with_suffix(".part")
        req = urllib.request.Request(url, headers={"User-Agent": "NoWordLost/2.0"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as f:
            while True:
                if cancelled():
                    raise RuntimeError("已取消")
                chunk = resp.read(1024 * 512)
                if not chunk:
                    break
                f.write(chunk)
                got = tmp.stat().st_size / 1e6
                progress(min(0.99, (done_mb + min(got, size_mb)) / total_mb),
                         f"正在下载 {name}（{got:.0f}/{size_mb:.0f} MB）")
        tmp.replace(target)
        done_mb += size_mb
    progress(1.0, "说话人模型下载完成")


def download(key: str, *, progress: Callable[[float, str], None] = lambda p, m: None,
             cancelled: Callable[[], bool] = lambda: False) -> Path:
    """下载指定模型到 models/ 下，返回目录。"""
    spec = next((s for s in REGISTRY if s.key == key), None)
    if spec is None:
        raise ValueError(f"未知模型：{key}")

    target = MODELS_DIR / f"faster-whisper-{spec.name}"
    if (target / "model.bin").exists():
        return target
    target.mkdir(parents=True, exist_ok=True)

    from huggingface_hub import snapshot_download

    stop = threading.Event()

    def watch() -> None:
        while not stop.is_set():
            try:
                size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
                progress(min(0.99, size / (spec.size_gb * 1e9)), f"已下载 {size / 1e9:.2f} GB / 约 {spec.size_gb} GB")
            except Exception:
                pass
            stop.wait(1.0)

    t = threading.Thread(target=watch, daemon=True)
    t.start()
    try:
        snapshot_download(spec.repo, local_dir=str(target), allow_patterns=ALLOW)
    finally:
        stop.set()
    if cancelled():
        raise RuntimeError("已取消")
    progress(1.0, "下载完成")
    return target