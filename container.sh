#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
docker compose version >/dev/null
if docker info --format '{{json .SecurityOptions}}' | grep -q rootless; then
    echo "Använd vanlig Docker i Linux-gästen. Rootless har separat nätverk och annan UID-mappning." >&2
    exit 1
fi
export PTZ_UID=${SUDO_UID:-$(id -u)} PTZ_GID=${SUDO_GID:-$(id -g)}
if [[ $PTZ_UID == 0 ]]; then
    echo "Kör från ett vanligt användarkonto, vid behov med sudo bash container.sh." >&2
    exit 1
fi
files=(-f compose.yaml)
case "${1:-cpu}" in
    cpu) ;;
    intel)
        [[ -c /dev/dri/renderD128 ]] || { echo "Intel-enheten saknas i Linux-gästen. Kör utan intel för CPU."; exit 1; }
        export RENDER_GID=$(stat -c %g /dev/dri/renderD128)
        files+=(-f compose.intel.yaml) ;;
    *) echo "Använd bash container.sh [cpu|intel]"; exit 1 ;;
esac
if [[ ! -d data ]]; then
    mkdir data
    if [[ $EUID == 0 ]]; then chown "$PTZ_UID:$PTZ_GID" data; fi
fi
[[ $(stat -c %u data) == "$PTZ_UID" ]] || { echo "Kontrollera ägare av data/"; exit 1; }
chmod 700 data
docker compose "${files[@]}" up -d --build --wait --wait-timeout 100
echo "PTZ Studio kör på http://127.0.0.1:8080 i Linux-gästen."
