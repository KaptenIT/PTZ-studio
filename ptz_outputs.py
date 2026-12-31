"""VISCA forwarding and ONVIF Media1 / PTZ adapter."""
import collections, select, socket, struct, time
from urllib.parse import urlsplit
from xml.sax.saxutils import escape
import iriz

PORTS={'axis':80,'onvif':80,'visca':52381,'udp':1259,'tcp':5678}

def packet(kind,seq,payload):
    return struct.pack('!HHI',kind,len(payload),seq)+payload

def unpack(data):
    if data[:1] not in (b'\x01',b'\x02'):return None,None,data
    if len(data)<8:return None,None,b''
    kind,size,seq=struct.unpack('!HHI',data[:8])
    return kind,seq,data[8:] if len(data)==8+size else b''

class Forward:
    """Keep the original VISCA payload. Route device replies to the IRIZ sender."""
    def __init__(self,w,endpoint,mode):
        self.w,self.endpoint,self.mode=w,endpoint,mode
        self.seq=0
        self.routes={}
        self.pending=collections.deque(maxlen=128)
        self.sockets={}
        self.running={}
        self.last=None
        self.buffer=b''
        self.device=None
        self.cache={}

    def send(self,b,route):
        if self.device is None:
            if self.mode=='tcp':
                self.device=socket.create_connection(self.endpoint,timeout=1)
                self.device.settimeout(.5)
            else:
                self.device=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
                self.device.connect(self.endpoint)
        if self.mode=='visca':
            kind=0x200 if b==b'\x01' else 0x110 if b[1]==9 else 0x100
            if kind==0x200:self.seq=0
            self.seq=(self.seq+1)&0xffffffff
            self.routes[self.seq]=route
            if len(self.routes)>256:self.routes.pop(next(iter(self.routes)))
            b=packet(kind,self.seq,b)
        else:self.pending.append(route+(b[1]==9,) if route else None)
        self.device.sendall(b)

    def incoming(self,data,addr):
        if addr[0]!=self.w.controller:return
        kind,seq,b=unpack(data)
        if kind not in (None,0x100,0x110,0x200):return
        if kind==0x200:
            if b!=b'\x01':return
            self.cache.clear()
            if self.mode!='visca':
                self.local.sendto(packet(0x201,seq,b),addr)
                return
        elif len(b)<3 or not 129<=b[0]<=136 or b[-1]!=255 or 255 in b[:-1]:return
        now=time.monotonic()
        route=(addr,seq,now)
        if seq is not None:
            self.cache={k:v for k,v in self.cache.items() if now-v[0]<3}
            key=(addr,seq)
            if key in self.cache and self.cache[key][1]==b:
                reply=self.cache[key][2]
                if reply:self.local.sendto(reply,addr)
                return
            self.cache[key]=(now,b,None)
        self.last=route
        self.w.last=time.strftime('%H:%M:%S')
        self.send(b,route)
        if len(b)==9 and b[1:4]==bytes([1,6,1]):
            self.motion('pt',b[6:8]!=bytes([3,3]),b[:4]+bytes([1,1,3,3,255]))
        elif len(b)==6 and b[1:3]==bytes([1,4]) and b[3] in (7,8):
            self.motion(b[3],b[4]!=0,b[:4]+bytes([0,255]))

    def motion(self,key,on,stop):
        if on:self.running[key]=(time.monotonic()+2,stop)
        else:self.running.pop(key,None)

    def check(self,force=False):
        for key,(deadline,b) in list(self.running.items()):
            if force or time.monotonic()>=deadline:
                self.running.pop(key,None)
                self.send(b,None)

    def response(self,data):
        kind,seq,b=unpack(data)
        if not b:return
        if self.mode=='visca':
            if kind not in (0x111,0x201):return
            route=self.routes.get(seq)
        else:
            if len(b)<3 or b[-1]!=255:return
            channel=b[1]&15
            code=b[1]>>4
            if code in (5,6) and channel in self.sockets:
                route=self.sockets.pop(channel)
            else:
                query=code==5 and channel==0
                index=next((i for i,r in enumerate(self.pending) if r and r[3]==query),0)
                if not self.pending:return
                route=self.pending[index]
                del self.pending[index]
                if code==4:self.sockets[channel]=route
        if not route:return
        addr,original,at=route[:3]
        if time.monotonic()-at>60:return
        out=b if original is None else packet(0x201 if kind==0x201 else 0x111,original,b)
        cached=self.cache.get((addr,original))
        if cached and cached[0]==at:self.cache[addr,original]=(at,cached[1],out)
        self.local.sendto(out,addr)
        self.w.error='Kameran avvisade VISCA-kommandot' if len(b)>1 and b[1]>>4==6 else ''

    def serve(self):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as local:
            self.local=local
            local.bind((self.w.bind,self.w.port))
            self.w.status='Lyssnar'
            try:
                while not self.w.stop.is_set():
                    self.check()
                    readers=[local]+([self.device] if self.device else [])
                    for s in select.select(readers,[],[],.08)[0]:
                        if s is local:self.incoming(*local.recvfrom(1024))
                        else:
                            chunk=s.recv(4096)
                            if not chunk:raise ConnectionError('Kameran stängde anslutningen')
                            if self.mode=='tcp':
                                self.buffer+=chunk
                                if len(self.buffer)>8192:raise ValueError('Ogiltigt VISCA-svar')
                                while b'\xff' in self.buffer:
                                    msg,_,self.buffer=self.buffer.partition(b'\xff')
                                    self.response(msg+b'\xff')
                            else:self.response(chunk)
            finally:
                try:self.check(True)
                except OSError:pass
                if self.device:self.device.close()

class Onvif(iriz.Axis):
    def __init__(self,base,user,password,profile):
        super().__init__(base,user,password,None)
        self.paths={'device':'/onvif/device_service'}
        self.running={}
        caps=self.invoke('device','GetCapabilities','<t:Category>All</t:Category>')
        for key in ('Media','PTZ'):
            addr=caps.findtext('.//'+key+'/XAddr')
            iriz.require(addr,'ONVIF saknar '+key)
            path=urlsplit(addr)
            iriz.require(path.path.startswith('/'))
            self.paths[key.lower()]=path.path+('?'+path.query if path.query else '')
        profiles=self.invoke('media','GetProfiles').findall('Profiles')
        self.token=next((p.get('token') for p in profiles if
            (p.get('token')==profile if profile else p.find('PTZConfiguration') is not None)),None)
        iriz.require(self.token,'Ingen passande ONVIF-profil med PTZ')
        self.profile='<t:ProfileToken>'+escape(self.token)+'</t:ProfileToken>'

    def call(self,path,body=None):
        return super().call(self.path,body)

    def invoke(self,service,op,body=''):
        self.path=self.paths[service]
        version='20' if service=='ptz' else '10'
        xml=f'<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:t="http://www.onvif.org/ver{version}/{service}/wsdl" xmlns:tt="http://www.onvif.org/ver10/schema"><s:Body><t:{op}>{body}</t:{op}></s:Body></s:Envelope>'
        return self.request_xml(xml,op)

    def send(self,op,body=''):
        return self.invoke('ptz',op,self.profile+body)

    def check(self,force=False):
        for axis,until in list(self.running.items()):
            if force or time.monotonic()>=until:
                self.running.pop(axis,None)
                try:self.halt(axis)
                except Exception:pass

    def halt(self,axis):
        self.running.pop(axis,None)
        self.send('Stop','<t:PanTilt>'+('true' if axis=='pt' else 'false')+'</t:PanTilt><t:Zoom>'+('false' if axis=='pt' else 'true')+'</t:Zoom>')

    def move(self,axis,velocity):
        self.running[axis]=time.monotonic()+2
        self.send('ContinuousMove','<t:Velocity>'+velocity+'</t:Velocity><t:Timeout>PT2S</t:Timeout>')

    def execute(self,b):
        iriz.require(len(b)>=5 and 129<=b[0]<=135 and b[-1]==255)
        typ,cat,op=b[1:4]
        p=b[4:-1]
        if (typ,cat,op)==(9,0,2):return bytes.fromhex('00010001010002')
        if (typ,cat,op)==(9,4,0):return bytes([2])
        if (typ,cat,op)==(9,6,17):return bytes([24,20])
        iriz.require(typ==1)
        if (cat,op)==(6,1):
            x,y,h,v=p
            iriz.require(h in (1,2,3) and v in (1,2,3))
            a=min(x/24,1)*[0,-1,1,0][h]
            d=min(y/20,1)*[0,1,-1,0][v]
            if not (a or d):self.halt('pt')
            else:self.move('pt',f'<tt:PanTilt x="{a:g}" y="{d:g}"/>')
        elif (cat,op)==(4,7):
            z,=p
            iriz.require(z in (0,2,3) or 32<=z<=39 or 48<=z<=55)
            if not z:self.halt('zoom')
            else:
                speed=(.5 if z<4 else ((z&7)+1)/8)*(-1 if z==3 or z>=48 else 1)
                self.move('zoom',f'<tt:Zoom x="{speed:g}"/>')
        elif (cat,op)==(6,4):self.send('GotoHomePosition')
        elif (cat,op)==(4,63):
            mode,n=p
            iriz.require(mode in (0,1,2) and n<128)
            name='IRIZ'+str(n)
            entries=self.send('GetPresets').findall('Preset')
            token=next((x.get('token') for x in entries if x.findtext('Name')==name),None)
            iriz.require(mode==1 or token,'IRIZ-positionen saknas')
            args='<t:PresetName>'+name+'</t:PresetName>' if mode==1 else ''
            if token:args+='<t:PresetToken>'+escape(token)+'</t:PresetToken>'
            self.send(['RemovePreset','SetPreset','GotoPreset'][mode],args)
        else:raise ValueError('Kommandot saknar ONVIF-översättning')
