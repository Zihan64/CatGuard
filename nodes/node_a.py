"""Node A entry point: hub at the main bed.

Loop (sketch):
    frame -> detector (every N frames) -> rest classifier -> breathing (while resting)
          -> bout tracker -> SQLite
    env sensors + mic -> environment log -> SQLite
    MQTT from Node B -> same tables, tagged node_b
    nightly: baseline -> anomaly -> context check -> alert (LED, Telegram)
    joystick press -> acknowledge -> buzzer chirp
"""
import time

from catguard.common import config, log


def main(cfg_path: str = "config/node_a.yaml") -> None:
    cfg = config.load(cfg_path)
    logger = log.setup(cfg.node.id)
    logger.info("CatGuard Node A starting (framework; pipeline not wired yet)")
    # TODO: build Camera, IRLight, Microphone, EnvSensors, CatDetector, RestClassifier,
    #       BreathingEstimator, BoutTracker, Baseline, AnomalyDetector, ContextCheck,
    #       SenseHatUI, Aimer, Buzzer, Bus, db, Telegram, Flask app; then run the loop.
    while True:
        time.sleep(1)


if __name__ == "__main__":
    main()
