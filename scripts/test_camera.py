"""Bring-up step 2: live preview with autofocus. Press Ctrl+C to stop."""
import time

from picamera2 import Picamera2
from libcamera import controls

cam = Picamera2()
cam.configure(cam.create_preview_configuration(main={"size": (1280, 720)}))
cam.set_controls({"AfMode": controls.AfModeEnum.Continuous})
cam.start(show_preview=True)
print("Preview running. Check the whole bed is in frame. Ctrl+C to stop.")
try:
    while True:
        md = cam.capture_metadata()
        print(f"gain={md.get('AnalogueGain', 0):.2f} exposure_us={md.get('ExposureTime', 0)}", end="\r")
        time.sleep(1)
except KeyboardInterrupt:
    cam.stop()
