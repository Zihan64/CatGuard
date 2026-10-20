"""Camera capture via picamera2 (IMX708 NoIR, 120° lens).

Plan:
- Stream at the configured resolution and fps.
- Expose the current exposure gain so Node B (no light sensor) can tell dark from bright.
- Hand full frames to the detector every N frames and a torso crop to the breathing
  estimator every frame while the cat is resting.
"""


class Camera:
    def __init__(self, cfg):
        self.cfg = cfg
        self._cam = None  # picamera2.Picamera2, created in start()

    def start(self) -> None:
        raise NotImplementedError("TODO: configure picamera2 with cfg.resolution / cfg.fps, continuous autofocus")

    def frame(self):
        """Return the latest frame as a numpy array (BGR)."""
        raise NotImplementedError

    def exposure_gain(self) -> float:
        """Analogue gain from picamera2 metadata; high gain means a dark room."""
        raise NotImplementedError

    def stop(self) -> None:
        if self._cam:
            self._cam.stop()
