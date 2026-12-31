#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
app="${XDG_DATA_HOME:-$HOME/.local/share}/ptz-studio"
test -f "$app/libbridge.so" || { echo "Använd install.sh för första installationen."; exit 1; }
python3 -m py_compile bridge.py control.py relay.py iriz.py
for f in bridge.py mediamtx; do install -m755 "$f" "$app/$f.new"; mv "$app/$f.new" "$app/$f"; done
install -m644 iriz.py production.py ptz_outputs.py capacity.py multiview.py tally.py relay.py control.py dashboard.html LICENSE-MediaMTX "$app/"
echo "Uppdaterat. Starta om PTZ Studio."
