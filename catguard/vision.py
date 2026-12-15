"""Camera -> detector -> (aim) -> activity -> breathing -> annotated JPEG, in one background thread.

Shared by both nodes. Every second it hands a summary dict to ``on_summary`` (Node A writes it
into its state, Node B publishes it over MQTT). The latest annotated JPEG is kept for the
MJPEG stream. Detection runs every ``detect_every`` frames; activity uses every frame.

With a ``tracker``, each fresh detection may nudge the servos toward the cat. After a move the
estimators pause for ``settle_s`` (the image is still shifting) and the next frame gets a fresh
detection, so nothing is measured against a stale box.
"""
import logging
import threading
import time

import cv2
import numpy as np

from catguard.actuators.pan_tilt import pick_target

log = logging.getLogger("catguard.vision")

GREEN, ORANGE, WHITE = (60, 200, 60), (0, 160, 255), (240, 240, 240)


PRESENCE_HOLD_S = 2.0
CAMERA_RETRY_S = 10


class VisionLoop(threading.Thread):
    def __init__(self, camera, detector, activity, ir=None, detect_every: int = 3,
                 on_summary=None, jpeg_quality: int = 70, stream_width: int = 960, breathing=None,
                 tracker=None, track_label: str = "cat", settle_s: float = 0.6, identity=None):
        super().__init__(daemon=True, name="vision")
        self.camera, self.detector, self.activity, self.ir = camera, detector, activity, ir
        self.breathing = breathing
        self.identity = identity            # CatIdentifier, or None when only one cat lives here
        self.tracker, self.track_label, self.settle_s = tracker, track_label, settle_s
        self._frozen_until = 0.0
        self._aim_requests: list = []   # manual moves from the dashboard, run on this thread
        self._aim_lock = threading.Lock()
        self.detect_every = max(1, detect_every)
        self.on_summary = on_summary
        self.jpeg_quality = jpeg_quality
        self.stream_width = stream_width
        self.summary: dict = {}
        self._jpeg = None
        self._cond = threading.Condition()
        self._running = True
        self.servo_error: str | None = None   # set when the config wants the pan-tilt but it failed

    # -- public --------------------------------------------------------------
    def latest_jpeg(self, timeout: float = 2.0) -> bytes | None:
        with self._cond:
            self._cond.wait(timeout)
            return self._jpeg

    def request_aim(self, action: str, d_pan: float = 0.0, d_tilt: float = 0.0) -> bool:
        """Queue a manual move ("nudge" or "home"); the vision thread runs it. False if no servos."""
        if self.tracker is None:
            return False
        with self._aim_lock:
            self._aim_requests.append((action, d_pan, d_tilt))
        return True

    def stop(self) -> None:
        self._running = False

    # -- loop ----------------------------------------------------------------
    def _start_camera(self) -> bool:
        """Start the camera, retrying every CAMERA_RETRY_S. While it fails, the summary carries
        ``camera_error`` so the dashboard can say so instead of waiting on a blank stream."""
        logged = None
        while self._running:
            try:
                self.camera.start()
                if logged:
                    log.info("Camera started after earlier failure")
                return True
            except Exception as exc:
                msg = str(exc) or type(exc).__name__
                if msg != logged:
                    log.error("Camera not available: %s (retrying every %d s)", msg, CAMERA_RETRY_S)
                    logged = msg
                try:
                    self.camera.stop()   # release a half-opened camera before the next try
                except Exception:
                    pass
                self.summary = {"camera_error": msg}
                if self.on_summary:
                    self.on_summary(self.summary)
                time.sleep(CAMERA_RETRY_S)
        return False

    def run(self) -> None:
        if not self._start_camera():
            return
        det = None
        last_cat_ts, last_cat_score = 0.0, 0.0  # debounced: one missed detection is not "cat left"
        frames, last_report, fps = 0, time.time(), 0.0
        detect_ms: list[float] = []
        act = {"activity": "unknown", "motion": None, "resting_for_s": 0}
        breath: dict = {}
        force_detect = False
        cat_name = None
        while self._running:
            try:
                frame, meta = self.camera.read()
            except Exception as exc:
                log.error("Camera read failed: %s", exc)
                time.sleep(1)
                continue
            frames += 1
            now = time.time()
            if self._aim_requests:
                self._run_aim_requests(now)
                force_detect = True
            moving = now < self._frozen_until
            fresh = False
            if not moving and (det is None or force_detect or frames % self.detect_every == 0):
                det = self.detector.detect(frame)
                fresh, force_detect = True, False
                detect_ms.append(det.latency_ms)
                if det.cat_present:
                    last_cat_ts, last_cat_score = time.time(), det.cat_score
                    if self.identity is not None:
                        cat_name = self.identity.update(frame, det.cat_box)
                elif self.identity is not None and time.time() - last_cat_ts >= PRESENCE_HOLD_S:
                    self.identity.reset()
                    cat_name = None
            if det is None:   # camera moved before the first detection
                continue

            if fresh and self.tracker is not None:
                step = self.tracker.update(pick_target(det, self.track_label), frame.shape,
                                           resting=act["activity"] == "resting")
                if step and step["moved"]:
                    self._camera_moved(now)
                    moving, force_detect = True, True

            gray_mean = float(np.mean(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)[::8, ::8]))
            if self.ir is not None:
                self.ir.auto_update(gray_mean)
            if not moving:  # while the camera moves, hold the last readings instead of measuring
                act = self.activity.update(frame, det.cat_box)
                breath = (self.breathing.update(frame, det.cat_box, act["activity"] == "resting")
                          if self.breathing else {})

            now = time.time()
            if now - last_report >= 1.0:
                fps = frames / (now - last_report)
                frames, last_report = 0, now
                self.summary = {
                    "cat_present": now - last_cat_ts < PRESENCE_HOLD_S,
                    "cat_score": round(last_cat_score if now - last_cat_ts < PRESENCE_HOLD_S else 0.0, 2),
                    "cat_name": cat_name if now - last_cat_ts < PRESENCE_HOLD_S else None,
                    "coat": self.identity.last_features if self.identity else None,
                    "people": len(det.people),
                    "activity": act["activity"],
                    "motion": act["motion"],
                    "resting_for_s": act["resting_for_s"],
                    "breathing_bpm": breath.get("breathing_bpm"),
                    "breathing_quality": breath.get("breathing_quality"),
                    "fps": round(fps, 1),
                    "detect_ms": round(float(np.mean(detect_ms)), 1) if detect_ms else None,
                    "brightness": round(gray_mean),
                    "gain": meta.get("gain"),
                    "ir_duty": round(self.ir.duty, 2) if self.ir else None,
                    "ir_mode": self.ir.mode if self.ir else None,
                    "aim": self._aim_summary(),
                    "mount": "fixed" if self.tracker is None else "pan_tilt",
                    "servo_error": self.servo_error,
                }
                detect_ms.clear()
                if self.on_summary:
                    try:
                        self.on_summary(self.summary)
                    except Exception as exc:
                        log.warning("on_summary failed: %s", exc)

            self._publish_jpeg(self._annotate(frame, det, act, fps, breath, cat_name))

    def _camera_moved(self, now: float) -> None:
        self._frozen_until = now + self.settle_s
        self.activity.camera_moved()
        if self.breathing:
            self.breathing.reset(drop_region=True)

    def _run_aim_requests(self, now: float) -> None:
        with self._aim_lock:
            requests, self._aim_requests = self._aim_requests, []
        aimer = self.tracker.aimer
        for action, d_pan, d_tilt in requests:
            if action == "home":
                pan, tilt = aimer.go_home()
            else:  # d_pan > 0 = look right, d_tilt > 0 = look down, same convention as the tracker
                pan, tilt = aimer.nudge(d_pan * self.tracker.pan_sign, d_tilt * self.tracker.tilt_sign)
            log.info("aim (manual %s): pan %s, tilt %s", action, pan, tilt)
        self.tracker.last_step_ts = now   # give the manual position a moment before tracking resumes
        self._camera_moved(now)

    def _aim_summary(self) -> dict | None:
        if self.tracker is None:
            return None
        return {**self.tracker.aimer.state(), "mode": "track" if self.tracker.move else "dry-run",
                "target": self.track_label, "moving": time.time() < self._frozen_until,
                "last_step": self.tracker.last_plan}

    def _annotate(self, frame, det, act, fps, breath=None, cat_name=None):
        out = frame.copy()
        if det.cat_box:
            x, y, w, h = det.cat_box
            color = GREEN if act["activity"] == "resting" else ORANGE
            cv2.rectangle(out, (x, y), (x + w, y + h), color, 3)
            label = f"{cat_name or 'cat'} {det.cat_score:.2f} | {act['activity']}"
            if act["activity"] == "resting":
                label += f" {act['resting_for_s']}s"
                if breath and breath.get("breathing_bpm"):
                    label += f" | {breath['breathing_bpm']} breaths/min"
            cv2.putText(out, label, (max(8, x), max(28, y - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2)
        for (x, y, w, h) in det.people:
            cv2.rectangle(out, (x, y), (x + w, y + h), WHITE, 2)
            cv2.putText(out, "person", (x, max(28, y - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, WHITE, 2)
        if self.tracker is not None:
            H, W = out.shape[:2]
            band = self.tracker.rest_deadband if act["activity"] == "resting" else self.tracker.deadband
            bx, by = int(W * band), int(H * band)
            cv2.rectangle(out, (W // 2 - bx, H // 2 - by), (W // 2 + bx, H // 2 + by), (120, 120, 120), 1)
            cv2.drawMarker(out, (W // 2, H // 2), (160, 160, 160), cv2.MARKER_CROSS, 24, 1)
            a = self.tracker.aimer
            txt = " ".join(f"{k} {v:.0f}" for k, v in (("pan", a.pan_deg), ("tilt", a.tilt_deg)) if v is not None)
            if not self.tracker.move:
                txt += " (dry run)"
            if time.time() < self._frozen_until:
                txt += " | moving"
            cv2.putText(out, txt, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.7, WHITE, 2)
        ir = f" | IR {self.ir.duty:.0%}" if self.ir and self.ir.duty > 0 else ""
        cv2.putText(out, f"{fps:.1f} fps | det {det.latency_ms:.0f} ms{ir}",
                    (16, out.shape[0] - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.7, WHITE, 2)
        if self.stream_width and out.shape[1] > self.stream_width:
            scale = self.stream_width / out.shape[1]
            out = cv2.resize(out, (self.stream_width, int(out.shape[0] * scale)))
        return out

    def _publish_jpeg(self, frame) -> None:
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])
        if ok:
            with self._cond:
                self._jpeg = buf.tobytes()
                self._cond.notify_all()
