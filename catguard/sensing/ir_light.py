"""940 nm IR LED driven by PWM through a D4184 MOSFET module.

Circuit: 5 V -> 12 ohm 2 W -> LED -> MOSFET OUT- ; MOSFET TRIG <- GPIO (default 18), common ground.

Modes:
- ``auto``: on at ``duty_night`` when the frame is dark, off when bright (with hysteresis,
  because the LED itself brightens the frame).
- ``on`` / ``off``: manual override from the dashboard.
"""
import logging

log = logging.getLogger("catguard.ir")


class IRLight:
    def __init__(self, gpio: int = 18, pwm_hz: int = 1000, duty_night: float = 0.4,
                 dark_below: float = 40, bright_above: float = 110, mock: bool = False):
        self.duty_night = duty_night
        self.dark_below = dark_below
        self.bright_above = bright_above
        self.mode = "auto"
        self._duty = 0.0
        self._pwm = None
        if not mock:
            try:
                from gpiozero import PWMOutputDevice
                self._pwm = PWMOutputDevice(gpio, frequency=pwm_hz, initial_value=0)
            except Exception as exc:
                log.warning("IR PWM unavailable on GPIO%s: %s (running without IR)", gpio, exc)

    def set(self, duty: float) -> None:
        self._duty = max(0.0, min(1.0, float(duty)))
        if self._pwm is not None:
            self._pwm.value = self._duty

    def set_mode(self, mode: str, duty: float | None = None) -> None:
        if mode not in ("auto", "on", "off"):
            raise ValueError(mode)
        self.mode = mode
        if duty is not None:
            self.duty_night = max(0.0, min(1.0, float(duty)))
        if mode == "on":
            self.set(self.duty_night)
        elif mode == "off":
            self.set(0.0)

    def auto_update(self, brightness: float) -> None:
        """Call once per frame with the mean grey level (0-255)."""
        if self.mode != "auto":
            return
        if self._duty == 0 and brightness < self.dark_below:
            self.set(self.duty_night)
            log.info("IR on (brightness %.0f)", brightness)
        elif self._duty > 0 and brightness > self.bright_above:
            self.set(0.0)
            log.info("IR off (brightness %.0f)", brightness)

    @property
    def duty(self) -> float:
        return self._duty

    @property
    def hardware(self) -> bool:
        return self._pwm is not None
