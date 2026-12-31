#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
if [[ $# != 1 || "$1" == "--help" ]]; then
  echo "Användning: ./install.sh /sökväg/till/NDI-SDK"
  echo "Debian: sudo apt install python3 ffmpeg g++"
  echo "Manjaro: sudo pacman -S --needed python ffmpeg gcc"
  echo "SDK: https://ndi.video/for-developers/ndi-sdk/download/"
  exit 1
fi
if [[ $EUID -eq 0 ]]; then
  echo "Kör installationsskriptet som ditt vanliga användarkonto, inte root." >&2
  exit 1
fi
for cmd in python3 ffmpeg ffprobe g++ find readlink; do
  command -v "$cmd" >/dev/null || { echo "Saknar $cmd; installera beroendena ovan." >&2; exit 1; }
done
SDK="$(realpath "$1")"
HEADER="$(find "$SDK" -type f -name Processing.NDI.Lib.h -print -quit)"
[[ -n "$HEADER" ]] || { echo "Hittar inte Processing.NDI.Lib.h i SDK." >&2; exit 1; }
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64) PATTERN='*x86_64*';;
  aarch64) PATTERN='*aarch64*';;
  *) echo "Ej stödd arkitektur: $ARCH" >&2; exit 1;;
esac
# Official Linux SDK has architecture-specific lib subdirectories.
LIB="$(find "$SDK" \( -type f -o -type l \) -name 'libndi.so' -path "$PATTERN" -print -quit)"
if [[ -z "$LIB" ]]; then
  LIB="$(find "$SDK" \( -type f -o -type l \) -name 'libndi.so*' -path "$PATTERN" -print -quit)"
fi
if [[ -z "$LIB" ]]; then
  echo "Hittar inte libndi.so för $ARCH. Ange hela Linux SDK-katalogen." >&2
  exit 1
fi
LIBDIR="$(dirname "$LIB")"
APP="${XDG_DATA_HOME:-$HOME/.local/share}/ptz-studio"
BIN="$HOME/.local/bin"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
g++ -std=c++17 -O2 -Wall -Wextra -fPIC -shared \
  -I"$(dirname "$HEADER")" ndi_bridge.cpp "$LIB" \
  -Wl,-rpath,"$LIBDIR" -o "$STAGE/libbridge.so"
install -m 755 bridge.py "$STAGE/bridge.py"
install -m 644 dashboard.html "$STAGE/dashboard.html"
install -m 755 mediamtx "$STAGE/"
install -m 644 relay.py LICENSE-MediaMTX "$STAGE/"
install -m 644 control.py tally.py production.py multiview.py iriz.py "$STAGE/"
python3 "$STAGE/bridge.py" doctor
mkdir -p "$APP" "$BIN"
install -m 755 "$STAGE/bridge.py" "$APP/bridge.py"
install -m 644 "$STAGE/dashboard.html" "$APP/dashboard.html"
install -m 755 "$STAGE/mediamtx" "$APP/"
install -m 644 "$STAGE/relay.py" "$STAGE/LICENSE-MediaMTX" "$APP/"
install -m 644 "$STAGE/control.py" "$STAGE/tally.py" "$STAGE/production.py" "$STAGE/multiview.py" "$STAGE/iriz.py" "$APP/"
install -m 755 "$STAGE/libbridge.so" "$APP/libbridge.so"
ln -sfn "$APP/bridge.py" "$BIN/ptz-studio"
mkdir -p "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
cat > "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/ptz-studio.service" <<'UNIT'
[Unit]
Description=RTSP camera bridge to NDI
After=network.target

[Service]
Type=simple
ExecStart=%h/.local/bin/ptz-studio serve
Restart=on-failure
RestartSec=3
TimeoutStopSec=15
KillMode=control-group
NoNewPrivileges=true
UMask=0077

[Install]
WantedBy=default.target
UNIT
echo "Installerat: $BIN/ptz-studio"
echo "Starta: $BIN/ptz-studio serve"
echo "Webb: http://127.0.0.1:8080"
echo "Systemd (valfritt): systemctl --user daemon-reload && systemctl --user enable --now ptz-studio"
echo "Behåll SDK-katalogen: $LIBDIR"
