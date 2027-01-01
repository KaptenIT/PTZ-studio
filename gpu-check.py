"""Non-disruptive VAAPI check for the LXC service account."""
import os
from pathlib import Path
import multiview
import relay

node=Path(os.environ['PTZ_INTEL_RENDER'])
if not node.is_char_device():
    raise SystemExit(f'{node} saknas. Kontrollera Device Passthrough i Proxmox.')
if not os.access(node,os.R_OK | os.W_OK):
    raise SystemExit(f'Ingen åtkomst till {node}. Jämför enhetens GID {node.stat().st_gid} med grupperna {os.getgroups()}.')
flags=relay.decoder('intel')
if not flags:
    raise SystemExit('VAAPI-testet misslyckades. Kontrollera intel-media-va-driver och Proxmox-värdens grafikdrivrutin.')
print('H.264-avkodning klarade VAAPI-testet på',flags[-1])
for height in (720,1080):
    cfg=dict(multiview.DEFAULT,slots=['test'],height=height,economy=True)
    grid=multiview.Grid(cfg,{'test':dict(gpu='intel')},None,'tcp')
    print(f'Multiview {height}p25 H.264 Baseline:', 'VAAPI OK' if grid.intel_encoder() else 'CPU-reserv')
