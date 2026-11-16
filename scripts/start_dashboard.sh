#!/bin/bash
# Start Node A if it is not running, wait for the dashboard, then open it full screen.
# Used by the "CatGuard" desktop shortcut (scripts/install_desktop_shortcut.sh).
#   scripts/start_dashboard.sh                          # config/node_a_car.yaml (the car demo)
#   scripts/start_dashboard.sh config/node_a.yaml       # the home Node A
cd "$(dirname "$0")/.." || exit 1
CONFIG="${1:-config/node_a_car.yaml}"
URL="http://localhost:8080"
LOG="$HOME/catguard_node_a.log"

if [ ! -f "$CONFIG" ] && [ -f "${CONFIG%.yaml}.example.yaml" ]; then
  cp "${CONFIG%.yaml}.example.yaml" "$CONFIG"
fi

if ! curl -s -o /dev/null "$URL/api/state"; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
  nohup python -m nodes.node_a --config "$CONFIG" > "$LOG" 2>&1 &
  for _ in $(seq 1 40); do
    curl -s -o /dev/null "$URL/api/state" && break
    sleep 1
  done
fi

if ! curl -s -o /dev/null "$URL/api/state"; then
  # Node A did not come up: show its log instead of an empty browser
  exec x-terminal-emulator -e bash -c "echo 'Node A did not start. Last lines of $LOG:'; echo; tail -n 30 '$LOG'; echo; read -rp 'Press Enter to close'"
fi

BROWSER="$(command -v chromium || command -v chromium-browser)"
exec "$BROWSER" --start-fullscreen --app="$URL"     # F11 leaves full screen
