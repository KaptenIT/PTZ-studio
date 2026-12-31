#!/usr/bin/env bash
set -eu
python3 -m pip install --target "$HOME/.local/share/ptz-studio-mix" --upgrade obsws-python==1.8.1 PyATEMMax==1.0b9 websocket-client==1.9.2
