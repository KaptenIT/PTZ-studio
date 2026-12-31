"""Shared, clocked mosaic. Independent latest-frame inputs and outputs."""
import ctypes, io, json, os, subprocess as sp, sys, threading, time
from pathlib import Path
sys.path.insert(0,str(Path.home()/'.local/share/ptz-studio-mix'))
try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image=None

DEFAULT=dict(web=False,rtsp=False,ndi=False,layout='2x2',height=720,fps=25,mbps=4,slots=[])
BUS={'pv4':(4,1),'pv8':(4,2),'pv16':(8,2)}
NAME='PTZ Studio - Multiview'

def validate(o,rows):
    c={k:o.get(k,v) for k,v in DEFAULT.items()}
    if not all(type(c[k]) is bool for k in ('web','rtsp','ndi')) or c['layout'] not in ('2x2','3x3','4x3',*BUS):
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

def ndi_child(w,h,fps):
    import bridge
    ndi=bridge.NDI()
    sender=ndi.lib.bridge_create(NAME.encode())
    if not sender: raise RuntimeError()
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
        self.rates={}
        self.errors={}
        self.status={}
        self.stop=threading.Event()
        self.processes=set()
        self.lock=threading.Lock()
        self.threads=[]
        self.latest=None
        self.jpeg=None
        self.view_until=0
        self.active=Image is not None and any(c[k] for k in ('web','rtsp','ndi'))
        if not self.active: return
        for key in self.rows: self.launch(self.input,key)
        for out in ('rtsp','ndi','web'):
            if c[out]: self.launch(self.output,out)
        self.launch(self.compose)

    def launch(self,fn,*args):
        t=threading.Thread(target=fn,args=args,daemon=True)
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
            with self.lock: self.processes.discard(p)

    def close(self):
        self.stop.set()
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

    def input(self,key):
        row=self.rows[key]
        w,h=(self.w//2,self.h//2) if self.bus else (self.tw,self.th)
        cmd=['ffmpeg','-nostdin','-v','error','-rtsp_transport',row['transport'],'-timeout','5000000',
             '-threads','2','-i',row['url'],'-map','0:v:0','-an','-vf',
             f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2',
             '-fps_mode','passthrough','-pix_fmt','rgb24','-threads','1','-f','rawvideo','pipe:1']
        while not self.stop.is_set():
            p=None
            try:
                p=self.spawn(cmd,stdout=sp.PIPE,stderr=sp.PIPE)
                threading.Thread(target=self.read_errors,args=(key,p.stderr),daemon=True).start()
                start=time.monotonic()
                count=0
                while not self.stop.is_set():
                    data=p.stdout.read(w*h*3)
                    if len(data)!=w*h*3: break
                    now=time.monotonic()
                    self.errors.pop(key,None)
                    self.frames[key]=(now,Image.frombytes('RGB',(w,h),data))
                    count+=1
                    if now-start>=2:
                        self.rates[key]=round(count/(now-start),1)
                        count,start=0,now
            except FileNotFoundError: self.errors[key]='FFmpeg saknas'
            except OSError: self.errors[key]='Kan inte starta FFmpeg'
            finally:
                self.errors.setdefault(key,'Ingen videobild, försöker igen')
                self.finish(p)
                self.frames.pop(key,None)
                self.rates[key]=0
            self.stop.wait(2)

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
            ts,frame=frames.get(k,(0,None))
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
            draw.rectangle((x,end-size,x+w-1,end),fill=color)
            try:
                text=text[:max(20,w//6)]
                while text and draw.textlength(text,font=font)>w-16: text=text[:-3]+'…' if len(text)>3 else ''
                draw.text((x+8,end-size+2),text,fill='white',font=font)
            except UnicodeError: draw.text((x+8,end-size+2),k,fill='white',font=font)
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

    def compose(self):
        try: font=ImageFont.truetype('DejaVuSans.ttf',max(14,self.th//18))
        except OSError: font=ImageFont.load_default()
        start=deadline=time.monotonic()
        count=seq=0
        while not self.stop.is_set():
            now=time.monotonic()
            canvas=self.render(now,font)
            seq+=1
            self.latest=(seq,canvas,canvas.tobytes() if self.c['ndi'] or self.c['rtsp'] else None)
            count+=1
            if now-start>=2:
                self.status['mix']=round(count/(now-start),1)
                count,start=0,now
            deadline+=1/self.c['fps']
            if deadline<time.monotonic()-.08: deadline=time.monotonic()
            self.stop.wait(max(0,deadline-time.monotonic()))

    def output(self,out):
        fps=self.c['fps']
        rate=str(self.c['mbps'])+'M'
        raw=['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{self.w}x{self.h}','-r',str(fps),'-i','pipe:0','-an','-threads','2']
        while not self.stop.is_set():
            p=q=None
            self.status[out]='Startar'
            try:
                if out=='rtsp':
                    p=self.spawn(raw+['-c:v','libx264','-preset','veryfast','-tune','zerolatency','-profile:v','baseline',
                        '-pix_fmt','yuv420p','-bf','0','-g',str(fps//2),'-x264-params','repeat-headers=1',
                        '-b:v',rate,'-maxrate',rate,'-bufsize',rate,'-f','rtsp','-rtsp_transport',self.transport,
                        'rtsp://127.0.0.1:8554/multiview'],stdin=sp.PIPE)
                elif out=='ndi':
                    p=self.spawn(raw+['-pix_fmt','uyvy422','-f','rawvideo','pipe:1'],stdin=sp.PIPE,stdout=sp.PIPE)
                    q=self.spawn([sys.executable,__file__,str(self.w),str(self.h),str(fps)],stdin=p.stdout,stdout=sp.PIPE)
                    p.stdout.close()
                    os.set_blocking(q.stdout.fileno(),False)
                seq=count=0
                start=time.monotonic()
                while not self.stop.is_set():
                    frame=self.latest
                    if q and q.poll() is not None: raise BrokenPipeError()
                    if out=='web' and self.view_until<time.monotonic():
                        self.status[out]='Väntar'
                        self.stop.wait(.1)
                        start=time.monotonic()
                        count=0
                        continue
                    if not frame or seq==frame[0]:
                        self.stop.wait(.003)
                        continue
                    seq,image,data=frame
                    if out=='web':
                        buf=io.BytesIO()
                        image.save(buf,'JPEG',quality=72)
                        self.jpeg=(seq,buf.getvalue())
                    else:
                        p.stdin.write(data)
                        p.stdin.flush()
                    count+=(q.stdout.read() or b'').count(b'1') if q else 1
                    now=time.monotonic()
                    if now-start>=2:
                        self.status[out]=round(count/(now-start),1)
                        count,start=0,now
            except OSError: self.status[out]='Fel · nytt försök'
            finally:
                self.finish(p)
                self.finish(q)
            self.stop.wait(2)

if __name__=='__main__': ndi_child(*map(int,sys.argv[1:]))
