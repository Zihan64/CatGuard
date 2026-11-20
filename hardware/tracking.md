# Servo tracking: bring-up

The camera follows the cat in proportional steps (`catguard/actuators/pan_tilt.py`). It moves only
when the cat has been in view for `settle_s` and sits outside a deadband around the frame centre.
While the cat rests, the deadband widens so the camera stays still for the rest timer and the
breathing estimate; a resting cat is re-centred only if it lies near the edge of the frame. After
every move, activity and breathing pause for `pause_after_move_s` and the breathing window restarts.

Two servo drivers share the same tracker:

| Node | Pan-tilt | Driver | Config |
| --- | --- | --- | --- |
| Node A (car) | Freenove car pan-tilt | PCA9685 on I2C 0x40, channels 8 / 9 (`tracking.driver: pca9685`) | `config/node_a_car.yaml` |
| Node B | XiaoR Geek kit, 2 × SG90 | GPIO 12 / 13 through lgpio, 1 µs pulses (`driver: gpio`, the default) | `config/node_b.yaml` |
| Node A (home layout) | XiaoR Geek kit | GPIO 12 / 13 | `config/node_a.example.yaml` |

## Fixed or pan-tilt: the `mount` switch

Node B can run with or without the pan-tilt:

```yaml
mount: pan_tilt        # or: fixed
```

`python -m nodes.node_b --mount fixed` overrides the config for one run (also works in
`scripts/install_service.sh b config/node_b.yaml --mount fixed`).

- `fixed`: no servo is driven and GPIO 12 / 13 are left alone. The dashboard hides Node B's aim and
  mode buttons and shows **Camera: fixed mount**.
- `pan_tilt`: tracking as described here. If the servos cannot be opened, the node logs a warning
  and runs fixed.
- When the node stops, it parks the camera at `tracking.home_deg` and releases the servos, so it can
  be lifted off the pan-tilt.

A config without `mount` (Node A) is `pan_tilt` when `tracking.enabled` is true, otherwise fixed.

Do the steps below in order. Each one catches a different mistake before it can cost a recording.

## 1. Servos alone

```bash
python scripts/test_servo.py 12 13           # GPIO servos (Node B): sweep 60-120 deg, back to 90
python scripts/aim.py --pca9685 110 100      # car: pan channel 8, tilt channel 9
```

With GPIO servos the Pi's power LED must not flicker; if it does, the servos are drawing from the
Pi or the BreadVolt ground is not tied to the Pi (see [wiring.md](wiring.md)).

## 2. Centre, then mount

```bash
python scripts/aim.py 90 90                  # GPIO: pan on 12, tilt on 13
```

With the horns off, fit each horn so the camera faces straight ahead at that position, then fix the
camera board (M2 screws or tape) close to the tilt axis. Leave the ribbon a loose loop so it does
not pull at the pan limits. Try nearby angles (`aim.py 85 95`) until the view is straight and level
and put them in `tracking.home_deg`. The node homes the servos there at start-up and the dashboard's
**Centre** button returns there.

On the car the horns are already fitted: straight ahead is pan ≈ 110°, so `home_deg: [110, 100]`.

## 3. Directions (dry run)

Start with `tracking.move: false` (the example configs do). Start the node, open the dashboard and
use the arrows under that node's camera:

- **▶** must turn the view to the right, **▼** must tilt it down.
- If one is reversed, set `pan_invert: true` or `tilt_invert: true` for that axis and restart.
  (The car's pan servo is reversed: `pan_invert: true`.)

The arrows and the tracker share the same convention, so once the arrows are right, tracking is too.

## 4. Dry-run tracking

Click **Person** (or set `target: person`) and walk to the left and right of the frame. The node log
should print `aim (dry run): would move pan -6.0 ...` with the sign pointing toward you, and nothing
while you stand inside the grey box drawn in the middle of the stream.

## 5. Live tracking

Click **Track** on the dashboard (or set `move: true` in the config so it survives a restart). Walk
slowly across the room: the camera should step after you and stop once you are inside the grey box.
Check:

- no back-and-forth hunting (if it hunts: lower `gain` or raise `deadband`);
- it stops cleanly at the soft limits (`pan_limits_deg`, `tilt_limits_deg`);
- the dashboard's **Camera** row counts moves and shows the last step.

Then click **Cat** again. With the cat asleep, the camera should not move at all unless the cat is
near the edge, and the rest timer must keep counting through any re-centre.

The dashboard buttons (◀▲▼▶ Centre, Track / Dry run, Cat / Person) appear for every node that is
tracking; for Node B they call `POST /api/aim` and `POST /api/mode` on Node B's port 8081. They are
not saved: after a restart the node uses the config again.

## Tuning reference

| Key | Default | Car config | Effect |
|---|---|---|---|
| `deadband` | 0.10 | 0.10 | Fraction of the frame around the centre where nothing moves |
| `rest_deadband` | 0.30 | 0.10 | Same while resting; larger = fewer moves during sleep (the car demo re-centres a still photo) |
| `gain` | 0.5 | 0.5 | Fraction of the angular error corrected per step |
| `max_step_deg` | 8 | 8 | Largest single step |
| `settle_s` | 1.0 | 0.5 | Cat must be seen this long before the camera moves |
| `cooldown_s` | 0.8 | 0.6 | Minimum time between steps; keep above `pause_after_move_s` |
| `pause_after_move_s` | 0.6 | 0.4 | Activity and breathing paused while the image settles |
| `hfov_deg` / `vfov_deg` | 66 / 41 | 79 / 48 | Field of view used to turn pixels into degrees; must match the lens and sensor mode |

In simulation the defaults keep a cat walking at up to 20 °/s in view, with no overshoot.
