# Placement

Each node sits on a shelf or cabinet beside the sleeping spot, side-on to the bed so the camera
sees the cat's flank (largest breathing motion).

| Part | Target |
| --- | --- |
| Camera | 0.8–1.5 m from the bed, 0.6–1.2 m high, tilted 30–45° down; whole bed in frame with margin at `tracking.home_deg` |
| Pan-tilt (Node B, Node A car) | level and fixed so it cannot tip when the servos move; the camera faces the bed at `home_deg` |
| BreadVolt + breadboard (Node B) | behind the Pi, out of paw reach; capacitor on the servo rail |
| IR LED (if fitted) | beside the camera, aimed at the bed, never into the lens; start at 30–50 % duty |
| Pi | within ~15 cm of the camera so the stock ribbon has slack for pan/tilt |
| Sense HAT (home layout) | LED face toward the owner, not the bed; dimmed at night |
| BME280 / ENS160 | 10–15 cm from the Pi and the IR LED on short wires |
| Resistor / MOSFET | behind the Pi, resistor not touching plastic |

Rules: soft servo limits (`pan_limits_deg`, `tilt_limits_deg`) so the camera never faces a window
or the LED; loose cable loop; no wires or warm parts within paw reach; node fixed so the cat cannot
knock it off. Node A currently runs on the car, which stays parked with its wheels off.

Node B can run without the pan-tilt (`--mount fixed`); then fix the camera on a stand at the same
height and angle.
