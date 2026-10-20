"""Node B entry point: satellite at the second sleeping spot.

Loop (sketch):
    frame -> detector -> rest classifier -> breathing (while resting) -> publish over MQTT
    BME280 + mic + camera exposure -> environment -> publish over MQTT
    tilt servo re-centres on a settled cat
All learning happens on Node A; Node B only reports.
"""
import time

from catguard.common import config, log


def main(cfg_path: str = "config/node_b.yaml") -> None:
    cfg = config.load(cfg_path)
    logger = log.setup(cfg.node.id)
    logger.info("CatGuard Node B starting (framework; pipeline not wired yet)")
    # TODO: build Camera, IRLight, Microphone, EnvSensors, CatDetector, RestClassifier,
    #       BreathingEstimator, Aimer (tilt only), Bus; publish presence/rest/breathing/environment.
    while True:
        time.sleep(1)


if __name__ == "__main__":
    main()
