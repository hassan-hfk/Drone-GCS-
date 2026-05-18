"""
Target Picture panel.

Operator types or selects a filename. The actual file lives on the Jetson
(see config.DEFAULT_TARGETS_DIR). GCS only sends the filename string.

Recents list persists across sessions via QSettings.
"""
from PyQt6.QtCore import pyqtSignal, Qt, QSettings
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
                              QGridLayout, QLabel, QLineEdit, QPushButton,
                              QListWidget, QListWidgetItem, QSizePolicy)

import config


class TargetPicturePanel(QWidget):
    """
    Signals:
      load_requested(str filename)
      clear_recents_requested()
    """
    load_requested = pyqtSignal(str)
    clear_recents_requested = pyqtSignal()

    SETTINGS_KEY_RECENTS = "target_picture/recents"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Preferred)

        self._settings = QSettings(config.APP_ORG, config.APP_NAME)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 0, 8, 0)
        outer.setSpacing(0)

        box = QGroupBox("Target Picture")
        v = QVBoxLayout(box)
        v.setSpacing(6)

        # Filename row
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)

        grid.addWidget(QLabel("Filename:"), 0, 0, Qt.AlignmentFlag.AlignRight)
        self.txt_filename = QLineEdit()
        self.txt_filename.setPlaceholderText("e.g. red_car.jpg")
        self.txt_filename.setToolTip(
            f"Filename only (no path). Drone reads from "
            f"{config.DEFAULT_TARGETS_DIR}"
        )
        self.txt_filename.returnPressed.connect(self._on_load_clicked)
        grid.addWidget(self.txt_filename, 0, 1)

        v.addLayout(grid)

        # Recents header
        rec_header = QHBoxLayout()
        rec_header.setContentsMargins(0, 4, 0, 0)
        rec_header.addWidget(QLabel("Recent:"))
        rec_header.addStretch(1)
        self.btn_clear_recents = QPushButton("× Clear")
        self.btn_clear_recents.setFlat(True)
        self.btn_clear_recents.setMaximumWidth(80)
        self.btn_clear_recents.clicked.connect(self._on_clear_recents)
        rec_header.addWidget(self.btn_clear_recents)
        v.addLayout(rec_header)

        # Recents list
        self.list_recents = QListWidget()
        self.list_recents.setMaximumHeight(110)
        self.list_recents.itemClicked.connect(self._on_recent_clicked)
        self.list_recents.itemDoubleClicked.connect(self._on_recent_double_clicked)
        v.addWidget(self.list_recents)

        # Load button
        self.btn_load = QPushButton("Load Target")
        self.btn_load.clicked.connect(self._on_load_clicked)
        v.addWidget(self.btn_load)

        # Status line
        self.lbl_status = QLabel("Status: idle")
        self.lbl_status.setStyleSheet("color: #888;")
        self.lbl_status.setWordWrap(True)
        v.addWidget(self.lbl_status)

        outer.addWidget(box)

        self._refresh_recents_from_settings()

    # ---------------------------------------------------------- public API
    def set_status_loading(self, filename: str):
        self.lbl_status.setText(f"Loading: {filename} …")
        self.lbl_status.setStyleSheet("color: #f39c12;")
        self.btn_load.setEnabled(False)

    def set_status_loaded(self, filename: str, class_name: str = ""):
        msg = f"Loaded: {filename}"
        if class_name:
            msg += f" — class={class_name}"
        self.lbl_status.setText(msg)
        self.lbl_status.setStyleSheet("color: #2ecc71;")
        self.btn_load.setEnabled(True)
        self._add_to_recents(filename)

    def set_status_error(self, filename: str, error_msg: str = ""):
        msg = f"Error: {filename}"
        if error_msg:
            msg += f" — {error_msg}"
        self.lbl_status.setText(msg)
        self.lbl_status.setStyleSheet("color: #e74c3c;")
        self.btn_load.setEnabled(True)

    def set_status_idle(self):
        self.lbl_status.setText("Status: idle")
        self.lbl_status.setStyleSheet("color: #888;")
        self.btn_load.setEnabled(True)

    def set_enabled(self, enabled: bool):
        self.txt_filename.setEnabled(enabled)
        self.btn_load.setEnabled(enabled)
        self.list_recents.setEnabled(enabled)

    # ---------------------------------------------------------- handlers
    def _on_load_clicked(self):
        filename = self.txt_filename.text().strip()
        if not filename:
            self.set_status_error("", "filename is empty")
            return
        self.set_status_loading(filename)
        self.load_requested.emit(filename)

    def _on_recent_clicked(self, item: QListWidgetItem):
        self.txt_filename.setText(item.text())

    def _on_recent_double_clicked(self, item: QListWidgetItem):
        self.txt_filename.setText(item.text())
        self._on_load_clicked()

    def _on_clear_recents(self):
        self._settings.remove(self.SETTINGS_KEY_RECENTS)
        self.list_recents.clear()
        self.clear_recents_requested.emit()

    # ---------------------------------------------------------- recents
    def _refresh_recents_from_settings(self):
        recents = self._settings.value(self.SETTINGS_KEY_RECENTS, [], type=list)
        self.list_recents.clear()
        for name in recents:
            self.list_recents.addItem(QListWidgetItem(str(name)))

    def _add_to_recents(self, filename: str):
        recents = self._settings.value(self.SETTINGS_KEY_RECENTS, [], type=list)
        recents = [str(x) for x in recents if x]
        if filename in recents:
            recents.remove(filename)
        recents.insert(0, filename)
        recents = recents[:config.MAX_RECENT_TARGETS]
        self._settings.setValue(self.SETTINGS_KEY_RECENTS, recents)
        self._refresh_recents_from_settings()
