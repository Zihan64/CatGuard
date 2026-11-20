"""USB microphone: rolling noise level and noise-event detection.

We never store audio. Each ``block_s`` block is reduced to one RMS level in dBFS (0 = the
loudest the mic can record, so a quiet room reads around -40). The background floor is the 20th
percentile of the last ``floor_window_s`` of blocks; a noise event starts when a block is
``noise_event_db`` above that floor and ends after ``end_hold_s`` below it. The floor is frozen
during an event so a long noise does not hide itself. Events feed the event log now and the
context check later.

The SunFounder USB mic only records at 44.1 or 48 kHz, so those are tried first.
"""
import logging
import threading
import time
from collections import deque

import numpy as np

log = logging.getLogger("catguard.mic")

RATES = (48000, 44100, 32000, 16000)


class Microphone:
    def __init__(self, device=None, noise_event_db: float = 15.0, block_s: float = 0.25,
                 floor_window_s: float = 60.0, end_hold_s: float = 0.5, max_event_s: float = 60.0,
                 warmup_s: float = 5.0):
        self.device = device
        self.noise_event_db, self.block_s = noise_event_db, block_s
        self.end_hold_s, self.max_event_s, self.warmup_s = end_hold_s, max_event_s, warmup_s
        self._hist: deque = deque(maxlen=max(8, int(floor_window_s / block_s)))
        self._lock = threading.Lock()
        self._events: deque = deque(maxlen=50)
        self._since_read: list[float] = []
        self._event = None          # {"start", "peak", "quiet_since", "floor"} while one is running
        self._stream = None
        self._t0 = 0.0
        self.samplerate = None
        self.name = ""

    # -- lifecycle -------------------------------------------------------------
    def start(self) -> None:
        import sounddevice as sd    # apt: libportaudio2; pip: sounddevice
        dev = self._pick_device(sd)
        info = sd.query_devices(dev, "input")
        self.name = info["name"]
        for rate in RATES:
            try:
                sd.check_input_settings(device=dev, samplerate=rate, channels=1)
            except Exception:
                continue
            self.samplerate = rate
            break
        if self.samplerate is None:
            raise RuntimeError(f"{self.name}: no supported sample rate among {RATES}")
        self._t0 = time.time()
        self._stream = sd.InputStream(device=dev, samplerate=self.samplerate, channels=1, dtype="float32",
                                      blocksize=int(self.samplerate * self.block_s), callback=self._callback)
        self._stream.start()
        log.info("Microphone: %s at %d Hz, event at +%g dB over background", self.name, self.samplerate,
                 self.noise_event_db)

    def stop(self) -> None:
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def _pick_device(self, sd):
        """``device`` may be an index, part of a name ("USB"), or None for the first input."""
        if isinstance(self.device, int):
            return self.device
        devices = sd.query_devices()
        inputs = [i for i, d in enumerate(devices) if d["max_input_channels"] > 0]
        if self.device:
            inputs = [i for i in inputs if str(self.device).lower() in devices[i]["name"].lower()]
        if not inputs:
            raise RuntimeError(f"no input device found{f' matching {self.device!r}' if self.device else ''}")
        return inputs[0]

    # -- audio thread ----------------------------------------------------------
    def _callback(self, indata, frames, t, status) -> None:
        rms = float(np.sqrt(np.mean(np.square(indata, dtype=np.float64))))
        self.feed(20 * np.log10(rms + 1e-9), time.time())

    def feed(self, db: float, now: float) -> None:
        """One block's level. Separate from the callback so it can be tested without a mic."""
        with self._lock:
            self._since_read.append(db)
            if len(self._since_read) > 10000:
                del self._since_read[:5000]
            ev = self._event
            if ev is None:
                self._hist.append(db)
                if now - self._t0 < self.warmup_s or len(self._hist) < 8:
                    return
                floor = self._floor()
                if db >= floor + self.noise_event_db:
                    self._event = {"start": now - self.block_s, "peak": db, "quiet_since": None, "floor": floor}
                return
            ev["peak"] = max(ev["peak"], db)
            loud = db >= ev["floor"] + self.noise_event_db - 3   # 3 dB hysteresis
            ev["quiet_since"] = None if loud else (ev["quiet_since"] or now)
            ended = ev["quiet_since"] is not None and now - ev["quiet_since"] >= self.end_hold_s
            if ended or now - ev["start"] >= self.max_event_s:
                end = ev["quiet_since"] - self.block_s if ended else now   # timestamps mark block ends
                self._events.append({"ts": ev["start"], "duration_s": round(max(self.block_s, end - ev["start"]), 2),
                                     "peak_db": round(ev["peak"], 1), "floor_db": round(ev["floor"], 1),
                                     "above_db": round(ev["peak"] - ev["floor"], 1)})
                self._event = None

    def _floor(self) -> float:
        return float(np.percentile(self._hist, 20))

    # -- readers -------------------------------------------------------------------
    def level_db(self) -> float | None:
        """Mean level over the last second."""
        with self._lock:
            last = self._since_read[-max(1, int(1 / self.block_s)):]
        return _energy_mean(last)

    def reading(self) -> dict:
        """Levels since the previous call, for the environment record."""
        with self._lock:
            blocks, self._since_read = self._since_read, []
            floor = self._floor() if len(self._hist) >= 8 else None
        if not blocks:
            return {}
        out = {"noise_db": round(_energy_mean(blocks), 1), "noise_peak_db": round(max(blocks), 1)}
        if floor is not None:
            out["noise_floor_db"] = round(floor, 1)
        return out

    def poll_event(self) -> dict | None:
        """The oldest finished noise event not yet collected, else None."""
        with self._lock:
            return self._events.popleft() if self._events else None


def _energy_mean(dbs: list[float]) -> float | None:
    """Average of dB values by energy (a short bang counts, unlike a plain mean of dB)."""
    if not dbs:
        return None
    return float(10 * np.log10(np.mean(np.power(10.0, np.asarray(dbs) / 10))))


def describe(ev: dict) -> str:
    return (f"Noise: {ev['above_db']:g} dB above background for {ev['duration_s']:g} s "
            f"(peak {ev['peak_db']:g} dBFS)")
