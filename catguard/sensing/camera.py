"""Frame source for the vision loop.

Three sources, same interface:
- ``picamera``: the IMX708 NoIR module through picamera2 (default on the Pi).
- ``video``:    a recorded file through OpenCV, looped; used for testing and demo backups.
- ``mock``:     synthetic frames with a moving blob; lets the whole stack run on a laptop.

``read()`` returns a BGR numpy array (what OpenCV expects) plus metadata with the sensor's
analogue gain when available. Node B has no light sensor, so high gain / low brightness is
how it knows the room is dark.
"""
import logging
import math
import time

import cv2
import numpy as np

log = logging.getLogger("catguard.camera")


class Camera:
    def __init__(self, resolution=(1280, 720), fps: int = 15, source: str = "picamera",
                 video_path: str | None = None):
        self.width, self.height = int(resolution[0]), int(resolution[1])
        self.fps = fps
        self.source = source
        self.video_path = video_path
        self._cam = None
        self._cap = None
        self._t0 = time.time()
        self._last = 0.0

    def start(self) -> None:
        if self.source == "picamera":
            from picamera2 import Picamera2  # apt: python3-picamera2
            self._cam = Picamera2()
            config = self._cam.create_video_configuration(
                main={"size": (self.width, self.height), "format": "RGB888"},  # stored as BGR bytes
                controls={"FrameRate": self.fps},
            )
            self._cam.configure(config)
            self._cam.start()
            try:
                from libcamera import controls
                self._cam.set_controls({"AfMode": controls.AfModeEnum.Continuous})
            except Exception as exc:  # autofocus is a nice-to-have
                log.warning("Continuous autofocus not set: %s", exc)
        elif self.source == "video":
            self._cap = cv2.VideoCapture(self.video_path)
            if not self._cap.isOpened():
                raise RuntimeError(f"Cannot open video {self.video_path}")
        elif self.source != "mock":
            raise ValueError(f"Unknown camera source {self.source}")
        log.info("Camera started (%s, %dx%d @ %d fps)", self.source, self.width, self.height, self.fps)

    def read(self) -> tuple[np.ndarray, dict]:
        if self.source == "picamera":
            request = self._cam.capture_request()
            try:
                frame = request.make_array("main")
                meta = request.get_metadata()
            finally:
                request.release()
            return frame, {"gain": meta.get("AnalogueGain"), "exposure_us": meta.get("ExposureTime")}

        self._pace()
        if self.source == "video":
            ok, frame = self._cap.read()
            if not ok:  # loop the clip
                self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self._cap.read()
            frame = cv2.resize(frame, (self.width, self.height))
            return frame, {"gain": None, "exposure_us": None}

        return self._mock_frame(), {"gain": 1.0, "exposure_us": 10000}

    def stop(self) -> None:
        if self._cam:
            self._cam.stop()
            self._cam.close()   # frees the camera so a later start() can open it again
            self._cam = None
        if self._cap:
            self._cap.release()

    # -- helpers -------------------------------------------------------------
    def _pace(self) -> None:
        wait = 1.0 / self.fps - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()

    def _mock_frame(self) -> np.ndarray:
        t = time.time() - self._t0
        frame = np.full((self.height, self.width, 3), 60, np.uint8)
        cx = int(self.width * (0.5 + 0.15 * math.sin(t / 6)))
        cy = int(self.height * 0.6)
        breath = 1 + 0.03 * math.sin(2 * math.pi * 0.4 * t)  # ~24 breaths/min
        cv2.ellipse(frame, (cx, cy), (int(160 * breath), int(90 * breath)), 0, 0, 360, (150, 150, 150), -1)
        cv2.putText(frame, "MOCK CAMERA", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (200, 200, 200), 2)
        return frame
