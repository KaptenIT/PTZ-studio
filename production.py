"""Linux host telemetry, vMix TCP tally and Axis JPEG previews."""
import os, socket, threading, time, re
from pathlib import Path
import control, iriz

def vmix_inputs(host):
    import xml.etree.ElementTree as ET
    with socket.create_connection((host,8099),timeout=3) as sock, sock.makefile('rb') as lines:
        sock.sendall(b'XML\r\n')
        header=lines.readline(128).split()
        if len(header)!=2 or header[0]!=b'XML' or not 0<int(header[1])<=8388608:
            raise ValueError('XML')
        root=ET.fromstring(lines.read(int(header[1])).strip())
        return [[int(i.get('number')),i.get('title') or i.text or ''] for i in root.findall('./inputs/input')
                if i.get('number','').isdigit() and 1<=int(i.get('number'))<=1000]

class Monitor:
    def __init__(self):
        self.lock=threading.Lock()
        self.prev=None
        self.usage=()
        self.costs=[]
        self.latest={}
        self.host=''
        self.states=''
        self.message='Av'
        self.stop=threading.Event()
        self.thread=threading.Thread(target=self.loop,daemon=True)
        self.inputs=[]
        self.thread.start()
        threading.Thread(target=self.discover,daemon=True).start()

    def discover(self):
        while not self.stop.wait(2):
            host=self.host
            if host and self.states:
                try: items=vmix_inputs(host)
                except Exception: items=[]
                if host==self.host and self.states: self.inputs=items
                self.stop.wait(3)

    def loop(self):
        while not self.stop.is_set():
            host=self.host
            if not host:
                self.stop.wait(.3)
                continue
            try:
                with socket.create_connection((host,8099),timeout=2) as sock, sock.makefile('rb') as lines:
                    while host==self.host and not self.stop.is_set():
                        sock.sendall(b'TALLY\r\n')
                        line=lines.readline(4096).strip()
                        if not re.fullmatch(rb'TALLY OK [012]+',line):
                            raise ValueError()
                        if host==self.host:
                            self.states=line[9:].decode()
                            self.message='Ansluten'
                        self.stop.wait(.25)
            except (OSError,ValueError):
                if host==self.host:
                    self.states=''
                    self.inputs=[]
                    self.message='Ingen kontakt med vMix på TCP 8099'
                    self.stop.wait(2)

    def performance(self,m):
        with self.lock:
            now=time.monotonic()
            if self.usage and now-self.usage[0]<1: return self.costs
            grid=m.grid
            jobs={os.getpid():'PTZ Studio · webb, styrning och bildmix'}
            jobs.update(grid.jobs.copy())
            for key,stream in m.streams.copy().items():
                pid=getattr(stream,'pid',None)
                if not pid: continue
                jobs[pid]='NDI · '+key
                try:
                    for child in Path(f'/proc/{pid}/task/{pid}/children').read_text().split():
                        jobs[int(child)]=jobs[pid]
                except OSError: pass
            proxy=m.proxy
            if proxy.pid and proxy.child: jobs[proxy.pid]='MediaMTX · distribution'
            folder=proxy.temp
            if folder:
                for route in list(proxy.inputs):
                    try:
                        pid=int((Path(folder.name)/(route+'.pid')).read_text())
                        if Path(f'/proc/{pid}/comm').read_text().strip()=='ffmpeg':
                            jobs[pid]='IRIZ · '+route
                    except (OSError,ValueError): pass
            then,old=self.usage or (now,{})
            current={}
            cpu={}
            for pid,label in jobs.items():
                try:
                    fields=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
                    key=pid,fields[19]
                    ticks=int(fields[11])+int(fields[12])
                except (OSError,IndexError,ValueError): continue
                current[key]=ticks
                if key in old:
                    cpu[label]=cpu.get(label,0)+(ticks-old[key])/os.sysconf('SC_CLK_TCK')/(now-then)*100
            self.usage=now,current
            self.costs=sorted([[label,round(value,1)] for label,value in cpu.items()],key=lambda row:-row[1])
            return self.costs

    def sample(self):
        with self.lock:
            now=time.monotonic()
            if not self.prev or now-self.prev[0]>=1:
                cpu=list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
                mem={x.split(':')[0]:int(x.split()[1]) for x in Path('/proc/meminfo').read_text().splitlines()}
                net={}
                for line in Path('/proc/net/dev').read_text().splitlines()[2:]:
                    name,values=line.split(':')
                    if name.strip()!='lo':
                        net[name.strip()]=[int(values.split()[i]) for i in (0,8)]
                total,idle=sum(cpu),sum(cpu[3:5])
                stats=dict(ram=round(100*(1-mem['MemAvailable']/mem['MemTotal'])),cpu=None,net={})
                if self.prev:
                    t,a,b,n=self.prev
                    if total>a:
                        stats['cpu']=round(100*(1-(idle-b)/(total-a)))
                    for name,v in net.items():
                        if name in n:
                            stats['net'][name]=[round(max(0,x-y)*8/(now-t)/1e6,2) for x,y in zip(v,n[name])]
                self.prev=now,total,idle,net
                self.latest=stats
            return dict(**self.latest,host=self.host,states=self.states,message=self.message)

def snapshot(cfg):
    host,user,password=control.credentials(cfg)
    cam=iriz.Axis('http://'+host,user,password,None)
    with cam.http.open(cam.base+'/axis-cgi/jpg/image.cgi?resolution=640x360&compression=40',timeout=2) as res:
        data=res.read(1000000)
    if not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
        raise ValueError('JPEG saknas')
    return data
