# Placement

Each node sits on a shelf or cabinet beside the sleeping spot, side-on to the bed so the camera
sees the cat's flank (largest breathing motion).

| Part | Target |
| --- | --- |
| Camera | 0.8–1.5 m from the bed, 0.6–1.2 m high, tilted 30–45° down; whole bed in frame with margin |
| IR LED | beside the camera, aimed at the bed, never into the lens; start at 30–50 % duty |
| Pi | within ~15 cm of the camera so the stock ribbon has slack for pan/tilt |
| Microphone | at the shelf edge on a short extension, away from the Pi fan |
| Sense HAT | LED face toward the owner, not the bed; dimmed at night |
| ENS160 / BME280 | 10–15 cm from the Pi and the IR LED on short wires |
| Resistor / MOSFET | behind the Pi, resistor not touching plastic |

Rules: soft servo limits so the camera never faces a window or the LED; loose cable loop;
no wires or warm parts within paw reach; node fixed so the cat cannot knock it off.
