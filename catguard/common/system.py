"""Pi health readings: CPU temperature and throttling flags (from vcgencmd)."""
import subprocess
import time

_START = time.time()

# Bits reported by `vcgencmd get_throttled`.
THROTTLE_FLAGS = {
    0x1: "under-voltage now",
    0x2: "frequency capped now",
    0x4: "throttled now",
    0x8: "soft temperature limit now",
    0x10000: "under-voltage since boot",
    0x40000: "throttled since boot",
}


def cpu_temp_c() -> float | None:
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return round(int(f.read().strip()) / 1000, 1)
    except (OSError, ValueError):
        return None


def throttled() -> int | None:
    try:
        out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=2).stdout
        return int(out.strip().split("=")[1], 16)
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return None


def describe_throttled(value: int | None) -> list[str]:
    if value is None:
        return []
    return [text for bit, text in THROTTLE_FLAGS.items() if value & bit]


def status() -> dict:
    value = throttled()
    return {
        "cpu_temp_c": cpu_temp_c(),
        "throttled": value,
        "throttle_flags": describe_throttled(value),
        "uptime_s": round(time.time() - _START),
    }
