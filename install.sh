#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
fail() { echo "$*" >&2; exit 1; }
if [[ ${1:-} == --help ]]; then
  echo 'bash install.sh [katalog med uppackat NDI SDK]'
  echo 'Installerar beroenden och startar om aktiv användartjänst.'
  exit 0
fi
(( EUID != 0 )) || fail 'Kör som vanlig användare. Skriptet använder sudo vid behov.'
(( $# <= 1 )) || fail 'Ange högst en SDK-katalog.'
APP="${XDG_DATA_HOME:-$HOME/.local/share}/ptz-studio"
BIN="$HOME/.local/bin"
UNIT="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/ptz-studio.service"
SDK="${1:-}"
ARCH=$(uname -m)
case "$ARCH" in
  x86_64) PATTERN='*x86_64*';;
  aarch64) PATTERN='*aarch64*'; echo 'Medföljande MediaMTX kräver x86-64. RTSP-proxy kräver separat ARM-version.';;
  *) fail "Ej stödd arkitektur $ARCH";;
esac
if [[ -z "$SDK" && ! -f "$APP/libbridge.so" ]]; then
  for dir in "${NDI_SDK_DIR:-}" "$PWD/NDI SDK for Linux" "$PWD/NDI-SDK" "$HOME/NDI SDK for Linux" "$HOME/Downloads/NDI SDK for Linux" "/opt/NDI SDK for Linux"; do
    if [[ -n "$dir" && -f "$dir/include/Processing.NDI.Lib.h" ]]; then SDK=$dir; break; fi
  done
fi
if [[ -n "$SDK" ]]; then
  [[ -d "$SDK" ]] || fail "SDK-katalogen saknas. $SDK"
  SDK=$(realpath "$SDK")
  HEADER=$(find "$SDK" -type f -name Processing.NDI.Lib.h -print -quit)
  LIB=$(find "$SDK" \( -type f -o -type l \) -name 'libndi.so*' -path "$PATTERN" -print -quit)
  [[ -f "$HEADER" && -f "$LIB" ]] || fail "Kontrollera NDI SDK för $ARCH i $SDK"
fi

echo '1/4  Kontrollerar Linuxpaket'
packages=()
if command -v apt-get >/dev/null; then
  manager=apt
  py=python3 pip=python3-pip compiler=g++ fonts=fonts-dejavu-core
elif command -v pacman >/dev/null; then
  manager=pacman
  py=python pip=python-pip compiler=gcc fonts=ttf-dejavu
else
  manager=other
  py=python3 pip=pip compiler=g++ fonts=DejaVu
fi
command -v python3 >/dev/null || packages+=("$py")
python3 -m pip --version >/dev/null 2>&1 || packages+=("$pip")
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then packages+=(ffmpeg); fi
if [[ -n "$SDK" ]] && ! command -v g++ >/dev/null; then packages+=("$compiler"); fi
if [[ ! -f /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf && ! -f /usr/share/fonts/TTF/DejaVuSans.ttf ]]; then packages+=("$fonts"); fi
if (( ${#packages[@]} )); then
  echo "Saknade paket – ${packages[*]}"
  command -v sudo >/dev/null || fail 'Installera paketen ovan och kör igen.'
  case "$manager" in
    apt) sudo apt-get update; sudo apt-get install -y "${packages[@]}";;
    pacman) sudo pacman -S --needed --noconfirm "${packages[@]}";;
    *) fail 'Installera paketen ovan och kör igen.';;
  esac
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' || fail 'Python 3.10 eller senare krävs.'
echo '2/4  Kontrollerar OBS, ATEM och multiview'
check_mixers() {
  python3 -c 'import tally, obsws_python, PyATEMMax, websocket
from importlib.metadata import version
assert [version(n) for n in ("obsws-python","PyATEMMax","websocket-client")]==["1.8.1","1.0b9","1.9.2"]'
}
if ! check_mixers 2>/dev/null; then bash mixers.sh; check_mixers; fi
bash video.sh
echo '3/4  Testar programfiler och NDI'
mkdir -p "$APP" "$BIN" "$(dirname "$UNIT")"
STAGE=$(mktemp -d "$APP/.stage.XXXXXX")
trap 'rm -rf "$STAGE"' EXIT
if [[ -n "$SDK" ]]; then
  g++ -std=c++17 -O2 -Wall -Wextra -fPIC -shared \
    -I"$(dirname "$HEADER")" ndi_bridge.cpp "$LIB" \
    -Wl,-rpath,"$(dirname "$LIB")" -o "$STAGE/libbridge.so"
  echo "Behåll SDK-katalogen $SDK"
elif [[ -f "$APP/libbridge.so" ]]; then
  echo 'Återanvänder befintlig NDI-brygga.'
  cp -p "$APP/libbridge.so" "$STAGE/"
else
  echo 'Installerar utan NDI. För NDI, kör samma skript med sökvägen till officiellt Linux SDK enligt START.md.'
fi
install -m755 bridge.py mediamtx "$STAGE/"
install -m644 dashboard.html relay.py LICENSE-MediaMTX control.py tally.py production.py ptz_outputs.py capacity.py multiview.py iriz.py "$STAGE/"
python3 "$STAGE/bridge.py" --help >/dev/null
if [[ -f "$STAGE/libbridge.so" ]]; then python3 "$STAGE/bridge.py" doctor; fi
echo '4/4  Installerar PTZ Studio'
for file in "$STAGE"/*; do [[ -f "$file" ]] && mv -f "$file" "$APP/"; done
ln -sfn "$APP/bridge.py" "$BIN/ptz-studio"
fresh=no
if [[ ! -e "$UNIT" && ! -L "$UNIT" ]]; then
  fresh=yes
  cat > "$UNIT" <<'UNIT'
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
fi
if systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user daemon-reload
  if systemctl --user is-active --quiet ptz-studio; then
    systemctl --user restart ptz-studio
  elif [[ "$fresh" == yes ]]; then
    systemctl --user start ptz-studio
  else
    echo 'Tidigare stoppad tjänst förblir stoppad. Starta med systemctl --user start ptz-studio'
  fi
else
  echo "Ingen systemd-användarsession. Starta manuellt med $BIN/ptz-studio serve"
fi
echo 'PTZ Studio installerat. Standardadress http://127.0.0.1:8080'
