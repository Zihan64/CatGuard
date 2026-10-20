"""Active buzzer: one short chirp to confirm a joystick acknowledgement. Silent in quiet hours."""
from time import sleep

from gpiozero import Buzzer as _Buzzer


class Buzzer:
    def __init__(self, gpio: int):
        self._b = _Buzzer(gpio)

    def chirp(self, seconds: float = 0.08) -> None:
        self._b.on()
        sleep(seconds)
        self._b.off()
