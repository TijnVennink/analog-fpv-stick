#!/usr/bin/env bash
# Linux: add "FPV Receiver" to the applications menu. Undo: rm ~/.local/share/applications/fpv-receiver.desktop
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
target=~/.local/share/applications/fpv-receiver.desktop
mkdir -p "$(dirname "$target")"
rm -f "$target"   # may be an old link: do not write through it
cat > "$target" <<DESKTOP
[Desktop Entry]
Type=Application
Name=FPV Receiver
Comment=Analog 5.8 GHz FPV video with an RTL8812BU stick
Exec=python3 "$repo/rx_ui.py"
Icon=$repo/icon/analog-fpv-stick.png
Terminal=false
Categories=AudioVideo;Video;
StartupWMClass=fpv-receiver
DESKTOP
echo "installed $target"
