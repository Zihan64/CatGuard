#!/bin/bash
# Put two icons on the Pi's desktop (and in the menu):
#   "CatGuard"       starts Node A if needed and opens the dashboard full screen
#   "CatGuard Stop"  stops Node A
#   bash scripts/install_desktop_shortcut.sh                       # car demo config
#   bash scripts/install_desktop_shortcut.sh config/node_a.yaml    # home Node A
set -e
REPO="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG="${1:-config/node_a_car.yaml}"
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
APPS="$HOME/.local/share/applications"
mkdir -p "$DESK" "$APPS"
chmod +x "$REPO/scripts/start_dashboard.sh"

write() {   # name, file, exec, icon, comment
  local tmp
  tmp="$(mktemp)"
  printf '[Desktop Entry]\nType=Application\nName=%s\nComment=%s\nExec=%s\nIcon=%s\nTerminal=false\nCategories=Utility;\n' \
    "$1" "$5" "$3" "$4" > "$tmp"
  for dir in "$DESK" "$APPS"; do
    rm -f "$dir/$2"
    cp "$tmp" "$dir/$2"
    chmod 755 "$dir/$2"
    if [ ! -s "$dir/$2" ]; then echo "ERROR: could not write $dir/$2"; exit 1; fi
    gio set "$dir/$2" metadata::trusted true 2>/dev/null || true
  done
  rm -f "$tmp"
}

write "CatGuard" "catguard.desktop" "/bin/bash \"$REPO/scripts/start_dashboard.sh\" $CONFIG" "camera-web" \
      "Start Node A and open the dashboard"
write "CatGuard Stop" "catguard-stop.desktop" "pkill -f nodes.node_a" "process-stop" \
      "Stop Node A"

echo "Added 'CatGuard' and 'CatGuard Stop' to $DESK and the menu (config: $CONFIG)."
echo "First double-click: if asked, choose Execute. To stop being asked: File Manager >"
echo "Edit > Preferences > General > tick \"Don't ask options on launch executable file\"."
echo; cat "$DESK/catguard.desktop"; echo
echo "Also in the main menu under Accessories. Each click is logged to ~/catguard_shortcut.log."
