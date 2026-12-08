"""运行环境修补与自检：让整个文件夹拷到别人的机器上也能跑起来。

三件事：
1. setup_cuda_dlls()：把 pip 装的 CUDA 运行库（nvidia-cublas-cu12 / nvidia-cudnn-cu12）
   目录注册进 DLL 搜索路径。没有这段，装机时没装 PyTorch 的机器会直接掉回 CPU；
2. env_report()：给人看的环境体检（Python、依赖、ffmpeg、模型、显卡）；
3. 供 main.py --doctor 调用打印。
"""
from __future__ import annotations

import importlib.metadata as md
import os
import platform
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED = [
    ("faster-whisper", "faster_whisper"),
    ("ctranslate2", "ctranslate2"),
    ("PySide6", "PySide6"),
    ("pysubs2", "pysubs2"),
    ("zhconv", "zhconv"),
    ("sherpa-onnx", "sherpa_onnx"),
    ("av", "av"),
    ("numpy", "numpy"),
    ("huggingface_hub", "huggingface_hub"),
]

_dll_dirs: list[str] = []


def setup_cuda_dlls() -> list[str]:
    """把 site-packages/nvidia/*/bin 加进 DLL 搜索路径，返回已注册的目录。"""
    if os.name != "nt":
        return []
    registered: list[str] = []
    roots: list[Path] = []
    for base in {Path(p) for p in sys.path if p}:
        nv = base / "nvidia"
        if nv.is_dir():
            roots.append(nv)
    if not roots:
        return []
    for nv in roots:
        for sub in sorted(nv.iterdir()):
            for cand in (sub / "bin", sub / "lib"):
                if cand.is_dir():
                    try:
                        os.add_dll_directory(str(cand))
                        registered.append(str(cand))
                    except OSError:
                        pass
    # 顺带把目录塞进 PATH，兼容少数仍走 PATH 加载的库
    if registered:
        os.environ["PATH"] = os.pathsep.join(registered + [os.environ.get("PATH", "")])
        _dll_dirs.extend(registered)
    return registered


def _ver(pkg: str) -> str:
    try:
        return md.version(pkg)
    except Exception:
        pass
    for alt in (f"{pkg}-Essentials", f"{pkg}_Essentials"):
        try:
            return md.version(alt)
        except Exception:
            continue
    try:
        mod = __import__(pkg.replace("-", "_"), fromlist=["__version__"])
        return str(getattr(mod, "__version__", ""))
    except Exception:
        return ""


def env_report() -> tuple[bool, list[str]]:
    """返回 (是否可正常使用, 报告行)。"""
    lines: list[str] = []
    ok = True

    lines.append(f"Python：{platform.python_version()}（{platform.architecture()[0]}）  {sys.executable}")
    if sys.version_info < (3, 10):
        lines.append("  ✗ 版本过低，需要 Python 3.10 及以上")
        ok = False
    elif sys.version_info >= (3, 14):
        lines.append("  ! 版本偏新，若某些依赖装不上，建议换 3.11 / 3.12")
    else:
        lines.append("  ✓ 版本合适")

    lines.append("")
    lines.append("依赖：")
    missing = []
    for pkg, mod in REQUIRED:
        try:
            __import__(mod)
            lines.append(f"  ✓ {pkg} {_ver(pkg)}")
        except Exception as exc:
            missing.append(pkg)
            lines.append(f"  ✗ {pkg} 未安装或损坏（{type(exc).__name__}）")
    if missing:
        ok = False
        lines.append("  → 双击「安装依赖.bat」补装")

    lines.append("")
    lines.append("ffmpeg：")
    from .media import find_ffmpeg
    ff = find_ffmpeg()
    if ff:
        lines.append(f"  ✓ {ff}（压制字幕视频可用）")
    else:
        lines.append("  ! 未找到（只影响「生成压制字幕的视频」，识别不需要它）")

    lines.append("")
    lines.append("模型：")
    from .config import scan_models
    models = scan_models()
    if models:
        for m in models:
            lines.append(f"  ✓ {m['name']}  {m['size'] / 1024 ** 3:.2f} GB  {m['path']}")
    else:
        ok = False
        lines.append("  ✗ models 目录里没有可用模型（需要 model.bin + config.json）")
        lines.append("  → 打开「模型」页下载，或从原机器把整个 models 文件夹拷过来")

    from .diarize import find_speaker_models
    seg, emb = find_speaker_models()
    if seg and emb:
        lines.append("  ✓ 说话人分离模型（约 117 MB）")
    else:
        lines.append("  ! 说话人分离模型未安装（不影响普通转写，要用「谁在说话」需在模型页下载）")

    lines.append("")
    lines.append("显卡：")
    try:
        import ctranslate2
        n = ctranslate2.get_cuda_device_count()
        if n > 0:
            lines.append(f"  ✓ 检测到 {n} 块可用 CUDA 设备，可用 float16 加速")
            if _dll_dirs:
                lines.append(f"  ✓ 已注册 CUDA 运行库目录 {len(_dll_dirs)} 个")
        else:
            lines.append("  ! 未检测到 CUDA 设备，将以 CPU 运行（可用，速度慢一些）")
            lines.append("  → 有 N 卡时检查驱动；并确认装了 CUDA 运行库（安装依赖.bat 会尝试）")
    except Exception as exc:
        lines.append(f"  ! 显卡检测失败：{exc}")
    try:
        import shutil as _sh
        free = _sh.disk_usage(str(ROOT)).free / 1024 ** 3
        lines.append(f"  · 安装盘剩余空间 {free:.1f} GB")
    except Exception:
        pass

    lines.append("")
    lines.append("结论：" + ("一切就绪，可以开始转写。" if ok else "还缺东西，按上面标 ✗ 的提示补齐即可。"))
    return ok, lines


def print_report() -> int:
    ok, lines = env_report()
    print("\n".join(lines))
    return 0 if ok else 1