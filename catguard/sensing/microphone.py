"""USB microphone: rolling noise level and noise-event detection.

We never store audio. The node keeps a rolling RMS level in dB, and emits an event when the
level rises more than ``noise_event_db`` above the rolling floor. Events feed the context check.
"""


class Microphone:
    def __init__(self, cfg):
        self.cfg = cfg

    def start(self) -> None:
        raise NotImplementedError("TODO: sounddevice InputStream with a callback computing RMS per block")

    def level_db(self) -> float:
        raise NotImplementedError

    def poll_event(self) -> dict | None:
        """Return {"noise_db": ..., "duration_s": ...} if an event just ended, else None."""
        raise NotImplementedError
