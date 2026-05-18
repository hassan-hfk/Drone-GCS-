"""
Shared MAVLink dialect for drone <-> GCS communication.

Design philosophy: use STANDARD MAVLink primitives, no custom dialect XML.
This way:
  - Any MAVLink tool (Mission Planner, QGroundControl, mavlogdump) can see
    our traffic and decode at least the standard parts
  - We don't have to regenerate pymavlink or maintain a custom .xml
  - The drone's MAVLink stream is one unified flow that ArduPilot ignores
    where appropriate and forwards otherwise

Our custom messages map to standard MAVLink as follows:

COMMANDS (GCS -> drone), all via COMMAND_LONG:
  CLICK            -> MAV_CMD_USER_1 (31010), p1=x_norm, p2=y_norm,
                                              p3=frame_id, p4=force_generic
  RESET            -> MAV_CMD_USER_2 (31011)
  ABORT            -> MAV_CMD_USER_3 (31012)
  SELECT_TARGET    -> MAV_CMD_USER_4 (31013) + STATUSTEXT "TGT:<filename>"
                      (filename can't fit in COMMAND_LONG's 7 floats, so we
                      pair the command with a STATUSTEXT)
  CONTROLLER_ARM   -> MAV_CMD_USER_5 (31014), p1=1.0 to arm, 0.0 to disarm
                      (CRITICAL for safety: controller never sends velocity
                      commands unless explicitly armed by operator)

TELEMETRY (drone -> GCS):
  TrackerTelemetry -> 5x NAMED_VALUE_FLOAT, names "trk_mode", "trk_state",
                      "trk_conf", "trk_fps", "trk_frame"
                      + STATUSTEXT "BBOX:<x1>,<y1>,<x2>,<y2>,<id>" (when valid)
  DroneTelemetry   -> native ArduPilot ATTITUDE + GLOBAL_POSITION_INT +
                      BATTERY_STATUS messages (already sent by FC, we just
                      pass them through unchanged)
  TargetLoaded     -> STATUSTEXT "TGTLOAD:<filename>|<class>|<ok>|<err>"
  CommandAck       -> COMMAND_ACK (standard MAVLink reply)
  ControllerStatus -> NAMED_VALUE_FLOAT names "ctl_armed", "ctl_state",
                      "ctl_vx", "ctl_vy", "ctl_vz", "ctl_yawrate"

CONTROLLER OUTPUT (drone -> FC):
  SET_POSITION_TARGET_LOCAL_NED with MAV_FRAME_BODY_NED, velocity bits enabled
  (this is what ArduPilot reads to fly in GUIDED mode)

All numeric encodings keep payloads under 50 bytes so a single 57600-baud
telemetry link can carry full bandwidth without fragmentation.
"""
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Optional, Tuple, Any


# ============================================================================
# Command IDs (MAV_CMD_USER range starts at 31010)
# ============================================================================
class CustomCmd(IntEnum):
    CLICK          = 31010   # MAV_CMD_USER_1
    RESET          = 31011   # MAV_CMD_USER_2
    ABORT          = 31012   # MAV_CMD_USER_3
    SELECT_TARGET  = 31013   # MAV_CMD_USER_4
    CONTROLLER_ARM = 31014   # MAV_CMD_USER_5


# ============================================================================
# STATUSTEXT prefixes (for messages that need >7 floats of payload)
# ============================================================================
STATUSTEXT_PREFIX_TARGET_FILENAME = "TGT:"      # GCS->drone: target filename
STATUSTEXT_PREFIX_TARGET_LOADED   = "TGTLOAD:"  # drone->GCS: load result
STATUSTEXT_PREFIX_BBOX            = "BBOX:"     # drone->GCS: tracker bbox
STATUSTEXT_PREFIX_CTL_LOG         = "CTL:"      # drone->GCS: controller log


# ============================================================================
# NAMED_VALUE_FLOAT names — limited to 10 ASCII chars by MAVLink spec
# ============================================================================
# Tracker telemetry stream
NVF_TRK_MODE  = "trk_mode"   # Mode enum value as float
NVF_TRK_STATE = "trk_state"  # TrackerState enum value as float
NVF_TRK_CONF  = "trk_conf"   # confidence [0..1]
NVF_TRK_FPS   = "trk_fps"
NVF_TRK_FRAME = "trk_frame"  # frame id (monotonic)

# Controller telemetry stream
NVF_CTL_ARMED   = "ctl_armed"  # 1.0 armed, 0.0 disarmed
NVF_CTL_STATE   = "ctl_state"  # CtrlState enum value
NVF_CTL_VX      = "ctl_vx"
NVF_CTL_VY      = "ctl_vy"
NVF_CTL_VZ      = "ctl_vz"
NVF_CTL_YAWRATE = "ctl_yaw"
NVF_CTL_VMAG    = "ctl_vmag"
NVF_CTL_QZ      = "ctl_qz"
NVF_CTL_QY      = "ctl_qy"


# ============================================================================
# Enum mappings (we send these as float values via NAMED_VALUE_FLOAT)
# ============================================================================
MODE_TO_INT = {
    "idle": 0,
    "coco": 1,
    "generic": 2,
    "upload_picture": 3,
}
INT_TO_MODE = {v: k for k, v in MODE_TO_INT.items()}

TRACKER_STATE_TO_INT = {
    "idle": 0,
    "searching": 1,
    "tracking": 2,
    "suspect": 3,
    "lost": 4,
}
INT_TO_TRACKER_STATE = {v: k for k, v in TRACKER_STATE_TO_INT.items()}

# Controller mission state (mirrors engineer's STATES)
CTRL_STATE_TO_INT = {
    "DISABLED":  0,
    "STANDBY":   1,    # armed but waiting for tracking lock
    "ENGAGED":   2,    # PNG actively running
    "ABORTED":   3,
    "DONE":      4,
}
INT_TO_CTRL_STATE = {v: k for k, v in CTRL_STATE_TO_INT.items()}


# ============================================================================
# Helpers for encoding/decoding STATUSTEXT payloads
# ============================================================================
STATUSTEXT_MAX_TEXT = 50   # MAVLink v2 STATUSTEXT.text is char[50]


def encode_target_filename(filename: str) -> str:
    """Encode a target filename for STATUSTEXT. Filename truncated if too long."""
    payload = f"{STATUSTEXT_PREFIX_TARGET_FILENAME}{filename}"
    return payload[:STATUSTEXT_MAX_TEXT]


def decode_target_filename(text: str) -> Optional[str]:
    """Returns filename if text is a target-filename STATUSTEXT, else None."""
    if text.startswith(STATUSTEXT_PREFIX_TARGET_FILENAME):
        return text[len(STATUSTEXT_PREFIX_TARGET_FILENAME):].rstrip('\x00').strip()
    return None


def encode_target_loaded(filename: str, class_name: str,
                         success: bool, error_msg: str = "") -> str:
    """Encode a target-loaded reply into one STATUSTEXT."""
    ok = "1" if success else "0"
    # Truncate filename if needed to fit under 50 chars total
    overhead = len(STATUSTEXT_PREFIX_TARGET_LOADED) + len(class_name) + len(ok) + len(error_msg) + 3
    max_fn = max(1, STATUSTEXT_MAX_TEXT - overhead)
    fn = filename[:max_fn]
    payload = f"{STATUSTEXT_PREFIX_TARGET_LOADED}{fn}|{class_name}|{ok}|{error_msg}"
    return payload[:STATUSTEXT_MAX_TEXT]


def decode_target_loaded(text: str) -> Optional[dict]:
    """Returns dict if text is a target-loaded STATUSTEXT, else None."""
    if not text.startswith(STATUSTEXT_PREFIX_TARGET_LOADED):
        return None
    body = text[len(STATUSTEXT_PREFIX_TARGET_LOADED):].rstrip('\x00').strip()
    parts = body.split("|")
    # Pad to 4 fields in case some are missing (e.g. empty error msg)
    while len(parts) < 4:
        parts.append("")
    filename, class_name, ok_str, error_msg = parts[:4]
    return {
        'filename':   filename,
        'class_name': class_name,
        'success':    ok_str == "1",
        'error_msg':  error_msg,
    }


def encode_bbox(bbox_xyxy: Tuple[int, int, int, int], track_id: int) -> str:
    """Encode a bbox into one STATUSTEXT. Integer coords keep it compact."""
    x1, y1, x2, y2 = bbox_xyxy
    payload = f"{STATUSTEXT_PREFIX_BBOX}{int(x1)},{int(y1)},{int(x2)},{int(y2)},{int(track_id)}"
    return payload[:STATUSTEXT_MAX_TEXT]


def decode_bbox(text: str) -> Optional[dict]:
    """Returns {'bbox_xyxy': (x1,y1,x2,y2), 'track_id': int} or None."""
    if not text.startswith(STATUSTEXT_PREFIX_BBOX):
        return None
    body = text[len(STATUSTEXT_PREFIX_BBOX):].rstrip('\x00').strip()
    try:
        parts = body.split(",")
        if len(parts) < 5:
            return None
        x1, y1, x2, y2, tid = (int(p) for p in parts[:5])
        return {'bbox_xyxy': (x1, y1, x2, y2), 'track_id': tid}
    except (ValueError, TypeError):
        return None


def encode_ctl_log(level: str, msg: str) -> str:
    """Encode a controller log line. level is single-char: I/W/E."""
    lc = (level[:1] or "I").upper()
    payload = f"{STATUSTEXT_PREFIX_CTL_LOG}{lc}:{msg}"
    return payload[:STATUSTEXT_MAX_TEXT]


def decode_ctl_log(text: str) -> Optional[dict]:
    """Returns {'level': str, 'msg': str} or None."""
    if not text.startswith(STATUSTEXT_PREFIX_CTL_LOG):
        return None
    body = text[len(STATUSTEXT_PREFIX_CTL_LOG):].rstrip('\x00').strip()
    if len(body) >= 2 and body[1] == ":":
        return {'level': body[0], 'msg': body[2:]}
    return {'level': 'I', 'msg': body}


# ============================================================================
# Defaults
# ============================================================================
# Our system ID range. ArduPilot is usually system 1, GCS often 255.
# We pick 200 for the drone-side companion computer (us) and 255 for GCS.
DEFAULT_DRONE_SYSTEM_ID    = 200
DEFAULT_DRONE_COMPONENT_ID = 191    # MAV_COMP_ID_ONBOARD_COMPUTER1 area
DEFAULT_GCS_SYSTEM_ID      = 255
DEFAULT_GCS_COMPONENT_ID   = 190    # MAV_COMP_ID_MISSIONPLANNER area

# ArduPilot is the autopilot the drone talks to. Default IDs:
ARDUPILOT_SYSTEM_ID    = 1
ARDUPILOT_COMPONENT_ID = 1
