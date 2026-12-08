"""媒体文件处理：扫描、时长探测、ffmpeg 压制字幕。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .config import MEDIA_EXTS

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def find_ffmpeg() -> str | None:
    """优先使用程序目录内的 ffmpeg，其次使用系统 PATH。"""
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for base in (Path(__file__).resolve().parent.parent, Path(__file__).resolve().parent.parent / "bin"):
        cand = base / exe
        if cand.exists():
            return str(cand)
    return shutil.which("ffmpeg")


def media_duration(path: str | Path) -> float:
    """用 ffprobe 读取时长（秒），失败返回 0。"""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    try:
        out = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "json", str(path)],
            capture_output=True, text=True, errors="ignore",
            creationflags=CREATE_NO_WINDOW, timeout=30,
        )
        data = json.loads(out.stdout or "{}")
        return float(data.get("format", {}).get("duration") or 0)
    except Exception:
        return 0.0


def decode_audio(path: str | Path, sample_rate: int = 16000):
    """用 PyAV 解码任意音视频为单声道 float32 波形，用于说话人分离。"""
    import av
    import numpy as np

    parts: list = []
    with av.open(str(path)) as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is None:
            raise RuntimeError("文件里没有音频轨道")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=sample_rate)
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                parts.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            parts.append(out.to_ndarray().reshape(-1))
    if not parts:
        return np.zeros(0, dtype="float32")
    return np.concatenate(parts).astype("float32")


def scan_inputs(paths: list[str]) -> list[str]:
    """把文件/文件夹混合列表展开成待处理的媒体文件列表（去重、排序）。"""
    result: list[str] = []
    seen: set[str] = set()
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            continue
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and f.suffix.lower() in MEDIA_EXTS:
                    key = str(f.resolve()).lower()
                    if key not in seen:
                        seen.add(key)
                        result.append(str(f))
        elif p.suffix.lower() in MEDIA_EXTS:
            key = str(p.resolve()).lower()
            if key not in seen:
                seen.add(key)
                result.append(str(p))
    return result


def burn_subtitle(video: Path, srt: Path, out_video: Path, font_size: int = 20,
                  progress_cb=None) -> bool:
    """把 srt 硬压进视频画面，返回是否成功。"""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return False
    # Windows 路径在 filter 中需要转义
    sub = str(srt.resolve()).replace("\\", "/").replace(":", "\\:")
    style = (f"FontSize={font_size},Outline=1.2,Shadow=0,BorderStyle=1,"
             f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,MarginV=28")
    vf = f"subtitles=filename='{sub}':force_style='{style}'"
    cmd = [ffmpeg, "-y", "-i", str(video), "-vf", vf,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-c:a", "copy", str(out_video)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, errors="ignore",
                              creationflags=CREATE_NO_WINDOW)
        return proc.returncode == 0 and out_video.exists()
    except Exception:
        return False