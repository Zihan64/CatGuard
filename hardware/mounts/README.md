# Mounts

3D-printed at Penn State Maker Commons. STL files will be added once the enclosures are printed and
checked against the boards.

- `node_b_cover` — simple cover in three parts: a tray for the Pi 5 and the breadboard supply, a bridge
  over the Pi, and a plate that carries the pan-tilt (or the camera alone when Node B runs fixed).
  Openings for the camera ribbon, USB-C power and the servo wires; vents over the Pi fan.
- Node A runs on the car's own chassis and pan-tilt for now, so it needs no mount. The original
  `node_a_adapter` (plate between the XiaoR Geek pan-tilt and the camera board) is only needed if
  Node A moves back to the home layout.

The single-servo `node_b_tilt_mount` (MG90S) is dropped: Node B uses the 2-axis pan-tilt.
