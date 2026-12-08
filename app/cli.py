"""命令行模式：不做界面，直接批量转写。"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .config import LANGS, Settings, load_settings, save_settings, scan_models
from .engine import Engine
from .media import scan_inputs
from .pipeline import process_file


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="nowordlost",
        description="一字不落 · NoWordLost 命令行 —— 本地音视频批量转文字/字幕",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例：python main.py --cli \"D:\\课程\" -o G:\\out -f srt txt --lang zh",
    )
    p.add_argument("inputs", nargs="+", help="文件或文件夹（可多个）")
    p.add_argument("--cli", action="store_true", help="强制使用命令行模式")
    p.add_argument("-o", "--out", help="输出目录，默认 output")
    p.add_argument("-m", "--model", help="模型目录，默认自动选择")
    p.add_argument("-l", "--lang", default="zh", help="识别语言代码，默认 zh，auto 自动检测")
    p.add_argument("-d", "--device", default="cuda", choices=["cuda", "cpu"])
    p.add_argument("-c", "--compute-type", default="float16",
                   choices=["float16", "int8", "float32", "int8_float16"])
    p.add_argument("-b", "--beam", type=int, default=5, help="beam size，默认 5")
    p.add_argument("-f", "--formats", nargs="+", default=["srt", "txt"],
                   choices=["txt", "srt", "vtt", "ass", "md", "json"])
    p.add_argument("--max-chars", type=int, default=18, help="单行字数上限，默认 18")
    p.add_argument("--max-duration", type=float, default=6.0, help="单条字幕最长秒数")
    p.add_argument("--no-vad", action="store_true", help="关闭 VAD 静音过滤")
    p.add_argument("--vad-ms", type=int, default=500, help="静音判定毫秒数")
    p.add_argument("--prompt", default="", help="热词 / 领域提示")
    p.add_argument("--no-words", action="store_true", help="不启用词级时间戳")
    p.add_argument("--burn", action="store_true", help="把字幕压进视频")
    p.add_argument("--diarize", action="store_true", help="启用说话人分离（谁在说话）")
    p.add_argument("--speakers", type=int, default=0,
                   help="说话人数，默认 0 自动判断，可指定 2/3/4…")
    p.add_argument("--diar-threshold", type=float, default=0.5,
                   help="聚类阈值，越小越容易分出更多人，默认 0.5")
    p.add_argument("--no-speaker-prefix", action="store_true", help="字幕里不加「说话人N：」前缀")
    p.add_argument("--translate", action="store_true", help="启用翻译（读取 config.json 的接口配置）")
    p.add_argument("--save-settings", action="store_true", help="把本次参数写入 config.json")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings()

    if args.out:
        settings.output_dir = str(Path(args.out).resolve())
    if args.model:
        settings.model_dir = str(Path(args.model).resolve())
    elif not settings.model_dir or not Path(settings.model_dir).exists():
        models = scan_models()
        if models:
            settings.model_dir = models[0]["path"]
    settings.language = args.lang
    settings.device = args.device
    settings.compute_type = args.compute_type
    settings.beam_size = args.beam
    settings.out_formats = args.formats
    settings.max_chars = args.max_chars
    settings.max_duration = args.max_duration
    settings.vad_filter = not args.no_vad
    settings.vad_min_silence_ms = args.vad_ms
    settings.initial_prompt = args.prompt
    settings.word_timestamps = not args.no_words
    settings.burn_in = args.burn
    settings.diarize_enabled = args.diarize
    settings.diarize_max_speakers = args.speakers
    settings.diarize_threshold = args.diar_threshold
    settings.diarize_prefix = not args.no_speaker_prefix
    settings.translate_enabled = args.translate or settings.translate_enabled

    if not settings.model_dir or not Path(settings.model_dir).exists():
        print("错误：没有可用模型，请先运行 python main.py --models 或到界面里下载。")
        return 2

    files = scan_inputs(args.inputs)
    if not files:
        print("没有找到可处理的音视频文件。")
        return 2

    print(f"模型：{Path(settings.model_dir).name}　设备：{settings.device}/{settings.compute_type}")
    print(f"共 {len(files)} 个文件，输出到 {settings.output_dir}\n")

    engine = Engine()
    ok = 0
    for i, f in enumerate(files, 1):
        print(f"[{i}/{len(files)}] {Path(f).name}")

        def log(msg: str) -> None:
            print("    " + msg)

        last = {"p": -1}

        def prog(p: float) -> None:
            pct = int(p * 100)
            if pct // 10 != last["p"]:
                last["p"] = pct // 10
                print(f"    进度 {pct}%")

        res = process_file(f, settings, engine, log=log, progress=prog)
        if res.ok:
            ok += 1
            print(f"    完成：{res.lines} 条字幕，用时 {res.elapsed:.0f}s")
        else:
            print(f"    失败：{res.message}")

    if args.save_settings:
        save_settings(settings)
    print(f"\n全部结束：成功 {ok}/{len(files)}，输出目录 {settings.output_dir}")
    return 0 if ok == len(files) else 1


def list_models() -> None:
    models = scan_models()
    if not models:
        print("尚未安装模型。可在界面「模型」页下载，或把 faster-whisper 模型目录放到 models/ 下。")
        return
    for m in models:
        print(f"{m['name']:<34} {m['size'] / 1e9:>5.2f} GB  {m['path']}")