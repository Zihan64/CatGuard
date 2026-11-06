"""Group rest samples into sleep bouts.

A bout is a run of "resting" samples lasting at least ``min_rest_s``. Short interruptions
(a stretch, an ear flick, one missed detection) shorter than ``gap_s`` do not end it. Each bout
records start, end, median breathing rate and coverage: the fraction of its samples that had a
breathing reading, which says how much of the bout the rate is based on.
"""
import statistics


class BoutTracker:
    def __init__(self, min_rest_s: int = 120, gap_s: int = 60):
        self.min_rest_s = min_rest_s
        self.gap_s = gap_s
        self._reset()

    def _reset(self) -> None:
        self._start: float | None = None
        self._last_rest = 0.0
        self._n = 0
        self._bpms: list[float] = []

    def update(self, ts: float, state: str, bpm: float | None, quality: float | None = None) -> dict | None:
        """Feed one sample. Returns a finished bout dict when one closes, else None."""
        if state == "resting":
            if self._start is None:
                self._start = ts
            self._last_rest = ts
            self._n += 1
            if bpm:
                self._bpms.append(float(bpm))
            return None
        if self._start is not None and ts - self._last_rest >= self.gap_s:
            return self._close()
        return None

    def current(self, now: float) -> dict | None:
        """The bout in progress, if it is already long enough to count."""
        if self._start is None or now - self._last_rest >= self.gap_s:
            return None
        if self._last_rest - self._start < self.min_rest_s:
            return None
        return {**self._stats(), "open": True}

    def close(self) -> dict | None:
        """End any bout in progress (e.g. at shutdown)."""
        return self._close() if self._start is not None else None

    def _close(self) -> dict | None:
        bout = self._stats() if self._last_rest - self._start >= self.min_rest_s else None
        self._reset()
        return bout

    def _stats(self) -> dict:
        return {"start_ts": self._start, "end_ts": self._last_rest,
                "duration_s": round(self._last_rest - self._start),
                "median_bpm": round(statistics.median(self._bpms), 1) if self._bpms else None,
                "coverage": round(len(self._bpms) / self._n, 2) if self._n else 0.0}
