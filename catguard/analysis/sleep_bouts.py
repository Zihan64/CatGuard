"""Group rest windows into sleep bouts.

A bout starts after ``min_rest_s`` of continuous rest and ends after ``gap_s`` of non-rest.
Each bout records node, start, end, median breathing rate and measurable-time coverage.
"""


class BoutTracker:
    def __init__(self, min_rest_s: int = 120, gap_s: int = 60):
        self.min_rest_s = min_rest_s
        self.gap_s = gap_s

    def update(self, ts: float, state: str, bpm: float | None, quality: float) -> dict | None:
        """Return a finished bout dict when one closes, else None."""
        raise NotImplementedError
