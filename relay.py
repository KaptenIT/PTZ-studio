"""Private on-demand MediaMTX instance. Only the server and IRIZ can read."""
import json, os, platform, shutil, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path

import functools, ipaddress, secrets, base64, re
from urllib.parse import urlsplit, parse_qsl, urlencode
from urllib.request import build_opener, ProxyHandler, Request

def access(data, previous):
    auth=data.get('auth')
    user=data.get('user','')
    password=data.get('password') or previous.get('password','')
    ips=data.get('ips')
    if type(auth)!=bool or not isinstance(ips,list) or not 1<=len(ips)<=64:
        raise ValueError('Ange minst en tillåten IPv4-adress eller ett subnät.')
    try:
        nets=list(dict.fromkeys(str(ipaddress.IPv4Network(x.strip(),strict=True)) if '/' in x else
                                str(ipaddress.IPv4Address(x.strip())) for x in ips))
    except (TypeError,AttributeError,ValueError):
        raise ValueError('Ogiltig adress. Exempel 192.168.2.78 eller 192.168.2.0/24.')
    if not re.fullmatch(r'[A-Za-z0-9._-]{1,48}',user) or user.lower() in ('any','studio-api','studio-local'):
        raise ValueError('Välj användarnamn med bokstäver a–z, siffror, punkt, bindestreck eller understreck.')
    if (auth or password) and (not isinstance(password,str) or not 1<=len(password)<=128 or not password.isascii() or not password.isprintable() or password.startswith(('sha256:','argon2:'))):
        raise ValueError('Ange ett lösenord med 1–128 skrivbara ASCII-tecken.')
    transport=data.get('output','auto')
    if transport not in ('auto','tcp','udp'):
        raise ValueError('Ogiltig proxytransport')
    return dict(auth=auth,user=user,password=password,ips=nets,output=transport)

ROOT = Path(__file__).resolve().parent

def local_ip(controller):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((controller,52381))
            return sock.getsockname()[0]
    except OSError:
        return '0.0.0.0'

PROFILES={'fast720':(1280,720,25,'2M','3.1'),'fast360':(640,360,25,'1M','3.0'),'720p':(1280,720,25,'2M','3.1'), 'safe':(640,360,25,'1M','3.0'),
          'low':(640,360,15,'512k','3.0'), 'legacy':(640,480,25,'1M','3.0')}

def proxy_source(url,size):
    if not size: return url
    u=urlsplit(url)
    if size not in ('640x360','1280x720') or u.path!='/axis-media/media.amp':
        raise ValueError('Axis-delström kräver /axis-media/media.amp')
    query=dict(parse_qsl(u.query,keep_blank_values=True))
    query.pop('streamprofile',None)
    query.update(resolution=size,videocodec='h264',fps='25',audio='0')
    return u._replace(query=urlencode(query)).geturl()

DECODERS=('cpu','auto','intel','amd','nvidia')

@functools.lru_cache(maxsize=5)
def decoder(mode):
    """Probe a real H.264 decode once per process before using a GPU."""
    if mode=='cpu': return ()
    choices=[]
    for device in sorted(Path('/dev/dri').glob('renderD*')):
        try: vendor=Path('/sys/class/drm',device.name,'device/vendor').read_text().strip()
        except OSError:
            # LXC can expose a render node without its host PCI sysfs tree.
            # Only try the explicitly mapped Intel node, still test FFmpeg below.
            if str(device)!=os.getenv('PTZ_INTEL_RENDER'): continue
            vendor='0x8086'
        brand={'0x8086':'intel','0x1002':'amd'}.get(vendor)
        if brand and mode in ('auto',brand):
            choices.append(('-hwaccel','vaapi','-hwaccel_device',str(device)))
    if mode in ('auto','nvidia') and Path('/dev/nvidiactl').exists():
        choices.append(('-hwaccel','cuda'))
    if not choices: return ()
    base=['ffmpeg','-v','error']
    try:
        sample=subprocess.check_output(base+['-f','lavfi','-i','color=size=640x360','-frames:v','2',
            '-c:v','libx264','-threads','1','-f','h264','pipe:1'],stderr=subprocess.DEVNULL,timeout=4)
    except (OSError,subprocess.SubprocessError): return ()
    for args in choices:
        try:
            subprocess.run(base+list(args)+['-f','h264','-i','pipe:0','-frames:v','1','-pix_fmt','yuv420p',
                '-f','rawvideo','-threads','1','pipe:1'],input=sample,stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,timeout=4,check=True)
            return args
        except (OSError,subprocess.SubprocessError): pass
    return ()

def accelerated(args,mode):
    flags=decoder(mode)
    idx=args.index('-i')
    return args[:idx]+list(flags)+args[idx:]

def publish(folder, name):
    cfg = json.loads((Path(folder)/'inputs.json').read_text())[name]
    args = ['ffmpeg','-nostdin','-loglevel','error','-rtsp_transport',cfg['transport'],
            '-timeout','8000000','-i',cfg['url'],'-map','0:v:0','-an']
    fast=cfg['relay'] in ('fast720','fast360')
    if fast:
        opts=['-flags','low_delay','-threads','1','-analyzeduration','180000','-probesize','131072']
        if cfg['transport']=='udp': opts+=['-max_delay','40000','-reorder_queue_size','8']
        args[args.index('-i'):args.index('-i')]=opts
    if cfg['relay']=='copy':
        args += ['-c:v','copy']
    else:
        w,h,fps,rate,level=PROFILES[cfg['relay']]
        args += ['-vf',f'fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p',
                 '-c:v','libx264','-preset','veryfast','-tune','zerolatency','-profile:v','baseline',
                 '-level:v',level,'-g',str((fps+1)//2),'-sc_threshold','0','-bf','0','-refs','1',
                 '-x264-params','repeat-headers=1:aud=1','-b:v',rate,'-maxrate',rate,'-bufsize',rate]
    if fast:
        for option,value in [('-preset','ultrafast'),('-g','6'),('-bufsize','400k' if h==720 else '200k')]:
            args[args.index(option)+1]=value
        args+=['-flush_packets','1','-muxdelay','0']
    if fast:
        args[1:1]=['-filter_threads','1']
        args+=['-threads:v','1']
    args += ['-f','rtsp','-rtsp_transport',cfg['publisher'],'rtsp://127.0.0.1:8554/'+name]
    if cfg['relay']!='copy':
        args=accelerated(args,cfg.get('gpu','cpu'))
    (Path(folder)/(name+'.pid')).write_text(str(os.getpid()))
    try:
        fd=os.open(Path(folder)/(name+'.fifo'),os.O_WRONLY|os.O_NONBLOCK)
        os.set_inheritable(fd,True)
        args[1:1]=['-progress',f'pipe:{fd}','-stats_period','1']
    except OSError: pass
    os.execvp(args[0],args)

class Relay:
    def __init__(self, controller):
        self.origins={}
        self.quality={}
        self.progress={}
        self.pipes={}
        self.pid=None
        self.multiview=False
        self.sleep_grid=False
        self.grid_requested=0
        self.local_password=secrets.token_hex(18)
        self.controller=controller
        self.policy=dict(output='auto',auth=False,user='iriz',password='',ips=list(dict.fromkeys(['127.0.0.1',controller,'192.168.2.78'])))
        self.sessions={}
        self.history={}
        self.token=secrets.token_hex(24)
        self.counts=None
        self.http=build_opener(ProxyHandler({}))
        self.inputs={}
        self.rev={}
        self.state='Av'
        self.temp=None
        self.child=None
        self.stop=threading.Event()

    def write(self, name, data):
        file=Path(self.temp.name)/name
        tmp=file.with_suffix('.tmp')
        tmp.write_text(json.dumps(data))
        tmp.replace(file)

    def shared_url(self,slot):
        return f'rtsp://studio-local:{self.local_password}@127.0.0.1:8554/shared{slot}'

    def sync(self, cameras):
        inputs={'cam'+str(c['ptz']):{k:c[k] for k in ('url','transport','relay')}
                for c in cameras.values() if c['relay']!='off'}
        for c in cameras.values():
            if c['relay']!='off':
                item=inputs['cam'+str(c['ptz'])]
                item['url']=proxy_source(c['url'],c.get('substream'))
                item['gpu']=c.get('gpu','cpu')
                if c.get('feed')=='shared':
                    item['origin']=item['url']
                    item['camera_transport']=item['transport']
                    item['url']=self.shared_url(c['ptz'])
                    item['transport']='udp' if self.policy['output']=='udp' else 'tcp'
        if self.multiview: inputs["multiview"]=dict(idle=self.sleep_grid)
        for cfg in inputs.values():
            cfg['publisher']='udp' if self.policy['output']=='udp' else 'tcp'
        if inputs==self.inputs:
            return
        if not inputs:
            self.close()
            self.inputs={}
            return
        if not self.temp:
            self.temp=tempfile.TemporaryDirectory(prefix='ptz-')
        for key,row in inputs.items():
            if row!=self.inputs.get(key):
                self.rev[key]=self.rev.get(key,0)+1
        for name in inputs:
            if name!='multiview' and name not in self.pipes:
                path=Path(self.temp.name)/(name+'.fifo')
                os.mkfifo(path,0o600)
                self.pipes[name]=os.open(path,os.O_RDWR|os.O_NONBLOCK)
        self.write('inputs.json',inputs)
        a=self.policy
        users=[dict(user='any',ips=['127.0.0.1'],permissions=[dict(action='publish')]),
               dict(user='studio-api',ips=['127.0.0.1'],permissions=[dict(action='api')],**{'pass':self.token}),
               dict(user='studio-local',ips=['127.0.0.1'],permissions=[dict(action='read',path='~^shared[0-9]+$')],**{'pass':self.local_password}),
               dict(user=a['user'] if a['auth'] else 'any',ips=a['ips'],permissions=[dict(action='read',path='~^(cam[0-9]+|multiview)$')],
                    **{'pass':a['password'] if a['auth'] else ''})]
        paths={k:dict(runOnDemand=f'python3 relay.py {k} {self.rev[k]}',
                      runOnDemandCloseAfter='5s',runOnDemandStartTimeout='18s',
                      overridePublisher=False) for k in inputs}
        for key,item in inputs.items():
            if 'origin' in item:
                paths['shared'+key[3:]]=dict(source=item['origin'],sourceOnDemand=True,
                    sourceOnDemandCloseAfter='3s',rtspTransport=item['camera_transport'])
        if self.multiview and not self.sleep_grid: paths['multiview']=dict(overridePublisher=False)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            if not self.child:
                self.api='127.0.0.1:'+str(sock.getsockname()[1])
        self.write('server.yml',dict(api=True,apiAddress=self.api,rtspAddress='0.0.0.0:8554',rtspTransports=['tcp','udp'] if a['output']=='auto' else [a['output']],
                    rtpAddress='0.0.0.0:8000',rtcpAddress='0.0.0.0:8001',
                    rtmp=False,hls=False,webrtc=False,srt=False,authInternalUsers=users,paths=paths))
        self.inputs=inputs
        if not self.child:
            self.stop.clear()
            self.child=threading.Thread(target=self.monitor,daemon=True)
            self.child.start()

    def grid_active(self):
        return time.monotonic()<self.grid_requested

    def read_progress(self):
        if self.sleep_grid and self.temp:
            try:
                if time.time()-(Path(self.temp.name)/'grid.request').stat().st_mtime<1.5:
                    self.grid_requested=time.monotonic()+1
            except OSError: pass
        for name,fd in self.pipes.copy().items():
            try:
                raw=os.read(fd,65536).decode('ascii','ignore')
                fields=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
                now=time.monotonic()
                self.progress[name]=(now,int(fields['frame']),float(fields['fps']),fields['speed'].strip())
                if 'out_time_us' in fields:
                    pts=int(fields['out_time_us'])/1e6
                    base=self.origins.get(name)
                    if not base or pts<base[1] or now-base[2]>5: base=(now-pts,pts,now)
                    self.origins[name]=(base[0],pts,now)
                    self.quality[name]=dict(drops=int(fields.get('drop_frames',0)),duplicates=int(fields.get('dup_frames',0)),
                        drift=round((now-pts-base[0])*1000))
            except (OSError,ValueError,KeyError): pass

    def read_counts(self):
        cred=base64.b64encode(('studio-api:'+self.token).encode()).decode()
        req=Request('http://'+self.api+'/v3/rtspsessions/list?itemsPerPage=200',headers={'Authorization':'Basic '+cred})
        try:
            with self.http.open(req,timeout=.4) as res:
                items=json.load(res)['items']
            current={}
            for item in items:
                if item.get('state')!='read':
                    continue
                name=item['path']
                if name.startswith('shared'): continue
                entry=dict(peer=item['remoteAddr'],transport=item.get('transport') or '?',
                           created=item['created'],sent=item.get('bytesSent',0),
                           seen=time.strftime('%H:%M:%S'))
                current.setdefault(name,[]).append(entry)
                self.history[name]=entry
            self.sessions=current
            self.counts={k:len(v) for k,v in current.items()}
        except (OSError,ValueError,TypeError,KeyError):
            self.counts=None

    def monitor(self):
        binary=ROOT/'mediamtx' if platform.machine()=='x86_64' else Path(shutil.which('mediamtx') or '/usr/bin/mediamtx')
        env={k:v for k,v in os.environ.items() if not k.startswith('MTX_')}
        env['PTZ_RELAY_HOME']=self.temp.name
        while not self.stop.is_set():
            self.state='Startar'
            try:
                with subprocess.Popen([binary,str(Path(self.temp.name)/'server.yml')],cwd=ROOT,
                       env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True) as proc:
                    self.pid=proc.pid
                    while not self.stop.wait(.25) and proc.poll() is None:
                        self.state='Server igång'
                        self.read_progress()
                        self.read_counts()
                    if self.stop.is_set():
                        if proc.poll() is None:
                            proc.send_signal(2)
                            try: proc.wait(5)
                            except subprocess.TimeoutExpired: proc.kill()
                        return
                self.state='Kontrollera portarna 8554, 8000 och 8001'
            except OSError:
                self.state='Kunde inte starta MediaMTX'
            self.counts=None
            self.stop.wait(5)

    def close(self):
        self.stop.set()
        self.inputs={}
        self.counts=None
        if self.child:
            self.child.join()
            self.child=None
        for fd in self.pipes.values(): os.close(fd)
        self.pipes.clear()
        self.progress.clear()
        self.quality.clear()
        self.origins.clear()
        if self.temp:
            self.temp.cleanup()
            self.temp=None
        self.state='Av'

if __name__=='__main__':
    if sys.argv[1]=='multiview':
        flag=Path(os.environ['PTZ_RELAY_HOME'])/'grid.request'
        while True:
            flag.touch()
            time.sleep(.5)
    else:
        publish(os.environ['PTZ_RELAY_HOME'],sys.argv[1])
