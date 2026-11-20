"""Point the servos at fixed angles: centring before mounting, and finding home_deg.

    python scripts/aim.py 90 90          # GPIO pan-tilt (Node B, or a breadboard Node A): pan 90, tilt 90
    python scripts/aim.py 85 95          # try an offset; put the result in tracking.home_deg
    python scripts/aim.py --tilt-only 90 # a single servo on GPIO 12
    python scripts/aim.py --pca9685 90 100   # Freenove car: PCA9685 channels 8 (pan) / 9 (tilt)

Uses the node's own servo driver (lgpio, 1 us pulses, 0.5-2.5 ms range). The servos are
released after --hold seconds so they do not buzz; they keep their position unless pushed.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from catguard.actuators.pan_tilt import make_servo  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("angles", type=float, nargs="+", help="pan tilt, or tilt with --tilt-only")
p.add_argument("--pan-gpio", type=int, default=12)
p.add_argument("--tilt-gpio", type=int, default=13)
p.add_argument("--tilt-only", action="store_true", help="one servo on GPIO 12")
p.add_argument("--hold", type=float, default=1.5)
p.add_argument("--pca9685", action="store_true", help="servos on a PCA9685 (Freenove car): pins are channels")
a = p.parse_args()
driver = "pca9685" if a.pca9685 else "gpio"
if a.pca9685 and a.pan_gpio == 12 and a.tilt_gpio == 13:
    a.pan_gpio, a.tilt_gpio = 8, 9
unit = "channel" if a.pca9685 else "GPIO"
Servo = lambda pin: make_servo(pin, driver)  # noqa: E731

if a.tilt_only:
    servos = [(f"tilt ({unit} {a.pan_gpio})", Servo(a.pan_gpio), a.angles[0])]
else:
    pan, tilt = (a.angles + [90.0])[:2]
    servos = [(f"pan ({unit} {a.pan_gpio})", Servo(a.pan_gpio), pan),
              (f"tilt ({unit} {a.tilt_gpio})", Servo(a.tilt_gpio), tilt)]

for name, servo, angle in servos:
    servo.angle = angle
    print(f"{name} -> {servo.angle:.1f} deg ({servo.pulse_us} us)")
time.sleep(a.hold)
for _, servo, _ in servos:
    servo.close()
print("released")
