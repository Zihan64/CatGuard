# Running as a service

Install a node as a systemd service so it starts on boot and restarts if it crashes:

```bash
bash scripts/install_service.sh a config/node_a_car.yaml              # Node A on the car
bash scripts/install_service.sh b config/node_b.yaml --mount pan_tilt # Node B on its pan-tilt
bash scripts/install_service.sh b config/node_b.yaml --mount fixed    # Node B without it
```

The script fills the templates in this folder (`catguard-a.service`, `catguard-b.service`; the
placeholders `@USER@`, `@REPO@` and `@ARGS@`) with the current user, the repository path and the
arguments after the node letter, writes `/etc/systemd/system/catguard-<a|b>.service`, then enables
and starts it. Run it again to change the config or the mount; it replaces the unit.

```bash
journalctl -u catguard-b -f          # live log
sudo systemctl restart catguard-b    # after editing the config
sudo systemctl stop catguard-b       # Node B parks the camera and releases the servos
sudo systemctl disable --now catguard-b   # stop starting on boot
```

Node A also needs the broker: `sudo apt install mosquitto && sudo systemctl enable --now mosquitto`
(and the LAN listener described in the top-level README).

Do not run the service and a manual `python -m nodes.node_a` at the same time: both want port 8080
and the camera. The **CatGuard** desktop icon checks the dashboard first, so with the service
running it only opens the browser.
