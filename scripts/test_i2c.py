"""Bring-up step 3: list I2C devices and name the ones we expect."""
import subprocess

KNOWN = {
    0x1c: "Sense HAT magnetometer", 0x6a: "Sense HAT IMU", 0x5c: "Sense HAT pressure",
    0x5f: "Sense HAT humidity", 0x46: "Sense HAT LED/joystick", 0x29: "Sense HAT colour (v2)",
    0x53: "ENS160 air quality", 0x52: "ENS160 (alt address)", 0x38: "AHT21 temp/humidity",
    0x76: "BME280", 0x77: "BME280 (alt address)",
    0x40: "PCA9685 servo/PWM driver (Freenove car shield)", 0x70: "PCA9685 all-call address",
}

out = subprocess.run(["i2cdetect", "-y", "1"], capture_output=True, text=True).stdout
print(out)
found = []
for line in out.splitlines()[1:]:
    row = line.split(":")[0]
    for i, tok in enumerate(line.split(":")[1].split()):
        if tok != "--":
            found.append(int(row, 16) + i)
for addr in sorted(found):
    print(f"0x{addr:02x}: {KNOWN.get(addr, 'unknown device')}")
