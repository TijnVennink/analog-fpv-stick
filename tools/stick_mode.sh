#!/usr/bin/env bash
# Switch the RTL8812BU stick between FPV receiver and normal Wi-Fi adapter. Needs root (the window uses pkexec).
#   stick_mode.sh wifi   remove the driver block, load Linux's own driver (rtw88_8822bu): a normal Wi-Fi adapter
#   stick_mode.sh fpv    block and unload that driver again, so the FPV receiver can use the stick
# Each undoes the other. Uses wifi-sdr's reviewed rtw88_guard.sh.
set -euo pipefail
G="$(dirname "$(readlink -f "$0")")/../fpvDROID/third_party/wifi-sdr/tools/rtw88_guard.sh"
case "${1:-}" in
  wifi) bash "$G" off; modprobe rtw88_8822bu; echo "Wi-Fi mode: Linux driver loaded" ;;
  fpv)  bash "$G" on; echo "FPV mode: Linux driver blocked" ;;
  *) echo "usage: $0 wifi|fpv" >&2; exit 2 ;;
esac
