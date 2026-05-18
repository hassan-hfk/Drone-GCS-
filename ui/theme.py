"""
Theme stylesheets for light and dark modes.
Switching is runtime-instant via QApplication.setStyleSheet().
"""

DARK = """
QMainWindow, QWidget {
    background-color: #1e1e1e;
    color: #e0e0e0;
}
QLabel { color: #e0e0e0; }
QPushButton {
    background-color: #2d2d2d;
    color: #e0e0e0;
    border: 1px solid #444;
    padding: 6px 14px;
    border-radius: 4px;
}
QPushButton:hover {
    background-color: #3a3a3a;
    border-color: #666;
}
QPushButton:pressed {
    background-color: #444;
}
QPushButton:disabled {
    color: #666;
    border-color: #2a2a2a;
}
QGroupBox {
    border: 1px solid #444;
    border-radius: 4px;
    margin-top: 12px;
    padding-top: 8px;
    font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #aaa;
}
QToolBar {
    background-color: #252525;
    border-bottom: 1px solid #333;
    spacing: 4px;
    padding: 4px;
}
QStatusBar {
    background-color: #252525;
    color: #aaa;
    border-top: 1px solid #333;
}
QStatusBar QLabel { color: #aaa; }
QSplitter::handle { background-color: #333; }
QComboBox, QLineEdit, QPlainTextEdit, QListWidget {
    background-color: #2a2a2a;
    color: #e0e0e0;
    border: 1px solid #444;
    padding: 4px;
    border-radius: 3px;
}
QListWidget::item:selected {
    background-color: #3a4a5a;
    color: #fff;
}
QScrollBar:vertical {
    background: #252525;
    width: 12px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #555;
    min-height: 20px;
    border-radius: 6px;
}
QScrollBar::handle:vertical:hover { background: #777; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""

LIGHT = """
QMainWindow, QWidget {
    background-color: #f5f5f5;
    color: #202020;
}
QLabel { color: #202020; }
QPushButton {
    background-color: #ffffff;
    color: #202020;
    border: 1px solid #c0c0c0;
    padding: 6px 14px;
    border-radius: 4px;
}
QPushButton:hover {
    background-color: #f0f0f0;
    border-color: #909090;
}
QPushButton:pressed {
    background-color: #e0e0e0;
}
QPushButton:disabled {
    color: #aaa;
    border-color: #e0e0e0;
}
QGroupBox {
    border: 1px solid #c0c0c0;
    border-radius: 4px;
    margin-top: 12px;
    padding-top: 8px;
    font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #555;
}
QToolBar {
    background-color: #ebebeb;
    border-bottom: 1px solid #d0d0d0;
    spacing: 4px;
    padding: 4px;
}
QStatusBar {
    background-color: #ebebeb;
    color: #555;
    border-top: 1px solid #d0d0d0;
}
QStatusBar QLabel { color: #555; }
QSplitter::handle { background-color: #d0d0d0; }
QComboBox, QLineEdit, QPlainTextEdit, QListWidget {
    background-color: #ffffff;
    color: #202020;
    border: 1px solid #c0c0c0;
    padding: 4px;
    border-radius: 3px;
}
QListWidget::item:selected {
    background-color: #cce5ff;
    color: #202020;
}
QScrollBar:vertical {
    background: #ebebeb;
    width: 12px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #c0c0c0;
    min-height: 20px;
    border-radius: 6px;
}
QScrollBar::handle:vertical:hover { background: #909090; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def get_stylesheet(theme_name: str) -> str:
    if theme_name == "light":
        return LIGHT
    return DARK
