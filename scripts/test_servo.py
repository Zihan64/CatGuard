"""Bring-up step 5: sweep servos slowly between soft limits.

Servos MUST be on their own 5 V supply with ground tied to the Pi. Watch the Pi's power LED:
if it flickers or the Pi reboots, the servo is drawing from the Pi. Usage:
    python scripts/test_servo.py 12          # one axis on GPIO 12
    python scripts/test_servo.py 12 13       # pan on 12, tilt on 13
"""
import sys
import time

from gpiozero import AngularServo

pins = [int(p) for p in sys.argv[1:]] or [12]
servos = [AngularServo(p, min_angle=0, max_angle=180) for p in pins]
for s, p in zip(servos, pins):
    print(f"GPIO {p}: sweeping 60 -> 120 -> 60")
    for a in list(range(60, 121, 5)) + list(range(120, 59, -5)):
        s.angle = a
        time.sleep(0.05)
    s.detach()
print("done")
