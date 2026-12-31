"""One independent VISCA listener per enabled PTZ slot."""
from ipaddress import IPv4Address
from types import SimpleNamespace
from urllib.parse import urlsplit, unquote
import threading
import iriz

def address(value):
    return str(IPv4Address(value))

def credentials(cfg):
    url = urlsplit(cfg['url'])
    if not url.username or not url.password:
        raise ValueError('PTZ kräver användare och lösenord i RTSP-adressen.')
    try:
        ip = address(url.hostname)
    except ValueError:
        raise ValueError('PTZ kräver kamerans IPv4-adress.')
    return ip, unquote(url.username), unquote(url.password)

def check(cameras):
    slots, hosts = set(), set()
    for cfg in cameras.values():
        slot = cfg['ptz']
        if not slot:
            continue
        ip = credentials(cfg)[0]
        if slot in slots or ip in hosts:
            raise ValueError('Välj en ledig IRIZ-kanal och en unik kameraadress.')
        slots.add(slot)
        hosts.add(ip)

def signature(cfg):
    return (cfg['ptz'], credentials(cfg), cfg['focus_step']) if cfg and cfg['ptz'] else None

class Listener:
    def __init__(self, cfg, bind, controller):
        self.step=cfg["focus_step"]
        self.ip, self.user, self.password = credentials(cfg)
        self.w = SimpleNamespace(bind=bind, controller=controller, port=52380+cfg['ptz'],
                                 stop=threading.Event(), last='', status='Startar', error='')
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def loop(self):
        w = self.w
        while not w.stop.is_set():
            bridge = None
            try:
                w.status = 'Ansluter'
                camera = iriz.Axis('http://'+self.ip, self.user, self.password, None)
                if 'pan' not in camera.ptz(query='position'):
                    raise ValueError('VAPIX PTZ saknas')
                try:
                    camera.limits = camera.ptz(query='limits')
                except Exception:
                    camera.limits = {}
                bridge = iriz.Bridge(camera, 2)
                w.error = ''
                bridge.focus_step=self.step
                iriz.serve(w, bridge)
            except Exception as exc:
                w.status = 'Nytt försök om 15 s'
                w.error = str(exc)[:120]
            finally:
                if bridge:
                    bridge.check(True)
            w.stop.wait(15)

    def stop(self):
        self.w.stop.set()
        self.thread.join()

def interfaces():
    """Enumerate local Linux IPv4 addresses, including secondary addresses."""
    import subprocess, json, shutil
    cmd = shutil.which('ip') or '/usr/sbin/ip'
    try:
        data=json.loads(subprocess.check_output([cmd,'-j','-4','addr','show','up'],timeout=3))
        return {a['local']:dev['ifname'] for dev in data for a in dev.get('addr_info',[])
                if a['family']=='inet' and not a['local'].startswith('127.')}
    except (OSError,ValueError,subprocess.SubprocessError):
        return {}


def camera_command(cfg,req):
    ip,user,password=credentials(cfg)
    cam=iriz.Axis('http://'+ip,user,password,None)
    cmd=req['cmd']
    if cmd=='position':
        pos=cam.ptz(query='position')
        return {key:pos.get(key,'?') for key in ('pan','tilt','zoom','focus','autofocus')}
    if cmd=='presets':
        data=cam.ptz(query='presetposall')
        return dict(names=sorted({v for v in data.values() if v.startswith('IRIZ') and v[4:].isdigit()},key=lambda v:int(v[4:])))
    if cmd in ('save','recall','delete'):
        n=req['number']
        iriz.require(type(n)==int and 0<=n<=127)
        mode={'save':1,'recall':2,'delete':0}[cmd]
        iriz.Bridge(cam,2).execute(bytes([129,1,4,63,mode,n,255]))
    elif cmd=='home':
        cam.ptz(move='home')
    elif cmd in ('absolute','relative'):
        limits=cam.ptz(query='limits')
        args={}
        for name in ('Pan','Tilt','Zoom'):
            value=req.get(name.lower())
            if value is None: continue
            lo,hi=float(limits['Min'+name]),float(limits['Max'+name])
            if cmd=='relative': lo,hi=lo-hi,hi-lo
            iriz.require(type(value) in (float,int) and lo<=value<=hi)
            args[('r' if cmd=='relative' else '')+name.lower()]=value if name!='Zoom' else round(value)
        iriz.require(args)
        cam.ptz(**args)
    elif cmd in ('wdr','ON','OFF'):
        return dict(wdr=cam.wdr(None if cmd=='wdr' else cmd))
    else: raise ValueError('Okänt kommando')
    return dict(ok=True)
