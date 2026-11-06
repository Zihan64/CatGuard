"""Point the servos at fixed angles: centring before mounting, and finding home_deg.

    python scripts/aim.py 90 90          # Node A: pan 90, tilt 90 (straight ahead)
    python scripts/aim.py 85 95          # try an offset; put the result in tracking.home_deg
    python scripts/aim.py --tilt-only 90 # Node B: tilt on GPIO 12

Uses the same 0.5-2.5 ms pulse range as the node. The servos are released after --hold
seconds so they do not buzz; they keep their position unless pushed.
"""
import argparse
import time

from gpiozero import AngularServo

KW = dict(min_angle=0, max_angle=180, min_pulse_width=0.0005, max_pulse_width=0.0025)

p = argparse.ArgumentParser()
p.add_argument("angles", type=float, nargs="+", help="pan tilt (Node A) or tilt (with --tilt-only)")
p.add_argument("--pan-gpio", type=int, default=12)
p.add_argument("--tilt-gpio", type=int, default=13)
p.add_argument("--tilt-only", action="store_true", help="one servo (Node B) on --pan-gpio's pin 12")
p.add_argument("--hold", type=float, default=1.5)
a = p.parse_args()

if a.tilt_only:
    servos = [(f"tilt (GPIO {a.pan_gpio})", AngularServo(a.pan_gpio, **KW), a.angles[0])]
else:
    pan, tilt = (a.angles + [90.0])[:2]
    servos = [(f"pan (GPIO {a.pan_gpio})", AngularServo(a.pan_gpio, **KW), pan),
              (f"tilt (GPIO {a.tilt_gpio})", AngularServo(a.tilt_gpio, **KW), tilt)]

for name, servo, angle in servos:          # keep references: a servo object that is
    servo.angle = max(0.0, min(180.0, angle))  # garbage-collected stops its signal
    print(f"{name} -> {servo.angle:.0f} deg")
time.sleep(a.hold)
for _, servo, _ in servos:
    servo.detach()
print("released")
