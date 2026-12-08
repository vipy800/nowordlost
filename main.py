"""一字不落 · NoWordLost 入口：默认启动界面，带 --cli 时走命令行。"""
from __future__ import annotations

import os
import sys
import warnings
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# 模型下载与调用统一走镜像，避免国内直连超时
warnings.filterwarnings("ignore")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

# 把 pip 装的 CUDA 运行库注册进 DLL 路径（别人机器上没装 PyTorch 时靠它跑 GPU）
try:
    from app.runtime_env import setup_cuda_dlls
    setup_cuda_dlls()
except Exception:
    pass


def _setup_log() -> None:
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    f = open(logs / "app.log", "a", encoding="utf-8")
    sys.stdout = sys.stdout
    sys.stderr = f


def main() -> int:
    argv = sys.argv[1:]

    if argv and argv[0] in ("--models", "list-models"):
        from app.cli import list_models
        list_models()
        return 0

    if argv and argv[0] in ("--doctor", "doctor"):
        from app.runtime_env import print_report
        return print_report()

    if "--cli" in argv:
        from app.cli import main as cli_main
        argv = [a for a in argv if a != "--cli"]
        return cli_main(argv)

    # 截图模式：--shot out.png（用于自检界面）
    shot = None
    page = 0
    if "--shot" in argv:
        i = argv.index("--shot")
        shot = argv[i + 1] if len(argv) > i + 1 else str(ROOT / "shot.png")
        rest = argv[:i] + argv[i + 2:]
        if "--page" in rest:
            j = rest.index("--page")
            try:
                page = int(rest[j + 1])
            except Exception:
                page = 0
            rest = rest[:j] + rest[j + 2:]
        argv = rest

    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("NoWordLost")

    from app.ui.main_window import MainWindow
    win = MainWindow()
    win.show()
    if page:
        win.sidebar.select(page)

    if shot:
        def grab() -> None:
            win.grab().save(shot)
            print(f"saved {shot}")
            app.quit()
        QTimer.singleShot(1500, grab)

    return app.exec()


if __name__ == "__main__":
    try:
        _setup_log()
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
