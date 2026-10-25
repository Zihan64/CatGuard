"""Sense HAT LED face and joystick on Node A.

LED: green = normal, blue = cat in view, amber = watching a drift, red = alert.
Low-light mode is on so the matrix does not light up the room at night.
Joystick middle press acknowledges an alert (the buzzer chirps once to confirm).
"""
import logging

log = logging.getLogger("catguard.hat")

COLORS = {
    "normal": (0, 110, 0),
    "cat": (0, 60, 160),
    "watching": (160, 100, 0),
    "alert": (170, 0, 0),
    "off": (0, 0, 0),
}


class SenseHatUI:
    def __init__(self, low_light: bool = True):
        from sense_hat import SenseHat
        self.hat = SenseHat()
        self.hat.low_light = low_light
        self.status = None

    def show(self, status: str) -> None:
        if status == self.status:
            return
        self.status = status
        try:
            self.hat.clear(COLORS.get(status, COLORS["off"]))
        except Exception as exc:
            log.warning("LED update failed: %s", exc)

    def on_press(self, callback) -> None:
        """Call ``callback()`` on a joystick middle press."""
        def _handler(event):
            if event.action == "pressed":
                callback()
        self.hat.stick.direction_middle = _handler

    def clear(self) -> None:
        self.show("off")
