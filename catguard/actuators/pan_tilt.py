"""Servo aiming and cat tracking.

Node A has two axes (SG90 pan + tilt); Node B has tilt only (MG90S). Servos are powered from
their own 5 V supply, never the Pi.

``Aimer``   drives the servos: clamps every move to soft limits, and releases the PWM a moment
            after each move so the servo does not buzz or jitter while holding still.
``Tracker`` decides when and how far to move. It nudges the camera so the cat's box drifts
            toward the frame centre, in small proportional steps:

- Only when the cat has been seen continuously for ``settle_s`` (no chasing one-off detections).
- Not inside a deadband around the centre, so a cat near the middle never moves the camera.
- At most ``max_step_deg`` per step (steps are proportional to the error), and only every ``cooldown_s``, so the next detection sees
  where the last step landed before another is taken (no overshoot or oscillation).
- While the cat rests, the deadband widens to ``rest_deadband``: a resting cat is re-centred
  only if it sits near the edge of the frame. Any camera move looks like motion to the activity
  and breathing estimators, so the camera stays still while they measure.

Every move is reported to the caller, which pauses those estimators until the image settles
and logs the move so the microphone can ignore servo noise.
"""
import logging
import threading
import time

log = logging.getLogger("catguard.aim")


class _MockServo:
    def __init__(self, *_, **__):
        self.angle = None

    def detach(self):
        pass

    def close(self):
        pass


class Aimer:
    def __init__(self, pan_gpio: int | None, tilt_gpio: int | None, pan_limits=(40, 140),
                 tilt_limits=(60, 120), home=(90, 90), min_pulse_ms: float = 0.5,
                 max_pulse_ms: float = 2.5, hold_s: float = 0.4, mock: bool = False):
        if mock:
            make = _MockServo
        else:
            from gpiozero import AngularServo
            make = lambda pin: AngularServo(pin, min_angle=0, max_angle=180,  # noqa: E731
                                            min_pulse_width=min_pulse_ms / 1000,
                                            max_pulse_width=max_pulse_ms / 1000)
        self.pan = make(pan_gpio) if pan_gpio is not None else None
        self.tilt = make(tilt_gpio) if tilt_gpio is not None else None
        self.pan_limits, self.tilt_limits = tuple(pan_limits), tuple(tilt_limits)
        self.home = tuple(home)
        self.hold_s = hold_s
        self.pan_deg = float(home[0]) if self.pan else None
        self.tilt_deg = float(home[1]) if self.tilt else None
        self.moves = 0
        self.last_move_ts = 0.0
        self._lock = threading.Lock()
        self._release = None

    @property
    def axes(self) -> int:
        return (self.pan is not None) + (self.tilt is not None)

    def aim(self, pan_deg: float | None, tilt_deg: float | None) -> tuple:
        """Move to absolute angles (clamped). Returns the angles actually set."""
        with self._lock:
            if self.pan is not None and pan_deg is not None:
                self.pan_deg = _clamp(pan_deg, self.pan_limits)
                self.pan.angle = self.pan_deg
            if self.tilt is not None and tilt_deg is not None:
                self.tilt_deg = _clamp(tilt_deg, self.tilt_limits)
                self.tilt.angle = self.tilt_deg
            self.moves += 1
            self.last_move_ts = time.time()
            if self._release:
                self._release.cancel()
            self._release = threading.Timer(self.hold_s, self._detach)
            self._release.daemon = True
            self._release.start()
            return self.pan_deg, self.tilt_deg

    def nudge(self, d_pan: float = 0.0, d_tilt: float = 0.0) -> tuple:
        return self.aim(None if self.pan_deg is None else self.pan_deg + d_pan,
                        None if self.tilt_deg is None else self.tilt_deg + d_tilt)

    def go_home(self) -> tuple:
        return self.aim(*self.home)

    def at_limit(self) -> dict:
        def edge(v, lim):
            return None if v is None else ("min" if v <= lim[0] else "max" if v >= lim[1] else None)
        return {"pan": edge(self.pan_deg, self.pan_limits), "tilt": edge(self.tilt_deg, self.tilt_limits)}

    def state(self) -> dict:
        return {"pan": None if self.pan_deg is None else round(self.pan_deg, 1),
                "tilt": None if self.tilt_deg is None else round(self.tilt_deg, 1),
                "moves": self.moves, "last_move_ts": round(self.last_move_ts, 2)}

    def _detach(self) -> None:
        with self._lock:
            for s in (self.pan, self.tilt):
                if s is not None:
                    s.detach()

    def close(self) -> None:
        if self._release:
            self._release.cancel()
        for s in (self.pan, self.tilt):
            if s is not None:
                s.close()


class Tracker:
    def __init__(self, aimer: Aimer, hfov_deg: float = 66.0, vfov_deg: float = 41.0,
                 gain: float = 0.5, deadband: float = 0.10, rest_deadband: float = 0.30,
                 max_step_deg: float = 8.0, settle_s: float = 1.0, cooldown_s: float = 0.8,
                 pan_invert: bool = False, tilt_invert: bool = False, move: bool = True):
        self.aimer = aimer
        self.hfov, self.vfov = hfov_deg, vfov_deg
        self.gain, self.deadband, self.rest_deadband = gain, deadband, rest_deadband
        self.max_step = max_step_deg
        self.settle_s, self.cooldown_s = settle_s, cooldown_s
        self.pan_sign = -1.0 if pan_invert else 1.0
        self.tilt_sign = -1.0 if tilt_invert else 1.0
        self.move = move          # False = dry run: log what it would do, never drive the servos
        self.seen_since: float | None = None
        self.last_seen_ts = 0.0
        self.lost_grace_s = 1.0
        self.last_step_ts = 0.0
        self.last_plan: dict | None = None

    def update(self, box, frame_shape, resting: bool, ts: float | None = None) -> dict | None:
        """Call once per fresh detection. Returns the step taken (or planned in dry run), else None."""
        ts = time.time() if ts is None else ts
        if box is None:
            if ts - self.last_seen_ts > self.lost_grace_s:   # one missed detection is not "gone"
                self.seen_since = None
            return None
        if self.seen_since is None:
            self.seen_since = ts
        self.last_seen_ts = ts
        if ts - self.seen_since < self.settle_s or ts - self.last_step_ts < self.cooldown_s:
            return None

        H, W = frame_shape[:2]
        x, y, w, h = box
        ex = (x + w / 2) / W - 0.5     # -0.5 .. 0.5, + means the cat is right of centre
        ey = (y + h / 2) / H - 0.5     # + means below centre
        band = self.rest_deadband if resting else self.deadband
        d_pan = d_tilt = 0.0
        if self.aimer.pan is not None and abs(ex) > band:
            d_pan = self._step(ex * self.hfov) * self.pan_sign
        if self.aimer.tilt is not None and abs(ey) > band:
            d_tilt = self._step(ey * self.vfov) * self.tilt_sign
        # at a soft limit a step changes nothing: skip it, or it would pause the estimators forever
        a = self.aimer
        if a.pan_deg is not None:
            d_pan = _clamp(a.pan_deg + d_pan, a.pan_limits) - a.pan_deg
        if a.tilt_deg is not None:
            d_tilt = _clamp(a.tilt_deg + d_tilt, a.tilt_limits) - a.tilt_deg
        if abs(d_pan) < 0.05 and abs(d_tilt) < 0.05:
            return None

        self.last_step_ts = ts
        plan = {"d_pan": round(d_pan, 1), "d_tilt": round(d_tilt, 1),
                "err_x": round(ex, 2), "err_y": round(ey, 2), "resting": resting, "moved": self.move}
        if self.move:
            pan, tilt = self.aimer.nudge(d_pan, d_tilt)
            plan.update(pan=pan, tilt=tilt)
            log.info("aim: pan %+.1f -> %s, tilt %+.1f -> %s (err %.2f, %.2f)",
                     d_pan, _r(pan), d_tilt, _r(tilt), ex, ey)
        else:
            log.info("aim (dry run): would move pan %+.1f, tilt %+.1f (err %.2f, %.2f)", d_pan, d_tilt, ex, ey)
        self.last_plan = plan
        return plan

    def _step(self, err_deg: float) -> float:
        step = self.gain * err_deg
        return max(-self.max_step, min(self.max_step, step))


def pick_target(det, label: str = "cat"):
    """The box to follow: the cat, or for bench tests the largest person."""
    if label == "person":
        return max(det.people, key=lambda b: b[2] * b[3]) if det.people else None
    return det.cat_box


def _clamp(v: float, lim) -> float:
    return float(min(max(v, lim[0]), lim[1]))


def _r(v):
    return None if v is None else round(v, 1)
