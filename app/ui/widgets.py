"""通用界面组件。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal, QSize, QPoint
from PySide6.QtGui import QFont, QColor
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QProgressBar, QPlainTextEdit, QAbstractItemView,
)


class TitleBar(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setFixedHeight(44)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 8, 0)
        lay.setSpacing(8)

        from pathlib import Path as _P
        dot = QLabel()
        _icon = _P(__file__).resolve().parent.parent.parent / "assets" / "icon.png"
        if _icon.exists():
            from PySide6.QtGui import QPixmap
            dot.setPixmap(QPixmap(str(_icon)).scaled(18, 18, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            dot.setText("◉")
        lay.addWidget(dot)
        title = QLabel("一字不落 · NoWordLost")
        title.setObjectName("AppTitle")
        lay.addWidget(title)
        lay.addStretch(1)

        self.btn_skin = QPushButton("◐ 换肤")
        self.btn_skin.setObjectName("Ghost")
        self.btn_skin.setCursor(Qt.PointingHandCursor)
        lay.addWidget(self.btn_skin)

        for text, name in (("—", "WinBtn"), ("□", "WinBtn"), ("✕", "WinClose")):
            b = QPushButton(text)
            b.setObjectName(name)
            b.setFixedSize(42, 30)
            b.setCursor(Qt.PointingHandCursor)
            lay.addWidget(b)
            if text == "—":
                self.btn_min = b
            elif text == "□":
                self.btn_max = b
            else:
                self.btn_close = b

    def mousePressEvent(self, e):  # noqa: N802
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):  # noqa: N802
        if e.buttons() & Qt.LeftButton and hasattr(self, "_drag"):
            self.window().move(e.globalPosition().toPoint() - self._drag)
            e.accept()


class Sidebar(QFrame):
    nav_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(196)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 18, 14, 14)
        lay.setSpacing(6)

        brand = QLabel("一字不落")
        brand.setObjectName("Brand")
        sub = QLabel("NoWordLost · 本地字幕工坊")
        sub.setObjectName("BrandSub")
        sub.setWordWrap(True)
        lay.addWidget(brand)
        lay.addWidget(sub)
        lay.addSpacing(16)

        self.buttons: list[QPushButton] = []
        for idx, (icon, text) in enumerate((("▤", "任务"), ("◈", "模型"), ("⚙", "设置"), ("ⓘ", "关于"))):
            b = QPushButton(f"  {icon}   {text}")
            b.setProperty("nav", "true")
            b.setProperty("active", "true" if idx == 0 else "false")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=idx: self.select(i))
            lay.addWidget(b)
            self.buttons.append(b)

        lay.addStretch(1)
        self.status = QLabel("就绪")
        self.status.setObjectName("Hint")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

    def select(self, idx: int) -> None:
        for i, b in enumerate(self.buttons):
            b.setProperty("active", "true" if i == idx else "false")
            b.style().unpolish(b)
            b.style().polish(b)
        self.nav_changed.emit(idx)


class Card(QFrame):
    def __init__(self, title: str = "", hint: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 14, 16, 14)
        self.lay.setSpacing(10)
        if title:
            head = QHBoxLayout()
            head.setSpacing(6)
            t = QLabel(title)
            t.setObjectName("CardTitle")
            head.addWidget(t)
            head.addStretch(1)
            self.head = head
            self.lay.addLayout(head)
        if hint:
            h = QLabel(hint)
            h.setObjectName("Hint")
            h.setWordWrap(True)
            self.lay.addWidget(h)


class StatCard(QFrame):
    def __init__(self, label: str, value: str = "0", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(2)
        self.value = QLabel(value)
        self.value.setObjectName("Value")
        lab = QLabel(label)
        lab.setObjectName("Hint")
        lay.addWidget(self.value)
        lay.addWidget(lab)

    def set_value(self, text: str) -> None:
        self.value.setText(text)


class DropArea(QFrame):
    files_dropped = Signal(list)
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(110)
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(4)
        icon = QLabel("⤓")
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet("font-size:30px;")
        t = QLabel("把音频 / 视频拖进来，或点击选择文件")
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet("font-weight:600;")
        h = QLabel("支持 mp3 wav flac m4a mp4 mkv avi mov flv 等 17 种格式，可整文件夹拖入")
        h.setObjectName("Hint")
        h.setAlignment(Qt.AlignCenter)
        lay.addWidget(icon)
        lay.addWidget(t)
        lay.addWidget(h)

    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasUrls():
            self.setProperty("drag", "true")
            self.style().unpolish(self)
            self.style().polish(self)
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):  # noqa: N802
        self.setProperty("drag", "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, e):  # noqa: N802
        self.setProperty("drag", "false")
        self.style().unpolish(self)
        self.style().polish(self)
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)

    def mouseReleaseEvent(self, e):  # noqa: N802
        self.clicked.emit()


class TaskTable(QTableWidget):
    COLS = ["文件", "时长", "状态", "进度", "用时", "输出"]

    def __init__(self, parent=None):
        super().__init__(0, len(self.COLS), parent)
        self.setHorizontalHeaderLabels(self.COLS)
        self.verticalHeader().setVisible(False)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setShowGrid(False)
        self.setAlternatingRowColors(False)
        self.verticalHeader().setDefaultSectionSize(38)
        hh = self.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        widths = {1: 78, 2: 84, 3: 110, 4: 66, 5: 96}
        for i, w in widths.items():
            hh.setSectionResizeMode(i, QHeaderView.Fixed)
            self.setColumnWidth(i, w)
        self.setMinimumHeight(150)

    def paintEvent(self, e):  # noqa: N802
        super().paintEvent(e)
        if self.rowCount() == 0:
            from PySide6.QtGui import QPainter, QColor
            from PySide6.QtCore import QRect
            p = QPainter(self.viewport())
            p.setPen(QColor("#6B7280"))
            f = self.font()
            f.setPointSize(11)
            p.setFont(f)
            rect = QRect(0, 0, self.viewport().width(), self.viewport().height())
            p.drawText(rect, Qt.AlignCenter, "任务列表为空 —— 把文件拖到上方区域即可开始")

    def ensure_row(self, idx: int, name: str, duration: str = "--:--") -> None:
        while self.rowCount() <= idx:
            self.insertRow(self.rowCount())
        self.setItem(idx, 0, QTableWidgetItem(name))
        self.setItem(idx, 1, QTableWidgetItem(duration))
        self.setItem(idx, 2, QTableWidgetItem("排队中"))
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.setFixedHeight(8)
        bar.setTextVisible(False)
        wrap = QWidget()
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(8, 4, 8, 4)
        wl.addWidget(bar)
        self.setCellWidget(idx, 3, wrap)
        self.setItem(idx, 4, QTableWidgetItem("--"))
        self.setItem(idx, 5, QTableWidgetItem(""))
        self._bars = getattr(self, "_bars", {})
        self._bars[idx] = bar

    def set_state(self, idx: int, state: str, color: str | None = None) -> None:
        item = self.item(idx, 2)
        if item:
            item.setText(state)
            if color:
                item.setForeground(QColor(color))

    def set_progress(self, idx: int, value: float) -> None:
        bar = getattr(self, "_bars", {}).get(idx)
        if bar:
            bar.setValue(int(max(0, min(1, value)) * 100))

    def set_meta(self, idx: int, col: int, text: str) -> None:
        item = self.item(idx, col)
        if item is None:
            self.setItem(idx, col, QTableWidgetItem(text))
        else:
            item.setText(text)


class LogPane(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(4000)
        self.setFont(QFont("Consolas", 9))

    def add(self, text: str) -> None:
        self.appendPlainText(text)
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())


class LivePane(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(3000)


class Badge(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("Badge")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Maximum)

