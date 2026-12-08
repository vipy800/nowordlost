"""智能断句：把逐词时间戳重新组织成可直接发布的字幕行。

相比原工具直接采用 whisper 原始分段，这里做三件事：
1. 按标点 + 字数 + 时长 + 停顿 四个维度重新切行；
2. 中英文分别计算视觉宽度，避免一行过长或过短；
3. 修正过短/过长的字幕时长，消除重叠与闪烁。
"""
from __future__ import annotations

from dataclasses import dataclass

from .engine import Segment, Word

STRONG_END = "。！？!?…‼⁇⁈"
WEAK_END = "，、；：,;:"
CLOSERS = "”’」』）)》】\"'"


@dataclass
class Line:
    start: float
    end: float
    text: str
    speaker: str = ""


def _width(text: str) -> float:
    """估算显示宽度：中日韩字符 1，拉丁字母 0.55，空格 0.3。"""
    w = 0.0
    for ch in text:
        if ch.isspace():
            w += 0.3
        elif ord(ch) > 0x2E7F:
            w += 1.0
        else:
            w += 0.55
    return w


def _join(a: str, b: str) -> str:
    if not a:
        return b
    if not b:
        return a
    if a[-1].isspace() or b[0].isspace():
        return a + b
    if a[-1].isascii() and a[-1].isalnum() and b[0].isascii() and b[0].isalnum():
        return a + " " + b
    return a + b


def _flatten(segments: list[Segment]) -> list[Word]:
    words: list[Word] = []
    for seg in segments:
        if seg.words:
            for w in seg.words:
                t = w.text
                if not t.strip():
                    continue
                words.append(Word(w.start, w.end, t))
        elif seg.text.strip():
            # 没有词级时间戳时，按字数比例估算
            chars = list(seg.text.strip())
            dur = max(0.01, seg.end - seg.start)
            step = dur / max(1, len(chars))
            for i, ch in enumerate(chars):
                words.append(Word(seg.start + i * step, seg.start + (i + 1) * step, ch))
    # 修正异常时间戳
    for i in range(1, len(words)):
        if words[i].start < words[i - 1].start:
            words[i].start = words[i - 1].start
        if words[i].end < words[i].start:
            words[i].end = words[i].start + 0.05
    return words


def _flush(buf: list[Word], out: list[Line]) -> None:
    if not buf:
        return
    text = ""
    for w in buf:
        text = _join(text, w.text)
    text = " ".join(text.split()) if text.isascii() else text.strip()
    text = text.strip().lstrip("，,、；;：:。. ")
    if text:
        out.append(Line(buf[0].start, buf[-1].end, text))
    buf.clear()


def normalize_punct(text: str) -> str:
    """中文里混入的半角标点统一成全角，更符合字幕排版习惯。"""
    cjk = any("\u4e00" <= ch <= "\u9fff" for ch in text)
    if not cjk:
        return text
    table = {",": "，", ";": "；", ":": "：", "!": "！", "?": "？"}
    chars = []
    for ch in text:
        chars.append(table.get(ch, ch))
    out = "".join(chars)
    return out.replace(" ，", "，").replace(" 。", "。")


def _has_punct_ahead(words: list[Word], idx: int, budget: float) -> bool:
    """硬切之前先看一眼：后面不远处如果有标点，就多等几个字，别把词切断。"""
    acc = 0.0
    for w in words[idx + 1: idx + 9]:
        acc += _width(w.text)
        if acc > budget:
            return False
        core = w.text.rstrip(CLOSERS)
        if core and (core[-1] in STRONG_END or core[-1] in WEAK_END):
            return True
    return False


def build_lines(
    segments: list[Segment],
    max_chars: int = 18,
    max_duration: float = 6.0,
    min_duration: float = 0.8,
    gap_break: float = 1.2,
) -> list[Line]:
    words = _flatten(segments)
    if not words:
        return []

    limit = max(6, int(max_chars))
    lines: list[Line] = []
    buf: list[Word] = []
    text = ""

    for idx, w in enumerate(words):
        text = _join(text, w.text)
        buf.append(w)
        nxt = words[idx + 1] if idx + 1 < len(words) else None

        dur = buf[-1].end - buf[0].start
        width = _width(text.strip())
        tail = text.rstrip()
        last_char = tail[-1] if tail else ""
        core_char = tail.rstrip(CLOSERS)[-1] if tail else ""

        hard_break = (core_char in STRONG_END and width >= limit * 0.35)
        if not hard_break and width >= limit:
            # 超过目标字数：若后面几个字内就有标点，宁可略超一点，也不要从词中间切开
            budget = max(4.0, limit * 0.5)
            if width > limit * 1.45 or not _has_punct_ahead(words, idx, budget):
                hard_break = True
        soft_break = (
            (core_char in "，；：,;:" and width >= limit * 0.58)
            or (core_char == "、" and width >= limit * 0.88)
            or dur >= max_duration
        )
        pause_break = nxt is not None and (nxt.start - buf[-1].end) >= gap_break

        if hard_break or soft_break or pause_break or nxt is None:
            _flush(buf, lines)
            text = ""

    # 合并不足 2 个字/极短的碎片
    merged: list[Line] = []
    for line in lines:
        too_short = _width(line.text) < 2.0 or line.end - line.start < 0.35
        orphan = (
            merged
            and _width(line.text) < 5.0
            and merged[-1].text[-1:] not in STRONG_END
            and _width(merged[-1].text) + _width(line.text) <= max_chars * 1.3
        )
        if merged and (too_short or orphan):
            merged[-1].text = _join(merged[-1].text, line.text)
            merged[-1].end = max(merged[-1].end, line.end)
        else:
            merged.append(line)

    # 时长修正
    for i, line in enumerate(merged):
        nxt_start = merged[i + 1].start if i + 1 < len(merged) else line.end + 10
        if line.end - line.start < min_duration:
            line.end = min(line.start + min_duration, max(line.start + 0.2, nxt_start - 0.02))
        if line.end <= line.start:
            line.end = line.start + 0.3
        if line.end - line.start > max_duration * 1.6:
            # 超长行按字数均分时间
            parts = max(2, int((line.end - line.start) // max_duration) + 1)
            chars = list(line.text)
            per = max(1, len(chars) // parts)
            step = (line.end - line.start) / parts
            head, start0 = line.start, line.start
            merged[i] = Line(start0, start0 + step, "".join(chars[:per]))
            extra = []
            rest = chars[per:]
            pos = start0 + step
            while rest:
                chunk = rest[:per]
                rest = rest[per:]
                extra.append(Line(pos, min(pos + step, line.end), "".join(chunk)))
                pos += step
            merged[i:i + 1] = [merged[i]] + extra
    return merged


def translate_ready_text(text: str, to_simple: bool, rules: str) -> str:
    """繁转简 + 自定义替换。"""
    out = text
    if to_simple:
        try:
            import zhconv
            out = zhconv.convert(out, "zh-cn")
        except Exception:
            pass
    out = normalize_punct(out)
    if rules:
        for raw in rules.splitlines():
            raw = raw.strip()
            if not raw or "=>" not in raw:
                continue
            old, new = raw.split("=>", 1)
            old, new = old.strip(), new.strip()
            if old:
                out = out.replace(old, new)
    return out