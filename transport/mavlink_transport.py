"""
GCS-side MAVLink transport.

Connects to a telemetry radio (or USB to Pixhawk for bench testing), reads
the MAVLink stream, decodes:
  - native ATTITUDE / GLOBAL_POSITION_INT / BATTERY_STATUS from Pixhawk
    → emits drone_telemetry signal
  - our custom STATUSTEXT (BBOX:, TGTLOAD:, CTL:) and NAMED_VALUE_FLOAT
    (trk_*, ctl_*)
    → emits tracker_telemetry / target_loaded / log signals
  - COMMAND_ACK for our sent commands → emits command_ack signal

Sends GCS commands:
  - send_click       → COMMAND_LONG MAV_CMD_USER_1
  - send_reset       → COMMAND_LONG MAV_CMD_USER_2
  - send_abort       → COMMAND_LONG MAV_CMD_USER_3
  - send_select_target → COMMAND_LONG MAV_CMD_USER_4 + STATUSTEXT TGT:filename
  - send_controller_arm → COMMAND_LONG MAV_CMD_USER_5
"""
import threading
import time
from typing import Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from pymavlink import mavutil
from pymavlink.dialects.v20 import ardupilotmega as mav

from transport.transport_base import TransportBase
from transport.mavlink_dialect import (
    CustomCmd,
    STATUSTEXT_MAX_TEXT,
    NVF_TRK_MODE, NVF_TRK_STATE, NVF_TRK_CONF, NVF_TRK_FPS, NVF_TRK_FRAME,
    NVF_CTL_ARMED, NVF_CTL_STATE, NVF_CTL_VX, NVF_CTL_VY, NVF_CTL_VZ,
    NVF_CTL_YAWRATE, NVF_CTL_VMAG, NVF_CTL_QZ, NVF_CTL_QY,
    INT_TO_MODE, INT_TO_TRACKER_STATE, INT_TO_CTRL_STATE,
    encode_target_filename, decode_bbox, decode_target_loaded, decode_ctl_log,
    DEFAULT_GCS_SYSTEM_ID, DEFAULT_GCS_COMPONENT_ID,
    DEFAULT_DRONE_SYSTEM_ID, DEFAULT_DRONE_COMPONENT_ID,
)


class MAVLinkTransport(TransportBase):
    """
    GCS-side MAVLink bridge. Implements TransportBase so it drops into main.py
    in place of NullTransport / FakeTransport.
    """

    # Internal signal used by the rx thread to marshal back to the main thread.
    _msg_received = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._mav: Optional[mavutil.mavfile] = None
        self._tx_lock = threading.Lock()
        self._rx_thread: Optional[threading.Thread] = None
        self._running = False

        # Aggregation: NAMED_VALUE_FLOAT messages come one at a time, we
        # gather the tracker bundle and emit when complete (or 100ms passes)
        self._trk_acc: dict = {}
        self._trk_last_emit = 0.0
        self._ctl_acc: dict = {}
        self._ctl_last_emit = 0.0
        # Periodic flush timer (in case telemetry stops mid-bundle)
        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(250)   # ms
        self._flush_timer.timeout.connect(self._flush_partial)

        # Bridge from rx thread to Qt signals
        self._msg_received.connect(self._on_msg_main_thread)

        # Heartbeat
        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setInterval(1000)
        self._heartbeat_timer.timeout.connect(self._send_heartbeat)

        # Diagnostics
        self.rx_count = 0
        self.tx_count = 0
        self.rx_decode_errors = 0
        self._last_heartbeat_from_drone = 0.0

    # ====================================================================
    # Lifecycle
    # ====================================================================
    def open(self, **kwargs):
        """
        kwargs:
          port: e.g. '/dev/ttyUSB0' or 'COM3' or 'udp:127.0.0.1:14550'
          baud: 57600 (typical telem radio) / 921600 (direct USB) (ignored for udp:)
        """
        port = kwargs.get('port', None)
        baud = kwargs.get('baud', 57600)

        if not port:
            self.error.emit("MAVLink: no port specified")
            return

        try:
            self.log.emit(f"MAVLink: opening {port}@{baud} ...")
            self._mav = mavutil.mavlink_connection(
                device=port,
                baud=baud,
                source_system=DEFAULT_GCS_SYSTEM_ID,
                source_component=DEFAULT_GCS_COMPONENT_ID,
                autoreconnect=True,
            )
        except Exception as e:
            self.error.emit(f"MAVLink: open failed: {e}")
            self._mav = None
            return

        self._send_heartbeat()
        self._running = True
        self._rx_thread = threading.Thread(
            target=self._rx_loop, name="mavlink-gcs-rx", daemon=True)
        self._rx_thread.start()
        self._heartbeat_timer.start()
        self._flush_timer.start()

        # We consider ourselves connected as soon as the port is open. The
        # rx loop will detect the first drone heartbeat and emit `connected`.
        self.log.emit(f"MAVLink: listening on {port}, awaiting drone heartbeat")
        # If we see no heartbeat within 5s, we'll log a warning (but stay open).
        QTimer.singleShot(5000, self._check_heartbeat)

    def close(self):
        self._running = False
        self._heartbeat_timer.stop()
        self._flush_timer.stop()
        if self._rx_thread is not None:
            self._rx_thread.join(timeout=2.0)
        if self._mav is not None:
            try:
                self._mav.close()
            except Exception:
                pass
            self._mav = None
        if self._is_connected:
            self._is_connected = False
            self.disconnected.emit()
        self.log.emit("MAVLink: closed")

    @staticmethod
    def list_available_ports():
        """Return [(device, label), ...] for the connection panel."""
        try:
            from serial.tools import list_ports
        except ImportError:
            return []
        results = []
        for p in list_ports.comports():
            label = f"{p.device} - {p.description}" if p.description else p.device
            results.append((p.device, label))
        # Always offer a SITL convenience entry
        results.append(('udp:127.0.0.1:14550', 'udp:127.0.0.1:14550 (SITL)'))
        return results

    # ====================================================================
    # Outbound — commands
    # ====================================================================
    def send_click(self, x_norm: float, y_norm: float,
                   frame_id: int = 0, force_generic: bool = False):
        """Send CLICK as COMMAND_LONG MAV_CMD_USER_1."""
        self._send_command_long(
            CustomCmd.CLICK,
            float(x_norm), float(y_norm),
            float(int(frame_id) & 0xFFFFFFFF),
            1.0 if force_generic else 0.0,
        )
        self.log.emit(
            f"MAVLink: → CLICK norm=({x_norm:.3f},{y_norm:.3f}) "
            f"frame_id={frame_id} force_generic={force_generic}"
        )

    def send_reset(self):
        self._send_command_long(CustomCmd.RESET)
        self.log.emit("MAVLink: → RESET")

    def send_abort(self):
        self._send_command_long(CustomCmd.ABORT)
        self.log.emit("MAVLink: → ABORT")

    def send_select_target(self, filename: str):
        """Send the filename STATUSTEXT first, then the command itself.
        Drone tolerates either order but matching order is more deterministic."""
        if self._mav is None:
            self.error.emit("MAVLink: not connected")
            return
        text = encode_target_filename(filename)
        with self._tx_lock:
            try:
                self._mav.mav.statustext_send(
                    mav.MAV_SEVERITY_INFO,
                    text.encode('utf-8').ljust(STATUSTEXT_MAX_TEXT, b'\x00'))
                self.tx_count += 1
            except Exception as e:
                self.error.emit(f"MAVLink: send_select_target STATUSTEXT failed: {e}")
                return
        self._send_command_long(CustomCmd.SELECT_TARGET)
        self.log.emit(f"MAVLink: → SELECT_TARGET filename={filename}")

    def send_controller_arm(self, armed: bool):
        """Arm or disarm the autonomous controller. CRITICAL safety command."""
        self._send_command_long(CustomCmd.CONTROLLER_ARM,
                                1.0 if armed else 0.0)
        self.log.emit(
            f"MAVLink: → CONTROLLER_ARM {'ARM' if armed else 'DISARM'}"
        )

    # ====================================================================
    # Internals — outbound
    # ====================================================================
    def _send_command_long(self, command_id, p1=0.0, p2=0.0, p3=0.0, p4=0.0,
                           p5=0.0, p6=0.0, p7=0.0):
        if self._mav is None:
            self.error.emit("MAVLink: not connected")
            return
        with self._tx_lock:
            try:
                self._mav.mav.command_long_send(
                    DEFAULT_DRONE_SYSTEM_ID,
                    DEFAULT_DRONE_COMPONENT_ID,
                    int(command_id),
                    0,            # confirmation
                    float(p1), float(p2), float(p3), float(p4),
                    float(p5), float(p6), float(p7),
                )
                self.tx_count += 1
            except Exception as e:
                self.error.emit(f"MAVLink: command_long send failed: {e}")

    def _send_heartbeat(self):
        if self._mav is None:
            return
        with self._tx_lock:
            try:
                self._mav.mav.heartbeat_send(
                    mav.MAV_TYPE_GCS,
                    mav.MAV_AUTOPILOT_INVALID,
                    0, 0, mav.MAV_STATE_ACTIVE)
                self.tx_count += 1
            except Exception as e:
                # Don't spam on every heartbeat failure; just log once
                if self.tx_count % 60 == 0:
                    self.log.emit(f"MAVLink: heartbeat failed: {e}")

    # ====================================================================
    # Internals — inbound
    # ====================================================================
    def _rx_loop(self):
        while self._running:
            if self._mav is None:
                time.sleep(0.1)
                continue
            try:
                msg = self._mav.recv_match(blocking=True, timeout=0.5)
            except Exception as e:
                if self._running:
                    print(f"[gcs MAVLink] recv error: {e}")
                time.sleep(0.1)
                continue
            if msg is None:
                continue
            self.rx_count += 1
            # Marshal to main thread via signal
            self._msg_received.emit(msg)

    def _on_msg_main_thread(self, msg):
        """Runs on the main (Qt) thread. Safe to emit signals."""
        try:
            mt = msg.get_type()

            if mt == "HEARTBEAT":
                # Only count heartbeats from the drone's onboard computer
                sid = msg.get_srcSystem()
                cid = msg.get_srcComponent()
                if sid == DEFAULT_DRONE_SYSTEM_ID and \
                        cid == DEFAULT_DRONE_COMPONENT_ID:
                    self._last_heartbeat_from_drone = time.monotonic()
                    if not self._is_connected:
                        self._is_connected = True
                        self.connected.emit()
                return

            if mt == "NAMED_VALUE_FLOAT":
                self._handle_named_value_float(msg)
                return

            if mt == "STATUSTEXT":
                self._handle_statustext(msg)
                return

            if mt == "ATTITUDE":
                self.drone_telemetry.emit({
                    'roll_deg':  msg.roll * 57.2957795,
                    'pitch_deg': msg.pitch * 57.2957795,
                    'yaw_deg':   msg.yaw * 57.2957795,
                })
                return

            if mt == "GLOBAL_POSITION_INT":
                self.drone_telemetry.emit({
                    'lat':           msg.lat / 1e7,
                    'lon':           msg.lon / 1e7,
                    'altitude_m':    msg.relative_alt / 1000.0,
                })
                return

            if mt == "BATTERY_STATUS":
                voltage = None
                if msg.voltages and msg.voltages[0] != 65535:
                    voltage = msg.voltages[0] / 1000.0
                pct = float(msg.battery_remaining) if msg.battery_remaining >= 0 else 0.0
                self.drone_telemetry.emit({
                    'battery_voltage': voltage if voltage is not None else 0.0,
                    'battery_pct': pct,
                })
                return

            if mt == "GPS_RAW_INT":
                self.drone_telemetry.emit({
                    'gps_fix': int(msg.fix_type),
                    'sat_count': int(msg.satellites_visible),
                })
                return

            if mt == "HEARTBEAT" and msg.get_srcSystem() == 1:
                # ArduPilot heartbeat — tells us flight mode + armed state
                base_mode = int(msg.base_mode)
                custom_mode = int(msg.custom_mode)
                armed = bool(base_mode & mav.MAV_MODE_FLAG_SAFETY_ARMED)
                # Decode ArduPilot copter mode number to a name
                COPTER_MODES = {
                    0: 'STABILIZE', 1: 'ACRO', 2: 'ALT_HOLD', 3: 'AUTO',
                    4: 'GUIDED', 5: 'LOITER', 6: 'RTL', 7: 'CIRCLE',
                    9: 'LAND', 16: 'POSHOLD', 17: 'BRAKE', 18: 'THROW',
                    20: 'GUIDED_NOGPS', 21: 'SMART_RTL', 22: 'FLOWHOLD',
                    23: 'FOLLOW', 24: 'ZIGZAG', 25: 'SYSTEMID', 26: 'AUTOROTATE',
                }
                self.drone_telemetry.emit({
                    'armed': armed,
                    'flight_mode': COPTER_MODES.get(custom_mode, f'MODE_{custom_mode}'),
                })
                return

            if mt == "COMMAND_ACK":
                # Map back to the command type by id
                CMD_NAMES = {
                    CustomCmd.CLICK: "ClickCommand",
                    CustomCmd.RESET: "ResetCommand",
                    CustomCmd.ABORT: "AbortCommand",
                    CustomCmd.SELECT_TARGET: "SelectTargetCommand",
                    CustomCmd.CONTROLLER_ARM: "ControllerArmCommand",
                }
                name = CMD_NAMES.get(int(msg.command), f"cmd_{int(msg.command)}")
                self.command_ack.emit({
                    'command_type': name,
                    'success': msg.result == mav.MAV_RESULT_ACCEPTED,
                    'result_code': int(msg.result),
                })
                return

        except Exception as e:
            self.rx_decode_errors += 1
            if self.rx_decode_errors < 5 or self.rx_decode_errors % 100 == 0:
                self.log.emit(f"MAVLink: decode error ({type(msg).__name__}): {e}")

    def _handle_named_value_float(self, msg):
        try:
            name = msg.name
            if isinstance(name, bytes):
                name = name.decode('utf-8', errors='replace')
            name = name.rstrip('\x00').strip()
            val = float(msg.value)
        except Exception:
            return

        # Tracker telemetry
        if name in (NVF_TRK_MODE, NVF_TRK_STATE, NVF_TRK_CONF,
                    NVF_TRK_FPS, NVF_TRK_FRAME):
            self._trk_acc[name] = val
            self._maybe_emit_tracker()
            return

        # Controller telemetry
        if name in (NVF_CTL_ARMED, NVF_CTL_STATE, NVF_CTL_VX, NVF_CTL_VY,
                    NVF_CTL_VZ, NVF_CTL_YAWRATE, NVF_CTL_VMAG,
                    NVF_CTL_QZ, NVF_CTL_QY):
            self._ctl_acc[name] = val
            self._maybe_emit_controller()
            return

    def _maybe_emit_tracker(self):
        """Emit when full tracker bundle is in OR enough time has passed."""
        # We emit when we have at least mode + state (the must-haves) and
        # at least 30ms has passed since last emit. The bbox arrives via
        # STATUSTEXT and is patched in later.
        required = {NVF_TRK_MODE, NVF_TRK_STATE}
        if not required.issubset(self._trk_acc):
            return
        now = time.monotonic()
        if now - self._trk_last_emit < 0.030:
            return
        self._emit_tracker_now()

    def _emit_tracker_now(self):
        if not self._trk_acc:
            return
        mode_int = int(self._trk_acc.get(NVF_TRK_MODE, 0))
        state_int = int(self._trk_acc.get(NVF_TRK_STATE, 0))
        payload = {
            'mode':       INT_TO_MODE.get(mode_int, 'idle'),
            'state':      INT_TO_TRACKER_STATE.get(state_int, 'idle'),
            'confidence': self._trk_acc.get(NVF_TRK_CONF, 0.0),
            'fps':        self._trk_acc.get(NVF_TRK_FPS, 0.0),
            'frame_id':   int(self._trk_acc.get(NVF_TRK_FRAME, 0)),
            # bbox + track_id will be patched in by the STATUSTEXT handler
            # if a fresh BBOX: line arrived; otherwise emit without bbox
            'bbox_xyxy':  self._trk_acc.pop('_bbox', ()),
            'track_id':   self._trk_acc.pop('_track_id', -1),
        }
        self._trk_last_emit = time.monotonic()
        # Don't clear the float accumulators; they may continue updating.
        # We DO clear bbox so we don't re-emit a stale one.
        self.tracker_telemetry.emit(payload)

    def _maybe_emit_controller(self):
        required = {NVF_CTL_ARMED, NVF_CTL_STATE}
        if not required.issubset(self._ctl_acc):
            return
        now = time.monotonic()
        if now - self._ctl_last_emit < 0.030:
            return
        self._emit_controller_now()

    def _emit_controller_now(self):
        if not self._ctl_acc:
            return
        state_int = int(self._ctl_acc.get(NVF_CTL_STATE, 0))
        payload = {
            'kind':      'controller_status',
            'armed':     self._ctl_acc.get(NVF_CTL_ARMED, 0.0) > 0.5,
            'state':     INT_TO_CTRL_STATE.get(state_int, 'DISABLED'),
            'vx':        self._ctl_acc.get(NVF_CTL_VX, 0.0),
            'vy':        self._ctl_acc.get(NVF_CTL_VY, 0.0),
            'vz':        self._ctl_acc.get(NVF_CTL_VZ, 0.0),
            'yaw_rate':  self._ctl_acc.get(NVF_CTL_YAWRATE, 0.0),
            'vmag':      self._ctl_acc.get(NVF_CTL_VMAG, 0.0),
            'qz':        self._ctl_acc.get(NVF_CTL_QZ, 0.0),
            'qy':        self._ctl_acc.get(NVF_CTL_QY, 0.0),
        }
        self._ctl_last_emit = time.monotonic()
        # Reuse drone_telemetry signal so existing UI doesn't need new wiring
        self.drone_telemetry.emit(payload)

    def _flush_partial(self):
        """Periodic safety: if we have data older than 250ms, emit it anyway."""
        now = time.monotonic()
        if self._trk_acc and now - self._trk_last_emit > 0.25:
            self._emit_tracker_now()
        if self._ctl_acc and now - self._ctl_last_emit > 0.25:
            self._emit_controller_now()

    def _handle_statustext(self, msg):
        try:
            text = msg.text
            if isinstance(text, bytes):
                text = text.decode('utf-8', errors='replace')
            text = text.rstrip('\x00').strip()
        except Exception:
            return

        # BBOX: tracker bbox — patch into accumulator
        bbox_info = decode_bbox(text)
        if bbox_info is not None:
            self._trk_acc['_bbox']     = bbox_info['bbox_xyxy']
            self._trk_acc['_track_id'] = bbox_info['track_id']
            # Force-emit so UI sees the bbox immediately
            self._emit_tracker_now()
            return

        # TGTLOAD: target-loaded reply
        loaded = decode_target_loaded(text)
        if loaded is not None:
            self.target_loaded.emit(loaded)
            return

        # CTL: controller log
        ctl_log = decode_ctl_log(text)
        if ctl_log is not None:
            level = ctl_log['level']
            msg_text = ctl_log['msg']
            self.log.emit(f"[drone CTL/{level}] {msg_text}")
            return

        # Otherwise it's standard ArduPilot/Pixhawk text — surface as log
        # (ArduPilot sends things like "PreArm: GPS Glitch" — useful to see)
        if text:
            self.log.emit(f"[drone] {text}")

    def _check_heartbeat(self):
        """One-shot check: did we hear a drone heartbeat within 5s of open?"""
        if not self._running:
            return
        if self._last_heartbeat_from_drone == 0.0:
            self.log.emit(
                "MAVLink: no drone heartbeat yet — check baud, port, "
                "or that the Jetson drone_service is running."
            )
