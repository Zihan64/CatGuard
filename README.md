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
rest time,        per-cat sleep     sustained drift    Telegram +
nap count,        baseline from     from baseline,     dashboard, with
breathing rate    the first weeks   minus household    what changed
                                    causes
```

Sleep is the signal; health is the goal. CatGuard is not a sleep tracker. It compares the cat
to itself and flags changes for the owner to discuss with a vet. It does not diagnose.

## System architecture

| | Node A (hub) | Node B (second spot) |
| --- | --- | --- |
| Compute | Raspberry Pi 5 (currently the Pi of our Freenove 4WD car) | Raspberry Pi 5 |
| Camera | Camera Module 3 Wide on the car's pan-tilt | IMX708 NoIR, 120°, on a detachable 2-axis pan-tilt (or fixed) |
| Servos | car shield's PCA9685 (I2C 0x40), channels 8 / 9; wheels held off | 2 × SG90 on GPIO 12 / 13, own 5 V supply |
| IR light | removed for now | 940 nm 3 W LED, PWM via MOSFET (optional) |
| Environment | none on the car (Sense HAT in the home layout) | BME280 (T/RH/P), optional |
| Role | Detection, sleep bouts, SQLite history, Flask dashboard, Telegram, MQTT broker | Detection and environment readings, published to Node A over MQTT; serves its stream and aim controls |

Node A runs on the car because the car already has a working pan-tilt camera; the wheels are never
driven. `config/node_a.example.yaml` keeps the original home layout (Sense HAT, GPIO servos, IR
light) for when Node A moves back to a fixed spot. Wiring, placement and power are in
[`hardware/`](hardware/).

## Repository layout

```
catguard/            Python package shared by both nodes
  common/            config loading, MQTT client, logging
  sensing/           camera, microphone, environment sensors, IR light
  perception/        cat detection, rest/active classifier, breathing rate
  analysis/          sleep bouts, per-cat baseline, anomaly score, context check
  actuators/         Sense HAT LED/joystick, pan-tilt, buzzer
  storage/           SQLite schema, recorder and history queries
  alerts/            Telegram notifications
  web/               Flask dashboard
nodes/               entry points: node_a.py (hub), node_b.py (satellite)
config/              example YAML configs for each node
scripts/             bring-up, test, calibration, service and export scripts
training/            clip labeling and model training (run off-device)
systemd/             service unit templates (installed by scripts/install_service.sh)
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
```

Node A (on the car):

```bash
cp config/node_a_car.example.yaml config/node_a_car.yaml
python -m nodes.node_a --config config/node_a_car.yaml    # dashboard at http://<node-a-ip>:8080
```

Node B:

```bash
cp config/node_b.example.yaml config/node_b.yaml          # set mqtt.host to Node A's IP
python -m nodes.node_b                     # on the pan-tilt (mount: pan_tilt in the config)
python -m nodes.node_b --mount fixed       # pan-tilt removed: servos are never driven
```

Node B is detachable: `mount: pan_tilt | fixed` in `config/node_b.yaml`, or `--mount` on the
command line, which wins. When Node B stops (Ctrl-C or `systemctl stop`), it parks the camera at
`tracking.home_deg` and releases the servos, so it can be lifted off the pan-tilt. If the servos
fail to start, it logs a warning and runs fixed.

Node A runs the Mosquitto broker. Mosquitto 2 only listens on localhost by default, so add a
LAN listener (`listener 1883` and `allow_anonymous true`) in `/etc/mosquitto/conf.d/catguard.conf`
on a trusted home network.

To run both nodes unattended and restart them on boot, see [`systemd/`](systemd/):

```bash
bash scripts/install_service.sh a config/node_a_car.yaml
bash scripts/install_service.sh b config/node_b.yaml --mount pan_tilt
```

On a Pi with a desktop, `bash scripts/install_desktop_shortcut.sh` adds a **CatGuard** icon that
starts Node A (if needed) and opens the dashboard full screen, plus **CatGuard Stop**.

Networking: both nodes on the same home Wi-Fi; Node A's hostname is `catguard-a`. The dashboard
is plain `http://`, not `https://`. Campus networks are segmented and may block node-to-node
traffic, and the campus IoT network has been unreliable for the Pi; a phone hotspot works.
Tailscale on Node A gives remote access to the dashboard.

Useful extras:

- `python -m nodes.node_a --video clip.mp4` runs the real detector on a recorded clip.
- `python scripts/benchmark_detector.py` measures detector latency, fps and CPU temperature on the Pi
  and writes `data/benchmark.json`.
- `python scripts/export_history.py --db data/demo_car.db` exports the history as CSVs and a per-day
  summary (default database: `data/catguard.db`).
- `python scripts/demo_follow.py` is a standalone "camera follows the cat" page for the car
  (`config/demo_car_c.yaml`), without MQTT or history.

### Hardware bring-up

Each step has a script in `scripts/`; pass it before moving to the next.

1. Flash Raspberry Pi OS (64-bit) on both nodes, enable SSH and I2C.
2. `scripts/test_camera.py`: live preview with autofocus.
3. `scripts/test_i2c.py`: all expected I2C addresses present.
4. `scripts/test_ir.py`: sweep the IR LED; check with a phone camera (nodes with an IR light).
5. Servos: `python scripts/aim.py 90 90` (Node B, GPIO 12 / 13) or `python scripts/aim.py --pca9685 110 100`
   (car); `scripts/test_servo.py 12 13` sweeps GPIO servos and the Pi must not reset. Then follow
   [hardware/tracking.md](hardware/tracking.md) to set directions and turn on tracking.
6. `scripts/test_mqtt.py <node-a-ip>`: Node B reaches Node A's broker.

## What works today

- Live camera on both nodes (picamera2), with cat and person detection on-device (TFLite).
- Rest vs. active from motion energy inside the cat's box (a heuristic; the trained classifier in
  `perception/rest_classifier.py` is not written yet).
- Breathing rate from video while the cat rests.
- Which cat is it: a coat-colour match inside the detector's box, for homes with more than one cat
  (`perception/cat_identity.py`, off until the config lists a profile per cat).
- Node B → Node A over MQTT (vision, environment, Pi health), with auto-reconnect.
- Flask dashboard: both live streams, per-node readings, camera aim and tracking controls, IR control,
  event log (including every Telegram send and failure), Telegram test alert. A node that is not running shows as offline.
- Pan-tilt tracking: the camera re-centres on the cat and holds still while it rests. Verified on
  Node A (car, PCA9685); Node B's GPIO pan-tilt uses the same code and is detachable.
- History in SQLite on Node A (both nodes, every 10 s), sleep bouts, and a 6 h / 24 h / 7 day
  trend view on the dashboard. `scripts/export_history.py` exports CSVs and a per-day summary.
- IR light with automatic day/night switching by scene brightness, and Sense HAT status LED and
  joystick acknowledge (home layout; neither is on the car).

In progress:

- Telegram: automatic alerts for a node going offline, a camera not detected, an overheating
  or throttled Pi, high resting breathing (fixed threshold, 40/min for 5 min) and the cat unseen
  for 12 h; each is sent once when it starts and once when it clears. Status reports at 09:00
  and 21:00 and on start-up, so a quiet Telegram means CatGuard is down, not that all is well.
  Thresholds and times are under `alerts:` in the Node A config. Alerts from the per-cat
  baseline wait for the anomaly score.
- Ask the bot: send `/status` (or 状态) for the current report, `/photo` (or 照片) for a still from
  each camera. Only the configured chat id gets answers; turn it off with `alerts.commands: false`.
- Per-cat baseline, anomaly score and context check (`analysis/baseline.py`, `anomaly.py`,
  `context_check.py` are interfaces only).
- 24/7 recording at home on both nodes; enclosures.

Not started or cut for now: microphone (`sensing/microphone.py` is a stub), ENS160 air quality
(driver code exists, not wired), buzzer (driver exists, not used), clip labelling and the rest
classifier (`training/` scripts are stubs).

## Roadmap

- [x] Proposal and hardware request (Sep–Oct 2026)
- [x] Parts ordered; repository framework
- [x] Two-node pipeline: camera, cat/person detection, MQTT, live dashboard
- [x] Breathing rate from video
- [x] Servo tracking (verified on the car); sleep bouts; SQLite history and trend view
- [ ] Node B on its pan-tilt at home; both nodes recording 24/7
- [x] Telegram alerts for node, camera and Pi faults, fixed breathing threshold; scheduled reports
- [ ] Telegram alerts from the anomaly score
- [ ] Per-cat baseline, anomaly score, context check
- [ ] Clip labelling and trained rest classifier
- [ ] Two weeks of baseline data; accuracy study vs. manual breath counts
- [ ] Enclosures; demo video, final report, public release

## Team

Zihan Zhao and Aditya Mitra, Penn State University

## License

MIT. See [LICENSE](LICENSE).
