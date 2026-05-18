"""
Control panel — operator action buttons.

Reset:           cancel current track
Abort:           emergency stop, hand back to RC pilot
Arm Controller:  enable autonomous IBVS+PNG controller
Record:          toggle disk recording on the GCS

The autonomous controller is GATED behind two things:
  1. drone_service was started with --enable-control (else arm has no effect)
  2. The operator must click Arm Controller here
This is intentional defense in depth: the controller cannot send velocity
commands unless the operator has explicitly authorized it via this panel.
"""
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                              QGroupBox, QPushButton, QSizePolicy)


class ControlPanel(QWidget):
    """
    Signals:
      reset_clicked
      abort_clicked
      controller_arm_clicked(bool)  — True = arm, False = disarm
      recording_toggled(bool)       — True = start, False = stop
    """
    reset_clicked = pyqtSignal()
    abort_clicked = pyqtSignal()
    controller_arm_clicked = pyqtSignal(bool)
    recording_toggled = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Preferred)

        self._controller_armed = False
        self._recording = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 0, 8, 0)
        outer.setSpacing(0)

        box = QGroupBox("Operations")
        v = QVBoxLayout(box)
        v.setSpacing(6)

        # --- Reset ---
        self.btn_reset = QPushButton("Reset Track")
        self.btn_reset.setToolTip(
            "Cancel the current tracker. Drone returns to idle.")
        self.btn_reset.clicked.connect(self.reset_clicked.emit)
        v.addWidget(self.btn_reset)

        # --- Controller arm/disarm ---
        self.btn_arm = QPushButton("Arm Controller")
        self.btn_arm.setCheckable(True)
        self.btn_arm.setToolTip(
            "Enable the autonomous IBVS+PNG controller.\n"
            "The controller will run PNG once tracking locks AND ArduPilot\n"
            "is in GUIDED mode. Disarm to stop it.")
        self._update_arm_style(False)
        self.btn_arm.clicked.connect(self._on_arm_clicked)
        v.addWidget(self.btn_arm)

        # --- Controller status label ---
        self.lbl_ctrl_state = QLabel("Controller: DISABLED")
        self.lbl_ctrl_state.setStyleSheet("color: #888; font-size: 11px;")
        v.addWidget(self.lbl_ctrl_state)

        # --- Recording toggle ---
        self.btn_record = QPushButton("Record")
        self.btn_record.setCheckable(True)
        self.btn_record.setToolTip(
            "Toggle disk recording on the GCS (video + telemetry to logs/).")
        self.btn_record.clicked.connect(self._on_record_clicked)
        v.addWidget(self.btn_record)

        # --- Abort (prominent, separated visually) ---
        v.addSpacing(8)
        self.btn_abort = QPushButton("ABORT")
        self.btn_abort.setToolTip(
            "Emergency stop. Drone returns to RC pilot control immediately.\n"
            "Also disarms the autonomous controller.")
        self.btn_abort.setStyleSheet(
            "QPushButton { background-color: #c0392b; color: white; "
            "font-weight: bold; padding: 10px; }"
            "QPushButton:hover { background-color: #d44131; }"
            "QPushButton:pressed { background-color: #962d22; }"
        )
        self.btn_abort.clicked.connect(self._on_abort_clicked)
        v.addWidget(self.btn_abort)

        outer.addWidget(box)

    # =========================================================
    # Status update slots (called from main window when telemetry arrives)
    # =========================================================
    def update_controller_status(self, status: dict):
        """status is the dict emitted in drone_telemetry with kind='controller_status'."""
        if status.get('kind') != 'controller_status':
            return
        state = status.get('state', 'UNKNOWN')
        armed = status.get('armed', False)
        v_mag = status.get('vmag', 0.0)
        if armed:
            self.lbl_ctrl_state.setText(
                f"Controller: {state}  |v|={v_mag:.1f} m/s")
            self.lbl_ctrl_state.setStyleSheet(
                "color: #2ecc71; font-size: 11px; font-weight: bold;")
        else:
            self.lbl_ctrl_state.setText(f"Controller: {state}")
            self.lbl_ctrl_state.setStyleSheet(
                "color: #888; font-size: 11px;")

    # =========================================================
    # Button handlers
    # =========================================================
    def _on_arm_clicked(self):
        self._controller_armed = self.btn_arm.isChecked()
        self._update_arm_style(self._controller_armed)
        self.controller_arm_clicked.emit(self._controller_armed)

    def _on_record_clicked(self):
        self._recording = self.btn_record.isChecked()
        if self._recording:
            self.btn_record.setText("Recording...")
            self.btn_record.setStyleSheet(
                "QPushButton { background-color: #c0392b; color: white; "
                "font-weight: bold; }")
        else:
            self.btn_record.setText("Record")
            self.btn_record.setStyleSheet("")
        self.recording_toggled.emit(self._recording)

    def _on_abort_clicked(self):
        # ABORT also pops the controller-arm button
        if self.btn_arm.isChecked():
            self.btn_arm.setChecked(False)
            self._controller_armed = False
            self._update_arm_style(False)
        self.abort_clicked.emit()

    def _update_arm_style(self, armed: bool):
        if armed:
            self.btn_arm.setText("Disarm Controller")
            self.btn_arm.setStyleSheet(
                "QPushButton { background-color: #e67e22; color: white; "
                "font-weight: bold; padding: 6px; }")
        else:
            self.btn_arm.setText("Arm Controller")
            self.btn_arm.setStyleSheet("")

    def set_enabled(self, enabled: bool):
        self.btn_reset.setEnabled(enabled)
        self.btn_abort.setEnabled(enabled)
        self.btn_arm.setEnabled(enabled)
        # record button is always enabled — it's local
