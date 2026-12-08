"""处理流水线：识别 → 断句 → 翻译 → 输出 → 可选压制。"""
from __future__ import annotations

import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import formats
from .config import LANG_NAME, Settings
from .diarize import assign_speakers, available as diarize_available, dialogue_text, get_diarizer
from .engine import Engine, EngineError
from .media import burn_subtitle, decode_audio, media_duration
from .segmenter import Line, build_lines, translate_ready_text
from .translator import translate_lines


@dataclass
class JobResult:
    src: str
    ok: bool = False
    message: str = ""
    outputs: list[str] = field(default_factory=list)
    elapsed: float = 0.0
    lines: int = 0
    language: str = ""
    duration: float = 0.0


class Cancelled(Exception):
    pass


def _unique_target(out_dir: Path, stem: str, ext: str) -> Path:
    p = out_dir / f"{stem}.{ext}"
    i = 1
    while p.exists():
        p = out_dir / f"{stem}_{i}.{ext}"
        i += 1
    return p


def process_file(
    src: str,
    settings: Settings,
    engine: Engine,
    *,
    log: Callable[[str], None] = lambda m: None,
    progress: Callable[[float], None] = lambda p: None,
    live: Callable[[Line], None] = lambda l: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> JobResult:
    t0 = time.time()
    src_path = Path(src)
    res = JobResult(src=src)
    out_dir = Path(settings.output_dir or "output")
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        duration = media_duration(src_path)
        res.duration = duration
        log(f"开始：{src_path.name}（{_fmt_dur(duration)}）")

        segments_iter, info = engine.transcribe(
            str(src_path),
            model_path=settings.model_dir,
            device=settings.device,
            compute_type=settings.compute_type,
            language=settings.language,
            beam_size=settings.beam_size,
            vad_filter=settings.vad_filter,
            vad_min_silence_ms=settings.vad_min_silence_ms,
            condition_on_previous_text=settings.condition_on_previous_text,
            initial_prompt=settings.initial_prompt,
            word_timestamps=settings.word_timestamps,
            cpu_threads=settings.cpu_threads,
            log=log,
        )
        detected = getattr(info, "language", "") or settings.language
        res.language = LANG_NAME.get(detected, detected)
        log(f"识别语言：{res.language}")

        segments = []
        total = duration or getattr(info, "duration", 0) or 0
        for seg in segments_iter:
            if cancelled():
                raise Cancelled()
            segments.append(seg)
            live(Line(seg.start, seg.end, seg.text.strip()))
            if total > 0:
                progress(min(0.9, seg.end / total * 0.9))
        log(f"识别完成，共 {len(segments)} 个原始分段。")

        lines = build_lines(
            segments,
            max_chars=settings.max_chars,
            max_duration=settings.max_duration,
            min_duration=settings.min_duration,
        )
        for ln in lines:
            ln.text = translate_ready_text(ln.text, settings.traditional_to_simple, settings.replace_rules)
        if not lines:
            raise EngineError("没有识别到任何语音内容（可能是纯音乐或静音文件）")

        # 说话人分离（可选）
        speakers: dict[str, int] = {}
        if settings.diarize_enabled:
            ok, why = diarize_available(settings)
            if not ok:
                log(f"说话人分离已跳过：{why}")
            else:
                try:
                    log("正在分离说话人（本地声纹聚类）…")
                    progress(0.9)
                    waves = decode_audio(src_path, 16000)
                    diarizer = get_diarizer(settings)
                    turns = diarizer.run(waves)
                    lines, speakers = assign_speakers(lines, turns)
                    if settings.diarize_prefix:
                        for ln in lines:
                            if ln.speaker:
                                ln.text = f"{ln.speaker}：{ln.text}"
                    log(f"识别到 {len(speakers)} 位说话人，共 {len(turns)} 个发言段。")
                    if len(speakers) <= 1:
                        log("提示：只分离出 1 位说话人，人数阈值可能偏大，可调低阈值重试。")
                except Exception as exc:
                    log(f"说话人分离失败：{exc}")

        secondary: list[str] | None = None
        if settings.translate_enabled and settings.translate_api_key:
            target = LANG_NAME.get(settings.translate_target, "中文")
            log(f"翻译为{target}…")
            try:
                # 说话人前缀不参与翻译，译完再贴回去，避免把「说话人1」翻走
                heads = [f"{ln.speaker}：" if (ln.speaker and settings.diarize_prefix) else "" for ln in lines]
                bodies = []
                for ln, head in zip(lines, heads):
                    t = ln.text
                    bodies.append(t[len(head):] if head and t.startswith(head) else t)
                secondary = translate_lines(
                    bodies,
                    base_url=settings.translate_base_url,
                    api_key=settings.translate_api_key,
                    model=settings.translate_model,
                    target=target,
                    progress=lambda d, t: progress(0.9 + 0.08 * d / max(1, t)),
                )
                if settings.translate_style == "only":
                    for i, tr in enumerate(secondary):
                        if tr.strip():
                            lines[i].text = heads[i] + tr.strip()
                    secondary = None
                else:
                    secondary = [heads[i] + tr.strip() if tr.strip() else tr
                                 for i, tr in enumerate(secondary)]
                log("翻译完成。")
            except Exception as exc:
                log(f"翻译失败，已保留原文：{exc}")

        progress(0.92)
        stem = src_path.stem
        meta = {
            "源文件": src_path.name,
            "识别语言": res.language,
            "时长": _fmt_dur(duration),
            "字幕条数": len(lines),
            "模型": Path(settings.model_dir).name,
            "生成时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        if speakers:
            meta["说话人数"] = len(speakers)

        for fmt in settings.out_formats:
            fmt = fmt.lower()
            try:
                if fmt == "txt":
                    p = _unique_target(out_dir, stem, "txt")
                    formats.write_txt(p, lines, settings.timestamp_txt)
                elif fmt == "srt":
                    p = _unique_target(out_dir, stem, "srt")
                    formats.write_srt(p, lines, secondary)
                elif fmt == "vtt":
                    p = _unique_target(out_dir, stem, "vtt")
                    formats.write_vtt(p, lines, secondary)
                elif fmt == "ass":
                    p = _unique_target(out_dir, stem, "ass")
                    formats.write_ass(p, lines, secondary, settings.burn_font_size)
                elif fmt == "md":
                    p = _unique_target(out_dir, stem, "md")
                    formats.write_md(p, lines, stem, meta)
                elif fmt == "json":
                    p = _unique_target(out_dir, stem, "json")
                    formats.write_json(p, lines, meta, secondary)
                else:
                    continue
                res.outputs.append(str(p))
                log(f"已输出：{p.name}")
            except Exception as exc:
                log(f"写出 {fmt} 失败：{exc}")

        # 对话稿（按说话人合并成段落）
        if speakers:
            try:
                p = _unique_target(out_dir, f"{stem}_对话稿", "txt")
                p.write_text(dialogue_text(lines) + "\n", encoding="utf-8")
                res.outputs.append(str(p))
                log(f"已输出：{p.name}")
            except Exception as exc:
                log(f"写出对话稿失败：{exc}")

        # 可选：把字幕压进视频
        if settings.burn_in and src_path.suffix.lower() in {".mp4", ".mkv", ".avi", ".mov", ".flv", ".webm"}:
            srt_path = next((Path(o) for o in res.outputs if o.endswith(".srt")), None)
            if srt_path and srt_path.exists():
                log("正在压制字幕视频…")
                burned = _unique_target(out_dir, f"{stem}_字幕版", "mp4")
                if burn_subtitle(src_path, srt_path, burned, settings.burn_font_size):
                    res.outputs.append(str(burned))
                    log(f"已输出：{burned.name}")
                else:
                    log("字幕压制失败（检查 ffmpeg 是否可用）")

        res.lines = len(lines)
        res.ok = True
        res.message = f"完成，{len(lines)} 条字幕"
        progress(1.0)
    except Cancelled:
        res.message = "已取消"
        log("任务已取消。")
    except EngineError as exc:
        res.message = str(exc)
        log(f"失败：{exc}")
    except Exception as exc:
        res.message = f"异常：{exc}"
        log(f"异常：{exc}")
        log(traceback.format_exc(limit=3))
    finally:
        res.elapsed = time.time() - t0
    return res


def _fmt_dur(sec: float) -> str:
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"