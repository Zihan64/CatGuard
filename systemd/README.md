# Running as a service

```bash
sudo cp systemd/catguard-a.service /etc/systemd/system/   # or catguard-b on Node B
sudo systemctl daemon-reload
sudo systemctl enable --now catguard-a
journalctl -u catguard-a -f
```

Node A also needs the broker: `sudo apt install mosquitto && sudo systemctl enable --now mosquitto`.
