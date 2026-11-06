"""Breathing rate of a resting cat from video, without touching it.

How it works:
1. While the cat rests, crop its box (held fixed while the box is stable) and downscale to a
   small gray image.
2. Dense optical flow (Farneback) between consecutive crops. Average the flow over a grid of
   cells, so each cell gives a vertical and a horizontal velocity per frame. Breathing shows
   up as a slow, regular back-and-forth in some of these cells (the flank and chest).
3. Over a sliding window (default 20 s): integrate velocity into displacement, remove slow
   drift, keep only 0.2-1.5 Hz (12-90 breaths/min), and take the first principal component,
   which is the strongest shared rhythm across cells.
4. The spectral peak of that component is the breathing frequency. Quality is the peak power
   over the median power in the band; low-quality windows report no value.

Any larger movement (head turn, grooming, a person in the frame) resets the window, so the
rate is only reported from quiet stretches. This is signal processing on top of the detector;
it does not need training data.
"""
from collections import deque

import cv2
import numpy as np

from catguard.perception.activity import iou


class BreathingEstimator:
    def __init__(self, fps: float = 15.0, window_s: float = 20.0, min_bpm: float = 12.0,
                 max_bpm: float = 90.0, grid=(6, 4), size=(160, 96), move_limit: float = 0.06,
                 min_quality: float = 8.0, update_every_s: float = 2.0):
        self.fps = fps
        self.window = int(window_s * fps)
        self.band = (min_bpm / 60.0, max_bpm / 60.0)
        self.gx, self.gy = grid
        self.size = size
        self.move_limit = move_limit  # mean |flow| per frame (px at `size`) that counts as movement
        self.min_quality = min_quality
        self.update_every = max(1, int(update_every_s * fps))
        self._v: deque = deque(maxlen=self.window)
        self._prev = None
        self._roi = None
        self._missed = 0
        self.miss_grace = int(2 * fps)  # frames a lost box is held before giving up
        self._since_update = 0
        self._last = {"breathing_bpm": None, "breathing_quality": None}

    def reset(self, drop_region: bool = False) -> None:
        if drop_region:
            self._roi = None
        self._v.clear()
        self._prev = None
        self._since_update = 0
        self._last = {"breathing_bpm": None, "breathing_quality": None}

    def update(self, frame_bgr: np.ndarray, box, resting: bool) -> dict:
        if not resting:
            self._roi = None
            self.reset()
            return self._last
        if box is None:  # a missed detection: keep the last region for a short while
            self._missed += 1
            if self._roi is None or self._missed > self.miss_grace:
                self._roi = None
                self.reset()
                return self._last
        else:
            self._missed = 0
            if self._roi is None or iou(self._roi, box) < 0.8:
                self._roi = tuple(box)
                self.reset()

        x, y, w, h = self._roi
        H, W = frame_bgr.shape[:2]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if x1 - x0 < 16 or y1 - y0 < 16:
            return self._last
        g = cv2.resize(cv2.cvtColor(frame_bgr[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY), self.size)
        if self._prev is None:
            self._prev = g
            return self._last
        flow = cv2.calcOpticalFlowFarneback(self._prev, g, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        self._prev = g

        if float(np.abs(flow).mean()) > self.move_limit:  # the cat moved: start a new window
            self.reset()
            self._prev = g
            return self._last

        sw, sh = self.size
        cells = flow[: sh - sh % self.gy, : sw - sw % self.gx].reshape(
            self.gy, sh // self.gy, self.gx, sw // self.gx, 2).mean(axis=(1, 3))
        self._v.append(cells.reshape(-1))

        self._since_update += 1
        if len(self._v) == self.window and self._since_update >= self.update_every:
            self._since_update = 0
            self._last = self._estimate(np.array(self._v))
        return self._last

    def _estimate(self, v: np.ndarray) -> dict:
        n = len(v)
        d = np.cumsum(v, axis=0)
        k = np.arange(n)
        coef = np.polynomial.polynomial.polyfit(k, d, 2)          # remove slow drift
        d = d - np.polynomial.polynomial.polyval(k, coef).T
        spec = np.fft.rfft(d, axis=0)
        freqs = np.fft.rfftfreq(n, 1.0 / self.fps)
        spec[(freqs < self.band[0]) | (freqs > self.band[1])] = 0  # band-pass
        d = np.fft.irfft(spec, n=n, axis=0)
        d -= d.mean(axis=0)
        u, s, _ = np.linalg.svd(d, full_matrices=False)           # strongest shared rhythm
        pc = u[:, 0] * s[0]
        nfft = 4096
        p = np.abs(np.fft.rfft(pc * np.hanning(n), nfft)) ** 2
        f = np.fft.rfftfreq(nfft, 1.0 / self.fps)
        band = (f >= self.band[0]) & (f <= self.band[1])
        j = int(np.argmax(p[band]))
        quality = float(p[band][j] / (np.median(p[band]) + 1e-12))
        bpm = float(f[band][j] * 60)
        if quality < self.min_quality:
            return {"breathing_bpm": None, "breathing_quality": round(quality, 1)}
        return {"breathing_bpm": round(bpm), "breathing_quality": round(quality, 1)}
