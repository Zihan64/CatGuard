#!/bin/bash
# Start Node A if it is not running, wait for the dashboard, then open it full screen (Firefox kiosk).
# Used by the "CatGuard" desktop shortcut (scripts/install_desktop_shortcut.sh).
#   scripts/start_dashboard.sh                          # config/node_a_car.yaml (the car demo)
#   scripts/start_dashboard.sh config/node_a.yaml       # the home Node A
# Every click is logged to ~/catguard_shortcut.log; Node A's own output goes to ~/catguard_node_a.log.
REPO="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$REPO" || exit 1
CONFIG="${1:-config/node_a_car.yaml}"
URL="http://localhost:8080"
LOG="$HOME/catguard_node_a.log"
exec >>"$HOME/catguard_shortcut.log" 2>&1
echo "=== $(date '+%F %T') start_dashboard $CONFIG (DISPLAY=$DISPLAY WAYLAND_DISPLAY=$WAYLAND_DISPLAY)"

show_error() {   # a terminal with the message and Node A's log, so a failed click is never silent
  local msg="$1"
  echo "ERROR: $msg"
  local cmd="echo '$msg'; echo; tail -n 30 '$LOG' 2>/dev/null; echo; read -rp 'Press Enter to close'"
  for term in x-terminal-emulator lxterminal foot xterm; do
    command -v "$term" >/dev/null && exec "$term" -e bash -c "$cmd"
  done
  exit 1
}

up() { curl -s -o /dev/null --max-time 2 "$URL/api/state"; }

if [ ! -f "$CONFIG" ]; then
  if [ -f "${CONFIG%.yaml}.example.yaml" ]; then
    cp "${CONFIG%.yaml}.example.yaml" "$CONFIG"
  else
    show_error "Config $CONFIG not found in $REPO."
  fi
fi

if ! up; then
  [ -x .venv/bin/python ] || show_error "No virtual environment at $REPO/.venv"
  echo "starting Node A"
  nohup .venv/bin/python -m nodes.node_a --config "$CONFIG" > "$LOG" 2>&1 &
  for _ in $(seq 1 60); do
    up && break
    kill -0 $! 2>/dev/null || break      # Node A already exited: no point waiting
    sleep 1
  done
fi
up || show_error "Node A did not start. Last lines of $LOG:"
echo "dashboard is up"

# The dashboard's Quit button stops Node A; then close the browser window we opened (a page
# cannot close a kiosk window itself). Watches the process, not HTTP, so a slow poll never closes it.
open_and_watch() {
  "$@" &
  local browser=$!
  sleep 5                                  # give Node A time to show up in the process list
  while kill -0 "$browser" 2>/dev/null; do
    if ! pgrep -f "python -m nodes.node_a" >/dev/null; then
      echo "Node A stopped, closing the dashboard window"
      sleep 3                              # let the page show "CatGuard stopped"
      kill "$browser" 2>/dev/null
      break
    fi
    sleep 2
  done
  wait "$browser" 2>/dev/null
}

# Firefox first: the Pi's Chromium 149 opens a window but never loads any http page (white
# screen, even for a bare test page), while Firefox shows the dashboard fine.
if command -v firefox >/dev/null; then
  echo "opening firefox"
  open_and_watch firefox --kiosk "$URL"                       # Quit button, or Alt+F4
  exit 0
fi
for b in chromium chromium-browser; do
  if command -v "$b" >/dev/null; then
    echo "opening $b"
    # Raspberry Pi OS adds --js-flags=--no-decommit-pooled-pages, which this Chromium rejects;
    # an empty --js-flags given last overrides it.
    open_and_watch "$b" --js-flags= --start-fullscreen --app="$URL"   # Quit button, or F11
    exit 0
  fi
done
echo "no firefox or chromium found, using xdg-open"
exec xdg-open "$URL"
