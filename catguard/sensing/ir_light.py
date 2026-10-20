"""940 nm IR LED driven by hardware PWM through a D4184 MOSFET module.

Circuit: 5 V -> 12 Ω 2 W -> LED -> MOSFET OUT- ; MOSFET TRIG <- GPIO (default 18), common ground.
The LED is on only when the room is dark AND the cat is in view, at the lowest usable duty.
"""
from gpiozero import PWMOutputDevice


class IRLight:
    def __init__(self, gpio: int, pwm_hz: int = 1000, duty_night: float = 0.4):
        self._pwm = PWMOutputDevice(gpio, frequency=pwm_hz, initial_value=0)
        self.duty_night = duty_night

    def set(self, duty: float) -> None:
        self._pwm.value = max(0.0, min(1.0, duty))

    def on(self) -> None:
        self.set(self.duty_night)

    def off(self) -> None:
        self.set(0.0)

    @property
    def duty(self) -> float:
        return self._pwm.value
