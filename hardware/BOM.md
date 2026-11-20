# Bill of materials

Final list after the instructor's review (Oct 10, 2026). Prices are estimates at order time.

## Purchased (EE 497 hardware fund)

| Item | Qty | Use | Est. |
| --- | --- | --- | --- |
| IMX708 12 MP NoIR camera, 120°, autofocus, Pi 5 cable included | 2 | One per node | $68.00 |
| 940 nm 3 W IR LED on 20 mm star board (5-pack) | 1 | One per node, spares | $12.00 |
| SunFounder USB mini microphone | 2 | One per room | $16.00 |
| HiLetgo ENS160 + AHT21 | 1 | Node A air quality | $12.50 |
| ANMBEST D4184 dual MOSFET module (5-pack) | 1 | IR LED switching, PWM | $8.00 |
| XiaoR Geek mini pan-tilt kit with 2 × SG90 | 1 | Node A camera aiming | $14.00 |
| | | **Total** | **$130.50** |

## Lab inventory

Active buzzer, Waveshare BME280, jumper wire kit, breadboard power supply, USB power bank, 1 × MG90S servo.

## Course kit

2 × Raspberry Pi 5 (with fan and 64 GB card), 1 × Sense HAT.

## Own / lab stock (not fundable)

40-pin stacking header, 2 × 12 Ω 2 W resistors, breadboards, 470–1000 µF capacitors, USB-to-jumper cable,
M2 screws, zip ties, 3D-printed mounts (Maker Commons).

## Current use (Nov 2026)

The tables above are the purchase record. Where each part is now:

| Part | Now |
| --- | --- |
| IMX708 NoIR cameras | Node B (on its pan-tilt); the second is spare while Node A runs on the car |
| XiaoR Geek pan-tilt + 2 × SG90 | Node B, GPIO 12 / 13, powered from the breadboard supply |
| Breadboard power supply (SunFounder BreadVolt) | Node B servo rail |
| MG90S | unused (Node B's tilt-only mount was replaced by the pan-tilt) |
| D4184 MOSFET + 940 nm IR LED | removed from Node A; optional on Node B |
| ENS160 + AHT21 | not wired |
| BME280 | Node B, optional |
| Active buzzer, USB microphones | not used yet |
| Sense HAT | home layout of Node A only; not on the car |
| Node A compute + camera | the Freenove 4WD car's Pi 5 with its Camera Module 3 Wide and pan-tilt (PCA9685); the wheels are never driven |
