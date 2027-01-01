#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
fail() { echo "$*" >&2; exit 1; }
if [[ ${1:-} == --help ]]; then
    echo 'Kör som root i en oprivilegierad Debian 13 LXC: bash install-lxc.sh [IRIZ-IP]'
    exit 0
fi
[[ $(systemd-detect-virt --container || true) == lxc ]] || fail 'Kör inuti Debian LXC. Avbryter före ändringar.'
[[ $EUID == 0 ]] || fail 'Kör som root i containern.'
[[ $(uname -m) == x86_64 && -e /run/systemd/system ]] || fail 'Kräver x86-64 med systemd.'
source /etc/os-release
[[ $ID == debian && $VERSION_ID == 13 ]] || fail 'Använd Debian 13.'
(( $# <= 1 )) || fail 'Ange endast kontrollerns IPv4-adress.'
cfg=/etc/default/ptz-studio-lxc
app=/opt/ptz-studio
data=/var/lib/ptz-studio
controller=${1:-}
if [[ -z "$controller" && -f "$cfg" ]]; then controller=$(sed -n 's/^PTZ_CONTROLLER=//p' "$cfg"); fi
if [[ -z "$controller" ]]; then read -rp 'IRIZ-kontrollerns IPv4-adress: ' controller; fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends python3 python3-venv ffmpeg iproute2 ca-certificates fonts-dejavu-core
python3 -c 'from ipaddress import IPv4Address; import sys; IPv4Address(sys.argv[1])' "$controller" || fail 'Ogiltig IPv4-adress.'
if [[ -c /dev/dri/renderD128 ]]; then
    apt-get install -y --no-install-recommends intel-media-va-driver || echo 'Intel-drivrutin saknas, använder CPU.'
fi
if ! id ptz-studio >/dev/null 2>&1; then
    useradd --system --user-group --home-dir "$data" --shell /usr/sbin/nologin ptz-studio
fi
[[ $(id -u ptz-studio) != 0 && $(id -gn ptz-studio) == ptz-studio ]] || fail 'Kontrollera tjänstekontot.'
getent group render >/dev/null || groupadd --system render
usermod -aG render ptz-studio
install -d -m700 -o ptz-studio -g ptz-studio "$data"
install -d -m755 "$app"
python3 -m venv "$app/venv"
"$app/venv/bin/pip" install --disable-pip-version-check 'Pillow>=11,<13' obsws-python==1.8.1 PyATEMMax==1.0b9 websocket-client==1.9.2
files=(gpu-check.py bridge.py dashboard.html relay.py LICENSE-MediaMTX control.py tally.py production.py ptz_outputs.py capacity.py multiview.py iriz.py)
"$app/venv/bin/python" -c 'import PIL, PyATEMMax, obsws_python, bridge'
install -m644 "${files[@]}" "$app/"
install -m755 mediamtx "$app/"
install -m644 ptz-studio-lxc.service /etc/systemd/system/
printf 'PTZ_CONTROLLER=%s\n' "$controller" >"$cfg"
if [[ ! -e $data/cameras.rtsp.json ]]; then
    printf '{"auth":false,"user":"iriz","output":"auto","ips":["127.0.0.1","%s"]}\n' "$controller" |
        runuser -u ptz-studio -- sh -c 'umask 077; set -C; cat > /var/lib/ptz-studio/cameras.rtsp.json'
fi
install -m755 ptz-gpu-check /usr/local/bin/ptz-gpu-check
systemctl daemon-reload
systemctl enable ptz-studio-lxc
systemctl restart ptz-studio-lxc
for attempt in {1..20}; do
    if systemctl is-active --quiet ptz-studio-lxc && python3 -c 'import urllib.request as u; assert b"PTZ Studio" in u.urlopen("http://127.0.0.1:18080/",timeout=2).read()' 2>/dev/null; then
        echo 'PTZ Studio kör på http://127.0.0.1:18080 i LXC. Se LXC.md för SSH-tunnel.'
        echo 'Kontrollera tillåtna RTSP-klienter efter byte av IP eller migrering.'
        exit 0
    fi
    sleep 1
done
fail 'Ingen bekräftad webbstart. Kontrollera journalctl -u ptz-studio-lxc -n 40'
