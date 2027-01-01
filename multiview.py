"""Shared, clocked mosaic. Independent latest-frame inputs and outputs."""
import relay
from urllib.parse import urlsplit
import socket, struct, ctypes, io, json, os, subprocess as sp, sys, threading, time
from pathlib import Path
sys.path.insert(0,str(Path.home()/'.local/share/ptz-studio-mix'))
try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image=None

DEFAULT=dict(studio=False,sleep=False,economy=False,web=False,rtsp=False,ndi=False,layout='2x2',height=720,fps=25,mbps=4,slots=[])
BUS={'pv4':(4,1),'pv8':(4,2),'pv16':(8,2)}
NAME='PTZ Studio - Multiview'

def validate(o,rows):
    c={k:o.get(k,v) for k,v in DEFAULT.items()}
    if not all(type(c[k]) is bool for k in ('web','rtsp','ndi','economy','sleep','studio')) or c['layout'] not in ('2x2','3x3','4x3',*BUS):
        raise ValueError('Ogiltiga multivyval')
    if c['height'] not in (720,1080) or c['fps'] not in (15,25,30) or c['mbps'] not in (2,4,6,8,12):
        raise ValueError('Ogiltigt videoformat')
    slots=c['slots']
    if not isinstance(slots,list) or len(slots)>(18 if c["layout"] in BUS else 12) or not all(isinstance(k,str) and (not k or k in rows) for k in slots):
        raise ValueError('Välj kameror igen')
    if any(c[k] for k in ('web','rtsp','ndi')):
        if Image is None: raise ValueError('Installera Pillow enligt MULTIVIEW.md och starta om.')
        if not any(slots[:{'2x2':4,'3x3':9,'4x3':12,'pv4':6,'pv8':10,'pv16':18}[c['layout']]]): raise ValueError('Välj minst en kamera')
    if c['ndi'] and any(x['name'].casefold()==NAME.casefold() for x in rows.values()):
        raise ValueError('NDI-namnet för multivyn är upptaget')
    return c

def ndi_child(w,h,fps,idle=0):
    import bridge
    ndi=bridge.NDI()
    sender=ndi.lib.bridge_create(NAME.encode())
    if not sender: raise RuntimeError()
    if idle:
        def report():
            while True:
                print('a' if ndi.receivers(sender)!=0 else 'z',end='',flush=True)
                time.sleep(.5)
        threading.Thread(target=report,daemon=True).start()
    buf=bytearray(w*h*2)
    ptr=(ctypes.c_ubyte*len(buf)).from_buffer(buf)
    try:
        while bridge.read_exact(sys.stdin.buffer,buf):
            if not ndi.lib.bridge_video(sender,ptr,w,h,fps,1): break
            print('1',flush=True)
    finally:
        ndi.lib.bridge_destroy(sender)
        ndi.close()

class Grid:
    def __init__(self,c,rows,monitor,transport):
        self.c=c
        self.monitor=monitor
        self.transport=transport
        self.h=c['height']
        self.w=self.h*16//9
        layout=c['layout']
        self.bus=layout in BUS
        self.n,m=BUS[layout] if self.bus else map(int,layout.split('x'))
        self.tw,self.th=self.w//self.n,self.h//(self.n if self.bus else m)
        count=self.n*m
        self.slots=c['slots'][:count]
        self.fixed=(c['slots'][count:count+2]+['',''])[:2] if self.bus else []
        self.bottom=self.h-m*self.th
        self.rows={k:rows[k] for k in self.slots+self.fixed if k in rows}
        self.frames={}
        self.received={}
        self.delivered=0
        self.owners={}
        unique={}
        for key,row in self.rows.items():
            self.owners[key]=unique.setdefault((row.get('url',key),row.get('transport'),row.get('feed'),row.get('substream')),key)
        self.rates={}
        self.errors={}
        self.status={}
        self.stop=threading.Event()
        self.processes=set()
        self.labels={}
        self.jobs={}
        self.timings={}
        self.lock=threading.Lock()
        self.threads=[]
        self.ready=threading.Condition()
        self.latest=None
        self.jpeg=None
        self.view_until=0
        self.ndi_until=0
        self.skipped={}
        self.gaps={}
        self.routes={}
        self.overruns=0
        self.active=Image is not None and any(c[k] for k in ('web','rtsp','ndi'))
        if not self.active: return
        for key in set(self.owners.values()): self.launch(self.input,key)
        for out in ('rtsp','ndi','web'):
            if c[out]: self.launch(self.output,out)
        self.launch(self.compose)

    def launch(self,fn,*args):
        def start():
            if self.c.get('studio'):
                try: os.nice(6)
                except OSError: pass
            fn(*args)
        t=threading.Thread(target=start,daemon=True)
        self.threads.append(t)
        t.start()

    def spawn(self,cmd,**kwargs):
        with self.lock:
            if self.stop.is_set(): raise InterruptedError()
            kwargs.setdefault("stderr",sp.DEVNULL)
            p=sp.Popen(cmd,**kwargs)
            self.processes.add(p)
            return p

    def finish(self,p):
        if p:
            if p.poll() is None: p.kill()
            p.wait()
            self.jobs.pop(p.pid,None)
            with self.lock: self.processes.discard(p)

    def close(self):
        self.stop.set()
        with self.ready: self.ready.notify_all()
        with self.lock:
            for p in self.processes: p.kill()
        for t in self.threads: t.join(1)

    def read_errors(self,key,pipe):
        # Translate known FFmpeg messages instead of displaying private URLs.
        with pipe:
            for line in pipe:
                line=line.lower()
                for token,message in (
                    (b'401', 'RTSP-inloggning nekad (401)'),
                    (b'403', 'Åtkomst nekad (403)'),
                    (b'404', 'RTSP-sökvägen saknas (404)'),
                    (b'453', 'Kameran saknar kapacitet för fler strömmar (453)'),
                    (b'461', 'Kameran stöder inte vald transport (461)'),
                    (b'connection refused', 'Anslutningen nekades'),
                    (b'timed out', 'Kameran svarade inte i tid'),
                    (b'unrecognized option', 'FFmpeg stöder inte ett kommandoval'),
                    (b'no route', 'Ingen nätverksväg till kameran'),
                    (b'filter', 'FFmpeg kunde inte skala bilden'),
                    (b'decod', 'Avkodningsfel i FFmpeg')):
                    if token in line:
                        self.errors[key]=message
                        break

    def requested(self,out):
        if not self.c[out]: return False
        if out=='web': return time.monotonic()<self.view_until
        if not self.c.get('sleep'): return True
        if out=='ndi': return time.monotonic()<self.ndi_until
        return self.monitor.proxy.grid_active()

    def visible(self):
        return any(self.requested(out) for out in ('web','rtsp','ndi'))

    def tap(self,key):
        if self.rows[key].get('feed','auto')!='auto': return None
        for k,stream in list(getattr(self.monitor,'streams',{}).items()):
            if self.owners.get(k)==key and stream.status()['state']=='live':
                return getattr(stream,'tap_path',None)

    def input_size(self,key):
        # A floating bus may pick any source. Fixed buses can share a decoder
        # with their thumbnails, including aliases for the same input.
        if self.bus and (not all(self.fixed) or any(self.owners.get(k)==key for k in self.fixed)):
            row=self.rows[key]
            feed=row.get('feed','auto')
            small=feed=='640x360' or (feed=='shared' and row.get('substream')=='640x360')
            if small and self.h>720: return 640,360
            return self.w//2,self.h//2
        return self.tw,self.th

    def input(self,key):
        row=self.rows[key]
        w,h=self.input_size(key)
        source=row['url']
        transport=row['transport']
        feed=row.get('feed','auto')
        if feed=='shared':
            source=self.monitor.proxy.shared_url(row['ptz'])
            transport=self.transport
        elif feed in ('640x360','1280x720'):
            source=relay.proxy_source(source,feed)
        elif feed=='auto' and self.c.get('economy') and urlsplit(source).path=='/axis-media/media.amp':
            source=relay.proxy_source(source,'640x360')
        cmd=['ffmpeg','-nostdin','-v','error','-rtsp_transport',transport,'-timeout','12000000' if feed=='shared' else '5000000',
             '-threads','2','-i',source,'-map','0:v:0','-an','-vf',
             f'scale={w}:{h}:flags=fast_bilinear:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2',
             '-fps_mode','passthrough','-pix_fmt','rgb24','-threads','1','-f','rawvideo','pipe:1']
        cmd[1:1]=['-filter_threads','1']
        use_gpu=row.get('gpu','cpu')
        while not self.stop.is_set():
            if not self.visible():
                self.errors.pop(key,None)
                self.stop.wait(.15)
                continue
            p=conn=None
            switch=False
            path=self.tap(key)
            try:
                args=cmd
                if path:
                    try:
                        conn=socket.socket(socket.AF_UNIX)
                        conn.settimeout(2)
                        conn.connect(path)
                        conn.sendall(bytes([self.c["fps"]]))
                        header=b''
                        while len(header)<8:
                            part=conn.recv(8-len(header))
                            if not part: raise OSError()
                            header+=part
                        width,height=struct.unpack('!II',header)
                        conn.setblocking(True)
                        args=cmd[:6]+['-f','rawvideo','-pixel_format','uyvy422','-video_size',f'{width}x{height}',
                            '-i','pipe:0']+cmd[cmd.index('-map'):]
                    except OSError:
                        if conn: conn.close()
                        conn=None
                if not conn:
                    args=relay.accelerated(cmd,use_gpu)
                    index=args.index('-vf')+1
                    fps=self.c['fps']
                    args[index]=f"select='isnan(prev_selected_t)+gt(floor(t*{fps}+0.001),floor(prev_selected_t*{fps}+0.001))',"+args[index]
                self.routes[key]='NDI' if conn else ('Delad' if feed=='shared' else 'RTSP')+(' GPU' if '-hwaccel' in args else '')
                p=self.spawn(args,stdin=conn,stdout=sp.PIPE,stderr=sp.PIPE)
                self.jobs[p.pid]=("Multiview · delad NDI-bild · " if conn else "Multiview · RTSP in · ")+key
                if conn: conn.close()
                threading.Thread(target=self.read_errors,args=(key,p.stderr),daemon=True).start()
                start=time.monotonic()
                count=0
                while not self.stop.is_set():
                    data=p.stdout.read(w*h*3)
                    if len(data)!=w*h*3: break
                    now=time.monotonic()
                    if not self.visible() or (not path and self.tap(key)):
                        switch=True
                        break
                    self.errors.pop(key,None)
                    if key in self.frames:
                        dt=now-self.frames[key][0]
                        self.gaps[key]=round(dt*1000)
                    self.frames[key]=(now,Image.frombytes('RGB',(w,h),data))
                    self.received[key]=self.received.get(key,0)+1
                    count+=1
                    if now-start>=2:
                        self.rates[key]=round(count/(now-start),1)
                        count,start=0,now
            except FileNotFoundError: self.errors[key]='FFmpeg saknas'
            except OSError: self.errors[key]='Kan inte starta FFmpeg'
            finally:
                if conn: conn.close()
                self.errors.setdefault(key,'Ingen videobild, försöker igen')
                self.finish(p)
                if p and p.stdout: p.stdout.close()
                if not switch and not conn and '-hwaccel' in args: use_gpu='cpu'
                self.routes.pop(key,None)
                self.gaps.pop(key,None)
                self.frames.pop(key,None)
                self.rates[key]=0
            if not switch: self.stop.wait(2)

    def render(self,now,font):
        canvas=Image.new('RGB',(self.w,self.h),'#080e16')
        draw=ImageDraw.Draw(canvas)
        states={}
        for k,row in self.rows.items():
            n=row['vmix']
            raw=self.monitor.states
            states[k]=self.monitor.frame(k,row) if hasattr(self.monitor,'frame') else (raw[n-1] if 0<n<=len(raw) else '0')
        frames=self.frames.copy()
        def tile(k,x,y,w,h,state,title=''):
            color={'1':'#ed2039','2':'#008850'}.get(state,'#172436')
            ts,frame=frames.get(self.owners.get(k,k),(0,None))
            live=frame is not None and now-ts<2
            if live:
                if frame.size!=(w,h): frame=frame.resize((w,h),0)
                canvas.paste(frame,(x,y))
            elif k: self.rates[k]=0
            name=self.rows[k]['name'] if k else 'Ingen källa'
            text=title+('OFFLINE  ' if k and not live else '')+name
            end=y+h-1
            size=max(22,h//12)
            draw.rectangle((x,y,x+w-1,end),outline=color,width=4)
            key=(w,size,color,text)
            if key not in self.labels:
                if len(self.labels)>=128: self.labels.clear()
                strip=Image.new('RGB',(w,size+1),color)
                pen=ImageDraw.Draw(strip)
                try:
                    text=text[:max(20,w//6)]
                    while text and pen.textlength(text,font=font)>w-16: text=text[:-3]+'…' if len(text)>3 else ''
                    pen.text((8,2),text,fill='white',font=font)
                except UnicodeError: pen.text((8,2),k,fill='white',font=font)
                self.labels[key]=strip
            canvas.paste(self.labels[key],(x,end-size))
        if self.bus:
            for i,(state,label) in enumerate([('2','PREVIEW'),('1','PROGRAM')]):
                matches=list(dict.fromkeys(k for k in self.slots if states.get(k)==state))
                k=self.fixed[i] or (matches[0] if matches else '')
                suffix=' · Fast' if self.fixed[i] else (f' · 1 av {len(matches)}' if len(matches)>1 else '')
                tile(k,i*self.w//2,(self.bottom-self.h//2)//2,self.w//2,self.h//2,state,label+suffix+'   ')
        for i,k in enumerate(self.slots):
            if k not in self.rows: continue
            x=i%self.n*self.tw
            y=(self.bottom if self.bus else 0)+i//self.n*self.th
            tile(k,x,y,self.tw,self.th,states[k])
        return canvas

    def measure(self,label,start):
        ms=(time.monotonic()-start)*1000
        self.timings[label]=round(.9*self.timings.get(label,ms)+.1*ms,2)

    def compose(self):
        try: font=ImageFont.truetype('DejaVuSans.ttf',max(14,self.th//18))
        except OSError: font=ImageFont.load_default()
        start=deadline=time.monotonic()
        count=seq=0
        while not self.stop.is_set():
            now=time.monotonic()
            if not self.visible():
                self.status['mix']='Vilar'
                self.timings.clear()
                self.jpeg=self.latest=None
                self.stop.wait(.15)
                start=deadline=time.monotonic()
                count=0
                continue
            canvas=self.render(now,font)
            seq+=1
            data=canvas.tobytes() if self.requested('rtsp') or self.requested('ndi') else None
            with self.ready:
                self.latest=(seq,canvas,data)
                self.ready.notify_all()
            self.measure('Bildmix',now)
            count+=1
            if now-start>=2:
                self.status['mix']=round(count/(now-start),1)
                count,start=0,now
            deadline+=1/self.c['fps']
            if deadline<time.monotonic()-.08:
                self.overruns+=1
                deadline=time.monotonic()
            self.stop.wait(max(0,deadline-time.monotonic()))

    def intel_encoder(self):
        # Opt in through the existing Intel + economy choices. Keep IRIZ unchanged.
        if not self.c.get('economy') or not any(r.get('gpu')=='intel' for r in self.rows.values()):
            return None
        flags=relay.decoder('intel')
        if not flags: return None
        device=['-vaapi_device',flags[-1]]
        options=['-vf','format=nv12,hwupload','-c:v','h264_vaapi','-profile:v','constrained_baseline',
                 '-bf','0','-g',str(self.c['fps']//2),'-async_depth','1']
        probe=['ffmpeg','-v','error']+device+['-f','lavfi','-i',f"color=s={self.w}x{self.h}:r={self.c['fps']}",
               '-frames:v','2']+options+['-f','h264','pipe:1']
        try:
            stream=sp.check_output(probe,stderr=sp.DEVNULL,timeout=4)
        except (OSError,sp.SubprocessError):
            return None
        # H.264 SPS followed by profile_idc 66 (Baseline).
        return (device,options) if bytes.fromhex('0000016742') in stream else None

    def output(self,out):
        fps=self.c['fps']
        rate=str(self.c['mbps'])+'M'
        raw=['ffmpeg','-v','error','-filter_threads','1','-f','rawvideo','-pix_fmt','rgb24','-s',f'{self.w}x{self.h}','-r',str(fps),'-i','pipe:0','-an','-threads','2']
        intel=None
        checked=False
        while not self.stop.is_set():
            if out=='rtsp' and not self.requested(out):
                self.status[out]='Vilar'
                self.stop.wait(.2)
                continue
            p=q=None
            self.status[out]='Startar'
            try:
                if out=='rtsp':
                    if not checked:
                        intel=self.intel_encoder()
                        checked=True
                    self.status['Kodare']='Intel VAAPI' if intel else 'CPU'
                    encode=raw[:3]+intel[0]+raw[3:]+intel[1] if intel else raw+['-c:v','libx264','-preset',('ultrafast' if self.c.get('economy') else 'veryfast'),'-tune','zerolatency','-profile:v','baseline',
                        '-pix_fmt','yuv420p','-bf','0','-g',str(fps//2),'-x264-params','repeat-headers=1']
                    p=self.spawn(encode+['-b:v',rate,'-maxrate',rate,'-bufsize',rate,'-f','rtsp','-rtsp_transport',self.transport,
                        'rtsp://127.0.0.1:8554/multiview'],stdin=sp.PIPE)
                elif out=='ndi':
                    p=self.spawn(raw+['-pix_fmt','uyvy422','-f','rawvideo','pipe:1'],stdin=sp.PIPE,stdout=sp.PIPE)
                    q=self.spawn([sys.executable,__file__,str(self.w),str(self.h),str(fps),str(int(self.c.get('sleep',False)))],stdin=p.stdout,stdout=sp.PIPE)
                    p.stdout.close()
                    os.set_blocking(q.stdout.fileno(),False)
                for child in (p,q):
                    if child: self.jobs[child.pid]="Multiview · "+out.upper()+" ut"
                seq=count=0
                start=time.monotonic()
                while not self.stop.is_set():
                    frame=self.latest
                    if q and q.poll() is not None: raise BrokenPipeError()
                    if q:
                        receipt=q.stdout.read() or b''
                        if b'a' in receipt: self.ndi_until=time.monotonic()+3
                        count+=receipt.count(b'1')
                    if not self.requested(out):
                        if out=='rtsp': break
                        self.status[out]='Vilar'
                        self.timings.pop('Webb JPEG' if out=='web' else 'NDI · skrivtid',None)
                        seq=count=0
                        start=time.monotonic()
                        self.stop.wait(.1)
                        continue
                    if not frame or seq==frame[0] or (out!='web' and frame[2] is None):
                        with self.ready:
                            self.ready.wait_for(lambda: self.latest is not frame or self.stop.is_set(),.1)
                        continue
                    if seq and frame[0]>seq+1:
                        self.skipped[out]=self.skipped.get(out,0)+frame[0]-seq-1
                    seq,image,data=frame
                    tick=time.monotonic()
                    if out=='web':
                        buf=io.BytesIO()
                        image.save(buf,'JPEG',quality=72)
                        with self.ready:
                            self.jpeg=(seq,buf.getvalue())
                            self.ready.notify_all()
                        self.delivered+=1
                    else:
                        p.stdin.write(data)
                        p.stdin.flush()
                    self.measure("Webb JPEG" if out=="web" else out.upper()+" · skrivtid",tick)
                    if not q: count+=1
                    now=time.monotonic()
                    if now-start>=2:
                        self.status[out]=round(count/(now-start),1)
                        count,start=0,now
            except OSError:
                if intel:
                    intel=None
                    self.status['Kodare']='CPU · reserv'
                self.status[out]='Fel · nytt försök'
            finally:
                self.finish(p)
                self.finish(q)
                for child in (p,q):
                    if child:
                        for pipe in (child.stdin,child.stdout):
                            if pipe:
                                try: pipe.close()
                                except OSError: pass
            self.stop.wait(2)

if __name__=='__main__': ndi_child(*map(int,sys.argv[1:]))
