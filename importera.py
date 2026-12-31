"""Engångsimport till en ny konfiguration. Ändrar aldrig originalen."""
import bridge, control, json, os
from pathlib import Path
from urllib.parse import urlsplit, quote
target=bridge.CONFIG
if target.exists():
    raise SystemExit('PTZ Studio har redan en konfiguration. Importen avbröts.')
old=target.parent.parent/'rtsp-ndi'/'cameras.json'
iriz=Path.home()/'.config/iriz-axis/cameras.json'
if not old.exists() and not iriz.exists():
    raise SystemExit('Inga gamla inställningar hittades.')
data=bridge.load_config(old)
if iriz.exists():
    for i,r in enumerate(json.loads(iriz.read_text()),1):
        if not r['enabled']:
            continue
        ip=control.address(r['ip'])
        matches=[c for c in data.values() if urlsplit(c['url']).hostname==ip]
        if matches:
            try:
                same=control.credentials(matches[0])==(ip,r['user'],r['password'])
            except ValueError:
                same=False
            if len(matches)==1 and same:
                matches[0]['ptz']=i
            else:
                print(f'Kanal {i} behöver matchas manuellt i panelen. Kontrollera konto för {ip}.')
            continue
        key=f'iriz-{i}'
        while key in data: key+='x'
        name=r['name'] or key
        while any(c['name'].casefold()==name.casefold() for c in data.values()): name+=' '+str(i)
        url="rtsp://{}:{}@{}:554/axis-media/media.amp".format(quote(r['user'],safe=''),quote(r['password'],safe=''),ip)
        data[key]=bridge.validated(dict(name=name,url=url,enabled=False,ptz=i))
control.check(data)
if len(data)>bridge.MAX_CAMERAS: raise SystemExit('För många kameror.')
target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
with os.fdopen(os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:
    json.dump(data,f)
print(len(data),'kameror importerade till',target)
