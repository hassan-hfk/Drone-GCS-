"""
Null transport — a placeholder that doesn't actually transport anything.

Used so the GCS UI works fully even when nothing is connected.
All send_*() methods just emit a log line so you can verify the wiring.

Replace with TCPTransport (sim drone) or MAVLinkTransport (real drone) later.
"""
from PyQt6.QtCore import pyqtSlot

from .transport_base import TransportBase


class NullTransport(TransportBase):
    def __init__(self, parent=None):
        super().__init__(parent)

    # --- lifecycle ---
    def open(self, **kwargs):
        # NullTransport never actually connects. We log the request so the
        # UI flow is verifiable.
        port = kwargs.get('port', '?')
        baud = kwargs.get('baud', '?')
        self.log.emit(
            f"NullTransport: open(port={port}, baud={baud}) — stub, "
            "stays disconnected. Replace with real transport for actual link."
        )
        self._is_connected = False

    def close(self):
        self._is_connected = False

    # --- sends ---
    def send_click(self, x_norm, y_norm, frame_id=0, force_generic=False):
        self.log.emit(
            f"NullTransport: would send CLICK norm=({x_norm:.3f},{y_norm:.3f}) "
            f"frame_id={frame_id} force_generic={force_generic}"
        )

    def send_reset(self):
        self.log.emit("NullTransport: would send RESET")

    def send_abort(self):
        self.log.emit("NullTransport: would send ABORT")

    def send_select_target(self, filename):
        self.log.emit(f"NullTransport: would send SELECT_TARGET filename={filename}")

    @staticmethod
    def list_available_ports():
        return []  # null has no ports


# ----------------------------------------------------------------------------
# Optional: a debug version that fakes replies, for UI testing without a drone
# ----------------------------------------------------------------------------
class FakeTransport(NullTransport):
    """
    Same as NullTransport but pretends to "connect" and emits fake replies
    so you can exercise success/error states in the UI without real hardware.

    Use only for UI debugging.
    """

    def open(self, **kwargs):
        port = kwargs.get('port', '?')
        baud = kwargs.get('baud', '?')
        self.log.emit(f"FakeTransport: pretending to connect to {port}@{baud}")
        self._is_connected = True
        self.connected.emit()

    def close(self):
        if self._is_connected:
            self._is_connected = False
            self.disconnected.emit()

    def send_select_target(self, filename):
        super().send_select_target(filename)
        # Pretend the drone replies after a short pause; for real testing we'd
        # use QTimer. Here we just emit synchronously.
        if filename.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp')):
            self.target_loaded.emit({
                'success': True,
                'filename': filename,
                'class_name': 'simulated_class',
                'error_msg': '',
            })
        else:
            self.target_loaded.emit({
                'success': False,
                'filename': filename,
                'class_name': '',
                'error_msg': 'Not an image file',
            })
