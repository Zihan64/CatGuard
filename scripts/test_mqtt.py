"""Bring-up step 7: run on Node B to check it reaches Node A's broker.
    python scripts/test_mqtt.py catguard-a.local
"""
import sys
import time

sys.path.insert(0, ".")
from catguard.common.mqtt import Bus

host = sys.argv[1] if len(sys.argv) > 1 else "catguard-a.local"
bus = Bus(host, 1883, "catguard", "node_b")
bus.publish("status", {"hello": "from node_b"})
time.sleep(1)
print(f"published to {host}; check with: mosquitto_sub -h localhost -t 'catguard/#' -v   (on Node A)")
