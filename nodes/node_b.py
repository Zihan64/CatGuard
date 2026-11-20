"""Node B: satellite at the second sleeping spot.

Runs detection locally and publishes vision, environment and health messages to Node A over
MQTT. It also serves its own camera stream, which Node A's dashboard embeds. All learning
happens on Node A; Node B only reports.

The camera is detachable: it works on the breadboard pan-tilt (``mount: pan_tilt``, tracks the
cat) or on a plain stand (``mount: fixed``, servos never touched). ``--mount`` overrides the
config for one run. On stop the pan-tilt is parked at home and released.

    python -m nodes.node_b
    python -m nodes.node_b --mount fixed
    python -m nodes.node_b --mock
"""
from catguard import runtime
from catguard.common.mqtt import Bus
from catguard.web.app import create_stream_app

get = runtime.get


def main() -> None:
    args = runtime.parse_args("config/node_b.yaml")
    cfg = runtime.load_config(args)
    node_id = get(cfg, "node.id", "node_b")

    bus = Bus(get(cfg, "mqtt.host", "catguard-a.local"), get(cfg, "mqtt.port", 1883),
              get(cfg, "mqtt.topic_prefix", "catguard"), node_id)

    ir = runtime.build_ir(cfg, args)
    env = runtime.build_env(cfg, args)
    read_env = runtime.env_reader(env, runtime.build_mic(cfg, args))
    vision = runtime.build_vision(cfg, args, ir, lambda summary: bus.publish("vision", summary))
    vision.start()
    runtime.park_on_exit(vision)
    runtime.log.info("Node B camera mount: %s", "pan_tilt" if vision.tracker else "fixed")

    runtime.every(get(cfg, "sensors.interval_s", 5), lambda: bus.publish("environment", read_env()), "env")
    runtime.every(10, lambda: bus.publish("status", runtime.pi_status(args)), "status")

    app = create_stream_app(vision)
    app.run(host="0.0.0.0", port=get(cfg, "web.stream_port", 8081), threaded=True)


if __name__ == "__main__":
    main()
