"""
Main GCS window.

Layout:
  +---------------------------------------------------------------+
  | Toolbar: file/source/theme                                    |
  +-----------------------------+---------------------------------+
  |                             |  Connection                     |
  |                             +---------------------------------+
  |                             |  Tracker telemetry              |
  |                             |                                 |
  |       Video widget          |  Drone telemetry                |
  |                             +---------------------------------+
  |                             |  Target Picture                 |
  |                             +---------------------------------+
  |                             |  Operations                     |
  |                             +---------------------------------+
  |                             |  Event Log                      |
  +-----------------------------+---------------------------------+
  | Status bar: source / mouse / FPS / link                       |
  +---------------------------------------------------------------+
"""
from pathlib import Path

from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (QMainWindow, QSplitter, QWidget, QVBoxLayout,
                              QStatusBar, QLabel, QFileDialog, QToolBar,
                              QComboBox, QApplication, QScrollArea,
                              QMessageBox)

import config
from ui.video_widget import VideoWidget
from ui.connection_panel import ConnectionPanel
from ui.telemetry_panel import TelemetryPanel
from ui.target_picture_panel import TargetPicturePanel
from ui.control_panel import ControlPanel
from ui.log_panel import LogPanel
from ui.theme import get_stylesheet
from transport.transport_base import TransportBase


# Bbox color per tracker state, RGB
STATE_COLORS = {
    "tracking": (46, 204, 113),     # green
    "suspect":  (243, 156, 18),     # orange
    "lost":     (231, 76, 60),      # red
    "idle":     (160, 160, 160),    # gray
}


class MainWindow(QMainWindow):
    def __init__(self, transport: TransportBase):
        super().__init__()
        self.setWindowTitle(config.WINDOW_TITLE)
        self.resize(config.WINDOW_DEFAULT_W, config.WINDOW_DEFAULT_H)

        self._settings = QSettings(config.APP_ORG, config.APP_NAME)
        self._theme = self._settings.value("theme", config.DEFAULT_THEME)

        self.transport = transport
        self._gcs_recorder = None    # lazy-created when operator presses Record

        self._build_ui()
        self._build_toolbar()
        self._build_statusbar()
        self._wire_signals()
        self._apply_theme(self._theme)

        self.log.append("GCS started", "OK")
        self.log.append(f"Logs directory: {config.LOGS_DIR}", "INFO")
        self.log.append(
            f"Drone target picture path (Jetson side): {config.DEFAULT_TARGETS_DIR}",
            "INFO"
        )

    # ============================================================== build
    def _build_ui(self):
        # Main horizontal splitter: video | right column
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.setCentralWidget(self.splitter)

        # Left: video
        self.video = VideoWidget()
        self.splitter.addWidget(self.video)

        # Right column inside a scroll area (so panels fit on small screens)
        right_inner = QWidget()
        right_layout = QVBoxLayout(right_inner)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(4)

        self.connection = ConnectionPanel()
        right_layout.addWidget(self.connection)

        self.telemetry = TelemetryPanel()
        right_layout.addWidget(self.telemetry)

        self.target_picture = TargetPicturePanel()
        right_layout.addWidget(self.target_picture)

        self.controls = ControlPanel()
        right_layout.addWidget(self.controls)

        self.log = LogPanel()
        right_layout.addWidget(self.log, stretch=1)

        scroll = QScrollArea()
        scroll.setWidget(right_inner)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        self.splitter.addWidget(scroll)

        # Initial split ratio
        total = config.WINDOW_DEFAULT_W
        self.splitter.setSizes(
            [int(total * config.VIDEO_PANEL_RATIO),
             int(total * (1 - config.VIDEO_PANEL_RATIO))]
        )
        self.splitter.setCollapsible(0, False)
        self.splitter.setCollapsible(1, False)

    def _build_toolbar(self):
        tb = QToolBar("Main")
        tb.setMovable(False)
        self.addToolBar(tb)

        act_open = QAction("Open Video…", self)
        act_open.setShortcut(QKeySequence.StandardKey.Open)
        act_open.triggered.connect(self._open_video_dialog)
        tb.addAction(act_open)

        act_camera = QAction("Open Camera 0", self)
        act_camera.triggered.connect(lambda: self._open_camera(0))
        tb.addAction(act_camera)

        act_close = QAction("Close Source", self)
        act_close.triggered.connect(self._close_source)
        tb.addAction(act_close)

        tb.addSeparator()

        self.act_pause = QAction("Pause", self)
        self.act_pause.setCheckable(True)
        self.act_pause.setShortcut(Qt.Key.Key_Space)
        self.act_pause.toggled.connect(self._on_pause_toggled)
        tb.addAction(self.act_pause)

        tb.addSeparator()

        tb.addWidget(QLabel(" Theme: "))
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Dark", "Light"])
        self.theme_combo.setCurrentText(
            "Dark" if self._theme == "dark" else "Light"
        )
        self.theme_combo.currentTextChanged.connect(self._on_theme_changed)
        tb.addWidget(self.theme_combo)

    def _build_statusbar(self):
        sb = QStatusBar()
        self.setStatusBar(sb)

        self.lbl_source = QLabel("No source")
        self.lbl_mouse = QLabel("Mouse: —")
        self.lbl_fps = QLabel("FPS: —")
        self.lbl_link = QLabel("● Disconnected")
        self.lbl_link.setStyleSheet("color: #888;")

        sb.addWidget(self.lbl_source)
        sb.addPermanentWidget(self.lbl_mouse)
        sb.addPermanentWidget(self.lbl_fps)
        sb.addPermanentWidget(self.lbl_link)

    # =========================================================== signals
    def _wire_signals(self):
        # Video widget
        self.video.click_received.connect(self._on_video_click)
        self.video.hover_position.connect(self._on_video_hover)
        self.video.fps_update.connect(self._on_fps_update)
        self.video.source_error.connect(self._on_source_error)
        self.video.source_ended.connect(self._on_source_ended)
        # Forward every displayed frame to the recorder (if running)
        self.video.frame_displayed.connect(self._on_frame_displayed)

        # Connection panel
        self.connection.connect_requested.connect(self._on_connect_requested)
        self.connection.disconnect_requested.connect(self._on_disconnect_requested)

        # Target picture panel
        self.target_picture.load_requested.connect(self._on_load_target)
        self.target_picture.clear_recents_requested.connect(
            lambda: self.log.append("Target recents cleared", "INFO")
        )

        # Control panel
        self.controls.reset_clicked.connect(self._on_reset)
        self.controls.abort_clicked.connect(self._on_abort)
        self.controls.controller_arm_clicked.connect(self._on_controller_arm)
        self.controls.recording_toggled.connect(self._on_recording_toggled)

        # Transport (incoming events from drone)
        self.transport.connected.connect(self._on_transport_connected)
        self.transport.disconnected.connect(self._on_transport_disconnected)
        self.transport.error.connect(lambda msg: self.log.append(msg, "ERROR"))
        self.transport.log.connect(self._on_transport_log)
        self.transport.tracker_telemetry.connect(self._on_tracker_telemetry)
        self.transport.drone_telemetry.connect(self._on_drone_telemetry)
        self.transport.target_loaded.connect(self._on_target_loaded_reply)
        self.transport.command_ack.connect(self._on_command_ack)

    # =========================================================== handlers
    # --- Video source ---
    def _open_video_dialog(self):
        last_dir = self._settings.value("last_video_dir", str(Path.home()))
        path, _ = QFileDialog.getOpenFileName(
            self, "Open video", last_dir,
            "Videos (*.mp4 *.avi *.mov *.mkv *.m4v);;All files (*)"
        )
        if path:
            self._settings.setValue("last_video_dir", str(Path(path).parent))
            self.video.open_source(path)
            self.lbl_source.setText(f"Source: {Path(path).name}")
            self.log.append(f"Opened video: {path}", "OK")

    def _open_camera(self, idx: int):
        self.video.open_source(idx)
        self.lbl_source.setText(f"Source: camera {idx}")
        self.log.append(f"Opened camera {idx}", "OK")

    def _close_source(self):
        self.video.close_source()
        self.lbl_source.setText("No source")
        self.log.append("Source closed", "INFO")

    def _on_pause_toggled(self, checked: bool):
        self.video.set_paused(checked)
        self.act_pause.setText("Resume" if checked else "Pause")
        self.log.append("Video " + ("paused" if checked else "resumed"), "INFO")

    def _on_source_error(self, msg: str):
        self.log.append(f"Source error: {msg}", "ERROR")
        self.lbl_source.setText("No source")

    def _on_source_ended(self):
        self.log.append("Video file ended", "INFO")
        self.lbl_source.setText("Source: (ended)")

    # --- Click + hover ---
    def _on_video_click(self, x: int, y: int, ctrl: bool):
        frame = self.video.current_frame()
        if frame is None:
            return
        h, w = frame.shape[:2]
        x_norm = x / w
        y_norm = y / h
        tag = " (CTRL=force generic)" if ctrl else ""
        self.log.append(
            f"Click ({x},{y}) norm=({x_norm:.3f},{y_norm:.3f}){tag}",
            "CLICK"
        )
        self.transport.send_click(x_norm, y_norm,
                                  frame_id=0, force_generic=ctrl)

    def _on_video_hover(self, x: int, y: int):
        self.lbl_mouse.setText(f"Mouse: ({x}, {y})")

    def _on_fps_update(self, fps: float):
        self.lbl_fps.setText(f"FPS: {fps:.1f}")

    # --- Operations ---
    def _on_reset(self):
        self.log.append("Reset requested", "INFO")
        self.transport.send_reset()
        self.video.clear_tracker_overlay()
        self.telemetry.update_tracker({
            'mode': 'idle', 'state': 'idle', 'track_id': -1,
            'confidence': 0.0, 'bbox_xyxy': None
        })

    def _on_abort(self):
        # Confirm — abort is destructive
        confirm = QMessageBox.warning(
            self, "Confirm ABORT",
            "Abort autonomous control and hand back to RC pilot?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        self.log.append("ABORT requested", "WARN")
        self.transport.send_abort()

    def _on_controller_arm(self, arm: bool):
        """Operator clicked Arm/Disarm controller."""
        verb = "ARM" if arm else "DISARM"
        self.log.append(f"{verb} controller", "WARN" if arm else "INFO")
        # Use the transport's send_controller_arm if available; otherwise log.
        if hasattr(self.transport, 'send_controller_arm'):
            self.transport.send_controller_arm(arm)
        else:
            self.log.append(
                "Transport does not support send_controller_arm "
                "(only MAVLinkTransport does)",
                "WARN"
            )

    def _on_recording_toggled(self, recording: bool):
        """Operator toggled local GCS-side recording (video + telemetry)."""
        if recording:
            # Start recorder lazily
            if self._gcs_recorder is None:
                from recording.recorder import GCSRecorder
                self._gcs_recorder = GCSRecorder()
            # Resolution from current video, fall back to default
            frame = self.video.current_frame()
            if frame is not None:
                res = (frame.shape[1], frame.shape[0])
            else:
                res = (1920, 1080)
            self._gcs_recorder.start(resolution=res, fps=30.0)
            self.log.append("Recording started (GCS)", "OK")
        else:
            if self._gcs_recorder is not None:
                self._gcs_recorder.stop()
            self.log.append("Recording stopped (GCS)", "INFO")

    # --- Target picture ---
    def _on_load_target(self, filename: str):
        self.log.append(f"Load target: {filename}", "INFO")
        self.transport.send_select_target(filename)

    def _on_target_loaded_reply(self, reply: dict):
        success = bool(reply.get('success'))
        filename = reply.get('filename', '')
        class_name = reply.get('class_name', '')
        error_msg = reply.get('error_msg', '')

        if success:
            self.target_picture.set_status_loaded(filename, class_name)
            self.log.append(
                f"Target loaded: {filename}"
                + (f" — class={class_name}" if class_name else ""),
                "OK"
            )
        else:
            self.target_picture.set_status_error(filename, error_msg)
            self.log.append(
                f"Target load FAILED: {filename}"
                + (f" — {error_msg}" if error_msg else ""),
                "ERROR"
            )

    # --- Connection ---
    def _on_connect_requested(self, port: str, baud: int):
        self.log.append(f"Connect: {port} @ {baud}", "INFO")
        try:
            self.transport.open(port=port, baud=baud)
        except Exception as e:
            self.log.append(f"Open failed: {e}", "ERROR")
            return

        # NullTransport stays disconnected by design — give a hint.
        if not self.transport.is_connected():
            self.log.append(
                "Stub transport active. Real link will appear when "
                "MAVLink/TCP transport is wired in.",
                "WARN"
            )

    def _on_disconnect_requested(self):
        self.log.append("Disconnect", "INFO")
        self.transport.close()
        self.connection.set_status(False)
        self.lbl_link.setText("● Disconnected")
        self.lbl_link.setStyleSheet("color: #888;")

    def _on_transport_connected(self):
        self.log.append("Transport connected", "OK")
        self.connection.set_status(True)
        self.lbl_link.setText("● Connected")
        self.lbl_link.setStyleSheet("color: #2ecc71;")

    def _on_transport_disconnected(self):
        self.log.append("Transport disconnected", "WARN")
        self.connection.set_status(False)
        self.lbl_link.setText("● Disconnected")
        self.lbl_link.setStyleSheet("color: #888;")
        # Clear stale telemetry
        self.video.clear_tracker_overlay()
        self.telemetry.reset()

    # --- Telemetry from drone ---
    def _on_tracker_telemetry(self, data: dict):
        self.telemetry.update_tracker(data)
        # Forward to recorder if active
        if self._gcs_recorder is not None and self._gcs_recorder.is_running():
            self._gcs_recorder.record_tracker_telemetry(data)
        # Update video overlay
        bbox = data.get('bbox_xyxy')
        state = str(data.get('state', 'idle')).lower()
        if bbox:
            color = STATE_COLORS.get(state, STATE_COLORS["idle"])
            mode = data.get('mode', '')
            tid = data.get('track_id', -1)
            label = str(mode).upper()
            if tid is not None and tid >= 0:
                label += f"  id={tid}"
            label += f"  {state}"
            conf = data.get('confidence', 0.0)
            sublabel = f"conf={conf:.2f}"
            self.video.set_tracker_overlay(bbox, color, label, sublabel)
        else:
            self.video.clear_tracker_overlay()

    def _on_drone_telemetry(self, data: dict):
        # Forward to recorder
        if self._gcs_recorder is not None and self._gcs_recorder.is_running():
            self._gcs_recorder.record_drone_telemetry(data)
        # Controller-status payloads come over the drone_telemetry signal
        # tagged with kind='controller_status'. Route those to the control
        # panel. Everything else (attitude, position, battery) goes to the
        # telemetry panel.
        if data.get('kind') == 'controller_status':
            self.controls.update_controller_status(data)
            return
        self.telemetry.update_drone(data)

    def _on_frame_displayed(self, frame, ts):
        """Called on every video frame; forwards to recorder if active."""
        if self._gcs_recorder is not None and self._gcs_recorder.is_running():
            self._gcs_recorder.record_frame(frame)

    def _on_transport_log(self, msg: str):
        self.log.append(msg, "INFO")
        if self._gcs_recorder is not None and self._gcs_recorder.is_running():
            self._gcs_recorder.record_log(msg, "INFO")

    def _on_command_ack(self, ack: dict):
        cmd_type = ack.get('command_type', '?')
        success = bool(ack.get('success'))
        msg = ack.get('message', '')
        level = "OK" if success else "WARN"
        self.log.append(
            f"ACK {cmd_type}: {'ok' if success else 'fail'}"
            + (f" — {msg}" if msg else ""),
            level
        )

    # ================================================================ theme
    def _on_theme_changed(self, name: str):
        theme = "dark" if name.lower() == "dark" else "light"
        self._apply_theme(theme)
        self._settings.setValue("theme", theme)
        self.log.append(f"Theme: {theme}", "INFO")

    def _apply_theme(self, theme: str):
        self._theme = theme
        QApplication.instance().setStyleSheet(get_stylesheet(theme))

    # ================================================================ close
    def closeEvent(self, event):
        if self._gcs_recorder is not None and self._gcs_recorder.is_running():
            self._gcs_recorder.stop()
        self.transport.close()
        self.video.close_source()
        super().closeEvent(event)
