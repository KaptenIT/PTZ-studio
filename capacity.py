"""Local H.264 RTSP capacity test. Never reads the production camera list."""
import json, os, platform, shutil, socket, subprocess as sp, tempfile, threading, time
from pathlib import Path
from types import SimpleNamespace
import multiview, relay

PROFILES={'360p15':(640,360,15),'360p25':(640,360,25),'720p25':(1280,720,25),
          '1080p25':(1920,1080,25),'1080p50':(1920,1080,50)}
ROOT=Path(__file__).resolve().parent

def read(path):
    try: return Path(path).read_text().strip()
    except OSError: return ''

def hardware():
    cpu=next((x.partition(':')[2].strip() for x in read('/proc/cpuinfo').splitlines()
              if x.startswith('model name')),platform.machine())
    threads=len(os.sched_getaffinity(0))
    ram=int(read('/proc/meminfo').split()[1])*1024
    quota=read('/sys/fs/cgroup/cpu.max').split()
    cap=threads
    if quota and quota[0].isdigit(): cap=min(threads,int(quota[0])/int(quota[1]))
    limit=read('/sys/fs/cgroup/memory.max')
    if limit.isdigit(): ram=min(ram,int(limit))
    cards=[]
    for device in Path('/sys/bus/pci/devices').glob('*'):
        if not read(device/'class').startswith('0x03'): continue
        vendor=read(device/'vendor')
        label={'0x8086':'Intel','0x1002':'AMD','0x10de':'NVIDIA'}.get(vendor,vendor)
        name=label+' '+read(device/'device')
        if shutil.which('lspci'):
            try:
                line=sp.check_output(['lspci','-s',device.name],timeout=2,text=True)
                name=line.strip().split(': ')[-1] or name
            except (OSError,sp.SubprocessError): pass
        cards.append(name)
    return dict(cpu=cpu,threads=threads,cores=round(cap,2),ram=round(ram/2**30,1),cards=cards)

def clock():
    quota=read('/sys/fs/cgroup/cpu.max').split()
    stat=dict(x.split() for x in read('/sys/fs/cgroup/cpu.stat').splitlines() if len(x.split())==2)
    if quota and quota[0].isdigit() and 'usage_usec' in stat:
        return time.monotonic()*min(len(os.sched_getaffinity(0)),int(quota[0])/int(quota[1])),int(stat['usage_usec'])/1e6
    v=list(map(int,read('/proc/stat').splitlines()[0].split()[1:9]))
    return sum(v),sum(v)-v[3]-v[4]

def assess(profile,n,seconds,cpu,inputs,output,skipped,decoder):
    fps=min(25,PROFILES[profile][2])
    expected=round(fps*seconds)
    rates={k:round(v/seconds,1) for k,v in inputs.items()}
    missing=sum(max(0,expected-v) for v in inputs.values())
    slow=min([output,*inputs.values()])<.95*expected
    reasons=[]
    if slow: reasons.append('Låg bildtakt')
    if cpu>70: reasons.append('CPU över 70 %')
    if skipped>.02*expected: reasons.append('Överhopp över 2 %')
    return dict(profile=profile,n=n,seconds=round(seconds,2),cpu=round(cpu,1),fps=round(output/seconds,1),
                minFps=min(rates.values()),rates=rates,missing=missing,skipped=skipped,decoder=decoder,
                ok=not reasons,reasons=reasons)

def recommend(rows):
    passed=[r for r in rows if r['ok']]
    if not passed: return None
    best=max(passed,key=lambda r:(r['n'],min(25,PROFILES[r['profile']][2]),PROFILES[r['profile']][1],-r['cpu']))
    return {k:best[k] for k in ('n','profile','cpu','fps','decoder')}

class Cancelled(Exception): pass

class Test:
    def __init__(self,path,save):
        self.path,self.save=path,save
        self.lock=threading.RLock()
        self.stop=threading.Event()
        self.thread=None
        self.closed=False
        self.info=hardware()
        self.data=dict(state='idle',message='Redo',rows=[],best=None)
        if path.exists():
            try:
                report=json.loads(path.read_text())
                if isinstance(report,dict) and report.get('state')=='done': self.data=report
            except (OSError,ValueError): pass

    def snapshot(self):
        with self.lock: return dict(self.data,hardware=self.info)

    def update(self,**changes):
        with self.lock: self.data.update(changes)

    def start(self,req):
        n=req.get('count',10)
        mode=req.get('mode','auto')
        gpu=req.get('gpu','auto')
        profiles=req.get('profiles',['360p25','720p25'])
        if (type(n)!=int or not 1<=n<=10 or mode not in ('auto','fixed') or gpu not in relay.DECODERS
            or not isinstance(profiles,list) or not 1<=len(profiles)<=len(PROFILES)
            or not all(isinstance(p,str) and p in PROFILES for p in profiles) or len(set(profiles))!=len(profiles)):
            raise ValueError('Kontrollera kameror, testprofiler och avkodare.')
        if multiview.Image is None: raise ValueError('Pillow saknas. Kör bash install.sh.')
        with self.lock:
            if self.closed or self.thread and self.thread.is_alive(): raise ValueError('Ett test pågår redan.')
            self.stop.clear()
            self.data=dict(state='running',message='Kontrollerar avkodare…',rows=[],best=None,mode=mode,
                started=time.strftime('%Y-%m-%d %H:%M:%S'),limit=n,profiles=profiles,gpu=gpu,host=self.info)
            self.thread=threading.Thread(target=self.run,args=(profiles,n,mode,gpu),daemon=True)
            self.thread.start()

    def cancel(self):
        with self.lock:
            if self.data['state']=='running':
                self.stop.set()
                self.update(message='Stoppar testet…')

    def close(self):
        with self.lock:
            self.closed=True
            self.cancel()
        if self.thread:self.thread.join()

    def wait(self,delay=0):
        if self.stop.wait(delay):raise Cancelled()

    def run(self,profiles,limit,mode,gpu):
        try:
            os.nice(4)
            probes={}
            for brand in ('intel','amd','nvidia'):
                self.wait()
                probes[brand]=bool(relay.decoder(brand))
            self.update(probes=probes)
            rows=[]
            with tempfile.TemporaryDirectory(prefix='ptz-capacity-') as folder:
                for profile in profiles:
                    self.wait()
                    self.update(message=f'{profile} · skapar testvideo')
                    clip=self.clip(Path(folder),profile)
                    low,high=0,limit
                    count=limit
                    while low<high:
                        self.wait()
                        result=self.trial(Path(folder),profile,count,gpu,clip)
                        rows.append(result)
                        self.update(rows=rows.copy(),best=recommend(rows))
                        if mode=='fixed':break
                        if result['ok']:low=count
                        else:high=count-1
                        count=(low+high+1)//2
            self.wait()
            with self.lock:
                report=dict(self.data,state='done',message='Testet är klart',ended=time.strftime('%Y-%m-%d %H:%M:%S'))
                self.save(self.path,report)
                self.data=report
        except Cancelled:self.update(state='cancelled',message='Avbrutet. Delresultaten sparas inte.',best=None)
        except Exception as exc:
            self.update(state='error',message=str(exc) if type(exc)==ValueError else 'Testfel · kontrollera FFmpeg, MediaMTX och ledigt diskutrymme.',best=None)

    def launch(self,args):
        return sp.Popen(args,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)

    def finish(self,p):
        if p is None:return
        if p.poll() is None:p.terminate()
        try:p.wait(2)
        except sp.TimeoutExpired:p.kill();p.wait()

    def clip(self,folder,profile):
        w,h,f=PROFILES[profile]
        clip=folder/(profile+'.mp4')
        p=self.launch(['ffmpeg','-nostdin','-f','lavfi','-i',f'testsrc2=size={w}x{h}:rate={f}',
            '-t','4','-c:v','libx264','-preset','veryfast','-threads','2','-g',str(f),'-bf','0',
            '-b:v',('1M' if h==360 else '3M' if h==720 else '6M'),'-pix_fmt','yuv420p',str(clip)])
        try:
            start=time.monotonic()
            while p.poll() is None:
                self.wait(.1)
                if time.monotonic()-start>75:raise ValueError('Testvideon tog för lång tid att skapa.')
            if p.returncode:raise ValueError('FFmpeg kunde inte skapa H.264 med libx264.')
        finally:self.finish(p)
        return clip

    def trial(self,folder,profile,n,gpu,clip):
        prefix=f'{profile} · {n} ' + ('kamera' if n == 1 else 'kameror')
        self.update(message=prefix+' · ansluter')
        server=publisher=grid=None
        binary=ROOT/'mediamtx' if platform.machine()=='x86_64' else shutil.which('mediamtx')
        if not binary or not os.access(binary,os.X_OK): raise ValueError('MediaMTX saknas eller kan inte köras.')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        keys=['cam'+str(i+1) for i in range(n)]
        cfg=folder/'test.yml'
        cfg.write_text(json.dumps(dict(rtspAddress=f'127.0.0.1:{port}',rtspTransports=['tcp'],
            rtmp=False,hls=False,webrtc=False,srt=False,api=False,paths={k:{} for k in keys})))
        urls={k:f'rtsp://127.0.0.1:{port}/{k}' for k in keys}
        try:
            env={k:v for k,v in os.environ.items() if not k.startswith('MTX_')}
            server=sp.Popen([binary,cfg],env=env,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            for _ in range(60):
                self.wait(.08)
                if server.poll()!=None: raise ValueError('Kunde inte starta lokal MediaMTX.')
                try:
                    with socket.create_connection(('127.0.0.1',port),timeout=.15):break
                except OSError:continue
            else:raise ValueError('Ingen kontakt med lokal MediaMTX.')
            outputs='|'.join('[f=rtsp:rtsp_transport=tcp]'+url for url in urls.values())
            publisher=self.launch(['ffmpeg','-nostdin','-re','-stream_loop','-1','-i',str(clip),
                '-map','0:v:0','-c','copy','-f','tee',outputs])
            self.wait(.9)
            rows={k:dict(name=k,url=urls[k],transport='tcp',gpu=gpu,vmix=0,feed='main') for k in keys}
            grid=multiview.Grid(dict(multiview.DEFAULT,web=True,layout='4x3',height=720,
                fps=min(25,PROFILES[profile][2]),slots=keys),rows,SimpleNamespace(states='',streams={}), 'tcp')
            grid.view_until=time.monotonic()+90
            start=time.monotonic()
            while len(grid.frames)<n or grid.jpeg is None:
                self.wait(.15)
                if publisher.poll()!=None or server.poll()!=None:raise ValueError('Lokal RTSP-video avbröts.')
                if time.monotonic()-start>18:break
            self.wait(1.5)
            if not grid.frames:raise ValueError('Ingen testbild kunde avkodas. Prova CPU eller en lägre profil.')
            first=grid.received.copy()
            sent=grid.delivered
            skip=grid.skipped.get('web',0)
            a,b=clock()
            start=time.monotonic()
            for left in range(8,0,-1):
                self.update(message=f'{prefix} · mäter · {left} s kvar')
                self.wait(1)
            elapsed=time.monotonic()-start
            c,d=clock()
            if server.poll()!=None or publisher.poll()!=None: raise ValueError('Testserver eller videokälla avbröts.')
            inputs={k:grid.received.get(k,0)-first.get(k,0) for k in keys}
            flags=sum('GPU' in grid.routes.get(k,'') for k in keys)
            decoder='CPU' if not flags else f'GPU {flags}/{n}'
            result=assess(profile,n,elapsed,100*(d-b)/max(.001,c-a),inputs,grid.delivered-sent,
                          grid.skipped.get('web',0)-skip,decoder)
            if len(grid.frames)<n:
                result['ok']=False
                result['reasons'].append('Saknad källa')
            return result
        finally:
            if grid:grid.close()
            self.finish(publisher)
            self.finish(server)
