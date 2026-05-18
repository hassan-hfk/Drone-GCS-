"""
Abstract transport interface.

GCS code never imports a specific transport. It receives an instance via
dependency injection and just calls send_*() methods + connects to signals.

This means swapping NullTransport -> TCPTransport -> MAVLinkTransport later
requires zero UI code changes.
"""
from PyQt6.QtCore import QObject, pyqtSignal


class TransportBase(QObject):
    """
    Signals all transports must emit:
      connected             — link established
      disconnected          — link dropped (intentional or otherwise)
      error(str)            — transport-level error
      tracker_telemetry(dict) — tracker state from drone
      drone_telemetry(dict)   — flight controller state
      target_loaded(dict)     — reply to SelectTargetCommand
      command_ack(dict)       — generic ack of a sent command
      log(str)              — informational log line
    """
    connected = pyqtSignal()
    disconnected = pyqtSignal()
    error = pyqtSignal(str)
    tracker_telemetry = pyqtSignal(dict)
    drone_telemetry = pyqtSignal(dict)
    target_loaded = pyqtSignal(dict)
    command_ack = pyqtSignal(dict)
    log = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._is_connected = False

    # --- connection lifecycle ---
    def open(self, **kwargs):
        """Open the transport. kwargs are transport-specific (port, baud, host, etc.)."""
        raise NotImplementedError

    def close(self):
        raise NotImplementedError

    def is_connected(self) -> bool:
        return self._is_connected

    # --- outbound messages ---
    def send_click(self, x_norm: float, y_norm: float,
                   frame_id: int = 0, force_generic: bool = False):
        raise NotImplementedError

    def send_reset(self):
        raise NotImplementedError

    def send_abort(self):
        raise NotImplementedError

    def send_select_target(self, filename: str):
        raise NotImplementedError

    # --- discovery (transport-specific helper) ---
    @staticmethod
    def list_available_ports() -> list:
        """Return list of (device, label) tuples for the connection panel."""
        return []
