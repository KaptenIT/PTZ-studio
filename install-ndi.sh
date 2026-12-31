#!/usr/bin/env bash
set -euo pipefail
fail() { echo "$*" >&2; exit 1; }
if [[ ${1:-} == --help || $# != 1 ]]; then
  echo 'bash install-ndi.sh "/sökväg/till/NDI SDK for Linux"'
  echo 'Ange en uppackad SDK-katalog eller den officiella Linux-installationsfilen (.sh).'
  echo 'https://ndi.video/for-developers/ndi-sdk/download/'
  [[ ${1:-} == --help ]] && exit 0 || exit 1
fi
(( EUID != 0 )) || fail 'Kör som samma vanliga användare som PTZ Studio.'
APP="${XDG_DATA_HOME:-$HOME/.local/share}/ptz-studio"
SRC=$(dirname "$(readlink -f "$0")")
[[ -f "$APP/bridge.py" ]] || fail 'Kör bash install.sh först.'
INPUT=$(realpath -- "$1")
case $(uname -m) in
  x86_64) arch=x86_64;;
  aarch64) arch=aarch64;;
  *) fail 'Arkitekturen stöds inte.';;
esac
stage=$(mktemp -d "$APP/.ndi.XXXXXX")
trap 'rm -rf "$stage"' EXIT
if [[ -f "$INPUT" && "$INPUT" == *.sh ]]; then
  mkdir "$stage/unpack"
  (cd "$stage/unpack" && bash "$INPUT")
  INPUT="$stage/unpack"
fi
[[ -d "$INPUT" ]] || fail 'Ange en SDK-katalog eller officiell .sh-fil.'
header=$(find "$INPUT" -type f -name Processing.NDI.Lib.h -print -quit)
lib=$(find "$INPUT" -type f -path "*/$arch*/*" -name 'libndi.so*' -print -quit)
[[ -f "$header" && -f "$lib" ]] || fail "SDK saknar header eller libndi för $arch."
if ! command -v g++ >/dev/null; then
  if command -v apt-get >/dev/null; then sudo apt-get update && sudo apt-get install -y g++
  elif command -v pacman >/dev/null; then sudo pacman -S --needed gcc
  else fail 'Installera g++ först.'; fi
fi
# Keep the old runtime intact until a fresh sender has passed its test.
sdk=$(mktemp -d "$APP/ndi-sdk.XXXXXX")
trap 'rm -rf "$stage" "$sdk"' EXIT
cp -a "$(dirname "$header")" "$sdk/include"
cp -a "$(dirname "$lib")" "$sdk/lib"
g++ -std=c++17 -O2 -Wall -Wextra -fPIC -shared -I"$sdk/include" \
  "$SRC/ndi_bridge.cpp" "$sdk/lib/$(basename "$lib")" \
  -Wl,-rpath,"$sdk/lib" -o "$stage/libbridge.so"
cp "$APP"/*.py "$stage/"
timeout 15s python3 "$stage/bridge.py" doctor
trap 'rm -rf "$stage"' EXIT
mv -f "$stage/libbridge.so" "$APP/libbridge.so"
echo "NDI installerat i $sdk. Behåll katalogen."
if systemctl --user is-active --quiet ptz-studio 2>/dev/null; then
  systemctl --user restart ptz-studio
else
  echo 'Starta om PTZ Studio manuellt innan du väljer NDI.'
fi
