# Wiring

Physical pin numbers on the 40-pin header. Every separate supply's ground is tied to a Pi GND pin.

## Node A, on the Freenove 4WD car (current, `config/node_a_car.yaml`)

The Pi 5 sits on the car's shield, so there is nothing to wire on a breadboard.

| Device | Connection | Notes |
| --- | --- | --- |
| Camera Module 3 Wide | ribbon to CAM/DISP 0 | mounted on the car's pan-tilt |
| Pan servo | shield PCA9685 channel 8 | larger angle turns **left** (`pan_invert: true`); straight ahead ≈ 110° |
| Tilt servo | shield PCA9685 channel 9 | |
| PCA9685 | I2C 0x40 (pins 3 / 5 through the shield) | also drives the wheels on channels 0–7; Node A sets them to 0 at start-up |
| Servo power | car battery via the shield | not from the Pi's 5 V pins |

No Sense HAT, IR light, buzzer or environment sensor on the car. `i2cdetect -y 1` should show 0x40
(often also 0x70, the PCA9685's all-call address).

## Node A, fixed home layout (`config/node_a.example.yaml`)

The original design, for when Node A moves back to the main bed. The Sense HAT sits on a 40-pin
stacking header; the other parts plug into the pins that stick out above it.

| Device | Device pin | Pi pin | Notes |
| --- | --- | --- | --- |
| Sense HAT | 40-pin | via stacking header | |
| ENS160 + AHT21 | VIN / GND | 1 (3.3 V) / 9 (GND) | not wired yet; 3.3 V keeps I2C at Pi logic level |
| ENS160 + AHT21 | SDA / SCL | 3 (GPIO2) / 5 (GPIO3) | shares the bus with the Sense HAT |
| Active buzzer | VCC / GND / I/O | 17 (3.3 V) / 14 (GND) / 11 (GPIO17) | driver exists, not used by the nodes yet |
| D4184 MOSFET | TRIG / GND | 12 (GPIO18) / 6 (GND) | hardware PWM |
| D4184 MOSFET | VIN+ / VIN− | 2 (5 V) / 34 (GND) | |
| IR LED | OUT+ → 12 Ω 2 W → LED+ ; LED− → OUT− | | ≈ 0.28 A |
| Pan servo | signal | 32 (GPIO12) | 50 Hz |
| Tilt servo | signal | 33 (GPIO13) | 50 Hz |
| Both servos | V+ / GND | breadboard supply 5 V / GND | supply GND also to Pi pin 39 |
| Camera | ribbon | CAM/DISP 0 | |

## Node B on the pan-tilt (`mount: pan_tilt`)

XiaoR Geek mini pan-tilt with 2 × SG90, powered from the SunFounder BreadVolt breadboard supply.
Pin numbers are the same with or without a Sense HAT: with one, it sits on a stacking header and
the wires go on the header pins sticking out above it (`sensors.sense_hat` in the config).

| Device | Device pin | Pi pin | Notes |
| --- | --- | --- | --- |
| Pan servo (SG90) | signal (orange) | 32 (GPIO12) | 50 Hz, 0.5–2.5 ms |
| Tilt servo (SG90) | signal (orange) | 33 (GPIO13) | 50 Hz, 0.5–2.5 ms |
| Both servos | V+ (red) / GND (brown) | BreadVolt 5 V rail / GND rail | BreadVolt jumper on 5 V |
| BreadVolt GND rail | | 39 (GND) | common ground; without it the servos jitter or do not move |
| Capacitor 470–1000 µF | across the servo 5 V / GND rail | | long leg (+) to 5 V |
| Camera | ribbon | CAM/DISP 0 | on the pan-tilt plate; leave a loose loop |
| BME280 (optional) | VCC / GND / SDA / SCL | 1 / 9 / 3 / 5 | address 0x76 or 0x77; `sensors.bme280: true` |
| D4184 MOSFET + IR LED (optional) | | as the home layout above | GPIO18; `ir_light.enabled` |

## Node B fixed (`mount: fixed`)

Lift the camera off the pan-tilt and fix it on a stand. Unplug the two servo signal wires (pins 32 /
33) and the BreadVolt if you like; with `mount: fixed` (or `--mount fixed`) Node B never drives
GPIO12 / 13. The camera ribbon and the optional BME280 / IR light stay as above.

Before unplugging, stop Node B (`sudo systemctl stop catguard-b` or Ctrl-C): it parks the camera
at `tracking.home_deg` and releases the servos first.

## Power

- Pi: official 27 W USB-C supply only. Servos never draw from the Pi's 5 V pins.
- 470–1000 µF capacitor across each GPIO servo rail.
- If the Pi's power LED flickers or the Pi resets when the servos move, the servos are drawing from
  the Pi or the ground is missing.
