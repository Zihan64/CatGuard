"""Bring-up step 5: sweep servos slowly between soft limits.

Servos MUST be on their own 5 V supply with ground tied to the Pi. Watch the Pi's power LED:
if it flickers or the Pi reboots, the servo is drawing from the Pi. Usage:
    python scripts/test_servo.py 12          # one axis on GPIO 12
    python scripts/test_servo.py 12 13       # pan on 12, tilt on 13
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from catguard.actuators.pan_tilt import Servo  # noqa: E402

pins = [int(p) for p in sys.argv[1:]] or [12]
servos = [Servo(p) for p in pins]
for s, p in zip(servos, pins):
    print(f"GPIO {p}: sweeping 60 -> 120 -> 60, then back to 90")
    for a in list(range(60, 121, 2)) + list(range(120, 59, -2)) + list(range(60, 91, 2)):
        s.angle = a
        time.sleep(0.03)
    time.sleep(0.3)
    s.close()
print("done")
