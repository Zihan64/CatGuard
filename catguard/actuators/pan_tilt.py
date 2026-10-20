"""Servo aiming: two axes on Node A (SG90 pair), tilt only on Node B (MG90S).

Servos are powered from their own 5 V supply, never the Pi. Moves happen only to re-centre
on a settled cat and are logged so the microphone ignores servo noise during that time.
"""
from gpiozero import AngularServo


class Aimer:
    def __init__(self, pan_gpio: int | None, tilt_gpio: int, pan_limits=(40, 140), tilt_limits=(60, 120)):
        self.pan = AngularServo(pan_gpio, min_angle=0, max_angle=180) if pan_gpio is not None else None
        self.tilt = AngularServo(tilt_gpio, min_angle=0, max_angle=180)
        self.pan_limits, self.tilt_limits = pan_limits, tilt_limits

    def aim(self, pan_deg: float | None, tilt_deg: float) -> None:
        if self.pan is not None and pan_deg is not None:
            self.pan.angle = min(max(pan_deg, self.pan_limits[0]), self.pan_limits[1])
        self.tilt.angle = min(max(tilt_deg, self.tilt_limits[0]), self.tilt_limits[1])

    def centre_on(self, box, frame_shape) -> None:
        """Nudge the camera so the detected box moves toward the frame centre."""
        raise NotImplementedError("TODO: proportional step per axis, then detach to stop jitter")
