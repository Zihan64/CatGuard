"""Decide whether today's drift is sustained enough to matter.

A single odd day is noise. A change that persists for ``drift_days`` in the same direction
(more sleep, fragmented sleep, new spot, higher resting bpm) becomes a candidate alert,
which then goes through the context check.
"""


class AnomalyDetector:
    def __init__(self, drift_days: int = 3, threshold: float = 2.5):
        self.drift_days = drift_days
        self.threshold = threshold

    def update(self, day: str, scores: dict) -> dict | None:
        """Return {"features": [...], "since": day, "direction": ...} when drift is sustained."""
        raise NotImplementedError
