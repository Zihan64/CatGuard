#!/bin/bash
# Run a node as a systemd service: starts at boot, restarts if it crashes.
#   bash scripts/install_service.sh a config/node_a_car.yaml            # Node A on the car
#   bash scripts/install_service.sh a                                   # Node A, config/node_a.yaml
#   bash scripts/install_service.sh b                                   # Node B, config/node_b.yaml
#   bash scripts/install_service.sh b config/node_b.yaml --mount fixed  # Node B off the pan-tilt
# Run it again with other arguments to change them. Logs: journalctl -u catguard-b -f
# Remove: sudo systemctl disable --now catguard-b && sudo rm /etc/systemd/system/catguard-b.service
set -e
NODE="$1"
case "$NODE" in a|b) ;; *) echo "usage: $0 a|b [config] [extra args...]"; exit 1 ;; esac
shift
CONFIG="${1:-config/node_$NODE.yaml}"
[ $# -gt 0 ] && shift
REPO="$(cd "$(dirname "$0")/.." && pwd)"
RUN_AS="${SUDO_USER:-$USER}"

if [ ! -f "$REPO/$CONFIG" ]; then
  echo "$CONFIG not found. Copy ${CONFIG%.yaml}.example.yaml to $CONFIG and edit it first."; exit 1
fi
if [ ! -x "$REPO/.venv/bin/python" ]; then
  echo "No virtual environment at $REPO/.venv (see README: Getting started)."; exit 1
fi
ARGS="--config $CONFIG $*"
UNIT="/etc/systemd/system/catguard-$NODE.service"
sed -e "s|@USER@|$RUN_AS|g" -e "s|@REPO@|$REPO|g" -e "s|@ARGS@|$ARGS|g" \
    "$REPO/systemd/catguard-$NODE.service" | sudo tee "$UNIT" > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable "catguard-$NODE" > /dev/null 2>&1
sudo systemctl restart "catguard-$NODE"
echo "catguard-$NODE runs as $RUN_AS: python -m nodes.node_$NODE $ARGS"
echo "Logs: journalctl -u catguard-$NODE -f"
if [ "$NODE" = a ] && ! systemctl is-active --quiet mosquitto; then
  echo "Note: mosquitto is not running. sudo apt install mosquitto && sudo systemctl enable --now mosquitto"
fi
