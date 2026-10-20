"""Estimate resting breathing rate from torso motion.

Plan: track vertical motion of the torso crop (optical flow or intensity mean per row),
band-pass 0.2–1.5 Hz (12–90 breaths/min), take the dominant frequency over a 20–30 s window,
and report a quality score. Some postures (curled up, back to camera) give no usable signal;
``quality`` below a threshold means "unmeasurable", which is reported honestly rather than guessed.
"""


class BreathingEstimator:
    def __init__(self, fps: float, window_s: float = 30.0):
        self.fps = fps
        self.window_s = window_s

    def push(self, torso_crop) -> None:
        raise NotImplementedError

    def estimate(self) -> tuple[float | None, float]:
        """Return (breaths_per_minute or None, quality 0..1)."""
        raise NotImplementedError
