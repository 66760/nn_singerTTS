"""Visual theme (colors + Qt stylesheet) for the nn_singerTTS client."""
from __future__ import annotations

BG = "#0d1219"
SURFACE = "#141c26"
CARD = "#18222f"
CARD_ALT = "#1e2a39"
FIELD = "#0f1721"
BORDER = "#2a394b"
BORDER_SOFT = "#223042"
TEXT = "#eaf1fa"
MUTED = "#93a5bb"
FAINT = "#64768b"
ACCENT = "#45d6a4"
ACCENT_HOVER = "#63e6b9"
ACCENT_PRESSED = "#32b98b"
ACCENT_DIM = "rgba(69, 214, 164, 0.14)"
WARN = "#f2b84b"
WARN_DIM = "rgba(242, 184, 75, 0.14)"
DANGER = "#f4777f"
DANGER_DIM = "rgba(244, 119, 127, 0.14)"
BLUE = "#66b3ff"

STYLESHEET = f"""
* {{
    outline: none;
}}
QWidget {{
    color: {TEXT};
    font-family: "Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif;
    font-size: 13px;
}}
QWidget#Root, QWidget#ScrollContent {{
    background: {BG};
}}
QScrollArea#ScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea#ScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QDialog#SettingsDialog {{
    background: {BG};
}}
QFrame#Header {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #121b26, stop:0.55 #131e2a, stop:1 #10202a);
    border-bottom: 1px solid {BORDER_SOFT};
}}
QLabel#HeaderTitle {{
    font-size: 20px;
    font-weight: 700;
    color: {TEXT};
    letter-spacing: 0.3px;
}}
QLabel#HeaderSubtitle {{
    font-size: 12px;
    color: {MUTED};
}}
QLabel#Pill {{
    background: {CARD_ALT};
    color: #b8c7d9;
    border: 1px solid {BORDER};
    border-radius: 12px;
    padding: 4px 11px;
    font-size: 11px;
}}
QLabel#PillAccent {{
    background: {ACCENT_DIM};
    color: {ACCENT};
    border: 1px solid rgba(69, 214, 164, 0.35);
    border-radius: 12px;
    padding: 4px 11px;
    font-size: 11px;
    font-weight: 600;
}}
QFrame#Card {{
    background: {CARD};
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}
QLabel#CardTitle {{
    font-size: 14px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#CardHint {{
    font-size: 11px;
    color: {MUTED};
}}
QLabel#Muted {{
    color: {MUTED};
    font-size: 12px;
}}
QLabel#CharCount {{
    color: {FAINT};
    font-size: 11px;
}}
QLabel#FieldLabel {{
    color: {MUTED};
    font-size: 12px;
}}
QPlainTextEdit#TextInput {{
    background: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 10px 12px;
    color: {TEXT};
    font-size: 15px;
    line-height: 150%;
    selection-background-color: rgba(69, 214, 164, 0.35);
    selection-color: #ffffff;
}}
QPlainTextEdit#TextInput:focus {{
    border: 1px solid rgba(69, 214, 164, 0.65);
    background: #0f1823;
}}
QPlainTextEdit#LogView {{
    background: #0b121a;
    border: 1px solid {BORDER_SOFT};
    border-radius: 9px;
    padding: 7px 9px;
    color: #a9bbcf;
    font-family: "Cascadia Mono", "Consolas", "Microsoft YaHei UI", monospace;
    font-size: 11px;
    selection-background-color: rgba(69, 214, 164, 0.3);
}}
QLineEdit {{
    background: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 7px 10px;
    color: {TEXT};
    selection-background-color: rgba(69, 214, 164, 0.35);
}}
QLineEdit:focus {{
    border: 1px solid rgba(69, 214, 164, 0.65);
}}
QLineEdit:disabled {{
    color: {FAINT};
    background: #111923;
}}
QDoubleSpinBox {{
    background: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 4px 6px;
    color: {TEXT};
    selection-background-color: rgba(69, 214, 164, 0.35);
}}
QDoubleSpinBox:focus {{
    border: 1px solid rgba(69, 214, 164, 0.65);
}}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 16px;
    border: none;
    background: transparent;
}}
QDoubleSpinBox::up-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-bottom: 5px solid {MUTED};
    width: 0; height: 0;
}}
QDoubleSpinBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {MUTED};
    width: 0; height: 0;
}}
QPushButton {{
    background: {CARD_ALT};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 7px 13px;
    font-size: 12px;
}}
QPushButton:hover {{
    background: #263547;
    border-color: #3a4e65;
}}
QPushButton:pressed {{
    background: #1a2635;
}}
QPushButton:disabled {{
    color: {FAINT};
    background: #141d28;
    border-color: {BORDER_SOFT};
}}
QPushButton#PrimaryButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3fd1a0, stop:1 #52dfb3);
    color: #06231a;
    border: 1px solid #5fe7bd;
    border-radius: 10px;
    padding: 11px 18px;
    font-size: 14px;
    font-weight: 700;
}}
QPushButton#PrimaryButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #55e2b4, stop:1 #6aebc2);
}}
QPushButton#PrimaryButton:pressed {{
    background: {ACCENT_PRESSED};
}}
QPushButton#PrimaryButton:disabled {{
    background: #1c3a33;
    color: #547b70;
    border-color: #21463d;
}}
QPushButton#SecondaryButton {{
    background: #1d2b3b;
    border: 1px solid #33475e;
    border-radius: 9px;
    padding: 9px 14px;
    font-weight: 600;
}}
QPushButton#SecondaryButton:hover {{
    background: #243549;
    border-color: #48617f;
}}
QPushButton#SecondarySmall {{
    padding: 7px 11px;
    border-radius: 8px;
}}
QPushButton#GhostButton {{
    background: transparent;
    border: 1px solid transparent;
    color: #a9bfd6;
    padding: 6px 9px;
}}
QPushButton#GhostButton:hover {{
    background: rgba(255, 255, 255, 0.05);
    border-color: {BORDER_SOFT};
    color: {TEXT};
}}
QPushButton#GhostButton:disabled {{
    color: #465668;
}}
QPushButton#LinkButton {{
    background: transparent;
    border: none;
    color: {MUTED};
    padding: 2px 4px;
    font-size: 11px;
}}
QPushButton#LinkButton:hover {{
    color: {ACCENT};
    background: transparent;
}}
QPushButton#Chip {{
    background: #1c2836;
    border: 1px solid {BORDER};
    color: #b9c9dc;
    border-radius: 13px;
    padding: 4px 12px;
    font-size: 12px;
}}
QPushButton#Chip:hover {{
    border-color: rgba(69, 214, 164, 0.55);
    color: {TEXT};
    background: #213142;
}}
QPushButton#Chip[selected="true"] {{
    background: {ACCENT_DIM};
    border: 1px solid rgba(69, 214, 164, 0.65);
    color: {ACCENT};
    font-weight: 600;
}}
QCheckBox {{
    color: #b7c8da;
    font-size: 12px;
    spacing: 7px;
    padding: 2px 0;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid #3a4e66;
    background: #0f1721;
}}
QCheckBox::indicator:hover {{
    border-color: rgba(69, 214, 164, 0.7);
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border: 1px solid #6ff0c5;
}}
QSlider::groove:horizontal {{
    height: 5px;
    background: #253445;
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2fb98d, stop:1 #57e2b6);
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
    background: #eafff7;
    border: 2px solid {ACCENT};
}}
QSlider::handle:horizontal:hover {{
    background: #ffffff;
    border-color: {ACCENT_HOVER};
}}
QProgressBar#ProgressBar {{
    background: #0e161f;
    border: none;
    border-radius: 3px;
    min-height: 6px;
    max-height: 6px;
    text-align: center;
    color: transparent;
}}
QProgressBar#ProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2fb98d, stop:1 #67eac0);
    border-radius: 3px;
}}
QLabel#StatusPill {{
    background: {CARD_ALT};
    color: {MUTED};
    border: 1px solid {BORDER};
    border-radius: 11px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#StatusPill[state="busy"] {{
    background: {WARN_DIM};
    color: {WARN};
    border-color: rgba(242, 184, 75, 0.4);
}}
QLabel#StatusPill[state="ok"] {{
    background: {ACCENT_DIM};
    color: {ACCENT};
    border-color: rgba(69, 214, 164, 0.4);
}}
QLabel#StatusPill[state="error"] {{
    background: {DANGER_DIM};
    color: {DANGER};
    border-color: rgba(244, 119, 127, 0.4);
}}
QFrame#SummaryStat {{
    background: #111b26;
    border: 1px solid {BORDER_SOFT};
    border-radius: 10px;
}}
QLabel#SummaryLabel {{
    color: {MUTED};
    font-size: 11px;
}}
QLabel#SummaryValue {{
    color: {TEXT};
    font-size: 14px;
    font-weight: 700;
}}
QLabel#SummarySub {{
    color: {FAINT};
    font-size: 10px;
}}
QTabWidget#ResultTabs::pane {{
    border: 1px solid {BORDER_SOFT};
    border-radius: 10px;
    background: #0e161f;
    top: -1px;
}}
QTabWidget#ResultTabs QTabBar::tab {{
    background: transparent;
    color: {MUTED};
    padding: 7px 15px;
    margin-right: 4px;
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-size: 12px;
}}
QTabWidget#ResultTabs QTabBar::tab:hover {{
    color: {TEXT};
}}
QTabWidget#ResultTabs QTabBar::tab:selected {{
    color: {ACCENT};
    background: #0e161f;
    border-color: {BORDER_SOFT};
    font-weight: 600;
}}
QTableWidget {{
    background: transparent;
    alternate-background-color: rgba(255, 255, 255, 0.025);
    border: none;
    gridline-color: transparent;
    color: #d8e3ef;
    selection-background-color: rgba(69, 214, 164, 0.2);
    selection-color: #ffffff;
    font-size: 12px;
}}
QTableWidget::item {{
    padding: 3px 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.035);
}}
QHeaderView::section {{
    background: #131d28;
    color: {MUTED};
    border: none;
    border-bottom: 1px solid {BORDER_SOFT};
    padding: 6px 8px;
    font-size: 11px;
    font-weight: 600;
}}
QTableCornerButton::section {{
    background: #131d28;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 2px 1px 2px 1px;
}}
QScrollBar::handle:vertical {{
    background: #2f4156;
    border-radius: 4px;
    min-height: 26px;
}}
QScrollBar::handle:vertical:hover {{
    background: #425a76;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
    background: transparent;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
    margin: 1px 2px 1px 2px;
}}
QScrollBar::handle:horizontal {{
    background: #2f4156;
    border-radius: 4px;
    min-width: 26px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
    background: transparent;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}
QFrame#HLine {{
    background: {BORDER_SOFT};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}
QToolTip {{
    background: #1d2a39;
    color: {TEXT};
    border: 1px solid #3a4e66;
    padding: 5px 8px;
}}
QMessageBox {{
    background: {CARD};
}}
QMessageBox QLabel {{
    color: {TEXT};
}}
QFileDialog {{
    background: {CARD};
}}
"""
