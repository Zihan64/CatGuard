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
import os
import re
import select
import shutil
import subprocess
import threading
import time
from collections import deque

import numpy as np

log = logging.getLogger("catguard.mic")

RATES = (48000, 44100, 32000, 16000)
ARECORD_BUFFER_US = 2_000_000   # ALSA buffer for arecord: rides out 2 s of a busy Python process
STALL_S = 5.0                   # no audio this long -> restart the capture


class Microphone:
    """Capture runs in an ``arecord`` subprocess when it is available (the default on the Pi).

    Why not PortAudio: with a fixed 0.25 s block, PortAudio's ALSA backend keeps only two periods
    of buffer, overflows many times a minute on the C-Media USB mic even on an idle Pi, and now and
    then fails to recover: the callback stops for good (seen 42 times in one night, 2026-11-24).
    arecord is a separate process with its own 2 s buffer, unaffected by the GIL, and the reader
    thread below restarts it if audio stops for ``STALL_S`` (also after the mic is re-plugged).
    PortAudio (sounddevice) is the fallback, with its own buffering left to it.
    """

    def __init__(self, device=None, noise_event_db: float = 15.0, block_s: float = 0.25,
                 floor_window_s: float = 60.0, end_hold_s: float = 0.5, max_event_s: float = 60.0,
                 warmup_s: float = 5.0, backend: str = "auto"):
        self.device = device
        self.backend = backend      # "auto" (arecord if installed), "arecord" or "portaudio"
        self.noise_event_db, self.block_s = noise_event_db, block_s
        self.end_hold_s, self.max_event_s, self.warmup_s = end_hold_s, max_event_s, warmup_s
        self._hist: deque = deque(maxlen=max(8, int(floor_window_s / block_s)))
        self._lock = threading.Lock()
        self._events: deque = deque(maxlen=50)
        self._since_read: list[float] = []
        self._event = None          # {"start", "peak", "quiet_since", "floor"} while one is running
        self._stream = None         # PortAudio stream
        self._proc = None           # arecord process
        self._thread = None
        self._running = False
        self._acc = []              # PortAudio: samples gathered towards one block
        self._acc_n = 0
        self._t0 = 0.0
        self.samplerate = None
        self.name = ""
        self.restarts = 0

    # -- lifecycle -------------------------------------------------------------
    def start(self) -> None:
        use_arecord = self.backend == "arecord" or (
            self.backend == "auto" and shutil.which("arecord") and not isinstance(self.device, int))
        if use_arecord:
            found = self._alsa_device()
            if found is None:
                raise RuntimeError(f"no ALSA capture device found{f' matching {self.device!r}' if self.device else ''}")
            self.name = found[1]
            self.samplerate = RATES[0]          # plughw converts if the card runs at another rate
            self._t0 = time.time()
            self._running = True
            self._thread = threading.Thread(target=self._arecord_loop, name="mic", daemon=True)
            self._thread.start()
            log.info("Microphone: %s (%s via arecord) at %d Hz, event at +%g dB over background",
                     self.name, found[0], self.samplerate, self.noise_event_db)
            return
        self._start_portaudio()

    def stop(self) -> None:
        self._running = False
        if self._proc:
            self._kill_proc()
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None
        if self._stream:
            self._stream.abort()            # stop() can hang when the ALSA stream is stuck
            self._stream.close()
            self._stream = None

    # -- arecord backend ---------------------------------------------------------------
    def _alsa_device(self) -> tuple[str, str] | None:
        """(``plughw:card,dev``, name) of the first capture device whose `arecord -l` line
        contains ``device`` (case-insensitive), or the first one when ``device`` is empty.
        Looked up again on every restart, so a re-plugged mic on a new card number is found."""
        try:
            out = subprocess.run(["arecord", "-l"], capture_output=True, text=True, timeout=5).stdout
        except Exception:
            return None
        for m in re.finditer(r"^card (\d+): [^\[]*\[([^\]]*)\], device (\d+):.*$", out, re.M):
            if not self.device or str(self.device).lower() in m.group(0).lower():
                return f"plughw:{m.group(1)},{m.group(3)}", m.group(2)
        return None

    def _arecord_loop(self) -> None:
        nbytes = int(self.samplerate * self.block_s) * 2        # S16_LE mono
        first = True
        while self._running:
            found = self._alsa_device()
            if found is None:
                log.warning("Microphone not found; retrying in %gs", STALL_S)
                time.sleep(STALL_S)
                continue
            if not first:
                self.restarts += 1
                log.warning("Microphone capture restarted (%d so far) on %s", self.restarts, found[0])
            first = False
            self._proc = subprocess.Popen(
                ["arecord", "-q", "-D", found[0], "-f", "S16_LE", "-r", str(self.samplerate), "-c", "1",
                 "-t", "raw", "-B", str(ARECORD_BUFFER_US)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
            threading.Thread(target=self._log_stderr, args=(self._proc,), name="mic-err", daemon=True).start()
            fd = self._proc.stdout.fileno()
            buf = bytearray()
            while self._running:
                ready, _, _ = select.select([fd], [], [], STALL_S)
                if not ready:
                    log.warning("Microphone: no audio for %gs", STALL_S)
                    break
                chunk = os.read(fd, 65536)
                if not chunk:
                    log.warning("Microphone: arecord exited (code %s)", self._proc.poll())
                    break
                buf += chunk
                while len(buf) >= nbytes:
                    block = np.frombuffer(bytes(buf[:nbytes]), dtype=np.int16).astype(np.float64) / 32768.0
                    del buf[:nbytes]
                    self.feed(_rms_db(block), time.time())
            self._kill_proc()
            if self._running:
                time.sleep(1)

    def _kill_proc(self) -> None:
        p, self._proc = self._proc, None
        if p and p.poll() is None:
            p.kill()
            try:
                p.wait(timeout=2)
            except Exception:
                pass

    @staticmethod
    def _log_stderr(proc) -> None:
        for line in proc.stderr:
            text = line.decode(errors="replace").strip()
            if text:
                log.warning("arecord: %s", text)       # e.g. "overrun!!! (at least 12 ms long)"

    # -- PortAudio fallback ----------------------------------------------------------
    def _start_portaudio(self) -> None:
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
        # blocksize 0 + high latency: PortAudio picks its own period. A fixed 0.25 s block overflowed
        # constantly on the USB mic; blocks of block_s are gathered in the callback instead.
        self._stream = sd.InputStream(device=dev, samplerate=self.samplerate, channels=1, dtype="float32",
                                      blocksize=0, latency="high", callback=self._callback)
        self._stream.start()
        log.info("Microphone: %s at %d Hz (PortAudio), event at +%g dB over background", self.name,
                 self.samplerate, self.noise_event_db)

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

    def _callback(self, indata, frames, t, status) -> None:
        self._acc.append(indata[:, 0].astype(np.float64))
        self._acc_n += frames
        need = int(self.samplerate * self.block_s)
        if self._acc_n >= need:
            data = np.concatenate(self._acc)
            self._acc, self._acc_n = [data[need:]], len(data) - need
            self.feed(_rms_db(data[:need]), time.time())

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


def _rms_db(x) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-9))


def _energy_mean(dbs: list[float]) -> float | None:
    """Average of dB values by energy (a short bang counts, unlike a plain mean of dB)."""
    if not dbs:
        return None
    return float(10 * np.log10(np.mean(np.power(10.0, np.asarray(dbs) / 10))))


def describe(ev: dict) -> str:
    return (f"Noise: {ev['above_db']:g} dB above background for {ev['duration_s']:g} s "
            f"(peak {ev['peak_db']:g} dBFS)")
