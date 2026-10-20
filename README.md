# CatGuard

> **Status: in development.** CatGuard is our final project for EE 497 (Embedded Systems
> Application Development) at Penn State, Fall 2026. This repository holds the project
> framework while we build it. Trained models, mount files, evaluation results and a
> write-up will be published here when the project is complete (target: December 2026).

CatGuard is a contactless monitor that watches a cat's sleep to catch health problems early.
Two Raspberry Pi 5 nodes sit beside the cat's favourite sleeping spots, track when and how the
cat rests, learn what is normal for *that* cat, and alert the owner when the pattern drifts,
after first ruling out household causes such as noise, light or visitors.

Nothing is attached to the cat. Processing happens on the Pi; no continuous video leaves the home.

## How it works

```
TRACK ──────────▶ LEARN ──────────▶ DETECT ──────────▶ ALERT
rest time,        per-cat sleep     sustained drift    LED + Telegram,
nap count,        baseline from     from baseline,     with what changed
breathing rate    the first weeks   minus household    and since when
                                    causes
```

Sleep is the signal; health is the goal. CatGuard is not a sleep tracker. It compares the cat
to itself and flags changes for the owner to discuss with a vet. It does not diagnose.

## System architecture

| | Node A (main bed, hub) | Node B (second spot) |
| --- | --- | --- |
| Compute | Raspberry Pi 5 + Sense HAT | Raspberry Pi 5 |
| Camera | IMX708 NoIR, 120°, on a 2-axis pan-tilt | IMX708 NoIR, 120°, tilt-only mount |
| IR light | 940 nm 3 W LED, PWM via MOSFET | same |
| Sound | USB microphone | USB microphone |
| Environment | Sense HAT (light, T/RH/P), ENS160 + AHT21 (air) | BME280 (T/RH/P) |
| Role | Detection, sleep bouts, baseline, context check, SQLite, Flask dashboard, Telegram alerts, MQTT broker | Detection and environment readings, published to Node A over MQTT |

The full wiring, placement and power plan lives in [`hardware/`](hardware/).

## Repository layout

```
catguard/            Python package shared by both nodes
  common/            config loading, MQTT client, logging
  sensing/           camera, microphone, environment sensors, IR light
  perception/        cat detection, rest/active classifier, breathing rate
  analysis/          sleep bouts, per-cat baseline, anomaly score, context check
  actuators/         Sense HAT LED/joystick, pan-tilt, buzzer
  storage/           SQLite schema and access
  alerts/            Telegram notifications
  web/               Flask dashboard
nodes/               entry points: node_a.py (hub), node_b.py (satellite)
config/              example YAML configs for each node
scripts/             bring-up and hardware test scripts
training/            clip labeling and model training (run off-device)
systemd/             service units for unattended operation
hardware/            BOM, wiring, placement, mount files
```

## Getting started (bring-up)

Each step has a script in `scripts/`; pass it before moving to the next.

1. Flash Raspberry Pi OS (64-bit) on both nodes, enable SSH and I2C.
2. `scripts/test_camera.py` — live preview with autofocus.
3. `scripts/test_i2c.py` — all expected I2C addresses present.
4. `scripts/test_ir.py` — sweep the IR LED; check with a phone camera.
5. `scripts/test_servo.py` — sweep servos between soft limits; the Pi must not reset.
6. `scripts/test_mic.py` — record a few seconds and check the level.
7. `scripts/test_mqtt.py` — Node B reaches Node A's broker.
8. Copy `config/node_a.example.yaml` to `config/node_a.yaml` (same for B), fill in the values, and run `python -m nodes.node_a`.

```bash
sudo apt install -y python3-picamera2 python3-opencv mosquitto
python3 -m venv --system-site-packages .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Roadmap

- [x] Proposal and hardware request (Sep–Oct 2026)
- [x] Parts ordered; repository framework
- [ ] Hardware bring-up on both nodes
- [ ] Clip recording and labeling; cat detection and rest classifier
- [ ] End-to-end MVP: track, store, display, alert
- [ ] Two weeks of baseline data; context check; accuracy study vs. manual breath counts
- [ ] Demo video, final report, public release

## Team

Zihan Zhao (perception and models) and Aditya Mitra (hardware and system).
Instructor: Dr. Xiaozhen Wang, Penn State EE 497.

## License

MIT. See [LICENSE](LICENSE).
