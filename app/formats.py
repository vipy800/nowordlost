"""输出格式：txt / srt / vtt / ass / json / md。"""
from __future__ import annotations

import json
from pathlib import Path

from .segmenter import Line

BOM = "\ufeff"


def _ts(seconds: float, sep: str = ",") -> str:
    seconds = max(0.0, seconds)
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def write_txt(path: Path, lines: list[Line], with_time: bool = True) -> None:
    buf: list[str] = []
    for ln in lines:
        if with_time:
            buf.append(f"[{_ts(ln.start, '.')[:8]}] {ln.text}")
        else:
            buf.append(ln.text)
    path.write_text(BOM + "\n".join(buf) + "\n", encoding="utf-8")


def write_srt(path: Path, lines: list[Line], secondary: list[str] | None = None) -> None:
    buf: list[str] = []
    for i, ln in enumerate(lines, 1):
        buf.append(str(i))
        buf.append(f"{_ts(ln.start)} --> {_ts(ln.end)}")
        buf.append(ln.text)
        if secondary and i - 1 < len(secondary) and secondary[i - 1].strip():
            buf.append(secondary[i - 1].strip())
        buf.append("")
    path.write_text(BOM + "\n".join(buf), encoding="utf-8")


def write_vtt(path: Path, lines: list[Line], secondary: list[str] | None = None) -> None:
    buf = ["WEBVTT", ""]
    for i, ln in enumerate(lines, 1):
        buf.append(f"{_ts(ln.start, '.')} --> {_ts(ln.end, '.')}")
        buf.append(ln.text)
        if secondary and i - 1 < len(secondary) and secondary[i - 1].strip():
            buf.append(secondary[i - 1].strip())
        buf.append("")
    path.write_text("\n".join(buf), encoding="utf-8")


def write_ass(path: Path, lines: list[Line], secondary: list[str] | None = None,
              font_size: int = 20) -> None:
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,{font_size * 2},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,1,2,60,60,48,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def ts(t: float) -> str:
        cs = int(round(t * 100))
        h, cs = divmod(cs, 360000)
        m, cs = divmod(cs, 6000)
        s, cs = divmod(cs, 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    rows = []
    for i, ln in enumerate(lines):
        text = ln.text.replace("\n", "\\N")
        if secondary and i < len(secondary) and secondary[i].strip():
            text = f"{text}\\N{{\\fs{int(font_size * 1.6)}}}{secondary[i].strip()}"
        rows.append(f"Dialogue: 0,{ts(ln.start)},{ts(ln.end)},Default,,0,0,0,,{text}")
    path.write_text(head + "\n".join(rows) + "\n", encoding="utf-8")


def write_json(path: Path, lines: list[Line], meta: dict,
               secondary: list[str] | None = None) -> None:
    data = {
        "meta": meta,
        "lines": [
            {
                "index": i + 1,
                "start": round(ln.start, 3),
                "end": round(ln.end, 3),
                "speaker": getattr(ln, "speaker", "") or "",
                "text": ln.text,
                **({"translation": secondary[i]} if secondary and i < len(secondary) else {}),
            }
            for i, ln in enumerate(lines)
        ],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_md(path: Path, lines: list[Line], title: str, meta: dict) -> None:
    buf = [f"# {title}", ""]
    buf += [f"- {k}：{v}" for k, v in meta.items()]
    buf.append("")
    buf.append("| 时间 | 内容 |")
    buf.append("| --- | --- |")
    for ln in lines:
        t = _ts(ln.start, ".")[:8]
        buf.append(f"| {t} | {ln.text.replace('|', '\\|')} |")
    path.write_text("\n".join(buf) + "\n", encoding="utf-8")