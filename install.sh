#!/usr/bin/env bash
set -euo pipefail
source_dir=$PWD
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
if [[ -n "$SDK" && "$SDK" != /* ]]; then SDK="$source_dir/$SDK"; fi
if [[ $(uname -m) != x86_64 ]]; then echo 'RTSP-proxy kräver separat MediaMTX för denna arkitektur.'; fi
echo '1/4  Kontrollerar Linuxpaket'
packages=()
if command -v apt-get >/dev/null; then
  manager=apt
  py=python3 pip=python3-pip fonts=fonts-dejavu-core
elif command -v pacman >/dev/null; then
  manager=pacman
  py=python pip=python-pip fonts=ttf-dejavu
else
  manager=other
  py=python3 pip=pip fonts=DejaVu
fi
command -v python3 >/dev/null || packages+=("$py")
python3 -m pip --version >/dev/null 2>&1 || packages+=("$pip")
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then packages+=(ffmpeg); fi
if [[ ! -f /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf && ! -f /usr/share/fonts/TTF/DejaVuSans.ttf ]]; then packages+=("$fonts"); fi
# Optional Intel support. Do not block a working CPU installation.
for vendor in /sys/class/drm/renderD*/device/vendor; do
  [[ -r "$vendor" && $(<"$vendor") == 0x8086 ]] || continue
  if [[ "$manager" == apt ]] && ! compgen -G '/usr/lib/*/dri/iHD_drv_video.so' >/dev/null; then
    if command -v sudo >/dev/null && apt-cache show intel-media-va-driver >/dev/null 2>&1; then
      sudo apt-get install -y intel-media-va-driver || echo 'Intel-drivrutin saknas, CPU är tillgänglig.'
    else
      echo 'För Intel VAAPI kan du installera intel-media-va-driver.'
    fi
  fi
  break
done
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
install -m755 bridge.py mediamtx "$STAGE/"
install -m644 dashboard.html relay.py LICENSE-MediaMTX control.py tally.py production.py ptz_outputs.py capacity.py multiview.py iriz.py "$STAGE/"
python3 "$STAGE/bridge.py" --help >/dev/null

echo '4/4  Installerar PTZ Studio'
for file in "$STAGE"/*; do [[ -f "$file" ]] && mv -f "$file" "$APP/"; done
ln -sfn "$APP/bridge.py" "$BIN/ptz-studio"
fresh=no
if [[ ! -e "$UNIT" && ! -L "$UNIT" ]]; then
  fresh=yes
  cat > "$UNIT" <<'UNIT'
[Unit]
Description=PTZ Studio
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
if [[ -n "$SDK" ]]; then
  bash install-ndi.sh "$SDK"
elif [[ -f "$APP/libbridge.so" ]] && timeout 15s python3 "$APP/bridge.py" doctor; then
  echo 'Befintlig NDI-brygga fungerar.'
else
  echo 'NDI avstängt. Kör bash install-ndi.sh --help för att lägga till NDI senare.'
fi
if systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user daemon-reload
  if systemctl --user is-active --quiet ptz-studio; then
    if [[ -z "$SDK" ]]; then systemctl --user restart ptz-studio; fi
  elif [[ "$fresh" == yes ]]; then
    systemctl --user start ptz-studio
  else
    echo 'Tidigare stoppad tjänst förblir stoppad. Starta med systemctl --user start ptz-studio'
  fi
else
  echo "Ingen systemd-användarsession. Starta manuellt med $BIN/ptz-studio serve"
fi
echo 'PTZ Studio installerat. Standardadress http://127.0.0.1:8080'
