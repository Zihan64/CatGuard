"""Keep a node's pan servo sweeping left and right through its /api/aim nudge endpoint.

    .venv/bin/python scripts/pan_sweep.py                          # Node A, pan 60..160
    .venv/bin/python scripts/pan_sweep.py --lo 70 --hi 150 --step 2 --every 0.2
    .venv/bin/python scripts/pan_sweep.py --pause-on-cat           # hold still while a cat is seen
Ctrl+C (or kill) stops it and sends the camera home.
"""
import argparse
import json
import signal
import sys
import time
import urllib.request

p = argparse.ArgumentParser()
p.add_argument("--url", default="http://localhost:8080")
p.add_argument("--node", default="node_a")
p.add_argument("--lo", type=float, default=60)
p.add_argument("--hi", type=float, default=160)
p.add_argument("--step", type=float, default=3, help="degrees per nudge")
p.add_argument("--every", type=float, default=0.25, help="seconds between nudges")
p.add_argument("--pause-on-cat", action="store_true")
a = p.parse_args()


def post(path, body):
    req = urllib.request.Request(a.url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.load(r)


def vision():
    with urllib.request.urlopen(a.url + "/api/state", timeout=3) as r:
        return json.load(r)["nodes"][a.node]["vision"]


def stop(*_):
    try:
        post("/api/aim", {"action": "home"})
    except Exception:
        pass
    print("stopped, camera sent home", flush=True)
    sys.exit(0)


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)

direction = 1
pan = None
print(f"sweeping pan {a.lo}..{a.hi} step {a.step} every {a.every}s", flush=True)
while True:
    try:
        if pan is None or (a.pause_on_cat and vision().get("cat_present")):
            v = vision()                 # /api/state lags the servo, so only resync here
            pan = v["aim"]["pan"]
            if a.pause_on_cat and v.get("cat_present"):
                pan = None
                time.sleep(0.5)
                continue
        if pan + direction * a.step > a.hi:
            direction = -1
        elif pan + direction * a.step < a.lo:
            direction = 1
        post("/api/aim", {"action": "nudge", "pan": direction * a.step, "tilt": 0})
        pan += direction * a.step
    except Exception as e:          # dashboard restarting etc.: keep trying
        print("error:", e, flush=True)
        pan = None
        time.sleep(2)
    time.sleep(a.every)
