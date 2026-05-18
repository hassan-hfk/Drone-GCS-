"""
GCS entry point.

Usage:
    python3 main.py                       # MAVLink transport (real drone)
    python3 main.py --fake                # FakeTransport (UI testing, no drone)
    python3 main.py --null                # NullTransport (no transport at all)
    python3 main.py --source video.mp4    # open a video on startup
    python3 main.py --source 0            # open a camera index on startup
    python3 main.py --mavlink-port udp:127.0.0.1:14550  # explicit port

Default transport is MAVLinkTransport. The connection panel still needs the
user to click Connect — main.py constructs the transport but doesn't open it.
"""
import sys
import argparse
from PyQt6.QtWidgets import QApplication

import config
from ui.main_window import MainWindow


def parse_args():
    p = argparse.ArgumentParser(description="Drone GCS")
    p.add_argument("--source", default=None,
                   help="Video file path or camera index to open at startup")
    p.add_argument("--fake", action="store_true",
                   help="Use FakeTransport (simulates a connected drone for UI testing)")
    p.add_argument("--null", action="store_true",
                   help="Use NullTransport (no transport, fully offline)")
    p.add_argument("--mavlink-port", default=None,
                   help="Pre-fill the connection panel port (e.g. udp:127.0.0.1:14550, "
                        "/dev/ttyUSB0)")
    return p.parse_args()


def main():
    args = parse_args()

    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setOrganizationName(config.APP_ORG)

    # Pick transport
    if args.fake:
        from transport.null_transport import FakeTransport
        transport = FakeTransport()
        print("Transport: FakeTransport (UI testing)")
    elif args.null:
        from transport.null_transport import NullTransport
        transport = NullTransport()
        print("Transport: NullTransport (no link)")
    else:
        from transport.mavlink_transport import MAVLinkTransport
        transport = MAVLinkTransport()
        print("Transport: MAVLink (use Connect button to open the link)")

    window = MainWindow(transport)

    # Optional: pre-fill the connection panel's port
    if args.mavlink_port:
        try:
            window.connection.set_port(args.mavlink_port)
        except AttributeError:
            pass    # connection panel might not have that method yet

    window.show()

    if args.source is not None:
        try:
            src = int(args.source)
        except ValueError:
            src = args.source
        window.video.open_source(src)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
