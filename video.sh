#!/usr/bin/env bash
set -eu
if ! python3 -c 'import multiview; import PIL; assert multiview.Image is not None and int(PIL.__version__.split(".")[0])>=10' 2>/dev/null; then
    python3 -m pip install --target "$HOME/.local/share/ptz-studio-mix" --upgrade 'Pillow>=10'
fi
python3 -c 'import multiview; import PIL; assert multiview.Image is not None and int(PIL.__version__.split(".")[0])>=10; print("Pillow OK")'
