"""GCS configuration constants and defaults."""
from pathlib import Path
import sys

# --- Paths ---
GCS_ROOT = Path(__file__).resolve().parent
ASSETS_DIR = GCS_ROOT / "assets"
LOGS_DIR = GCS_ROOT / "logs"

# Auto-create logs dir on first run
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# --- Window ---
WINDOW_TITLE = "Drone GCS"
WINDOW_DEFAULT_W = 1600
WINDOW_DEFAULT_H = 900
VIDEO_PANEL_RATIO = 0.72  # 72% video, 28% telemetry

# --- Video ---
VIDEO_TARGET_FPS = 30
DEFAULT_VIDEO_SOURCE = ""

# --- Theme ---
DEFAULT_THEME = "dark"  # "dark" or "light"

# --- App identity (for QSettings persistence) ---
APP_ORG = "DroneGCS"
APP_NAME = "DroneGCS"

# --- Targets ---
# Path on the DRONE (Jetson/RPi) where target pictures live.
# GCS only sends filenames; drone resolves against this directory.
# Change this to match the path on your drone's onboard computer.
DEFAULT_TARGETS_DIR = "/home/pi/targets/"
MAX_RECENT_TARGETS = 10

# --- Connection defaults ---
DEFAULT_BAUD = 57600
BAUD_RATES = ["9600", "19200", "38400", "57600", "115200",
              "230400", "460800", "921600"]

# --- Platform helpers ---
IS_WINDOWS = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform.startswith("darwin")
