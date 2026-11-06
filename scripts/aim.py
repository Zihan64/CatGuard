"""Point the servos at fixed angles: centring before mounting, and finding home_deg.

    python scripts/aim.py 90 90          # Node A: pan 90, tilt 90 (straight ahead)
    python scripts/aim.py 85 95          # try an offset; put the result in tracking.home_deg
    python scripts/aim.py --tilt-only 90 # Node B: tilt on GPIO 12

Uses the node's own servo driver (lgpio, 1 us pulses, 0.5-2.5 ms range). The servos are
released after --hold seconds so they do not buzz; they keep their position unless pushed.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from catguard.actuators.pan_tilt import Servo  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("angles", type=float, nargs="+", help="pan tilt (Node A) or tilt (with --tilt-only)")
p.add_argument("--pan-gpio", type=int, default=12)
p.add_argument("--tilt-gpio", type=int, default=13)
p.add_argument("--tilt-only", action="store_true", help="one servo (Node B) on GPIO 12")
p.add_argument("--hold", type=float, default=1.5)
a = p.parse_args()

if a.tilt_only:
    servos = [(f"tilt (GPIO {a.pan_gpio})", Servo(a.pan_gpio), a.angles[0])]
else:
    pan, tilt = (a.angles + [90.0])[:2]
    servos = [(f"pan (GPIO {a.pan_gpio})", Servo(a.pan_gpio), pan),
              (f"tilt (GPIO {a.tilt_gpio})", Servo(a.tilt_gpio), tilt)]

for name, servo, angle in servos:
    servo.angle = angle
    print(f"{name} -> {servo.angle:.1f} deg ({servo.pulse_us} us)")
time.sleep(a.hold)
for _, servo, _ in servos:
    servo.close()
print("released")
