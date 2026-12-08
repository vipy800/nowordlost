"""主窗口：任务、模型、设置、关于四个页面 + 后台线程。"""
from __future__ import annotations

import dataclasses
import os
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QSize, QUrl
from PySide6.QtGui import QIcon, QFont, QColor, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QScrollArea, QSizeGrip, QSpinBox, QSplitter, QStackedWidget, QVBoxLayout,
    QWidget, QAbstractItemView,
)

from ..config import LANGS, LANG_NAME, ROOT, Settings, load_settings, save_settings, scan_models
from ..engine import Engine
from ..media import media_duration, scan_inputs
from ..models import REGISTRY, download, download_speaker, installed
from ..pipeline import JobResult, process_file
from . import skins
from .widgets import Badge, Card, DropArea, LivePane, LogPane, Sidebar, StatCard, TaskTable, TitleBar

APP_TITLE = "一字不落 · NoWordLost"
VERSION = "2.0"

# 发布 / 分发地址：新版本放这里，关于页一键打开或复制
LINKS = (
    ("夸克网盘", "https://pan.quark.cn/s/8f58fd4c32d6"),
    ("迅雷网盘", "https://pan.xunlei.com/s/VP8Ipwiy0-bYoTObQ6tqcRRKA1?pwd=d8k9"),
    ("开源地址", "https://github.com/vipy800/nowordlost"),
)

# 翻译接口的快速注册入口（专属邀请链接，双方各有赠送）
REGISTER = {
    "siliconflow": {
        "label": "硅基流动",
        "url": "https://cloud.siliconflow.cn/i/9VTziPIQ",
        "base": "https://api.siliconflow.cn/v1",
        "model": "Qwen/Qwen3-8B",
        "tip": ("硅基流动：支持调用 API，模型全。通过专属链接注册送 16 元，够用几个月。\n"
                "（专属邀请链接，注册后在控制台创建 Key，粘到上方「API Key」）\n"
                "https://cloud.siliconflow.cn/i/9VTziPIQ"),
    },
    "zhipu": {
        "label": "智谱 GLM",
        "url": ("https://www.bigmodel.cn/invite?icode="
                "XG%2FAr2D7pjbGwf3MI83HHWczbXFgPRGIalpycrEwJ28%3D"),
        "base": "https://open.bigmodel.cn/api/paas/v4",
        "model": "",
        "tip": ("智谱 GLM：GLM-5.3 最新模型，支持调用 API。通过专属链接注册送 2 亿 Tokens。\n"
                "（专属邀请链接，注册后在控制台创建 Key，粘到上方「API Key」）\n"
                "https://www.bigmodel.cn/invite?icode=XG%2FAr2D7pjbGwf3MI83HHWczbXFgPRGIalpycrEwJ28%3D"),
    },
}


# --------------------------------------------------------------------------- 后台线程
class ConvertWorker(QThread):
    file_started = Signal(int, str)
    file_progress = Signal(int, float)
    file_done = Signal(int, object)
    log = Signal(str)
    live = Signal(str)
    all_done = Signal()

    def __init__(self, queue: list[int], sources: dict[int, str], settings: Settings,
                 engine: Engine, parent=None):
        super().__init__(parent)
        self.queue = queue
        self.sources = sources
        self.settings = settings
        self.engine = engine
        self._stop = False

    def cancel(self) -> None:
        self._stop = True

    def run(self) -> None:  # noqa: D401
        for idx in self.queue:
            if self._stop:
                self.log.emit("已停止，剩余任务未执行。")
                break
            src = self.sources[idx]
            self.file_started.emit(idx, src)
            res = process_file(
                src, self.settings, self.engine,
                log=lambda m, i=idx: self.log.emit(f"[{Path(self.sources[i]).name}] {m}"),
                progress=lambda p, i=idx: self.file_progress.emit(i, p),
                live=lambda line, i=idx: self.live.emit(
                    f"[{_hms(line.start)}] {line.text}"),
                cancelled=lambda: self._stop,
            )
            self.file_done.emit(idx, res)
        self.all_done.emit()


class DownloadWorker(QThread):
    progress = Signal(float, str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, key: str, parent=None):
        super().__init__(parent)
        self.key = key
        self._stop = False

    def cancel(self) -> None:
        self._stop = True

    def run(self) -> None:
        try:
            path = download(self.key, progress=lambda p, m: self.progress.emit(p, m),
                            cancelled=lambda: self._stop)
            self.done.emit(str(path))
        except Exception as exc:
            self.failed.emit(str(exc))


class SpeakerDownloadWorker(QThread):
    progress = Signal(float, str)
    done = Signal()
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop = False

    def cancel(self) -> None:
        self._stop = True

    def run(self) -> None:
        try:
            download_speaker(progress=lambda p, m: self.progress.emit(p, m),
                             cancelled=lambda: self._stop)
            self.done.emit()
        except Exception as exc:
            self.failed.emit(str(exc))


class ImportWorker(QThread):
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, src: str, parent=None):
        super().__init__(parent)
        self.src = src

    def run(self) -> None:
        try:
            import shutil
            src = Path(self.src)
            dst = ROOT / "models" / src.name
            if dst.exists():
                raise RuntimeError(f"models 下已存在同名目录：{src.name}")
            shutil.copytree(src, dst)
            self.done.emit(str(dst))
        except Exception as exc:
            self.failed.emit(str(exc))


def _hms(sec: float) -> str:
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


# --------------------------------------------------------------------------- 主窗口
class MainWindow(QMainWindow):
    def __init__(self, settings: Settings | None = None):
        super().__init__()
        self.settings = settings or load_settings()
        self.engine = Engine()
        self.jobs: list[dict] = []
        self.worker: ConvertWorker | None = None
        self.dl_worker: DownloadWorker | None = None
        self.spk_worker: SpeakerDownloadWorker | None = None
        self._dl_buttons: dict[str, QPushButton] = {}

        self.setWindowTitle(APP_TITLE)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.resize(1200, 830)
        self.setMinimumSize(1040, 720)
        icon_path = ROOT / "assets" / "icon.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.titlebar = TitleBar()
        outer.addWidget(self.titlebar)
        self.titlebar.btn_close.clicked.connect(self.close)
        self.titlebar.btn_min.clicked.connect(self.showMinimized)
        self.titlebar.btn_max.clicked.connect(self._toggle_max)
        self.titlebar.btn_skin.clicked.connect(self.toggle_skin)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.sidebar = Sidebar()
        body.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        outer.addLayout(body, 1)

        self.page_tasks = self._build_tasks_page()
        self.page_models = self._build_models_page()
        self.page_settings = self._build_settings_page()
        self.page_about = self._build_about_page()
        for p in (self.page_tasks, self.page_models, self.page_settings, self.page_about):
            self.stack.addWidget(p)

        self.sidebar.nav_changed.connect(self._on_nav)
        self.apply_skin(self.settings.skin, persist=False)
        self.log(f"{APP_TITLE} v{VERSION} 已启动")
        self._report_env()
        self.refresh_models()
        self._load_settings_to_ui()

    # ---------------------------------------------------------------- 皮肤
    def apply_skin(self, name: str, persist: bool = True) -> None:
        if name not in skins.PALETTES:
            name = "night"
        self.settings.skin = name
        self.setStyleSheet(skins.qss(skins.PALETTES[name]))
        if hasattr(self, "titlebar"):
            self.titlebar.btn_skin.setText("◐ 夜航" if name == "night" else "◐ 便当")
        if hasattr(self, "btn_tab_live"):
            self._switch_tab("live" if not self.log_pane.isVisible() else "log")
        if persist:
            save_settings(self.settings)

    def toggle_skin(self) -> None:
        self.apply_skin("bento" if self.settings.skin == "night" else "night")

    def _toggle_max(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _on_nav(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        if idx == 1:
            self.refresh_models()

    # ---------------------------------------------------------------- 任务页
    def _build_tasks_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("任务")
        title.setStyleSheet("font-size:19px;font-weight:700;")
        head.addWidget(title)
        head.addSpacing(8)
        self.badge_queue = Badge("0 个文件")
        head.addWidget(self.badge_queue)
        head.addStretch(1)

        self.btn_add_file = QPushButton("＋ 添加文件")
        self.btn_add_dir = QPushButton("＋ 添加文件夹")
        self.btn_clear = QPushButton("清空列表")
        self.btn_clear.setObjectName("Ghost")
        for b in (self.btn_add_file, self.btn_add_dir, self.btn_clear):
            b.setCursor(Qt.PointingHandCursor)
            head.addWidget(b)
        lay.addLayout(head)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.stat_wait = StatCard("待处理", "0")
        self.stat_done = StatCard("已完成", "0")
        self.stat_time = StatCard("累计用时", "00:00")
        self.stat_chars = StatCard("字幕条数", "0")
        for s in (self.stat_wait, self.stat_done, self.stat_time, self.stat_chars):
            stats.addWidget(s, 1)
        lay.addLayout(stats)

        self.drop = DropArea()
        self.drop.setMaximumHeight(112)
        lay.addWidget(self.drop)

        split = QSplitter(Qt.Vertical)
        split.setChildrenCollapsible(False)
        self.table = TaskTable()
        split.addWidget(self.table)

        bottom = QWidget()
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 6, 0, 0)
        bl.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_start = QPushButton("▶  开始转换")
        self.btn_start.setObjectName("Primary")
        self.btn_start.setMinimumWidth(130)
        self.btn_stop = QPushButton("■  停止")
        self.btn_open_out = QPushButton("打开输出目录")
        for b in (self.btn_start, self.btn_stop, self.btn_open_out):
            b.setCursor(Qt.PointingHandCursor)
            row.addWidget(b)
        row.addStretch(1)
        self.lbl_engine = QLabel("引擎：待加载")
        self.lbl_engine.setObjectName("Hint")
        row.addWidget(self.lbl_engine)
        bl.addLayout(row)

        self.tabs = QFrame()
        tl = QVBoxLayout(self.tabs)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(6)
        tabrow = QHBoxLayout()
        self.btn_tab_live = QPushButton("实时字幕")
        self.btn_tab_log = QPushButton("运行日志")
        for b in (self.btn_tab_live, self.btn_tab_log):
            b.setObjectName("Ghost")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            tabrow.addWidget(b)
        tabrow.addStretch(1)
        tl.addLayout(tabrow)

        self.live_pane = LivePane()
        self.live_pane.setPlaceholderText("识别结果会实时显示在这里，完成后自动写入输出目录。")
        self.log_pane = LogPane()
        self.live_pane.setMinimumHeight(70)
        self.log_pane.setMinimumHeight(70)
        self.log_pane.hide()
        tl.addWidget(self.live_pane)
        tl.addWidget(self.log_pane)
        bl.addWidget(self.tabs)
        bottom.setMinimumHeight(160)
        split.addWidget(bottom)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([400, 230])

        self.btn_tab_live.clicked.connect(lambda: self._switch_tab("live"))
        self.btn_tab_log.clicked.connect(lambda: self._switch_tab("log"))
        self._switch_tab("live")

        lay.addWidget(split, 1)
        self.sizegrip = QSizeGrip(page)
        self.sizegrip.setFixedSize(14, 14)

        self.btn_add_file.clicked.connect(self.pick_files)
        self.btn_add_dir.clicked.connect(self.pick_folder)
        self.btn_clear.clicked.connect(self.clear_jobs)
        self.btn_start.clicked.connect(self.start_jobs)
        self.btn_stop.clicked.connect(self.stop_jobs)
        self.btn_open_out.clicked.connect(self.open_output)
        self.drop.files_dropped.connect(self.add_paths)
        self.drop.clicked.connect(self.pick_files)
        self.table.itemDoubleClicked.connect(lambda item: self._open_row_output(item.row()))
        return page

    def _switch_tab(self, which: str) -> None:
        live = which == "live"
        self.live_pane.setVisible(live)
        self.log_pane.setVisible(not live)
        accent = skins.PALETTES[self.settings.skin]["accent"]
        self.btn_tab_live.setStyleSheet(f"color:{accent};font-weight:600;" if live else "")
        self.btn_tab_log.setStyleSheet("" if live else f"color:{accent};font-weight:600;")

    def pick_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择音视频文件", self.settings.last_input_dir or "",
            "媒体文件 (*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus *.wma *.mp4 *.mkv *.avi *.flv *.mov *.wmv *.ts *.webm *.m4v);;所有文件 (*.*)")
        if files:
            self.settings.last_input_dir = str(Path(files[0]).parent)
            self.add_paths(files)

    def pick_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "选择文件夹", self.settings.last_input_dir or "")
        if d:
            self.settings.last_input_dir = d
            self.add_paths([d])

    def add_paths(self, paths: list[str]) -> None:
        files = scan_inputs(paths)
        if not files:
            self.log("没有找到可处理的音视频文件。")
            return
        existing = {j["src"] for j in self.jobs}
        added = 0
        for f in files:
            if f in existing:
                continue
            idx = len(self.jobs)
            self.jobs.append({"src": f, "state": "pending", "elapsed": 0.0, "result": None})
            self.table.ensure_row(idx, Path(f).name)
            added += 1
        self.log(f"已添加 {added} 个文件。")
        self._update_stats()

    def clear_jobs(self) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "提示", "任务正在运行，请先停止再清空。")
            return
        self.jobs.clear()
        self.table.setRowCount(0)
        self.live_pane.clear()
        self._update_stats()

    def start_jobs(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        queue = [i for i, j in enumerate(self.jobs) if j["state"] in ("pending", "failed")]
        if not queue:
            QMessageBox.information(self, "提示", "没有待处理的任务，请先添加文件。")
            return
        self._collect_ui_settings()
        if not self.settings.model_dir or not Path(self.settings.model_dir).exists():
            QMessageBox.warning(self, "缺少模型", "还没有可用的模型，请先到「模型」页下载。")
            self.sidebar.select(1)
            return
        save_settings(self.settings)
        self.btn_start.setEnabled(False)
        self.lbl_engine.setText(f"引擎：{Path(self.settings.model_dir).name} / {self.settings.device}")
        sources = {i: self.jobs[i]["src"] for i in queue}
        self.worker = ConvertWorker(queue, sources, dataclasses.replace(self.settings), self.engine, self)
        self.worker.file_started.connect(self._on_file_started)
        self.worker.file_progress.connect(self._on_file_progress)
        self.worker.file_done.connect(self._on_file_done)
        self.worker.log.connect(self.log)
        self.worker.live.connect(self.live)
        self.worker.all_done.connect(self._on_all_done)
        self.worker.start()

    def stop_jobs(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.log("正在停止…（当前文件完成后退出）")
            self.btn_stop.setEnabled(False)

    def _on_file_started(self, idx: int, src: str) -> None:
        self.jobs[idx]["state"] = "running"
        self.table.set_state(idx, "识别中", "#6E8BFF")
        dur = media_duration(src)
        self.table.set_meta(idx, 1, _hms(dur) if dur else "--:--")
        self.live_pane.appendPlainText(f"—— {Path(src).name} ——")
        self._update_stats()

    def _on_file_progress(self, idx: int, p: float) -> None:
        self.table.set_progress(idx, p)

    def _on_file_done(self, idx: int, res: JobResult) -> None:
        j = self.jobs[idx]
        j["result"] = res
        j["elapsed"] = res.elapsed
        if res.ok:
            j["state"] = "done"
            self.table.set_state(idx, "完成", "#3DDC97")
            self.table.set_progress(idx, 1.0)
            self.table.set_meta(idx, 5, f"{len(res.outputs)} 个文件" if res.outputs else "")
            self.live_pane.appendPlainText(
                f"✔ {Path(res.src).name} 完成：{res.lines} 条字幕，用时 {res.elapsed:.0f}s")
        elif res.message == "已取消":
            j["state"] = "pending"
            self.table.set_state(idx, "已取消", "#FFB454")
        else:
            j["state"] = "failed"
            self.table.set_state(idx, "失败", "#FF6B81")
            self.live_pane.appendPlainText(f"✘ {Path(res.src).name}：{res.message}")
        self.table.set_meta(idx, 4, f"{res.elapsed:.0f}s")
        self._update_stats()

    def _on_all_done(self) -> None:
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(True)
        self.log("全部任务结束。")
        if self.settings.open_output_when_done:
            self.open_output()

    def _update_stats(self) -> None:
        wait = sum(1 for j in self.jobs if j["state"] in ("pending", "running", "failed"))
        done = sum(1 for j in self.jobs if j["state"] == "done")
        total = sum(j["elapsed"] for j in self.jobs)
        lines = sum((j["result"].lines if j.get("result") and j["result"].ok else 0) for j in self.jobs)
        self.stat_wait.set_value(str(wait))
        self.stat_done.set_value(str(done))
        self.stat_time.set_value(_hms(total)[3:] if total < 3600 else _hms(total))
        self.stat_chars.set_value(str(lines))
        self.badge_queue.setText(f"{len(self.jobs)} 个文件")
        self.sidebar.status.setText(f"队列 {wait} · 完成 {done}")

    def log(self, text: str) -> None:
        self.log_pane.add(f"{time.strftime('%H:%M:%S')}  {text}")

    def live(self, text: str) -> None:
        self.live_pane.appendPlainText(text)
        bar = self.live_pane.verticalScrollBar()
        bar.setValue(bar.maximum())

    def open_output(self) -> None:
        p = Path(self.settings.output_dir or "output")
        p.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(p))  # type: ignore[attr-defined]
        except Exception:
            subprocess.Popen(["explorer", str(p)])

    def _open_row_output(self, row: int) -> None:
        if row < 0 or row >= len(self.jobs):
            return
        res = self.jobs[row].get("result")
        if res and res.outputs:
            try:
                os.startfile(str(Path(res.outputs[0]).parent))  # type: ignore[attr-defined]
            except Exception:
                pass

    # ---------------------------------------------------------------- 模型页
    def _build_models_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(18, 16, 18, 14)
        outer.setSpacing(12)

        head = QHBoxLayout()
        t = QLabel("模型")
        t.setStyleSheet("font-size:19px;font-weight:700;")
        head.addWidget(t)
        head.addSpacing(8)
        self.badge_models = Badge("")
        head.addWidget(self.badge_models)
        head.addStretch(1)
        self.btn_open_models = QPushButton("打开模型目录")
        self.btn_open_models.setCursor(Qt.PointingHandCursor)
        self.btn_open_models.clicked.connect(lambda: os.startfile(str(ROOT / "models")))  # type: ignore[attr-defined]
        self.btn_import_model = QPushButton("导入本地模型")
        self.btn_import_model.setCursor(Qt.PointingHandCursor)
        self.btn_import_model.clicked.connect(self.import_model)
        head.addWidget(self.btn_import_model)
        head.addWidget(self.btn_open_models)
        outer.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        holder = QWidget()
        self.models_lay = QVBoxLayout(holder)
        self.models_lay.setContentsMargins(0, 0, 6, 0)
        self.models_lay.setSpacing(10)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)
        return page

    def refresh_models(self) -> None:
        while self.models_lay.count():
            item = self.models_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._dl_buttons.clear()

        local = installed()
        card_local = Card("已安装", f"共 {len(local)} 个模型，存放在 models 目录，识别时不会联网。")
        if not local:
            empty = QLabel("还没有模型，先在下面下载一个（推荐 large-v3-turbo，约 1.6 GB）。")
            empty.setObjectName("Hint")
            card_local.lay.addWidget(empty)
        for name, m in local.items():
            row = QHBoxLayout()
            row.setSpacing(10)
            nm = QLabel(name)
            nm.setStyleSheet("font-weight:600;")
            sz = QLabel(f"{m['size'] / 1e9:.2f} GB")
            sz.setObjectName("Hint")
            row.addWidget(nm)
            row.addWidget(sz)
            row.addStretch(1)
            btn_use = QPushButton("当前使用" if Path(self.settings.model_dir).name == name else "设为默认")
            btn_use.setObjectName("Primary" if Path(self.settings.model_dir).name == name else "")
            btn_use.setEnabled(Path(self.settings.model_dir).name != name)
            btn_use.clicked.connect(lambda _=False, n=name: self.use_model(n))
            btn_del = QPushButton("删除")
            btn_del.setObjectName("Ghost")
            btn_del.clicked.connect(lambda _=False, n=name: self.delete_model(n))
            row.addWidget(btn_use)
            row.addWidget(btn_del)
            card_local.lay.addLayout(row)
        self.models_lay.addWidget(card_local)

        card_dl = Card("可下载", "走 HuggingFace 镜像（hf-mirror.com），下载后完全离线运行。")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        for i, spec in enumerate(REGISTRY):
            box = QFrame()
            box.setObjectName("Card")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(14, 12, 14, 12)
            bl.setSpacing(4)
            t1 = QLabel(spec.name)
            t1.setStyleSheet("font-weight:600;")
            t2 = QLabel(f"约 {spec.size_gb} GB · {spec.note}")
            t2.setObjectName("Hint")
            t2.setWordWrap(True)
            bl.addWidget(t1)
            bl.addWidget(t2)
            bar = QProgressBar()
            bar.setValue(0)
            bar.hide()
            btn = QPushButton("下载")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=spec.key, b=bar: self.start_download(k, b))
            bl.addWidget(bar)
            bl.addWidget(btn)
            self._dl_buttons[spec.key] = btn
            grid.addWidget(box, i // 2, i % 2)
        card_dl.lay.addLayout(grid)
        self.models_lay.addWidget(card_dl)

        # 说话人分离模型
        from ..diarize import find_speaker_models
        card_spk = Card("说话人分离模型",
                        "pyannote 分割模型 + 3D-Speaker 中文声纹模型，约 117 MB，走魔搭下载，纯 CPU 运行。")
        seg, emb = find_speaker_models(self.settings)
        state = QLabel("已就绪" if (seg and emb) else "未安装：开启「说话人分离」前需要先下载")
        state.setObjectName("Hint")
        state.setStyleSheet("color:#3DDC97;" if (seg and emb) else "color:#FFB454;")
        card_spk.lay.addWidget(state)
        self.spk_bar = QProgressBar()
        self.spk_bar.setValue(0)
        self.spk_bar.hide()
        self.btn_spk_dl = QPushButton("下载分离模型（约 117 MB）" if not (seg and emb) else "重新校验 / 补齐")
        self.btn_spk_dl.setCursor(Qt.PointingHandCursor)
        self.btn_spk_dl.clicked.connect(self.start_speaker_download)
        card_spk.lay.addWidget(self.spk_bar)
        card_spk.lay.addWidget(self.btn_spk_dl)
        self.models_lay.addWidget(card_spk)
        self.models_lay.addStretch(1)
        self.badge_models.setText(f"{len(local)} 个可用")

    def import_model(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "选择 faster-whisper 模型目录（需含 model.bin 与 config.json）")
        if not d:
            return
        src = Path(d)
        if not (src / "model.bin").exists() or not (src / "config.json").exists():
            QMessageBox.warning(self, "不是有效模型", "该目录缺少 model.bin 或 config.json，不是 faster-whisper 模型。")
            return
        self.log(f"正在导入模型：{src.name} …")
        self.import_worker = ImportWorker(str(src), self)
        self.import_worker.done.connect(self._on_import_done)
        self.import_worker.failed.connect(lambda m: QMessageBox.warning(self, "导入失败", m))
        self.import_worker.start()

    def _on_import_done(self, path: str) -> None:
        self.log(f"模型已导入：{path}")
        self.settings.model_dir = path
        save_settings(self.settings)
        self.refresh_models()
        self._load_settings_to_ui()

    def use_model(self, name: str) -> None:
        self.settings.model_dir = str(ROOT / "models" / name)
        save_settings(self.settings)
        self.engine.release()
        self._load_settings_to_ui()
        self.refresh_models()
        self.lbl_engine.setText(f"引擎：{name}")
        self.log(f"已切换模型：{name}")

    def delete_model(self, name: str) -> None:
        if Path(self.settings.model_dir).name == name:
            QMessageBox.information(self, "提示", "当前正在使用的模型不能删除。")
            return
        if QMessageBox.question(self, "确认", f"删除模型 {name}？") != QMessageBox.Yes:
            return
        from ..models import delete_model as _del
        _del(name)
        self.refresh_models()
        self.log(f"已删除模型 {name}")

    def start_download(self, key: str, bar: QProgressBar) -> None:
        if self.dl_worker and self.dl_worker.isRunning():
            QMessageBox.information(self, "提示", "已有下载任务在进行。")
            return
        bar.show()
        self.dl_worker = DownloadWorker(key, self)
        self.dl_worker.progress.connect(lambda p, msg, b=bar: (b.setValue(int(p * 100)), self.sidebar.status.setText(msg)))
        self.dl_worker.done.connect(lambda path: self._on_download_done(key, bar, path))
        self.dl_worker.failed.connect(lambda msg: self._on_download_failed(key, bar, msg))
        self.dl_worker.start()

    def _on_download_done(self, key: str, bar: QProgressBar, path: str) -> None:
        bar.setValue(100)
        self.log(f"模型下载完成：{path}")
        if not self.settings.model_dir or not Path(self.settings.model_dir).exists():
            self.settings.model_dir = path
            save_settings(self.settings)
        self.refresh_models()
        self._load_settings_to_ui()

    def _on_download_failed(self, key: str, bar: QProgressBar, msg: str) -> None:
        bar.hide()
        self.log(f"下载失败：{msg}")
        QMessageBox.warning(self, "下载失败", msg)

    def start_speaker_download(self) -> None:
        if (self.dl_worker and self.dl_worker.isRunning()) or (
                self.spk_worker and self.spk_worker.isRunning()):
            QMessageBox.information(self, "提示", "已有下载任务在进行。")
            return
        self.spk_bar.show()
        self.spk_bar.setValue(0)
        self.btn_spk_dl.setEnabled(False)
        self.spk_worker = SpeakerDownloadWorker(self)
        self.spk_worker.progress.connect(
            lambda p, m: (self.spk_bar.setValue(int(p * 100)), self.sidebar.status.setText(m)))
        self.spk_worker.done.connect(self._on_speaker_done)
        self.spk_worker.failed.connect(self._on_speaker_failed)
        self.spk_worker.start()

    def _on_speaker_done(self) -> None:
        self.btn_spk_dl.setEnabled(True)
        self.spk_bar.setValue(100)
        self.log("说话人分离模型已就绪。")
        self.refresh_models()
        self._check_diar_status()
        QMessageBox.information(self, "完成", "说话人分离模型已安装，可以在「设置」页开启「启用说话人分离」。")

    def _on_speaker_failed(self, msg: str) -> None:
        self.btn_spk_dl.setEnabled(True)
        self.spk_bar.hide()
        self.log(f"分离模型下载失败：{msg}")
        QMessageBox.warning(self, "下载失败", msg)

    # ---------------------------------------------------------------- 设置页
    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(18, 16, 18, 10)
        outer.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("设置")
        t.setStyleSheet("font-size:19px;font-weight:700;")
        head.addWidget(t)
        head.addStretch(1)
        btn_reset = QPushButton("恢复默认")
        btn_reset.setObjectName("Ghost")
        btn_reset.clicked.connect(self.reset_settings)
        btn_save = QPushButton("保存设置")
        btn_save.setObjectName("Primary")
        btn_save.clicked.connect(self._save_from_ui)
        head.addWidget(btn_reset)
        head.addWidget(btn_save)
        outer.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        holder = QWidget()
        lay = QVBoxLayout(holder)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(12)

        # 识别
        c1 = Card("识别", "识别参数影响速度与准确率，改完保存即可生效。")
        g1 = QGridLayout()
        g1.setHorizontalSpacing(12)
        g1.setVerticalSpacing(9)
        self.cb_model = QComboBox()
        self.cb_model.setMinimumWidth(260)
        self.cb_lang = QComboBox()
        for name, code in LANGS:
            self.cb_lang.addItem(name, code)
        self.cb_device = QComboBox()
        self.cb_device.addItem("显卡（CUDA，推荐）", "cuda")
        self.cb_device.addItem("CPU（慢，兼容性好）", "cpu")
        self.cb_precision = QComboBox()
        for label, val in (("float16（默认，画质最好）", "float16"), ("int8（省显存）", "int8"),
                           ("float32（最慢）", "float32")):
            self.cb_precision.addItem(label, val)
        self.sp_beam = QSpinBox()
        self.sp_beam.setRange(1, 10)
        self.sp_beam.setFixedWidth(90)
        self.chk_vad = QCheckBox("开启 VAD 静音过滤")
        self.sp_vad = QSpinBox()
        self.sp_vad.setRange(100, 5000)
        self.sp_vad.setSingleStep(100)
        self.sp_vad.setSuffix(" ms")
        self.sp_vad.setFixedWidth(110)
        self.chk_prev = QCheckBox("结合前文（可能出现重复句）")
        self.chk_words = QCheckBox("输出词级时间戳（断句更准）")
        self.chk_words.setChecked(True)
        self.txt_prompt = QPlainTextEdit()
        self.txt_prompt.setPlaceholderText("热词 / 领域提示：人名、公司名、专业术语，用顿号或换行分隔")
        self.txt_prompt.setFixedHeight(64)

        g1.addWidget(QLabel("模型"), 0, 0)
        g1.addWidget(self.cb_model, 0, 1, 1, 3)
        g1.addWidget(QLabel("识别语言"), 1, 0)
        g1.addWidget(self.cb_lang, 1, 1)
        g1.addWidget(QLabel("推理设备"), 1, 2)
        g1.addWidget(self.cb_device, 1, 3)
        g1.addWidget(QLabel("计算精度"), 2, 0)
        g1.addWidget(self.cb_precision, 2, 1)
        g1.addWidget(QLabel("beam size"), 2, 2)
        g1.addWidget(self.sp_beam, 2, 3)
        g1.addWidget(self.chk_vad, 3, 0, 1, 2)
        g1.addWidget(self.sp_vad, 3, 2)
        g1.addWidget(self.chk_prev, 4, 0, 1, 2)
        g1.addWidget(self.chk_words, 4, 2, 1, 2)
        g1.addWidget(QLabel("热词提示"), 5, 0)
        g1.addWidget(self.txt_prompt, 5, 1, 1, 3)
        c1.lay.addLayout(g1)
        lay.addWidget(c1)

        # 字幕
        c2 = Card("字幕排版", "按字数与标点重新断句，长句不会再被硬切。")
        g2 = QGridLayout()
        g2.setHorizontalSpacing(12)
        g2.setVerticalSpacing(9)
        self.sp_chars = QSpinBox()
        self.sp_chars.setRange(8, 40)
        self.sp_chars.setSuffix(" 字/行")
        self.sp_maxdur = QDoubleSpinBox()
        self.sp_maxdur.setRange(2.0, 15.0)
        self.sp_maxdur.setSingleStep(0.5)
        self.sp_maxdur.setSuffix(" 秒")
        self.sp_mindur = QDoubleSpinBox()
        self.sp_mindur.setRange(0.3, 3.0)
        self.sp_mindur.setSingleStep(0.1)
        self.sp_mindur.setSuffix(" 秒")
        self.chk_simple = QCheckBox("繁体自动转简体")
        self.txt_rules = QPlainTextEdit()
        self.txt_rules.setPlaceholderText("术语替换，每行一条，例如：\n人工智能=>AI\n张总=>张总（CEO）")
        self.txt_rules.setFixedHeight(60)
        fmt_row = QHBoxLayout()
        self.fmt_checks: dict[str, QCheckBox] = {}
        for fmt in ("txt", "srt", "vtt", "ass", "md", "json"):
            cb = QCheckBox(fmt.upper())
            self.fmt_checks[fmt] = cb
            fmt_row.addWidget(cb)
        fmt_row.addStretch(1)

        g2.addWidget(QLabel("每行字数"), 0, 0)
        g2.addWidget(self.sp_chars, 0, 1)
        g2.addWidget(QLabel("单条最长"), 0, 2)
        g2.addWidget(self.sp_maxdur, 0, 3)
        g2.addWidget(QLabel("单条最短"), 0, 4)
        g2.addWidget(self.sp_mindur, 0, 5)
        g2.addWidget(self.chk_simple, 1, 0, 1, 3)
        g2.addWidget(QLabel("输出格式"), 2, 0)
        g2.addLayout(fmt_row, 2, 1, 1, 5)
        g2.addWidget(QLabel("替换规则"), 3, 0)
        g2.addWidget(self.txt_rules, 3, 1, 1, 5)
        c2.lay.addLayout(g2)
        lay.addWidget(c2)

        # 说话人分离
        c2b = Card("说话人分离（谁在说话）",
                   "本地声纹聚类，纯离线、不需要 token。开启后每句话会自动标注说话人，并额外输出一份按人合并的对话稿。")
        g2b = QGridLayout()
        g2b.setHorizontalSpacing(12)
        g2b.setVerticalSpacing(9)
        self.chk_diar = QCheckBox("启用说话人分离")
        self.cb_speakers = QComboBox()
        self.cb_speakers.addItem("自动判断人数", 0)
        for n in (2, 3, 4, 5, 6):
            self.cb_speakers.addItem(f"固定 {n} 人", n)
        self.sp_diar_thr = QDoubleSpinBox()
        self.sp_diar_thr.setRange(0.20, 0.90)
        self.sp_diar_thr.setSingleStep(0.05)
        self.sp_diar_thr.setDecimals(2)
        self.sp_diar_thr.setFixedWidth(90)
        self.chk_diar_prefix = QCheckBox("字幕里加「说话人N：」前缀")
        self.lbl_diar = QLabel("检查中…")
        self.lbl_diar.setObjectName("Hint")
        btn_diar_dir = QPushButton("打开分离模型目录")
        btn_diar_dir.setObjectName("Ghost")
        btn_diar_dir.clicked.connect(lambda: self._open_speaker_dir())

        g2b.addWidget(self.chk_diar, 0, 0, 1, 2)
        g2b.addWidget(QLabel("说话人数"), 1, 0)
        g2b.addWidget(self.cb_speakers, 1, 1)
        g2b.addWidget(QLabel("聚类阈值"), 1, 2)
        g2b.addWidget(self.sp_diar_thr, 1, 3)
        g2b.addWidget(self.chk_diar_prefix, 2, 0, 1, 3)
        g2b.addWidget(self.lbl_diar, 3, 0, 1, 3)
        g2b.addWidget(btn_diar_dir, 3, 3, 1, 2)
        c2b.lay.addLayout(g2b)
        lay.addWidget(c2b)

        # 翻译
        c3 = Card("双语翻译（可选）", "接任意 OpenAI 兼容接口，把字幕整条翻译成目标语言，输出原文+译文双行字幕。")
        g3 = QGridLayout()
        g3.setHorizontalSpacing(12)
        g3.setVerticalSpacing(9)
        self.chk_trans = QCheckBox("启用翻译")
        self.ed_base = QLineEdit()
        self.ed_base.setPlaceholderText("https://api.siliconflow.cn/v1")
        self.ed_key = QLineEdit()
        self.ed_key.setEchoMode(QLineEdit.Password)
        self.ed_key.setPlaceholderText("sk-...")
        self.ed_model = QLineEdit()
        self.ed_model.setPlaceholderText("Qwen/Qwen3-8B")
        self.cb_target = QComboBox()
        self.cb_style = QComboBox()
        self.cb_style.addItem("原文 + 译文（双行）", "bilingual")
        self.cb_style.addItem("只保留译文", "only")
        g3.addWidget(self.chk_trans, 0, 0, 1, 2)
        g3.addWidget(QLabel("接口地址"), 1, 0)
        g3.addWidget(self.ed_base, 1, 1, 1, 3)
        g3.addWidget(QLabel("API Key"), 2, 0)
        g3.addWidget(self.ed_key, 2, 1, 1, 3)
        g3.addWidget(QLabel("模型名"), 3, 0)
        g3.addWidget(self.ed_model, 3, 1)
        g3.addWidget(QLabel("译文语言"), 3, 2)
        g3.addWidget(self.cb_target, 3, 3)
        hint_trans = QLabel(
            "地址填到 /v1 或 /v4 即可，例如硅基流动 https://api.siliconflow.cn/v1；"
            "本地 Ollama 填 http://127.0.0.1:11434/v1（Key 随便填）。"
            "不启用翻译时不会发出任何网络请求。")
        hint_trans.setObjectName("Hint")
        hint_trans.setWordWrap(True)
        g3.addWidget(hint_trans, 5, 0, 1, 4)

        # 快速注册（邀请链接）：没有 Key 的用户不用另外去搜渠道
        reg_row = QHBoxLayout()
        reg_row.setSpacing(6)
        lbl_reg = QLabel("还没有 Key？")
        lbl_reg.setObjectName("Hint")
        reg_row.addWidget(lbl_reg)
        for key, text in (
            ("siliconflow", "硅基流动 · 注册送 16 元"),
            ("zhipu", "智谱 GLM · 注册送 2 亿 Tokens"),
        ):
            btn = QPushButton(text + " ↗")
            btn.setObjectName("Ghost")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(REGISTER[key]["tip"])
            btn.clicked.connect(lambda _=False, k=key: self._open_register(k))
            reg_row.addWidget(btn)
        reg_row.addStretch(1)
        g3.addLayout(reg_row, 6, 0, 1, 4)
        g3.addWidget(QLabel("输出方式"), 4, 0)
        g3.addWidget(self.cb_style, 4, 1)
        c3.lay.addLayout(g3)
        lay.addWidget(c3)

        # 输出
        c4 = Card("输出")
        g4 = QGridLayout()
        g4.setHorizontalSpacing(12)
        g4.setVerticalSpacing(9)
        self.ed_out = QLineEdit()
        btn_browse = QPushButton("选择…")
        btn_browse.clicked.connect(self._pick_out_dir)
        self.chk_burn = QCheckBox("生成压制字幕的视频（较慢，需 ffmpeg）")
        self.sp_font = QSpinBox()
        self.sp_font.setRange(10, 60)
        self.sp_font.setSuffix(" px")
        self.chk_open = QCheckBox("全部完成后自动打开输出目录")
        g4.addWidget(QLabel("输出目录"), 0, 0)
        g4.addWidget(self.ed_out, 0, 1, 1, 3)
        g4.addWidget(btn_browse, 0, 4)
        g4.addWidget(self.chk_burn, 1, 0, 1, 2)
        g4.addWidget(QLabel("字幕字号"), 1, 2)
        g4.addWidget(self.sp_font, 1, 3)
        g4.addWidget(self.chk_open, 2, 0, 1, 3)
        c4.lay.addLayout(g4)
        lay.addWidget(c4)
        lay.addStretch(1)

        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)
        return page

    def _pick_out_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "选择输出目录", self.settings.output_dir)
        if d:
            self.ed_out.setText(d)

    def _open_register(self, key: str) -> None:
        """打开服务商注册页，并在用户还没配置时顺手填好接口地址。"""
        info = REGISTER[key]
        other = REGISTER["zhipu" if key == "siliconflow" else "siliconflow"]
        QDesktopServices.openUrl(QUrl(info["url"]))

        cur_base = self.ed_base.text().strip().rstrip("/")
        if not cur_base or cur_base == other["base"]:
            self.ed_base.setText(info["base"])
            self.log(f"已把接口地址切换为{info['label']}：{info['base']}")

        cur_model = self.ed_model.text().strip()
        if (not cur_model or cur_model == other["model"]) and info["model"]:
            self.ed_model.setText(info["model"])
        elif not info["model"] and cur_model == other["model"]:
            # 换到另一家时，别把上一家的模型名留着
            self.ed_model.clear()
            self.log(f"{info['label']}的模型名请填控制台里的模型 ID，例如 glm-4-flash 或更新的 GLM 版本。")

        self.ed_key.setFocus()
        self.log(f"已打开{info['label']}注册页：在控制台创建 API Key，粘贴到上方并勾选「启用翻译」即可。")

    def _open_speaker_dir(self) -> None:
        from ..config import SPEAKER_DIR
        SPEAKER_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(SPEAKER_DIR))  # type: ignore[attr-defined]
        except Exception:
            pass

    def _check_diar_status(self) -> None:
        from ..diarize import available as diar_available
        ok, why = diar_available(self.settings)
        if ok:
            self.lbl_diar.setText("分离引擎就绪，可直接开启")
            self.lbl_diar.setStyleSheet("color:#3DDC97;")
        else:
            self.lbl_diar.setText(f"未就绪：{why}")
            self.lbl_diar.setStyleSheet("color:#FFB454;")

    def reset_settings(self) -> None:
        defaults = Settings()
        defaults.model_dir = self.settings.model_dir
        defaults.output_dir = self.settings.output_dir
        defaults.skin = self.settings.skin
        self.settings = defaults
        save_settings(self.settings)
        self._load_settings_to_ui()
        self.log("已恢复默认参数。")

    def _load_settings_to_ui(self) -> None:
        s = self.settings
        self.cb_model.blockSignals(True)
        self.cb_model.clear()
        for m in scan_models():
            self.cb_model.addItem(f"{m['name']} · {m['size'] / 1e9:.2f} GB", m["path"])
        if self.cb_model.count() == 0:
            self.cb_model.addItem("尚未安装模型", "")
        idx = max(0, next((i for i in range(self.cb_model.count())
                           if self.cb_model.itemData(i) == s.model_dir), 0))
        self.cb_model.setCurrentIndex(idx)
        self.cb_model.blockSignals(False)

        self.cb_lang.setCurrentIndex(max(0, self.cb_lang.findData(s.language)))
        self.cb_device.setCurrentIndex(max(0, self.cb_device.findData(s.device)))
        self.cb_precision.setCurrentIndex(max(0, self.cb_precision.findData(s.compute_type)))
        self.sp_beam.setValue(s.beam_size)
        self.chk_vad.setChecked(s.vad_filter)
        self.sp_vad.setValue(s.vad_min_silence_ms)
        self.chk_prev.setChecked(s.condition_on_previous_text)
        self.chk_words.setChecked(s.word_timestamps)
        self.txt_prompt.setPlainText(s.initial_prompt)
        self.sp_chars.setValue(s.max_chars)
        self.sp_maxdur.setValue(s.max_duration)
        self.sp_mindur.setValue(s.min_duration)
        self.chk_simple.setChecked(s.traditional_to_simple)
        self.txt_rules.setPlainText(s.replace_rules)
        for fmt, cb in self.fmt_checks.items():
            cb.setChecked(fmt in s.out_formats)
        self.chk_diar.setChecked(s.diarize_enabled)
        self.cb_speakers.setCurrentIndex(max(0, self.cb_speakers.findData(s.diarize_max_speakers)))
        self.sp_diar_thr.setValue(s.diarize_threshold)
        self.chk_diar_prefix.setChecked(s.diarize_prefix)
        self._check_diar_status()
        self.chk_trans.setChecked(s.translate_enabled)
        self.ed_base.setText(s.translate_base_url)
        self.ed_key.setText(s.translate_api_key)
        self.ed_model.setText(s.translate_model)
        self.cb_target.clear()
        for name, code in LANGS:
            if code != "auto":
                self.cb_target.addItem(name, code)
        self.cb_target.setCurrentIndex(max(0, self.cb_target.findData(s.translate_target)))
        self.cb_style.setCurrentIndex(max(0, self.cb_style.findData(s.translate_style)))
        self.ed_out.setText(s.output_dir)
        self.chk_burn.setChecked(s.burn_in)
        self.sp_font.setValue(s.burn_font_size)
        self.chk_open.setChecked(s.open_output_when_done)

    def _collect_ui_settings(self) -> None:
        s = self.settings
        s.model_dir = self.cb_model.currentData() or s.model_dir
        s.language = self.cb_lang.currentData() or "zh"
        s.device = self.cb_device.currentData() or "cuda"
        s.compute_type = self.cb_precision.currentData() or "float16"
        s.beam_size = self.sp_beam.value()
        s.vad_filter = self.chk_vad.isChecked()
        s.vad_min_silence_ms = self.sp_vad.value()
        s.condition_on_previous_text = self.chk_prev.isChecked()
        s.word_timestamps = self.chk_words.isChecked()
        s.initial_prompt = self.txt_prompt.toPlainText().strip()
        s.max_chars = self.sp_chars.value()
        s.max_duration = self.sp_maxdur.value()
        s.min_duration = self.sp_mindur.value()
        s.traditional_to_simple = self.chk_simple.isChecked()
        s.replace_rules = self.txt_rules.toPlainText()
        s.out_formats = [f for f, cb in self.fmt_checks.items() if cb.isChecked()] or ["srt"]
        s.diarize_enabled = self.chk_diar.isChecked()
        s.diarize_max_speakers = int(self.cb_speakers.currentData() or 0)
        s.diarize_threshold = float(self.sp_diar_thr.value())
        s.diarize_prefix = self.chk_diar_prefix.isChecked()
        s.translate_enabled = self.chk_trans.isChecked()
        s.translate_base_url = self.ed_base.text().strip()
        s.translate_api_key = self.ed_key.text().strip()
        s.translate_model = self.ed_model.text().strip()
        s.translate_target = self.cb_target.currentData() or "zh"
        s.translate_style = self.cb_style.currentData() or "bilingual"
        s.output_dir = self.ed_out.text().strip() or str(ROOT / "output")
        s.burn_in = self.chk_burn.isChecked()
        s.burn_font_size = self.sp_font.value()
        s.open_output_when_done = self.chk_open.isChecked()

    def _save_from_ui(self) -> None:
        old = (self.settings.model_dir, self.settings.device, self.settings.compute_type)
        self._collect_ui_settings()
        save_settings(self.settings)
        if (self.settings.model_dir, self.settings.device, self.settings.compute_type) != old:
            self.engine.release()
        self.log("设置已保存。")

    # ---------------------------------------------------------------- 关于页
    def _build_about_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(12)
        t = QLabel("关于")
        t.setStyleSheet("font-size:19px;font-weight:700;")
        lay.addWidget(t)

        card = Card("一字不落 · NoWordLost")
        body = QLabel(
            f"版本 {VERSION}　本地离线运行，音视频不出本机。\n\n"
            "· 识别引擎：faster-whisper（CTranslate2），支持 large-v3-turbo / large-v3 / medium / small\n"
            "· 断句：按标点、字数、时长、停顿四维重排，可输出 TXT / SRT / VTT / ASS / MD / JSON\n"
            "· 翻译：任意 OpenAI 兼容接口，输出双语字幕\n"
            "· 说话人分离：本地声纹聚类，标注「说话人1/2」，另出按人合并的对话稿\n"
            "· 模型走 HuggingFace / 魔搭镜像下载，识别过程完全离线\n\n"
            "快捷键：Ctrl+O 添加文件，Ctrl+Enter 开始转换，F5 换肤，Esc 停止。"
        )
        body.setWordWrap(True)
        card.lay.addWidget(body)
        lay.addWidget(card)

        card2 = Card("命令行")
        cmd = QLabel(
            "python main.py --cli \"D:\\视频\\课程\" -f srt txt --lang zh --max-chars 16\n\n"
            "适合服务器 / 批处理，参数说明见 README.md。"
        )
        cmd.setWordWrap(True)
        cmd.setObjectName("Hint")
        card2.lay.addWidget(cmd)
        lay.addWidget(card2)

        # 更新地址：网盘放免安装包，GitHub 放源码与问题反馈
        card3 = Card("更新地址")
        tip = QLabel("新版本、免安装整合包都放在这里。用着有问题，去开源地址提个 issue。")
        tip.setObjectName("Hint")
        tip.setWordWrap(True)
        card3.lay.addWidget(tip)
        for name, url in LINKS:
            row = QHBoxLayout()
            row.setSpacing(8)
            lbl = QLabel(name)
            lbl.setFixedWidth(78)
            row.addWidget(lbl)
            shown = QLabel(url if len(url) <= 52 else url[:49] + "…")
            shown.setObjectName("Hint")
            shown.setToolTip(url)
            shown.setTextInteractionFlags(Qt.TextSelectableByMouse)
            row.addWidget(shown, 1)
            btn_copy = QPushButton("复制")
            btn_copy.setObjectName("Ghost")
            btn_copy.setCursor(Qt.PointingHandCursor)
            btn_copy.setFixedWidth(64)
            btn_copy.clicked.connect(lambda _=False, n=name, u=url: self._copy_link(n, u))
            row.addWidget(btn_copy)
            btn_open = QPushButton("打开")
            btn_open.setObjectName("Ghost")
            btn_open.setCursor(Qt.PointingHandCursor)
            btn_open.setFixedWidth(64)
            btn_open.clicked.connect(lambda _=False, n=name, u=url: self._open_link(n, u))
            row.addWidget(btn_open)
            card3.lay.addLayout(row)
        lay.addWidget(card3)

        lay.addStretch(1)
        return page

    def _open_link(self, name: str, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))
        self.log(f"已在浏览器打开{name}：{url}")

    def _copy_link(self, name: str, url: str) -> None:
        QApplication.clipboard().setText(url)
        self.log(f"{name}链接已复制：{url}")

    # ---------------------------------------------------------------- 环境信息
    def _report_env(self) -> None:
        try:
            import ctranslate2
            n = ctranslate2.get_cuda_device_count()
            if n:
                import subprocess as sp
                name = ""
                try:
                    out = sp.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                                 capture_output=True, text=True, timeout=5,
                                 creationflags=0x08000000 if os.name == "nt" else 0)
                    name = out.stdout.strip().splitlines()[0] if out.stdout.strip() else ""
                except Exception:
                    pass
                self.log(f"检测到 GPU：{name or 'CUDA 设备 x1'}（可用于加速）")
            else:
                self.log("未检测到可用的 CUDA 设备，将使用 CPU 推理。")
                # 换了机器没 N 卡：别让用户先去改设置，直接切到 CPU + int8
                if self.settings.device == "cuda":
                    self.settings.device = "cpu"
                    self.settings.compute_type = "int8"
                    save_settings(self.settings)
                    self.log("已自动切换为 CPU / int8（可在设置页改回）。")
        except Exception as exc:
            self.log(f"CUDA 检测失败：{exc}")
        models = scan_models()
        if models:
            self.lbl_engine.setText(f"引擎：{Path(self.settings.model_dir).name or models[0]['name']}")
        else:
            self.lbl_engine.setText("引擎：未安装模型")
            self.log("还没有模型，请到「模型」页下载（推荐 large-v3-turbo）。")

    # ---------------------------------------------------------------- 快捷键 / 关闭
    def keyPressEvent(self, e):  # noqa: N802
        if e.key() == Qt.Key_F5:
            self.toggle_skin()
        elif e.key() == Qt.Key_Escape:
            self.stop_jobs()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ControlModifier:
            self.start_jobs()
        elif e.key() == Qt.Key_O and e.modifiers() & Qt.ControlModifier:
            self.pick_files()
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e):  # noqa: N802
        if self.worker and self.worker.isRunning():
            if QMessageBox.question(self, "退出", "任务还在运行，确定退出吗？") != QMessageBox.Yes:
                e.ignore()
                return
            self.worker.cancel()
            self.worker.wait(3000)
        self._collect_ui_settings()
        save_settings(self.settings)
        e.accept()


