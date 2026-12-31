"""One independent VISCA listener per enabled PTZ slot."""
from ipaddress import IPv4Address
from types import SimpleNamespace
from urllib.parse import urlsplit, unquote
import threading, time
import iriz,ptz_outputs

def address(value):
    return str(IPv4Address(value))

def settings(data):
    mode=data.get('protocol','axis')
    if not isinstance(mode,str) or mode not in ptz_outputs.PORTS:raise ValueError('Ogiltigt PTZ-protokoll')
    port=data.get('control_port',ptz_outputs.PORTS[mode])
    if type(port)!=int or not 1<=port<=65535:raise ValueError('Ogiltig styrport')
    out=dict(protocol=mode,control_port=port)
    for name in ('control_host','control_user','control_secret','profile'):
        v=data.get(name,'')
        if not isinstance(v,str) or len(v)>256:raise ValueError('Kontrollera styrinställningarna')
        out[name]=v
    if out['control_host']:out['control_host']=address(out['control_host'])
    if mode not in ('axis','onvif'):out.update(control_user='',control_secret='')
    return out

def target(cfg):
    return cfg.get('control_host') or urlsplit(cfg['url']).hostname

def credentials(cfg):
    url=urlsplit(cfg['url'])
    ip=address(target(cfg))
    if cfg.get('protocol','axis') not in ('axis','onvif'):return ip,'',''
    if cfg.get('control_user') or cfg.get('control_secret') or ip!=url.hostname:
        if not cfg.get('control_user') or not cfg.get('control_secret'):
            raise ValueError('Ange separat PTZ-konto och lösenord för styradressen.')
        return ip,cfg['control_user'],cfg['control_secret']
    if not url.username or not url.password:raise ValueError('Ange PTZ-konto eller inloggning i RTSP-adressen.')
    return ip,unquote(url.username),unquote(url.password)

def base(cfg):
    return 'http://'+target(cfg)+(':'+str(cfg['control_port']) if cfg.get('control_port',80)!=80 else '')

def merge(old,patch):
    cfg={**old,**patch}
    if cfg['protocol']!=old['protocol'] and 'control_port' not in patch:
        cfg.pop('control_port',None)
    if not patch.get('control_secret'):
        same=target(cfg)==target(old) and all(cfg.get(k)==old.get(k) for k in ('protocol','control_port','control_user'))
        cfg['control_secret']=old.get('control_secret','') if same else ''
    return cfg

def check(cameras):
    slots, hosts = set(), set()
    for cfg in cameras.values():
        slot = cfg['ptz']
        if not slot:
            continue
        ip = credentials(cfg)[0]
        endpoint=(ip,cfg.get('control_port',80))
        if slot in slots or endpoint in hosts:
            raise ValueError('Välj en ledig IRIZ-kanal och en unik kombination av styradress och port.')
        slots.add(slot)
        hosts.add(endpoint)

def signature(cfg):
    return (cfg['ptz'], credentials(cfg), cfg['focus_step'],cfg.get('protocol'),cfg.get('control_port'),cfg.get('profile')) if cfg and cfg['ptz'] else None

class Listener:
    def __init__(self, cfg, bind, controller):
        self.cfg=cfg
        self.step=cfg["focus_step"]
        self.ip, self.user, self.password = credentials(cfg)
        self.w = SimpleNamespace(bind=bind, controller=controller, port=52380+cfg['ptz'],
                                 cap_lock=threading.Lock(), grant=None, stop=threading.Event(), last='', status='Startar', error='')
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def loop(self):
        w = self.w
        while not w.stop.is_set():
            bridge = None
            try:
                w.status = 'Ansluter'
                mode=self.cfg.get('protocol','axis')
                if mode in ('visca','udp','tcp'):
                    port=self.cfg['control_port']
                    if mode!='tcp' and port==w.port and (self.ip==w.bind or self.ip.startswith('127.') or self.ip in interfaces()):
                        raise ValueError('Styrutgången pekar på den egna lyssnaren')
                    ptz_outputs.Forward(w,(self.ip,port),mode).serve()
                    return
                if mode=='onvif':
                    bridge=ptz_outputs.Onvif(base(self.cfg),self.user,self.password,self.cfg['profile'])
                    w.error=''
                    iriz.serve(w,bridge)
                    return
                camera = iriz.Axis(base(self.cfg), self.user, self.password, None)
                if 'pan' not in camera.ptz(query='position'):
                    raise ValueError('VAPIX PTZ saknas')
                try:
                    camera.limits = camera.ptz(query='limits')
                except Exception:
                    camera.limits = {}
                bridge = iriz.Bridge(camera, 2)
                w.error = ''
                bridge.gate=w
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


def camera_command(cfg,req,gate=None):
    ip,user,password=credentials(cfg)
    cam=iriz.Axis(base(cfg),user,password,None)
    cmd=req['cmd']
    if cmd in ('capture','set-capture'):
        iriz.require(gate is not None)
        with gate.cap_lock:
            gate.grant=None
            if cmd=='capture':
                return dict(capture=cam.capture())
            field,target,expected=req['field'],req['target'],req['expected']
            iriz.require(req.get('confirm') is True and field in ('arm','mode','frequency'))
            if field=='arm':
                state=cam.capture()
                iriz.require(target in ('50Hz','60Hz') and target in state['frequencyOptions'])
                iriz.require(expected==[state['frequency'],state['mode']])
                gate.grant=(target,time.monotonic()+30,expected)
                return dict(armed=True)
            return dict(capture=cam.capture(field,target,expected))
    if cmd=='sensor':
        return dict(sensor=cam.sensor_report())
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
