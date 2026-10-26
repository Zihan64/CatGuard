"""Build a node's components from its config. Shared by nodes/node_a.py and nodes/node_b.py.

Flags:
    --mock          no hardware: synthetic camera, mock detector, mock sensors, no GPIO
    --video PATH    real detector on a recorded clip instead of the live camera
"""
import argparse
import logging
import os
import threading
import time

from catguard.common import config as config_mod
from catguard.common import system
from catguard.perception.activity import ActivityMeter
from catguard.perception.breathing import BreathingEstimator
from catguard.perception.cat_detector import CatDetector, MockDetector
from catguard.sensing.camera import Camera
from catguard.sensing.env_sensors import EnvSensors
from catguard.sensing.ir_light import IRLight
from catguard.vision import VisionLoop

log = logging.getLogger("catguard")


def parse_args(default_config: str) -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--config", default=default_config)
    p.add_argument("--mock", action="store_true", help="run without any hardware")
    p.add_argument("--video", help="use a recorded clip instead of the camera")
    return p.parse_args()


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


def build_breathing(cfg) -> BreathingEstimator | None:
    if not get(cfg, "breathing.enabled", True):
        return None
    return BreathingEstimator(fps=get(cfg, "camera.fps", 15), window_s=get(cfg, "breathing.window_s", 20),
                              move_limit=get(cfg, "breathing.move_limit", 0.06),
                              min_quality=get(cfg, "breathing.min_quality", 8.0))


def build_vision(cfg, args, ir, on_summary) -> VisionLoop:
    return VisionLoop(camera=build_camera(cfg, args), detector=build_detector(cfg, args),
                      activity=ActivityMeter(window_s=get(cfg, "activity.window_s", 8),
                                             rest_threshold=get(cfg, "activity.rest_threshold", 3.0)),
                      ir=ir, detect_every=get(cfg, "camera.detect_every_n_frames", 3),
                      on_summary=on_summary, breathing=build_breathing(cfg))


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
