"""Node A: hub at the main bed.

Runs its own vision loop and sensors, collects Node B's messages over MQTT, and serves the
dashboard. Telegram alerts and scheduled reports come from ``alerts/monitor.py``. Later milestones add sleep bouts, the per-cat baseline, the anomaly score and
the context check on top of the state collected here.

    python -m nodes.node_a                      # on the Pi
    python -m nodes.node_a --mock               # anywhere, no hardware
    python -m nodes.node_a --video cat.mp4      # real detector on a recorded clip
"""
import logging
import threading

from catguard import runtime
from catguard.alerts.commands import CommandListener, grab_jpeg
from catguard.alerts.monitor import AlertMonitor
from catguard.alerts.telegram import Telegram
from catguard.common.mqtt import Bus
from catguard.common.state import NodeState
from catguard.sensing.microphone import describe as describe_noise
from catguard.storage.recorder import Recorder
from catguard.web.app import create_app

get = runtime.get


def main() -> None:
    args = runtime.parse_args("config/node_a.yaml")
    cfg = runtime.load_config(args)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)   # no line per dashboard poll
    node_id = get(cfg, "node.id", "node_a")
    state = NodeState()

    # Sense HAT: LED status face + joystick + environment readings share one object.
    hat_ui = None
    if get(cfg, "sensors.sense_hat", False) and not args.mock:
        try:
            from catguard.actuators.sense_hat_ui import SenseHatUI
            hat_ui = SenseHatUI()
            hat_ui.show("normal")
            hat_ui.on_press(lambda: state.add_event(node_id, "Alert acknowledged (joystick)"))
        except Exception as exc:
            runtime.log.warning("Sense HAT UI unavailable: %s", exc)

    ir = runtime.build_ir(cfg, args)
    env = runtime.build_env(cfg, args, sense=hat_ui.hat if hat_ui else None)

    def on_vision(summary: dict) -> None:
        state.update(node_id, "vision", summary)
        if hat_ui:
            hat_ui.show("cat" if summary.get("cat_present") else "normal")

    vision = runtime.build_vision(cfg, args, ir, on_vision)
    vision.start()

    read_env = runtime.env_reader(env, runtime.build_mic(cfg, args))

    def on_env(nid: str, payload: dict) -> None:   # both nodes: noise events go to the event log
        for ev in payload.pop("noise_events", []):
            state.add_event(nid, describe_noise(ev), ev["ts"])   # when it happened, not when read
        state.update(nid, "environment", payload)

    runtime.every(get(cfg, "sensors.interval_s", 5), lambda: on_env(node_id, read_env()), "env")
    runtime.every(10, lambda: state.update(node_id, "status", runtime.pi_status(args)), "status")

    bus = Bus(get(cfg, "mqtt.host", "127.0.0.1"), get(cfg, "mqtt.port", 1883),
              get(cfg, "mqtt.topic_prefix", "catguard"), node_id)
    for kind in ("vision", "environment", "status"):
        handler = on_env if kind == "environment" else (lambda nid, payload, kind=kind: state.update(nid, kind, payload))
        bus.subscribe(kind, lambda nid, payload, h=handler: nid != node_id and h(nid, payload))

    recorder = None
    if get(cfg, "storage.enabled", True):
        recorder = Recorder(get(cfg, "storage.path", "data/catguard.db"), state,
                            sample_every_s=get(cfg, "storage.sample_every_s", 10),
                            env_every_s=get(cfg, "storage.env_every_s", 60),
                            min_rest_s=get(cfg, "bouts.min_rest_s", 120), gap_s=get(cfg, "bouts.gap_s", 60))
        runtime.every(get(cfg, "storage.sample_every_s", 10), recorder.tick, "recorder")

    telegram = Telegram(get(cfg, "alerts.telegram_bot_token", ""), get(cfg, "alerts.telegram_chat_id", ""))
    state.add_event(node_id, "Node A started")
    monitor = AlertMonitor(telegram, state, node_id, cat_name=get(cfg, "node.cat_name", ""), recorder=recorder,
                           report_times=get(cfg, "alerts.report_times", ["09:00", "21:00"]),
                           offline_after_s=get(cfg, "alerts.offline_after_s", 120),
                           pi_temp_c=get(cfg, "alerts.pi_temp_c", 80),
                           high_resting_bpm=get(cfg, "alerts.high_resting_bpm", 40),
                           high_bpm_for_s=get(cfg, "alerts.high_bpm_for_s", 300),
                           cat_unseen_h=get(cfg, "alerts.cat_unseen_h", 12))
    if get(cfg, "alerts.report_on_start", True):
        threading.Thread(target=monitor.send_report, args=("Started",), daemon=True).start()
    runtime.every(get(cfg, "alerts.check_every_s", 15), monitor.check, "alerts")
    if telegram.enabled and get(cfg, "alerts.commands", True):   # answer /status and /photo from the owner
        peer = get(cfg, "web.peer_stream_url", "")
        cameras = {"Node A": lambda: vision.latest_jpeg(2.0)}
        if peer:
            cameras["Node B"] = lambda: grab_jpeg(peer)
        CommandListener(telegram, monitor, cameras).start()

    app = create_app(state, vision, node_id, ir=ir, telegram=telegram,
                     cat_name=get(cfg, "node.cat_name", ""),
                     peer_stream_url=get(cfg, "web.peer_stream_url", ""),
                     on_ack=lambda: state.add_event(node_id, "Alert acknowledged (dashboard)"),
                     recorder=recorder)
    app.run(host=get(cfg, "web.host", "0.0.0.0"), port=get(cfg, "web.port", 8080), threaded=True)


if __name__ == "__main__":
    main()
