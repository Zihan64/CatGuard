"""Per-cat baseline: what normal looks like for this cat.

After ``warmup_days`` of data, compute per-day features (total rest, bout count, longest bout,
night-time fraction, spot preference, median resting bpm) and keep a rolling distribution
(median and MAD) for each. The baseline updates slowly so a real change is not absorbed.
"""


class Baseline:
    def __init__(self, warmup_days: int = 14):
        self.warmup_days = warmup_days

    def ready(self) -> bool:
        raise NotImplementedError

    def day_features(self, bouts: list[dict]) -> dict:
        raise NotImplementedError

    def score(self, features: dict) -> dict:
        """Per-feature z-like scores against the rolling distribution."""
        raise NotImplementedError
