"""Sense HAT LED face and joystick on Node A.

LED: green = normal, amber = watching a drift, red = alert; dimmed during quiet hours.
Joystick: press to acknowledge/snooze an alert (buzzer chirps once to confirm).
"""

COLORS = {"normal": (0, 120, 0), "watching": (160, 100, 0), "alert": (160, 0, 0), "off": (0, 0, 0)}


class SenseHatUI:
    def __init__(self, low_light: bool = True):
        from sense_hat import SenseHat
        self.hat = SenseHat()
        self.hat.low_light = low_light

    def show(self, status: str) -> None:
        self.hat.clear(COLORS[status])

    def on_press(self, callback) -> None:
        """Call ``callback()`` on a joystick middle press."""
        def _handler(event):
            if event.action == "pressed" and event.direction == "middle":
                callback()
        self.hat.stick.direction_middle = _handler
