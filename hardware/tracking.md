# Servo tracking: bring-up

The camera follows the cat in proportional steps (`catguard/actuators/pan_tilt.py`). It moves only
when the cat has been in view for a second and sits outside a deadband around the frame centre.
While the cat rests, the deadband widens so the camera stays still for the rest timer and the
breathing estimate; a resting cat is re-centred only if it lies near the edge of the frame.
Node A has pan + tilt; Node B has tilt only.

Do these steps in order. Each one catches a different mistake before it can cost a recording.

## 1. Servos alone

```bash
python scripts/test_servo.py 12 13      # Node A (pan, tilt)
python scripts/test_servo.py 12         # Node B (tilt)
```

The Pi's power LED must not flicker; if it does, the servo is drawing from the Pi (see wiring.md).

## 2. Centre, then mount

Run `python scripts/aim.py 90 90` with the horns off (the node also homes the servos to
`tracking.home_deg` at start-up, and the dashboard has a **Centre** button). Fit each horn so the camera faces straight
ahead at that position, then fix the camera board (M2 screws or tape) close to the tilt axis.
Leave the ribbon a loose loop so it does not pull at the pan limits.

## 3. Directions (dry run)

In `config/node_a.yaml` (and `node_b.yaml`), add the `tracking:` block from the example config with
`move: false`. Start the node and use the dashboard arrows:

- **▶** must turn the view to the right, **▼** must tilt it down.
- If one is reversed, set `pan_invert: true` or `tilt_invert: true` for that axis and restart.

The arrows and the tracker share the same convention, so once the arrows are right, tracking is too.

## 4. Dry-run tracking

Still with `move: false`, set `target: person` and walk to the left and right of the frame. The node
log should print `aim (dry run): would move pan -6.0 ...` with the sign pointing toward you, and print
nothing while you stand inside the grey box drawn in the middle of the stream.

## 5. Live tracking

Set `move: true` and restart. Walk slowly across the room: the camera should step after you and stop
once you are inside the grey box. Check:

- no back-and-forth hunting (if it hunts: lower `gain` or raise `deadband`);
- it stops cleanly at the soft limits (`pan_limits_deg`, `tilt_limits_deg`);
- the dashboard's **Camera** row counts moves and shows the last step.

Then set `target: cat` again. With the cat asleep, the camera should not move at all unless the
cat is near the edge, and the rest timer must keep counting through any re-centre.

## Tuning reference

| Key | Default | Effect |
|---|---|---|
| `deadband` | 0.10 | Fraction of the frame around the centre where nothing moves |
| `rest_deadband` | 0.30 | Same while resting; larger = fewer moves during sleep |
| `gain` | 0.5 | Fraction of the angular error corrected per step |
| `max_step_deg` | 8 | Largest single step |
| `cooldown_s` | 0.8 | Minimum time between steps; keep above `pause_after_move_s` |
| `pause_after_move_s` | 0.6 | Activity and breathing paused while the image settles |

In simulation these defaults keep a cat walking at up to 20 °/s in view, with no overshoot.
