# CatGuard

> **Status: in development.** The code here is the working framework while we build it.
> Trained models, mount files, evaluation results and a write-up will be published here
> when the project is complete (target: December 2026).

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

## Getting started

### Try it without hardware

Mock mode runs the full pipeline (camera, detector, MQTT, dashboard) with simulated data on
any machine with Python 3.10+. Running both nodes also needs an MQTT broker on `localhost:1883`.

```bash
pip install numpy opencv-python paho-mqtt flask pyyaml
python -m nodes.node_a --mock          # dashboard at http://localhost:8080
python -m nodes.node_b --mock          # optional second node
```

### On the Raspberry Pi

```bash
sudo apt install -y python3-picamera2 python3-opencv python3-lgpio python3-sense-hat \
                    libportaudio2 mosquitto mosquitto-clients
python3 -m venv --system-site-packages .venv && source .venv/bin/activate
pip install -r requirements.txt
scripts/get_models.sh                  # COCO SSD MobileNet (cat + person)
cp config/node_a.example.yaml config/node_a.yaml   # on Node A; node_b on Node B
python -m nodes.node_a                 # Node A: dashboard at http://catguard-a.local:8080
python -m nodes.node_b                 # Node B: publishes to Node A, stream on :8081
```

Node A runs the Mosquitto broker. Mosquitto 2 only listens on localhost by default, so add a
LAN listener (`listener 1883` and `allow_anonymous true`) in `/etc/mosquitto/conf.d/catguard.conf`
on a trusted home network.

Useful extras:

- `python -m nodes.node_a --video clip.mp4` runs the real detector on a recorded clip.
- `python scripts/benchmark_detector.py` measures detector latency, fps and CPU temperature on the Pi
  and writes `data/benchmark.json`.

### Hardware bring-up

Each step has a script in `scripts/`; pass it before moving to the next.

1. Flash Raspberry Pi OS (64-bit) on both nodes, enable SSH and I2C.
2. `scripts/test_camera.py`: live preview with autofocus.
3. `scripts/test_i2c.py`: all expected I2C addresses present.
4. `scripts/test_ir.py`: sweep the IR LED; check with a phone camera.
5. `scripts/test_servo.py`: sweep servos between soft limits; the Pi must not reset. Then follow
   [hardware/tracking.md](hardware/tracking.md) to set directions and turn on tracking.
6. `scripts/test_mic.py`: record a few seconds and check the level.
7. `scripts/test_mqtt.py`: Node B reaches Node A's broker.

## What works today

- Live camera on both nodes (picamera2), with cat and person detection on-device (TFLite).
- Rest vs. active from motion energy inside the cat's box (placeholder until the trained classifier).
- Node B → Node A over MQTT (vision, environment, Pi health), with auto-reconnect.
- Flask dashboard: both live streams, per-node readings, IR control, event log, Telegram test alert.
- IR light with automatic day/night switching by scene brightness.
- Sense HAT status LED and joystick acknowledge.
- Breathing rate from video while the cat rests.
- Pan-tilt tracking: the camera re-centres on the cat and holds still while it rests.
- History in SQLite on Node A (both nodes, every 10 s), sleep bouts, and a 6 h / 24 h / 7 day
  trend view on the dashboard. `scripts/export_history.py` exports CSVs and a per-day summary.

## Roadmap

- [x] Proposal and hardware request (Sep–Oct 2026)
- [x] Parts ordered; repository framework
- [x] Two-node pipeline: camera, cat/person detection, MQTT, live dashboard, Telegram
- [ ] Hardware bring-up: IR light, servos, environment sensors, microphone
- [ ] Clip recording and labeling; trained rest classifier
- [x] Breathing rate from video
- [x] Servo tracking; sleep bouts; SQLite history and trend view
- [ ] Per-cat baseline, anomaly score
- [ ] Two weeks of baseline data; context check; accuracy study vs. manual breath counts
- [ ] Demo video, final report, public release

## Team

Zihan Zhao and Aditya Mitra, Penn State University

## License

MIT. See [LICENSE](LICENSE).
