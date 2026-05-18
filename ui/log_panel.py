"""
Event log panel.

Auto-scrolls to bottom on new entries, but preserves user scroll position
if they've scrolled up to read older entries. Cap is MAX_LINES; older lines
are dropped (ring buffer behavior).
"""
import time
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QFont
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QGroupBox, QPlainTextEdit,
                              QPushButton, QHBoxLayout, QSizePolicy)


class LogPanel(QWidget):
    LEVEL_COLORS = {
        "INFO":  None,
        "WARN":  "#e67e22",
        "ERROR": "#e74c3c",
        "OK":    "#2ecc71",
        "CLICK": "#3498db",
    }

    MAX_LINES = 1000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Expanding)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 0, 8, 8)
        outer.setSpacing(0)

        box = QGroupBox("Event Log")
        v = QVBoxLayout(box)
        v.setSpacing(4)

        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(self.MAX_LINES)
        f = QFont("Monospace")
        f.setStyleHint(QFont.StyleHint.TypeWriter)
        f.setPointSize(9)
        self.view.setFont(f)
        v.addWidget(self.view)

        btn_row = QHBoxLayout()
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self.view.clear)
        btn_row.addWidget(self.btn_clear)
        btn_row.addStretch(1)
        v.addLayout(btn_row)

        outer.addWidget(box)

    def append(self, message: str, level: str = "INFO"):
        ts = time.strftime("%H:%M:%S")
        color = self.LEVEL_COLORS.get(level)
        if color:
            html = (f'<span style="color:#777;">{ts}</span> '
                    f'<span style="color:{color}; font-weight:bold;">'
                    f'[{level}]</span> '
                    f'<span>{self._escape(message)}</span>')
        else:
            html = (f'<span style="color:#777;">{ts}</span> '
                    f'<span style="color:#999;">[{level}]</span> '
                    f'<span>{self._escape(message)}</span>')

        scroll_bar = self.view.verticalScrollBar()
        at_bottom = (scroll_bar.value() >= scroll_bar.maximum() - 4)

        self.view.appendHtml(html)

        if at_bottom:
            self.view.moveCursor(QTextCursor.MoveOperation.End)
            scroll_bar.setValue(scroll_bar.maximum())

    @staticmethod
    def _escape(s: str) -> str:
        return (s.replace("&", "&amp;")
                 .replace("<", "&lt;")
                 .replace(">", "&gt;"))
