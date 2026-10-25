"""Resting vs. active from motion inside the cat's box.

This is a transparent heuristic baseline that runs until the trained rest classifier
(rest_classifier.py) replaces it. Every frame, the cat crop is resized to a fixed size and
compared with the previous crop; the mean absolute difference is the motion energy. Low energy
held over the window means "resting". The trained model will also separate grooming and
twitching, which this heuristic cannot.
"""
import time
from collections import deque

import cv2
import numpy as np

CROP = (64, 64)


class ActivityMeter:
    def __init__(self, window_s: float = 8.0, rest_threshold: float = 3.0, absent_grace_s: float = 5.0):
        self.window_s = window_s
        self.rest_threshold = rest_threshold
        self.absent_grace_s = absent_grace_s
        self._energy: deque = deque()
        self._prev = None
        self._last_seen = 0.0
        self._resting_since: float | None = None

    def update(self, frame_bgr: np.ndarray, box, ts: float | None = None) -> dict:
        ts = ts or time.time()
        if box is None:
            self._prev = None
            if ts - self._last_seen > self.absent_grace_s:
                self._energy.clear()
                self._resting_since = None
                return {"activity": "absent", "motion": None, "resting_for_s": 0}
            return self._summary(ts)

        self._last_seen = ts
        x, y, w, h = box
        H, W = frame_bgr.shape[:2]
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(W, x + w), min(H, y + h)
        if x1 - x0 < 8 or y1 - y0 < 8:
            return self._summary(ts)

        crop = cv2.cvtColor(frame_bgr[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        crop = cv2.GaussianBlur(cv2.resize(crop, CROP), (5, 5), 0).astype(np.float32)
        if self._prev is not None:
            self._energy.append((ts, float(np.mean(np.abs(crop - self._prev)))))
        self._prev = crop
        while self._energy and ts - self._energy[0][0] > self.window_s:
            self._energy.popleft()
        return self._summary(ts)

    def _summary(self, ts: float) -> dict:
        if len(self._energy) < 5:
            return {"activity": "unknown", "motion": None, "resting_for_s": 0}
        motion = float(np.mean([e for _, e in self._energy]))
        if motion < self.rest_threshold:
            if self._resting_since is None:
                self._resting_since = ts
            return {"activity": "resting", "motion": round(motion, 2),
                    "resting_for_s": round(ts - self._resting_since)}
        self._resting_since = None
        return {"activity": "active", "motion": round(motion, 2), "resting_for_s": 0}
