"""Rule out the house before blaming the cat.

Given a candidate anomaly and the environment log for the same days, look for a household
explanation: unusual noise, people present, light at night, temperature or air quality outside
the cat's usual range. If one is found, log it and do not alert. If not, raise the alert.
This is what separates a useful health warning from a noisy one.
"""


class ContextCheck:
    def __init__(self, env_window_days: int = 3):
        self.env_window_days = env_window_days

    def explain(self, anomaly: dict, env_days: list[dict]) -> str | None:
        """Return a short household explanation, or None if nothing explains the change."""
        raise NotImplementedError
