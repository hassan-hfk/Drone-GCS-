"""
Connection panel.

Lets the operator pick a serial port and baud rate, then connect/disconnect.
The actual transport is owned by MainWindow; this panel just emits signals.
"""
from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QGroupBox, QGridLayout,
                              QLabel, QComboBox, QPushButton, QSizePolicy,
                              QHBoxLayout)

import config


def list_serial_ports():
    """Return list of (device, label) tuples. Empty if pyserial unavailable."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    ports = []
    for p in list_ports.comports():
        label = (f"{p.device} — {p.description}"
                 if p.description and p.description != "n/a"
                 else p.device)
        ports.append((p.device, label))
    return ports


class ConnectionPanel(QWidget):
    """
    Signals:
      connect_requested(str port, int baud)
      disconnect_requested()
    """
    connect_requested = pyqtSignal(str, int)
    disconnect_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Preferred)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 0)
        outer.setSpacing(0)

        box = QGroupBox("Connection")
        grid = QGridLayout(box)
        grid.setColumnStretch(1, 1)
        grid.setVerticalSpacing(6)

        # Port row
        grid.addWidget(QLabel("Port:"), 0, 0, Qt.AlignmentFlag.AlignRight)
        port_row = QHBoxLayout()
        self.cmb_port = QComboBox()
        self.cmb_port.setMinimumWidth(180)
        self.btn_refresh = QPushButton("⟳")
        self.btn_refresh.setFixedWidth(32)
        self.btn_refresh.setToolTip("Refresh available ports")
        self.btn_refresh.clicked.connect(self.populate_ports)
        port_row.addWidget(self.cmb_port, 1)
        port_row.addWidget(self.btn_refresh, 0)
        port_row.setContentsMargins(0, 0, 0, 0)
        port_widget = QWidget()
        port_widget.setLayout(port_row)
        grid.addWidget(port_widget, 0, 1)

        # Baud row
        grid.addWidget(QLabel("Baud:"), 1, 0, Qt.AlignmentFlag.AlignRight)
        self.cmb_baud = QComboBox()
        self.cmb_baud.addItems(config.BAUD_RATES)
        self.cmb_baud.setCurrentText(str(config.DEFAULT_BAUD))
        grid.addWidget(self.cmb_baud, 1, 1)

        # Connect button
        self.btn_connect = QPushButton("Connect")
        self.btn_connect.clicked.connect(self._on_connect_clicked)
        grid.addWidget(self.btn_connect, 2, 0, 1, 2)

        # Status
        self.lbl_status = QLabel("● Disconnected")
        self.lbl_status.setStyleSheet("color: #888;")
        grid.addWidget(self.lbl_status, 3, 0, 1, 2)

        outer.addWidget(box)

        self._connected = False
        self.populate_ports()

    # ------------------------------------------------------------- API
    def populate_ports(self):
        ports = list_serial_ports()
        current = self.cmb_port.currentData()
        self.cmb_port.clear()
        if ports:
            for device, label in ports:
                self.cmb_port.addItem(label, userData=device)
            # Restore previous selection if still present
            if current is not None:
                for i in range(self.cmb_port.count()):
                    if self.cmb_port.itemData(i) == current:
                        self.cmb_port.setCurrentIndex(i)
                        break
        else:
            self.cmb_port.addItem("(no serial ports detected)", userData=None)

    def set_status(self, connected: bool, message: str = ""):
        self._connected = connected
        if connected:
            self.lbl_status.setText("● Connected"
                                     + (f"  {message}" if message else ""))
            self.lbl_status.setStyleSheet("color: #2ecc71;")
            self.btn_connect.setText("Disconnect")
            self.cmb_port.setEnabled(False)
            self.cmb_baud.setEnabled(False)
            self.btn_refresh.setEnabled(False)
        else:
            self.lbl_status.setText("● Disconnected"
                                     + (f"  {message}" if message else ""))
            self.lbl_status.setStyleSheet("color: #888;")
            self.btn_connect.setText("Connect")
            self.cmb_port.setEnabled(True)
            self.cmb_baud.setEnabled(True)
            self.btn_refresh.setEnabled(True)

    # ------------------------------------------------------------- handlers
    def _on_connect_clicked(self):
        if self._connected:
            self.disconnect_requested.emit()
            return

        port = self.cmb_port.currentData()
        if port is None:
            return
        try:
            baud = int(self.cmb_baud.currentText())
        except ValueError:
            baud = config.DEFAULT_BAUD
        self.connect_requested.emit(port, baud)
