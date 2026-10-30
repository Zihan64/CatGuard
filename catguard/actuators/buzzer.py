"""Active buzzer: one short chirp to confirm a joystick acknowledgement. Silent in quiet hours.

The module we use is "low-level triggered" (低电平触发): the I/O pin pulls a PNP transistor on,
so LOW = sound and HIGH = silent. Power its VCC from 3.3 V, not 5 V, or a 3.3 V "high" cannot
fully switch it off. GPIO17 is pulled low at boot, so the buzzer sounds until this code (or
`gpio=17=op,dh` in /boot/firmware/config.txt) drives the pin high.
"""
from time import sleep

from gpiozero import Buzzer as _Buzzer


class Buzzer:
    def __init__(self, gpio: int = 17, active_low: bool = True):
        self._b = _Buzzer(gpio, active_high=not active_low, initial_value=False)

    def chirp(self, seconds: float = 0.08) -> None:
        self._b.on()
        sleep(seconds)
        self._b.off()

    def close(self) -> None:
        self._b.close()
