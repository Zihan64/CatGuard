"""Thin MQTT wrapper. Node B publishes; Node A subscribes.

Topics (prefix from config, default ``catguard``):
    catguard/<node_id>/vision        {"cat_present", "cat_score", "activity", "resting_for_s", "people",
                                      "fps", "detect_ms", "brightness", "ir_duty", ...}
    catguard/<node_id>/environment   {"temp_c", "rh", "pressure_hpa", "lux", "aqi", "tvoc_ppb", "eco2_ppm"}
    catguard/<node_id>/status        {"cpu_temp_c", "throttled", "uptime_s"}

The client connects in the background and reconnects on its own, so a node keeps running
(and keeps its local dashboard or stream up) even when the broker is down.
"""
import json
import logging
import time

import paho.mqtt.client as mqtt

log = logging.getLogger("catguard.mqtt")


class Bus:
    def __init__(self, host: str, port: int, prefix: str, node_id: str):
        self.prefix = prefix
        self.node_id = node_id
        self.connected = False
        self._subscriptions: list[str] = []
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"catguard-{node_id}")
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.reconnect_delay_set(min_delay=1, max_delay=10)
        self.client.connect_async(host, port, keepalive=30)
        self.client.loop_start()
        log.info("MQTT connecting to %s:%s", host, port)

    def topic(self, kind: str, node_id: str | None = None) -> str:
        return f"{self.prefix}/{node_id or self.node_id}/{kind}"

    def publish(self, kind: str, payload: dict) -> None:
        payload = {**payload, "ts": payload.get("ts", time.time())}
        self.client.publish(self.topic(kind), json.dumps(payload), qos=0)

    def subscribe(self, kind: str, handler, node_id: str = "+") -> None:
        """Call ``handler(node_id, payload)`` for every message of this kind."""
        topic = self.topic(kind, node_id)

        def _on_message(_client, _userdata, msg):
            parts = msg.topic.split("/")
            if len(parts) != 3:
                return
            try:
                payload = json.loads(msg.payload)
            except ValueError:
                log.warning("Bad JSON on %s", msg.topic)
                return
            handler(parts[1], payload)

        self.client.message_callback_add(topic, _on_message)
        self._subscriptions.append(topic)
        if self.connected:
            self.client.subscribe(topic, qos=0)

    def close(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties):
        if reason_code.is_failure:
            log.warning("MQTT connect failed: %s", reason_code)
            return
        self.connected = True
        log.info("MQTT connected")
        for topic in self._subscriptions:
            client.subscribe(topic, qos=0)

    def _on_disconnect(self, _client, _userdata, _flags, reason_code, _properties):
        self.connected = False
        log.warning("MQTT disconnected (%s); retrying", reason_code)
