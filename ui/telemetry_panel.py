"""
Telemetry panel — displays drone state and tracker state.

Receives data via update_tracker(dict) and update_drone(dict). Both methods
are tolerant of missing keys, so partial data still updates what's present.
"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QGroupBox, QGridLayout,
                              QLabel, QSizePolicy)


def _fmt(value, fmt_spec=None, default="—"):
    if value is None or value == "":
        return default
    try:
        if fmt_spec:
            return format(value, fmt_spec)
        return str(value)
    except (ValueError, TypeError):
        return default


class TelemetryPanel(QWidget):
    """Shows tracker state and drone state in two grouped sections."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Preferred)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 0, 8, 0)
        outer.setSpacing(8)

        # --- Tracker group ---
        tracker_box = QGroupBox("Tracker")
        tg = QGridLayout(tracker_box)
        tg.setColumnStretch(1, 1)

        self.lbl_mode = QLabel("—")
        self.lbl_state = QLabel("—")
        self.lbl_track_id = QLabel("—")
        self.lbl_confidence = QLabel("—")
        self.lbl_target_xy = QLabel("—")
        self.lbl_target_size = QLabel("—")
        self.lbl_tracker_fps = QLabel("—")

        rows = [
            ("Mode",        self.lbl_mode),
            ("State",       self.lbl_state),
            ("Track ID",    self.lbl_track_id),
            ("Confidence",  self.lbl_confidence),
            ("Target xy",   self.lbl_target_xy),
            ("Target size", self.lbl_target_size),
            ("Drone FPS",   self.lbl_tracker_fps),
        ]
        for i, (label, widget) in enumerate(rows):
            tg.addWidget(QLabel(label + ":"), i, 0,
                         Qt.AlignmentFlag.AlignRight)
            tg.addWidget(widget, i, 1)

        outer.addWidget(tracker_box)

        # --- Drone group ---
        drone_box = QGroupBox("Drone")
        dg = QGridLayout(drone_box)
        dg.setColumnStretch(1, 1)

        self.lbl_armed = QLabel("—")
        self.lbl_mode_fc = QLabel("—")
        self.lbl_alt = QLabel("—")
        self.lbl_battery = QLabel("—")
        self.lbl_gps = QLabel("—")
        self.lbl_attitude = QLabel("—")

        rows = [
            ("Armed",       self.lbl_armed),
            ("FC mode",     self.lbl_mode_fc),
            ("Altitude",    self.lbl_alt),
            ("Battery",     self.lbl_battery),
            ("GPS",         self.lbl_gps),
            ("Attitude",    self.lbl_attitude),
        ]
        for i, (label, widget) in enumerate(rows):
            dg.addWidget(QLabel(label + ":"), i, 0,
                         Qt.AlignmentFlag.AlignRight)
            dg.addWidget(widget, i, 1)

        outer.addWidget(drone_box)

    # --------------------------------------------------------------- updates
    def update_tracker(self, data: dict):
        """data: dict with keys like 'mode', 'state', 'bbox_xyxy', etc."""
        if 'mode' in data:
            self.lbl_mode.setText(_fmt(data['mode']))
        if 'state' in data:
            state = data['state']
            self.lbl_state.setText(_fmt(state))
            self._color_state(state)
        if 'track_id' in data:
            tid = data['track_id']
            self.lbl_track_id.setText(_fmt(tid) if tid != -1 else "—")
        if 'confidence' in data:
            self.lbl_confidence.setText(_fmt(data['confidence'], '.2f'))
        if 'bbox_xyxy' in data and data['bbox_xyxy']:
            x1, y1, x2, y2 = data['bbox_xyxy']
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            self.lbl_target_xy.setText(f"({cx}, {cy})")
            self.lbl_target_size.setText(f"{x2-x1} × {y2-y1}")
        elif 'bbox_xyxy' in data:
            self.lbl_target_xy.setText("—")
            self.lbl_target_size.setText("—")
        if 'fps' in data:
            self.lbl_tracker_fps.setText(_fmt(data['fps'], '.1f'))

    def update_drone(self, data: dict):
        if 'armed' in data:
            armed = bool(data['armed'])
            self.lbl_armed.setText("ARMED" if armed else "disarmed")
            self.lbl_armed.setStyleSheet(
                "color: #e74c3c; font-weight: bold;" if armed else "")
        if 'flight_mode' in data:
            self.lbl_mode_fc.setText(_fmt(data['flight_mode']))
        if 'altitude_m' in data:
            self.lbl_alt.setText(_fmt(data['altitude_m'], '.1f') + " m")
        if 'battery_voltage' in data or 'battery_pct' in data:
            v = data.get('battery_voltage', 0)
            p = data.get('battery_pct', 0)
            if v or p:
                self.lbl_battery.setText(f"{v:.2f} V ({p:.0f}%)")
        if 'gps_fix' in data or 'sat_count' in data:
            fix = data.get('gps_fix', 0)
            sats = data.get('sat_count', 0)
            self.lbl_gps.setText(f"fix={fix}, sats={sats}")
        if any(k in data for k in ('yaw_deg', 'pitch_deg', 'roll_deg')):
            yaw = data.get('yaw_deg', 0)
            pitch = data.get('pitch_deg', 0)
            roll = data.get('roll_deg', 0)
            self.lbl_attitude.setText(f"y={yaw:.1f}° p={pitch:.1f}° r={roll:.1f}°")

    def reset(self):
        """Clear all displayed values back to dashes."""
        for lbl in (self.lbl_mode, self.lbl_state, self.lbl_track_id,
                    self.lbl_confidence, self.lbl_target_xy,
                    self.lbl_target_size, self.lbl_tracker_fps,
                    self.lbl_armed, self.lbl_mode_fc, self.lbl_alt,
                    self.lbl_battery, self.lbl_gps, self.lbl_attitude):
            lbl.setText("—")
            lbl.setStyleSheet("")

    # --------------------------------------------------------------- helper
    def _color_state(self, state):
        s = str(state).lower()
        if "track" in s and "lost" not in s:
            self.lbl_state.setStyleSheet("color: #2ecc71; font-weight: bold;")
        elif "suspect" in s:
            self.lbl_state.setStyleSheet("color: #f39c12; font-weight: bold;")
        elif "lost" in s:
            self.lbl_state.setStyleSheet("color: #e74c3c; font-weight: bold;")
        else:
            self.lbl_state.setStyleSheet("")
