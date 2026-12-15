#!/bin/bash
# Keep Node A (and the live CSV logger) alive during an unattended recording run.
# Restarts Node A if the dashboard stops answering or the microphone has produced no noise
# reading for STALL_S seconds (seen 2026-11-24: the audio stream can open but never deliver).
#   setsid nohup scripts/overnight_watchdog.sh >> ~/catguard_watchdog.log 2>&1 < /dev/null &
REPO="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$REPO" || exit 1
CONFIG="${CONFIG:-config/node_a_collect.yaml}"
STALL_S="${STALL_S:-120}"
NODE_B="${NODE_B:-http://catguard-b.local:8081}"   # Node B base URL (mDNS name, survives DHCP changes); "" = no Node B
CAT="${CAT:-}"
NODE_B_CAT="${NODE_B_CAT:-Kiwi 猫咪}"   # user 2026-11-26: Node B watches Kiwi; "" = use colour label
last_noise=$(date +%s)

start_node() {
  echo "$(date '+%F %T') starting Node A"
  setsid nohup .venv/bin/python -m nodes.node_a --config "$CONFIG" --mount fixed >> "$HOME/catguard_node_a.log" 2>&1 < /dev/null &
  for _ in $(seq 1 60); do curl -s --max-time 2 localhost:8080/api/state >/dev/null && break; sleep 1; done
  last_noise=$(date +%s)
}

echo "$(date '+%F %T') watchdog up (config $CONFIG, mic stall limit ${STALL_S}s)"
while true; do
  now=$(date +%s)
  state=$(curl -s --max-time 3 localhost:8080/api/state)
  if [ -z "$state" ]; then
    echo "$(date '+%F %T') Node A not answering"
    pkill -f -x ".venv/bin/python -m nodes.node_a --config $CONFIG --mount fixed"
    sleep 5
    start_node
  else
    echo "$state" | grep -q '"noise_db"' && last_noise=$now
    if [ $((now - last_noise)) -ge "$STALL_S" ]; then
      echo "$(date '+%F %T') no noise reading for $((now - last_noise))s: restarting Node A"
      pid=$(pgrep -f -x ".venv/bin/python -m nodes.node_a --config $CONFIG --mount fixed")
      [ -n "$pid" ] && kill $pid
      for _ in $(seq 1 20); do [ -n "$pid" ] && kill -0 $pid 2>/dev/null || break; sleep 1; done
      start_node
    fi
  fi
  if ! pgrep -f "scripts/live_csv.py" >/dev/null; then
    echo "$(date '+%F %T') CSV logger not running: starting it"
    setsid nohup .venv/bin/python scripts/live_csv.py --every 2 --cat "$CAT" --node-b "$NODE_B" ${NODE_B_CAT:+--node-cat "node_b=$NODE_B_CAT"} >> "$HOME/catguard_live_csv.log" 2>&1 < /dev/null &
  fi
  # Node B forgets "track" when it restarts (config default is dry run): switch it back on.
  if [ -n "$NODE_B" ] && curl -s --max-time 3 "$NODE_B/health" | grep -q '"mode":"dry-run"'; then
    echo "$(date '+%F %T') Node B in dry run: turning tracking on"
    curl -s --max-time 3 -X POST -H 'Content-Type: application/json' -d '{"move":true,"target":"cat"}' "$NODE_B/api/mode" >/dev/null
  fi
  sleep 20
done
