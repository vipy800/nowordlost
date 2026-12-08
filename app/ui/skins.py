"""两套皮肤：夜航（深色）/ 便当（浅色）。"""
from __future__ import annotations

PALETTES: dict[str, dict[str, str]] = {
    "night": {
        "bg": "#0D1017",
        "bg2": "#11151D",
        "card": "#161B24",
        "card2": "#1B2230",
        "border": "#242C3A",
        "text": "#E8ECF6",
        "sub": "#8B95AA",
        "accent": "#6E8BFF",
        "accent2": "#A78BFA",
        "accent_text": "#FFFFFF",
        "hover": "#1C2433",
        "sel": "#1E2C4D",
        "ok": "#3DDC97",
        "warn": "#FFB454",
        "err": "#FF6B81",
        "input": "#10141B",
        "shadow": "rgba(0,0,0,120)",
    },
    "bento": {
        "bg": "#F5F1E8",
        "bg2": "#FFFDF8",
        "card": "#FFFFFF",
        "card2": "#FBF6EC",
        "border": "#E7E0D2",
        "text": "#2A251E",
        "sub": "#8B8172",
        "accent": "#E4623A",
        "accent2": "#F0A03C",
        "accent_text": "#FFFFFF",
        "hover": "#FBF5EA",
        "sel": "#FCE7DD",
        "ok": "#2FA36B",
        "warn": "#C8811B",
        "err": "#D8483F",
        "input": "#FFFDF8",
        "shadow": "rgba(120,100,70,40)",
    },
}


def qss(p: dict[str, str]) -> str:
    return f"""
* {{ Outline: 0; }}
QWidget {{
    background: transparent;
    color: {p['text']};
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI";
    font-size: 13px;
}}
#Root {{ background: {p['bg']}; border: 1px solid {p['border']}; border-radius: 12px; }}
#TitleBar {{ background: {p['bg']}; border-top-left-radius: 12px; border-top-right-radius: 12px; }}
#AppTitle {{ font-size: 13px; font-weight: 600; color: {p['sub']}; }}
#Sidebar {{ background: {p['bg2']}; border-bottom-left-radius: 12px; }}
#Brand {{ font-size: 16px; font-weight: 700; }}
#BrandSub {{ font-size: 11px; color: {p['sub']}; }}
#Card {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 10px; }}
#CardTitle {{ font-size: 13px; font-weight: 600; }}
#Hint {{ color: {p['sub']}; font-size: 12px; }}
#Value {{ font-size: 20px; font-weight: 700; }}

QPushButton {{
    background: {p['card2']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    padding: 7px 14px;
    color: {p['text']};
}}
QPushButton:hover {{ background: {p['hover']}; border-color: {p['accent']}; }}
QPushButton:pressed {{ background: {p['sel']}; }}
QPushButton:disabled {{ color: {p['sub']}; border-color: {p['border']}; background: transparent; }}
QPushButton#Primary {{
    background: {p['accent']}; color: {p['accent_text']}; border: none; font-weight: 600;
}}
QPushButton#Primary:hover {{ background: {p['accent2']}; }}
QPushButton#Ghost {{ background: transparent; border: none; color: {p['sub']}; padding: 6px 10px; }}
QPushButton#Ghost:hover {{ color: {p['text']}; background: {p['hover']}; }}
QPushButton#WinBtn {{ background: transparent; border: none; border-radius: 0; padding: 0; color: {p['sub']}; }}
QPushButton#WinBtn:hover {{ background: {p['hover']}; color: {p['text']}; }}
QPushButton#WinClose:hover {{ background: #E5484D; color: #FFFFFF; }}

QPushButton[nav="true"] {{
    background: transparent; border: none; border-radius: 8px;
    padding: 10px 14px; text-align: left; color: {p['sub']}; font-size: 13px;
}}
QPushButton[nav="true"]:hover {{ background: {p['hover']}; color: {p['text']}; }}
QPushButton[nav="true"][active="true"] {{
    background: {p['sel']}; color: {p['accent']}; font-weight: 600;
}}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {p['input']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 6px 9px;
    selection-background-color: {p['accent']}; selection-color: #fff;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {p['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {p['card']}; border: 1px solid {p['border']}; border-radius: 8px;
    selection-background-color: {p['sel']}; outline: 0; padding: 4px;
}}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border-radius: 5px;
    border: 1px solid {p['border']}; background: {p['input']};
}}
QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; }}

QTableWidget {{
    background: {p['card']}; border: 1px solid {p['border']}; border-radius: 10px;
    gridline-color: transparent; outline: 0;
}}
QTableWidget::item {{ padding: 6px 8px; border-bottom: 1px solid {p['border']}; }}
QTableWidget::item:selected {{ background: {p['sel']}; color: {p['text']}; }}
QHeaderView::section {{
    background: {p['card2']}; color: {p['sub']}; border: none; border-bottom: 1px solid {p['border']};
    padding: 8px; font-weight: 600;
}}
QTableCornerButton::section {{ background: {p['card2']}; border: none; }}

QProgressBar {{
    background: {p['card2']}; border: none; border-radius: 5px; height: 8px; text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{ border-radius: 5px; background: {p['accent']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p['sub']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {p['border']}; border-radius: 5px; min-width: 30px; }}

QToolTip {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['border']}; padding: 6px; }}
QSplitter::handle {{ background: transparent; }}
#DropZone {{
    border: 1.5px dashed {p['border']}; border-radius: 12px; background: {p['card']};
}}
#DropZone[drag="true"] {{ border-color: {p['accent']}; background: {p['sel']}; }}
#Badge {{ background: {p['card2']}; border-radius: 9px; color: {p['sub']}; padding: 2px 8px; font-size: 11px; }}
#Divider {{ background: {p['border']}; max-height: 1px; min-height: 1px; }}
"""