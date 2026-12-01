# Drone GCS

> The operator's ground control station for a vision-tracking drone.

Ground Control Station for the drone tracking system. Cross-platform PyQt6 application.

<p align="center">
  <img src="docs/gcs_screenshot.jpg" width="900" alt="Drone GCS playing recorded on-board footage"/>
  <br/><i>The GCS playing recorded on-board drone footage. The right panel shows link, tracker, drone and target-picture controls; telemetry fields fill in once a drone is connected.</i>
</p>

**Contents:** [At a glance](#at-a-glance) · [Technical overview](#technical-overview) · [In depth](#in-depth) · [Getting started](#getting-started)

---

## At a glance

**What it is.** A cross-platform desktop ground control station. It shows the drone's live video, lets the operator click a target or upload a target photo, talks to the drone over MAVLink, and records video and telemetry for review.

**Why it matters.** The on-board tracker needs a human in the loop to choose targets and supervise. This is that interface, designed for field use with a telemetry radio and a video capture card.

**Highlights**

- Click-to-track and upload-picture target modes
- MAVLink over serial telemetry radio or UDP for SITL
- Live tracker, flight-controller and autonomous-controller state panels
- Video + telemetry recording, event log, fake and null transports for testing without hardware

**Stack:** Python, PyQt6, pymavlink, OpenCV, pyserial

---

## Technical overview

### Architecture

```mermaid
flowchart LR
    subgraph Drone
        JET[Jetson tracker<br/>click / photo modes] --> FC[Pixhawk]
        JET --> VTX[Video out]
    end
    subgraph GCS[Ground Control Station - PyQt6]
        VID[Video panel<br/>capture card or file] --> CLICK[Click-to-track]
        TEL[Telemetry panels<br/>tracker / FC / controller]
        TGT[Target picture upload]
        REC[Recorder<br/>video + telemetry]
    end
    VTX -->|analog / capture card| VID
    CLICK -->|MAVLink| RADIO((Telemetry radio<br/>or UDP for SITL))
    TGT -->|MAVLink| RADIO
    RADIO <--> FC
    RADIO --> TEL
```

### What It Does

- Displays live video from the drone (capture card or video file for testing)
- Captures clicks on the video for click-and-track mode
- Connects to the drone over **MAVLink** (serial via telemetry radio, or
  UDP for SITL)
- Receives and displays drone telemetry: tracker state, flight controller
  state, autonomous controller state
- Lets the operator pre-load target pictures for upload-picture mode
- Lets the operator **arm/disarm the autonomous IBVS+PNG controller**
- **Records** video + telemetry to disk for post-flight review
- Logs all events with timestamps

### What It Does NOT Do (Yet)

- **Hardware integration not yet tested.** The MAVLink code is verified by
  unit test + loopback, but connection to a real Pixhawk + telemetry radio
  needs day-of-flight verification.
- **No frame ID overlay decoding on click.** The drone stamps frame IDs into
  the video (when `--enable-frame-id` is set on the drone side), but the
  GCS doesn't yet read them to pair clicks. Decoder lives in
  `drone/recording/frame_id_overlay.py` — when ready, copy it to
  `gcs/recording/` and hook it into `_on_video_click`.

### Layout

```
+---------------------------------------------------------------+
| Toolbar: Open Video | Open Camera | Pause | Theme             |
+-----------------------------+---------------------------------+
|                             |  Connection                     |
|                             |   Port / Baud / Connect         |
|                             +---------------------------------+
|                             |  Tracker telemetry              |
|                             |  Drone telemetry                |
|       Video                 +---------------------------------+
|       (with click           |  Target Picture                 |
|        capture)             |   Filename + Recents + Load     |
|                             +---------------------------------+
|                             |  Operations:                    |
|                             |    Reset Track                  |
|                             |    Arm Controller (toggle)      |
|                             |    Controller status            |
|                             |    Record (toggle)              |
|                             |    ABORT                        |
|                             +---------------------------------+
|                             |  Event Log                      |
+-----------------------------+---------------------------------+
| Status: source | mouse coords | FPS | link status             |
+---------------------------------------------------------------+
```

### Project Structure

```
gcs/
├── main.py                  # entry point (MAVLink transport by default)
├── config.py                # constants and defaults
├── requirements.txt
├── README.md
├── ui/
│   ├── main_window.py       # window assembly, signal wiring, controller routing
│   ├── video_widget.py      # video display + click capture + frame_displayed signal
│   ├── connection_panel.py  # port + baud selection
│   ├── telemetry_panel.py   # tracker + drone state display
│   ├── target_picture_panel.py  # pre-loaded target selection
│   ├── control_panel.py     # reset / arm controller / record / abort
│   ├── log_panel.py         # event log
│   └── theme.py             # dark/light stylesheets
├── transport/
│   ├── transport_base.py    # abstract transport interface
│   ├── null_transport.py    # placeholder + FakeTransport for UI testing
│   ├── mavlink_transport.py # real MAVLink transport (TransportBase subclass)
│   └── mavlink_dialect.py   # shared with drone-side (must stay identical)
├── recording/
│   └── recorder.py          # GCS-side flight recorder (video + telemetry JSONL)
└── messages/
    └── protocol.py          # message dataclasses (commands + telemetry)
```

The dialect file in `transport/mavlink_dialect.py` must remain byte-identical
to its sibling on the drone side. Both ends import from this single source
of truth for command IDs, NVF names, and STATUSTEXT prefixes.

---

## In depth

### Keyboard Shortcuts

- `Space` — pause/resume video
- `Ctrl+O` — open video file
- `Click` — send click command
- `Ctrl+Click` — send click forcing generic mode

### Configuration

Edit `config.py` to change:
- Default targets directory (path on drone's onboard computer)
- Default theme
- Window dimensions
- Default baud rate / available baud rates
- Logs directory

### Settings Persistence

These are remembered across runs (stored via QSettings):
- Theme choice (dark/light)
- Recent target filenames
- Last directory used for "Open Video"

Settings location depends on OS:
- **Linux**: `~/.config/DroneGCS/DroneGCS.conf`
- **Windows**: Registry under `HKEY_CURRENT_USER\Software\DroneGCS\DroneGCS`
- **macOS**: `~/Library/Preferences/com.DroneGCS.DroneGCS.plist`

### Cross-Platform Notes

- All paths use `pathlib.Path`
- No Linux-specific Qt features
- pyserial works on Windows/macOS/Linux for COM/serial enumeration
- Fonts use Qt defaults
- Should run on Python 3.9+ with PyQt6 6.6+

Tested on:
- [ ] Linux (Ubuntu 22.04+)
- [ ] Windows 10/11
- [ ] macOS

### Troubleshooting

**"No serial ports detected"** — Either no devices are plugged in or `pyserial`
isn't installed. Try `pip install pyserial`.

**Video won't open** — Check codec support. OpenCV can be picky on Linux without
`opencv-contrib-python`. Try a different video file or install `ffmpeg` system-wide.

**Click coordinates seem wrong** — They shouldn't be; the letterbox math accounts
for window resize. If you see issues, check the status bar's "Mouse" coords against
where you click — they should match the source frame coordinates exactly.

**Theme switching does nothing** — Check that `QSettings` is writable. On read-only
filesystems (containers, etc.), settings won't persist but theme should still apply
in-session.

---

## Getting started

### Install

Requires Python 3.9+.

```bash
pip install -r requirements.txt
```

### Run

```bash
python3 main.py
```

Default transport is **MAVLink** — you'll need to click Connect after
choosing a port/baud in the connection panel.

Optional flags:

```bash
# Auto-open a video file at startup
python3 main.py --source path/to/video.mp4

# Auto-open a camera (camera index)
python3 main.py --source 0

# Use a fake transport that simulates a "connected" drone for UI testing
# (clicks generate fake replies, target loads pretend to succeed/fail)
python3 main.py --fake

# Use NullTransport (no link at all, completely offline)
python3 main.py --null

# Pre-fill the connection panel port (handy for SITL)
python3 main.py --mavlink-port udp:127.0.0.1:14550
```

#### Connecting to a real drone
- Plug the GCS-side telemetry radio into USB
- In the connection panel, pick the port (often `/dev/ttyUSB0` on Linux,
  `COMx` on Windows) and baud rate (`57600` for 57600-baud radios)
- Click **Connect**. Within 5 seconds you should see "Transport connected"
  in the log and the link indicator goes green

#### Connecting to SITL
- Run ArduPilot SITL with output forwarded to `udp:127.0.0.1:14550`
- In the connection panel pick `udp:127.0.0.1:14550 (SITL)` from the
  port dropdown
- Click Connect

### How To Use

1. **Open a video source** — toolbar → "Open Video…" or "Open Camera 0"
   (or wait for the capture-card video to come up if you have a real link)
2. **Connect** — pick a serial port and baud rate, click Connect
3. **Click in the video** — sends a CLICK command. Tracker should lock.
4. **Ctrl+Click** — forces generic mode (skips COCO detection)
5. **Load a target picture** — type filename (e.g. `red_car.jpg`) and click Load.
   Drone reads the file from the targets directory configured in `config.py`.
6. **Reset Track** — cancels current track
7. **Arm Controller** — enables the autonomous IBVS+PNG controller. The
   controller will only engage when (a) tracker is in TRACKING state AND
   (b) ArduPilot is in GUIDED mode. Otherwise stays in STANDBY.
8. **Record** — toggles disk recording on the GCS side (independent of
   any drone-side recording)
9. **ABORT** — emergency stop. Also disarms the controller. Drone falls
   back to whatever ArduPilot does on GUIDED-stream-loss (usually LOITER).
