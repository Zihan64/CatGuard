"""Build a node's components from its config. Shared by nodes/node_a.py and nodes/node_b.py.

Flags:
    --mock          no hardware: synthetic camera, mock detector, mock sensors, no GPIO
    --video PATH    real detector on a recorded clip instead of the live camera
    --mount M       fixed | pan_tilt: overrides the config's ``mount`` (camera on or off the servos)
"""
import argparse
import atexit
import logging
import os
import signal
import threading
import time

from catguard.actuators.pan_tilt import Aimer, Tracker
from catguard.common import config as config_mod
from catguard.common import system
from catguard.perception.activity import ActivityMeter
from catguard.perception.breathing import BreathingEstimator
from catguard.perception.cat_detector import CatDetector, MockDetector
from catguard.perception.cat_identity import CatIdentifier
from catguard.sensing.camera import Camera
from catguard.sensing.env_sensors import EnvSensors
from catguard.sensing.ir_light import IRLight
from catguard.sensing.microphone import Microphone
from catguard.vision import VisionLoop

log = logging.getLogger("catguard")


def parse_args(default_config: str) -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--config", default=default_config)
    p.add_argument("--mock", action="store_true", help="run without any hardware")
    p.add_argument("--video", help="use a recorded clip instead of the camera")
    p.add_argument("--mount", choices=MOUNTS, help="camera on the pan-tilt or on a fixed mount (overrides config)")
    return p.parse_args()


MOUNTS = ("fixed", "pan_tilt")


def mount_of(cfg, args) -> str:
    """Where the camera sits: ``--mount`` beats the config's ``mount``. Configs without one
    (Node A's) fall back to ``tracking.enabled``, so they behave as before."""
    mount = getattr(args, "mount", None) or get(cfg, "mount")
    if mount is None:
        return "pan_tilt" if get(cfg, "tracking.enabled", False) else "fixed"
    if mount not in MOUNTS:
        log.warning("mount: %r is not one of %s; using fixed", mount, MOUNTS)
        return "fixed"
    return mount


def get(cfg, path: str, default=None):
    node = cfg
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            return default
        node = node[key]
    return node


def load_config(args):
    path = args.config
    example = path.replace(".yaml", ".example.yaml")
    fallback = not os.path.exists(path) and os.path.exists(example)
    cfg = config_mod.load(example if fallback else path)
    logging.basicConfig(level=os.environ.get("CATGUARD_LOG", "INFO"),
                        format=f"%(asctime)s {get(cfg, 'node.id', 'node')} %(levelname)s %(name)s: %(message)s")
    if fallback:
        log.warning("%s not found; using %s (copy it and fill in your values)", path, example)
    return cfg


def build_camera(cfg, args) -> Camera:
    source = "mock" if args.mock else ("video" if args.video else "picamera")
    return Camera(resolution=get(cfg, "camera.resolution", [1280, 720]), fps=get(cfg, "camera.fps", 15),
                  source=source, video_path=args.video)


def build_detector(cfg, args):
    if args.mock:
        res = get(cfg, "camera.resolution", [1280, 720])
        return MockDetector(res[0], res[1])
    return CatDetector(model_path=get(cfg, "detector.model", "models/cat_detector.tflite"),
                       labels_path=get(cfg, "detector.labels", "models/coco_labels.txt"),
                       threshold=get(cfg, "detector.threshold", 0.5),
                       person_threshold=get(cfg, "detector.person_threshold", 0.6),
                       threads=get(cfg, "detector.threads", 4))


def build_ir(cfg, args) -> IRLight | None:
    if not get(cfg, "ir_light.enabled", False):
        return None
    return IRLight(gpio=get(cfg, "ir_light.gpio", 18), pwm_hz=get(cfg, "ir_light.pwm_hz", 1000),
                   duty_night=get(cfg, "ir_light.duty_night", 0.4),
                   dark_below=get(cfg, "ir_light.dark_below", 40),
                   bright_above=get(cfg, "ir_light.bright_above", 110), mock=args.mock)


def build_env(cfg, args, sense=None) -> EnvSensors:
    env = EnvSensors(sense_hat=get(cfg, "sensors.sense_hat", False),
                     ens160_aht21=get(cfg, "sensors.ens160_aht21", False),
                     bme280=get(cfg, "sensors.bme280", False),
                     bme280_address=get(cfg, "sensors.bme280_address", 0x76),
                     mock=args.mock, sense=sense)
    env.start()
    return env


def build_mic(cfg, args) -> Microphone | None:
    """The USB microphone, or None when it is off, mocked, or missing (logged, not fatal)."""
    if not get(cfg, "microphone.enabled", False) or args.mock:
        return None
    mic = Microphone(device=get(cfg, "microphone.device", None),
                     noise_event_db=get(cfg, "microphone.noise_event_db", 15),
                     floor_window_s=get(cfg, "microphone.floor_window_s", 60))
    try:
        mic.start()
    except Exception as exc:
        log.warning("Microphone unavailable: %s", exc)
        return None
    return mic


def env_reader(env, mic):
    """``env.read()`` plus the microphone's levels and the noise events since the last read."""
    def read() -> dict:
        out = env.read()
        if mic is not None:
            out.update(mic.reading())
            out["sensors"] = list(out.get("sensors", [])) + ["microphone"]
            events = []
            while (ev := mic.poll_event()) is not None:
                events.append(ev)
            if events:
                out["noise_events"] = events
        return out
    return read


def build_breathing(cfg) -> BreathingEstimator | None:
    if not get(cfg, "breathing.enabled", True):
        return None
    return BreathingEstimator(fps=get(cfg, "camera.fps", 15), window_s=get(cfg, "breathing.window_s", 20),
                              move_limit=get(cfg, "breathing.move_limit", 0.06),
                              min_quality=get(cfg, "breathing.min_quality", 8.0))


def build_tracker(cfg, args) -> Tracker | None:
    """Servos + tracking policy, or None when the camera is on a fixed mount.

    Axes come from ``pan_tilt`` (two servos: GPIO pins, or PCA9685 channels) or ``tilt`` (one)."""
    if mount_of(cfg, args) == "fixed":
        log.info("Camera on a fixed mount: servos not used")
        return None
    driver = get(cfg, "tracking.driver", "gpio")
    if get(cfg, "pan_tilt") is not None:
        if driver == "pca9685":     # e.g. the Freenove 4WD car: pan/tilt on the shield's PCA9685
            pan_gpio, tilt_gpio = get(cfg, "pan_tilt.pan_channel", 8), get(cfg, "pan_tilt.tilt_channel", 9)
        else:
            pan_gpio, tilt_gpio = get(cfg, "pan_tilt.pan_gpio"), get(cfg, "pan_tilt.tilt_gpio")
        pan_lim = get(cfg, "pan_tilt.pan_limits_deg", [40, 140])
        tilt_lim = get(cfg, "pan_tilt.tilt_limits_deg", [60, 120])
    elif get(cfg, "tilt") is not None:
        pan_gpio, tilt_gpio, pan_lim = None, get(cfg, "tilt.gpio"), [90, 90]
        tilt_lim = get(cfg, "tilt.limits_deg", [60, 120])
    else:
        log.warning("tracking.enabled but no pan_tilt/tilt section; tracking off")
        return None
    try:
        aimer = Aimer(pan_gpio, tilt_gpio, pan_limits=pan_lim, tilt_limits=tilt_lim,
                      home=get(cfg, "tracking.home_deg", [90, 90]),
                      min_pulse_ms=get(cfg, "tracking.min_pulse_ms", 0.5),
                      max_pulse_ms=get(cfg, "tracking.max_pulse_ms", 2.5), mock=args.mock,
                      driver=driver, i2c_addr=int(str(get(cfg, "pan_tilt.i2c_addr", "0x40")), 0))
    except Exception as exc:
        log.warning("Servos unavailable, running as a fixed camera: %s", exc)
        return None
    if driver == "pca9685" and not args.mock:
        # Freenove car: the same PCA9685 drives the wheels (channels 0-7). Make sure they are off.
        from catguard.actuators.pan_tilt import _Pca9685
        chip = _Pca9685.get(addr=int(str(get(cfg, "pan_tilt.i2c_addr", "0x40")), 0))
        for ch in get(cfg, "pan_tilt.stop_channels", list(range(8))):
            chip.set(ch, 0)
    aimer.go_home()
    return Tracker(aimer, hfov_deg=get(cfg, "tracking.hfov_deg", 66.0), vfov_deg=get(cfg, "tracking.vfov_deg", 41.0),
                   gain=get(cfg, "tracking.gain", 0.5), deadband=get(cfg, "tracking.deadband", 0.10),
                   rest_deadband=get(cfg, "tracking.rest_deadband", 0.30),
                   max_step_deg=get(cfg, "tracking.max_step_deg", 8.0),
                   settle_s=get(cfg, "tracking.settle_s", 1.0), cooldown_s=get(cfg, "tracking.cooldown_s", 0.8),
                   pan_invert=get(cfg, "tracking.pan_invert", False),
                   tilt_invert=get(cfg, "tracking.tilt_invert", False),
                   move=get(cfg, "tracking.move", True))


def build_identity(cfg):
    """Coat-colour cat identity, when the config lists cat profiles under ``identity.cats``."""
    cats = get(cfg, "identity.cats", None) or []
    if not get(cfg, "identity.enabled", False) or not cats:
        return None
    return CatIdentifier(cats, white_balance=get(cfg, "identity.white_balance", False),
                         max_distance=get(cfg, "identity.max_distance", 0.35))


def build_vision(cfg, args, ir, on_summary) -> VisionLoop:
    tracker = build_tracker(cfg, args)
    vision = VisionLoop(camera=build_camera(cfg, args), detector=build_detector(cfg, args),
                        activity=ActivityMeter(window_s=get(cfg, "activity.window_s", 8),
                                               rest_threshold=get(cfg, "activity.rest_threshold", 3.0)),
                        ir=ir, detect_every=get(cfg, "camera.detect_every_n_frames", 3),
                        on_summary=on_summary, breathing=build_breathing(cfg),
                        tracker=tracker, track_label=get(cfg, "tracking.target", "cat"),
                        settle_s=get(cfg, "tracking.pause_after_move_s", 0.6),
                        identity=build_identity(cfg))
    if tracker is None and mount_of(cfg, args) == "pan_tilt":
        vision.servo_error = "pan-tilt did not start; running as a fixed camera (see the node's log)"
    return vision


def park_on_exit(vision) -> None:
    """On Ctrl-C or ``systemctl stop``: stop tracking, put the camera back at home_deg and
    release the servos, so a detachable pan-tilt can be unplugged and lifted off."""
    def park():
        vision.stop()
        if vision.tracker is not None:
            try:
                vision.tracker.aimer.park()
                log.info("Pan-tilt parked at home and released")
            except Exception as exc:
                log.warning("Could not park the pan-tilt: %s", exc)

    def on_term(signum, frame):
        raise SystemExit(0)     # unwinds app.run() so the atexit hook runs

    signal.signal(signal.SIGTERM, on_term)
    atexit.register(park)


def every(seconds: float, fn, name: str) -> threading.Thread:
    """Run ``fn()`` every ``seconds`` in a daemon thread; errors are logged, not fatal."""
    def loop():
        while True:
            try:
                fn()
            except Exception as exc:
                log.warning("%s failed: %s", name, exc)
            time.sleep(seconds)
    t = threading.Thread(target=loop, daemon=True, name=name)
    t.start()
    return t


def pi_status(args) -> dict:
    return {"cpu_temp_c": None, "throttled": 0, "throttle_flags": [], "mock": True} if args.mock else system.status()
