"""Bring-up step 6: show the microphone level for 10 s. Clap or close a door to see a spike."""
import time

import numpy as np
import sounddevice as sd

levels = []
def cb(indata, frames, t, status):
    rms = float(np.sqrt(np.mean(indata ** 2)) + 1e-9)
    levels.append(20 * np.log10(rms))
    print(f"{levels[-1]:6.1f} dB  " + "#" * int(max(0, levels[-1] + 60)), end="\r")

# the SunFounder USB mic records only at 44.1 / 48 kHz (16 kHz fails with "Invalid sample rate")
with sd.InputStream(samplerate=48000, channels=1, callback=cb):
    time.sleep(10)
print(f"\nfloor ~{np.percentile(levels, 10):.1f} dB, peak {max(levels):.1f} dB")
