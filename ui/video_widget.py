"""
Video display widget with letterboxing and click capture.

Architecture:
  - VideoSource (QThread): reads frames from a file or camera in a worker thread,
    so the UI stays responsive.
  - VideoWidget (QWidget): receives frames, renders with letterbox preserving
    aspect ratio, captures clicks and translates them to source-frame coords.

The letterbox math is the same in both directions (render and click), so click
coordinates map exactly to frame coordinates regardless of window size.
"""
import time
from typing import Optional

import cv2
import numpy as np
from PyQt6.QtCore import (Qt, QThread, pyqtSignal, QSize, QPoint)
from PyQt6.QtGui import (QImage, QPixmap, QPainter, QMouseEvent, QResizeEvent,
                          QFont)
from PyQt6.QtWidgets import QWidget, QSizePolicy


class VideoSource(QThread):
    """
    Reads frames from a video file or camera index.
    Emits frame_ready(np.ndarray, timestamp) for each frame.

    Video files are paced to the file's native FPS (capped at target_fps).
    Cameras are NOT paced — they emit frames as fast as the camera produces them.
    """
    frame_ready = pyqtSignal(np.ndarray, float)
    error = pyqtSignal(str)
    finished_source = pyqtSignal()

    def __init__(self, source, target_fps=30, parent=None):
        super().__init__(parent)
        self.source = source
        self.target_fps = target_fps
        self._running = False

    def run(self):
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            self.error.emit(f"Cannot open source: {self.source}")
            return

        self._running = True
        is_file = isinstance(self.source, str)

        # Use video's native FPS if available, capped to target_fps
        native_fps = cap.get(cv2.CAP_PROP_FPS) if is_file else 0
        effective_fps = (min(self.target_fps, native_fps)
                         if native_fps > 0 else self.target_fps)
        frame_interval = 1.0 / max(effective_fps, 1.0)

        last_emit = time.monotonic()
        while self._running:
            ret, frame = cap.read()
            if not ret:
                self.finished_source.emit()
                break

            now = time.monotonic()
            # Pace files; cameras self-pace
            if is_file:
                elapsed = now - last_emit
                if elapsed < frame_interval:
                    time.sleep(frame_interval - elapsed)
                    now = time.monotonic()

            self.frame_ready.emit(frame, now)
            last_emit = now

        cap.release()

    def stop(self):
        self._running = False
        self.wait(2000)


class VideoWidget(QWidget):
    """
    Displays video frames with letterboxing.

    Signals:
      click_received(int x, int y, bool ctrl_held)  - in source frame coords
      hover_position(int x, int y)                  - in source frame coords
      fps_update(float fps)                         - rolling 1-second FPS
      source_error(str message)                     - source open/read failure
      source_ended()                                - file finished playing
    """
    click_received = pyqtSignal(int, int, bool)
    hover_position = pyqtSignal(int, int)
    fps_update = pyqtSignal(float)
    source_error = pyqtSignal(str)
    source_ended = pyqtSignal()
    # Emitted whenever a new frame is rendered. Listeners (e.g. recorder)
    # can subscribe without modifying the frame pipeline.
    frame_displayed = pyqtSignal(np.ndarray, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)

        self._current_frame: Optional[np.ndarray] = None
        self._current_pixmap: Optional[QPixmap] = None
        self._scale: float = 1.0
        self._pad_x: int = 0
        self._pad_y: int = 0
        self._scaled_w: int = 0
        self._scaled_h: int = 0

        self._fps_window = []
        self._paused = False

        # Visual overlay state (drawn on top of video) ---
        # Tracker bbox: (x1, y1, x2, y2, color, label, sublabel)
        self._tracker_overlay = None

        self._source_thread: Optional[VideoSource] = None

    # ------------------------------------------------------------- API
    def open_source(self, source, target_fps=30):
        """source: filepath (str) or camera index (int)."""
        self.close_source()
        self._source_thread = VideoSource(source, target_fps=target_fps,
                                           parent=self)
        self._source_thread.frame_ready.connect(self._on_frame)
        self._source_thread.error.connect(self.source_error.emit)
        self._source_thread.finished_source.connect(self.source_ended.emit)
        self._source_thread.start()

    def close_source(self):
        if self._source_thread is not None:
            self._source_thread.stop()
            self._source_thread = None
        self._current_frame = None
        self._current_pixmap = None
        self._tracker_overlay = None
        self.update()

    def set_paused(self, paused: bool):
        self._paused = paused

    def is_paused(self) -> bool:
        return self._paused

    def has_source(self) -> bool:
        return (self._source_thread is not None
                and self._source_thread.isRunning())

    def current_frame(self) -> Optional[np.ndarray]:
        return self._current_frame

    def set_tracker_overlay(self, bbox_xyxy, color, label="", sublabel=""):
        """Show a colored bbox on top of video (e.g., active tracker output)."""
        if bbox_xyxy is None:
            self._tracker_overlay = None
        else:
            x1, y1, x2, y2 = bbox_xyxy
            self._tracker_overlay = (int(x1), int(y1), int(x2), int(y2),
                                      color, label, sublabel)
        self.update()

    def clear_tracker_overlay(self):
        self._tracker_overlay = None
        self.update()

    # ------------------------------------------------------------- internal
    def _on_frame(self, frame: np.ndarray, ts: float):
        if self._paused:
            return
        self._current_frame = frame
        self._update_pixmap()
        self._update_fps(ts)
        self.update()
        # Notify listeners (e.g. recorder) that a fresh frame arrived
        self.frame_displayed.emit(frame, ts)

    def _update_pixmap(self):
        if self._current_frame is None:
            return
        h, w = self._current_frame.shape[:2]
        rgb = cv2.cvtColor(self._current_frame, cv2.COLOR_BGR2RGB)
        rgb = np.ascontiguousarray(rgb)
        img = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888)
        # Copy detaches Qt from the numpy buffer
        self._current_pixmap = QPixmap.fromImage(img.copy())

    def _update_fps(self, ts: float):
        self._fps_window.append(ts)
        cutoff = ts - 1.0
        while self._fps_window and self._fps_window[0] < cutoff:
            self._fps_window.pop(0)
        if len(self._fps_window) >= 2:
            span = self._fps_window[-1] - self._fps_window[0]
            fps = (len(self._fps_window) - 1) / max(span, 1e-6)
            self.fps_update.emit(fps)

    # ------------------------------------------------------------- paint
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)

        if self._current_pixmap is None:
            painter.setPen(Qt.GlobalColor.gray)
            font = QFont()
            font.setPointSize(11)
            painter.setFont(font)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                             "No video source\n\nUse File menu or toolbar to open one")
            return

        # Compute letterbox geometry
        widget_w = self.width()
        widget_h = self.height()
        pix_w = self._current_pixmap.width()
        pix_h = self._current_pixmap.height()
        if pix_w == 0 or pix_h == 0:
            return

        self._scale = min(widget_w / pix_w, widget_h / pix_h)
        self._scaled_w = int(pix_w * self._scale)
        self._scaled_h = int(pix_h * self._scale)
        self._pad_x = (widget_w - self._scaled_w) // 2
        self._pad_y = (widget_h - self._scaled_h) // 2

        target_rect = self._current_pixmap.rect()
        target_rect.setSize(QSize(self._scaled_w, self._scaled_h))
        target_rect.moveTopLeft(QPoint(self._pad_x, self._pad_y))
        painter.drawPixmap(target_rect, self._current_pixmap,
                           self._current_pixmap.rect())

        # Tracker overlay
        if self._tracker_overlay is not None:
            x1, y1, x2, y2, color, label, sublabel = self._tracker_overlay
            # Translate from frame coords to widget coords
            wx1 = self._pad_x + int(x1 * self._scale)
            wy1 = self._pad_y + int(y1 * self._scale)
            wx2 = self._pad_x + int(x2 * self._scale)
            wy2 = self._pad_y + int(y2 * self._scale)
            pen = painter.pen()
            pen.setWidth(3)
            from PyQt6.QtGui import QColor
            r, g, b = color
            pen.setColor(QColor(r, g, b))
            painter.setPen(pen)
            painter.drawRect(wx1, wy1, wx2 - wx1, wy2 - wy1)
            if label:
                font = QFont()
                font.setBold(True)
                font.setPointSize(10)
                painter.setFont(font)
                painter.drawText(wx1 + 4, max(wy1 - 4, 14), label)
            if sublabel:
                font = QFont()
                font.setPointSize(8)
                painter.setFont(font)
                painter.drawText(wx1 + 4, wy2 + 14, sublabel)

    # ------------------------------------------------------------- input
    def _display_to_frame(self, x: int, y: int):
        """Convert display coords -> source-frame coords. None if outside image."""
        if self._current_pixmap is None or self._scale <= 0:
            return None
        if not (self._pad_x <= x < self._pad_x + self._scaled_w and
                self._pad_y <= y < self._pad_y + self._scaled_h):
            return None
        fx = int((x - self._pad_x) / self._scale)
        fy = int((y - self._pad_y) / self._scale)
        h, w = self._current_frame.shape[:2]
        fx = max(0, min(fx, w - 1))
        fy = max(0, min(fy, h - 1))
        return (fx, fy)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        result = self._display_to_frame(int(event.position().x()),
                                         int(event.position().y()))
        if result is None:
            return
        ctrl_held = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        self.click_received.emit(result[0], result[1], ctrl_held)

    def mouseMoveEvent(self, event: QMouseEvent):
        result = self._display_to_frame(int(event.position().x()),
                                         int(event.position().y()))
        if result is None:
            return
        self.hover_position.emit(result[0], result[1])

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self.update()

    def closeEvent(self, event):
        self.close_source()
        super().closeEvent(event)
