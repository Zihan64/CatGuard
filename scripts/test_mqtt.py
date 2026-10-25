"""Bring-up step 7: check Node B reaches Node A's broker and measure round-trip latency.

    python scripts/test_mqtt.py catguard-a.local            # on Node B, 100 pings
    python scripts/test_mqtt.py catguard-a.local --count 300

Each ping goes Node B -> broker on Node A -> back to Node B, so one-way latency is about
half the round trip. Results go to data/mqtt_latency.json.
"""
import argparse
import json
import os
import threading
import time

import numpy as np
import paho.mqtt.client as mqtt

p = argparse.ArgumentParser()
p.add_argument("host", nargs="?", default="catguard-a.local")
p.add_argument("--port", type=int, default=1883)
p.add_argument("--count", type=int, default=100)
p.add_argument("--interval", type=float, default=0.05)
args = p.parse_args()

TOPIC = "catguard/test/ping"
rtts, sent = [], {}
connected = threading.Event()


def on_connect(client, userdata, flags, reason_code, properties):
    client.subscribe(TOPIC, qos=0)
    connected.set()


def on_message(client, userdata, msg):
    seq = int(msg.payload)
    if seq in sent:
        rtts.append((time.perf_counter() - sent.pop(seq)) * 1000)


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"latency-{os.getpid()}")
client.on_connect = on_connect
client.on_message = on_message
t0 = time.perf_counter()
client.connect(args.host, args.port, keepalive=30)
client.loop_start()
if not connected.wait(10):
    raise SystemExit(f"could not connect to {args.host}:{args.port}")
connect_ms = (time.perf_counter() - t0) * 1000
time.sleep(0.3)  # let the subscription settle

for seq in range(args.count):
    sent[seq] = time.perf_counter()
    client.publish(TOPIC, str(seq), qos=0)
    time.sleep(args.interval)
time.sleep(1.0)
client.loop_stop()
client.disconnect()

if not rtts:
    raise SystemExit("no pings came back; check the broker's listener settings")
r = np.array(rtts)
result = {
    "broker": f"{args.host}:{args.port}",
    "connect_ms": round(connect_ms, 1),
    "sent": args.count,
    "received": len(rtts),
    "loss_pct": round(100 * (args.count - len(rtts)) / args.count, 1),
    "rtt_ms_mean": round(float(r.mean()), 2),
    "rtt_ms_p50": round(float(np.percentile(r, 50)), 2),
    "rtt_ms_p95": round(float(np.percentile(r, 95)), 2),
    "rtt_ms_max": round(float(r.max()), 2),
}
os.makedirs("data", exist_ok=True)
with open("data/mqtt_latency.json", "w") as f:
    json.dump(result, f, indent=2)
for k, v in result.items():
    print(f"{k:14s} {v}")
print("saved data/mqtt_latency.json")
