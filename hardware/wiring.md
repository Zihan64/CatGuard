# Wiring

Physical pin numbers on the 40-pin header. Every supply's ground is tied to a Pi GND pin.

## Node A

| Device | Device pin | Pi pin | Notes |
| --- | --- | --- | --- |
| ENS160 + AHT21 | VIN / GND | 1 (3.3 V) / 9 (GND) | 3.3 V keeps I2C at Pi logic level |
| ENS160 + AHT21 | SDA / SCL | 3 (GPIO2) / 5 (GPIO3) | Shares the bus with the Sense HAT |
| Active buzzer | VCC / GND / I/O | 17 (3.3 V) / 14 (GND) / 11 (GPIO17) | |
| D4184 MOSFET | TRIG / GND | 12 (GPIO18) / 6 (GND) | Hardware PWM |
| D4184 MOSFET | VIN+ / VIN− | 2 (5 V) / 34 (GND) | |
| IR LED | OUT+ → 12 Ω 2 W → LED+ ; LED− → OUT− | | ≈ 0.28 A |
| Pan servo | signal | 32 (GPIO12) | 50 Hz |
| Tilt servo | signal | 33 (GPIO13) | 50 Hz |
| Both servos | V+ / GND | breadboard supply 5 V / GND | supply GND also to Pi pin 39 |
| Camera | ribbon | CAM/DISP 0 | |
| Sense HAT | 40-pin | via stacking header | |

## Node B

| Device | Device pin | Pi pin | Notes |
| --- | --- | --- | --- |
| BME280 | VCC / GND / SDA / SCL | 1 / 9 / 3 / 5 | address 0x76 or 0x77 |
| D4184 MOSFET + IR LED | | as Node A | |
| Tilt servo (MG90S) | signal | 32 (GPIO12) | |
| Tilt servo | V+ / GND | USB power bank 5 V / GND | bank GND also to Pi pin 39 |
| Camera | ribbon | CAM/DISP 0 | |

## Power

- Pi: official 27 W USB-C supply only. Servos never draw from the Pi.
- 470–1000 µF capacitor across each servo rail.
- Node A: `i2cdetect -y 1` should show the Sense HAT addresses plus 0x53 (ENS160) and 0x38 (AHT21).
