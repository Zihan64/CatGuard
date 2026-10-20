"""Bring-up step 4: sweep the IR LED 0 -> 100% -> 0 on GPIO 18.

Point a phone camera at the LED: most phones see 940 nm as a faint purple glow.
Do not stare into the LED at close range.
"""
import sys
import time

sys.path.insert(0, ".")
from catguard.sensing.ir_light import IRLight

ir = IRLight(gpio=18)
for duty in [i / 10 for i in range(0, 11)] + [i / 10 for i in range(9, -1, -1)]:
    ir.set(duty)
    print(f"duty {duty:.1f}")
    time.sleep(0.5)
ir.off()
print("done")
