"""
Message protocol shared between GCS and drone.

These are the dataclasses that flow over whatever transport (TCP, MAVLink, etc).
GCS uses them as outbound commands and inbound telemetry.

Keep these fields lean — every byte costs latency on a 57600-baud telemetry radio.
"""
from dataclasses import dataclass, field
from enum import Enum


class Mode(str, Enum):
    IDLE = "idle"
    COCO = "coco"
    GENERIC = "generic"
    UPLOAD_PICTURE = "upload_picture"


class TrackerState(str, Enum):
    IDLE = "idle"
    TRACKING = "tracking"
    SUSPECT = "suspect"
    LOST = "lost"


# ============================================================================
# GCS -> drone (commands)
# ============================================================================

@dataclass
class ClickCommand:
    """User clicked on the live video. Drone decides COCO vs generic mode."""
    x_norm: float            # [0, 1] click x in source frame
    y_norm: float            # [0, 1] click y in source frame
    frame_id: int = 0        # paired display frame; 0 if unsynced
    force_generic: bool = False
    timestamp: float = 0.0   # GCS-side monotonic time when click occurred


@dataclass
class ResetCommand:
    """Cancel current tracker. Drone returns to idle, hovers."""
    timestamp: float = 0.0


@dataclass
class AbortCommand:
    """Stop autonomous behavior immediately. Drone hands control back to RC pilot."""
    timestamp: float = 0.0


@dataclass
class SelectTargetCommand:
    """Switch to upload-picture mode using a file already on Jetson disk."""
    filename: str           # filename only, no path
    timestamp: float = 0.0


# ============================================================================
# drone -> GCS (telemetry / replies)
# ============================================================================

@dataclass
class TrackerTelemetry:
    """Periodic update on tracker state. Sent at ~5-10 Hz."""
    mode: Mode = Mode.IDLE
    state: TrackerState = TrackerState.IDLE
    bbox_xyxy: tuple = field(default_factory=tuple)  # source-frame coords
    track_id: int = -1
    confidence: float = 0.0
    components: dict = field(default_factory=dict)
    fps: float = 0.0
    frame_id: int = 0


@dataclass
class DroneTelemetry:
    """Periodic flight controller state. Sent at ~5 Hz."""
    armed: bool = False
    flight_mode: str = ""
    altitude_m: float = 0.0
    battery_voltage: float = 0.0
    battery_pct: float = 0.0
    lat: float = 0.0
    lon: float = 0.0
    yaw_deg: float = 0.0
    pitch_deg: float = 0.0
    roll_deg: float = 0.0
    gps_fix: int = 0
    sat_count: int = 0


@dataclass
class TargetLoadedReply:
    """Result of SelectTargetCommand."""
    success: bool
    filename: str
    class_name: str = ""    # e.g. "car", "person"
    error_msg: str = ""
    timestamp: float = 0.0


@dataclass
class CommandAck:
    """Generic ack so GCS knows the drone received a command."""
    command_type: str       # name of the command class, e.g. "ClickCommand"
    success: bool
    message: str = ""
    timestamp: float = 0.0
