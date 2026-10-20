"""Thin MQTT wrapper. Node B publishes; Node A subscribes.

Topics (prefix from config, default ``catguard``):
    catguard/<node_id>/presence      {"cat": bool, "ts": ...}
    catguard/<node_id>/rest          {"state": "rest"|"active"|"grooming", "confidence": ..., "ts": ...}
    catguard/<node_id>/breathing     {"bpm": ..., "quality": 0..1, "ts": ...}
    catguard/<node_id>/environment   {"temp_c": ..., "rh": ..., "lux": ..., "noise_db": ..., "aqi": ..., "ts": ...}
    catguard/<node_id>/status        {"uptime_s": ..., "cpu_temp_c": ..., "ir_duty": ...}
"""
import json
import time

import paho.mqtt.client as mqtt


class Bus:
    def __init__(self, host: str, port: int, prefix: str, node_id: str):
        self.prefix = prefix
        self.node_id = node_id
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=node_id)
        self.client.connect(host, port, keepalive=60)
        self.client.loop_start()

    def topic(self, kind: str, node_id: str | None = None) -> str:
        return f"{self.prefix}/{node_id or self.node_id}/{kind}"

    def publish(self, kind: str, payload: dict) -> None:
        payload = {**payload, "ts": payload.get("ts", time.time())}
        self.client.publish(self.topic(kind), json.dumps(payload), qos=1)

    def subscribe(self, kind: str, handler, node_id: str = "+") -> None:
        """Call ``handler(node_id, payload)`` for every message of this kind from any node."""
        def _on_message(_client, _userdata, msg):
            _, nid, _ = msg.topic.split("/", 2)
            handler(nid, json.loads(msg.payload))
        topic = self.topic(kind, node_id)
        self.client.message_callback_add(topic, _on_message)
        self.client.subscribe(topic, qos=1)
