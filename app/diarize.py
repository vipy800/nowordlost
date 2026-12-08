"""说话人分离：基于 sherpa-onnx（pyannote 分割 + 3D-Speaker 声纹 + 聚类）。

全部本地离线，不需要 HuggingFace token，也不依赖 torch。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import SPEAKER_DIR, Settings
from .segmenter import Line

SEG_NAME = "seg_model.onnx"
EMB_CANDIDATES = [
    "3dspeaker_eres2net_large_zh.onnx",
    "3dspeaker_speech_eres2net_large_sv_zh-cn_3dspeaker_16k.onnx",
    "campplus.onnx",
    "3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx",
]


@dataclass
class Turn:
    start: float
    end: float
    speaker: str


def speaker_dir(settings: Settings | None = None) -> Path:
    if settings and settings.diarize_dir:
        return Path(settings.diarize_dir)
    return SPEAKER_DIR


def find_speaker_models(settings: Settings | None = None) -> tuple[Path | None, Path | None]:
    d = speaker_dir(settings)
    seg = d / SEG_NAME
    seg = seg if seg.exists() else None
    emb = None
    for name in EMB_CANDIDATES:
        p = d / name
        if p.exists():
            emb = p
            break
    if emb is None and d.exists():
        for p in d.glob("*.onnx"):
            if p != seg and p.stat().st_size > 20_000_000:
                emb = p
                break
    return seg, emb


def available(settings: Settings | None = None) -> tuple[bool, str]:
    try:
        import sherpa_onnx  # noqa: F401
    except Exception:
        return False, "缺少 sherpa-onnx，请运行 安装依赖.bat"
    seg, emb = find_speaker_models(settings)
    if seg is None or emb is None:
        return False, "缺少分离模型，请到「模型」页下载"
    return True, "就绪"


class Diarizer:
    """包装 sherpa-onnx 的离线分离器，进程内复用。"""

    def __init__(self, seg: Path, emb: Path, max_speakers: int = 0,
                 threshold: float = 0.5, threads: int = 4):
        import sherpa_onnx

        self._sherpa = sherpa_onnx
        cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
            segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
                pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(seg)),
                num_threads=threads,
                debug=False,
                provider="cpu",
            ),
            embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=str(emb), num_threads=threads, debug=False, provider="cpu"),
            clustering=sherpa_onnx.FastClusteringConfig(
                num_clusters=max_speakers if max_speakers > 0 else -1,
                threshold=float(threshold),
            ),
            min_duration_on=0.25,
            min_duration_off=0.45,
        )
        if not cfg.validate():
            raise RuntimeError("说话人分离模型配置无效，请检查模型文件")
        self._sd = sherpa_onnx.OfflineSpeakerDiarization(cfg)
        self.sample_rate = self._sd.sample_rate

    def run(self, samples) -> list[Turn]:
        result = self._sd.process(samples).sort_by_start_time()
        turns: list[Turn] = []
        for s in result:
            turns.append(Turn(float(s.start), float(s.end), f"spk{s.speaker}"))
        return turns


_CACHE: dict[tuple, "Diarizer"] = {}


def get_diarizer(settings: Settings) -> "Diarizer":
    seg, emb = find_speaker_models(settings)
    if seg is None or emb is None:
        raise RuntimeError("缺少说话人分离模型")
    key = (str(seg), str(emb), settings.diarize_max_speakers,
           round(settings.diarize_threshold, 2), settings.diarize_threads)
    if key not in _CACHE:
        _CACHE.clear()
        _CACHE[key] = Diarizer(seg, emb, settings.diarize_max_speakers,
                               settings.diarize_threshold, settings.diarize_threads)
    return _CACHE[key]


def assign_speakers(lines: list[Line], turns: list[Turn],
                    gap_tolerance: float = 1.0) -> tuple[list[Line], dict[str, int]]:
    """把说话人轮次映射到字幕行，返回带前缀的行与统计。"""
    if not lines or not turns:
        return lines, {}

    names: dict[str, int] = {}

    def label(raw: str) -> str:
        if raw not in names:
            names[raw] = len(names) + 1
        return f"说话人{names[raw]}"

    for ln in lines:
        best, best_overlap = None, 0.0
        for t in turns:
            overlap = min(ln.end, t.end) - max(ln.start, t.start)
            if overlap > best_overlap:
                best, best_overlap = t, overlap
        if best is None or best_overlap <= 0:
            # 落在空隙里：取最近的一轮
            nearest = min(turns, key=lambda t: min(abs(t.start - ln.end), abs(ln.start - t.end)))
            gap = min(abs(nearest.start - ln.end), abs(ln.start - nearest.end))
            best = nearest if gap <= gap_tolerance else None
        if best is not None:
            ln.speaker = label(best.speaker)  # type: ignore[attr-defined]
    return lines, names


def dialogue_text(lines: list[Line]) -> str:
    """把相邻同一个人的字幕合并成对话稿。"""
    blocks: list[tuple[str, list[str]]] = []
    for ln in lines:
        spk = getattr(ln, "speaker", "") or ""
        body = ln.text
        prefix = f"{spk}：" if spk else ""
        if prefix and body.startswith(prefix):
            body = body[len(prefix):]
        if blocks and blocks[-1][0] == spk:
            blocks[-1][1].append(body)
        else:
            blocks.append((spk, [body]))
    out: list[str] = []
    for spk, texts in blocks:
        body = "".join(texts)
        out.append(f"{spk}：{body}" if spk else body)
    return "\n\n".join(out)