"""Opt-in Axis TallyLED with independent credentials and mixer connections."""
import sys, threading, time, json, logging
from pathlib import Path
from ipaddress import IPv4Address
from urllib.parse import urlsplit
from urllib.error import HTTPError
from iriz import Axis, require

DEFAULT=dict(source='disabled',user='',password='',delay=150,invert=False,scene='',input=1,kind='scene',visual=False,number=0)
MIX=dict(obs='',port=4455,password='',atem='')
sys.path.insert(0,str(Path.home()/'.local/share/ptz-studio-mix'))
logging.getLogger('obsws_python').disabled=True

def obs_snapshot(client,inputs):
    info=client.get_scene_list()
    scenes=[i['sceneName'] for i in info.scenes]
    data={}
    cache={}
    def visit(name,group,value,seen):
        if name in seen: return
        seen.add(name)
        if name not in cache:
            fetch=client.get_group_scene_item_list if group else client.get_scene_item_list
            cache[name]=fetch(name).scene_items
        for item in cache[name]:
            if not item.get('sceneItemEnabled'): continue
            child=item['sourceName']
            if item.get('isGroup') or child in scenes:
                visit(child,item.get('isGroup',False),value,seen)
            else:
                data[('input',child)]=value
    for name,value in [(getattr(info,'current_preview_scene_name',None),2),
                       (info.current_program_scene_name,1)]:
        if name:
            data[name]=value
            if inputs: visit(name,False,value,set())
    return scenes,data

def atem_snapshot(client):
    data={}
    items=[]
    for n in sorted({i.value for i in client.inputProperties.itemDict if 0<=i.value<=65535}):
        props=client.inputProperties[n]
        name=props.longName or props.shortName
        flag=client.tally.bySource.flags[n]
        data[n]=1 if flag.program else 2 if flag.preview else 0
        if name or data[n]: items.append([n,str(name or 'SDI')])
    return items,data

class Mixers:
    def __init__(self,config,monitor):
        self.config=config
        self.monitor=monitor
        self.stop=threading.Event()
        self.status={}
        self.data={}
        self.catalog={}
        for src in ('obs','atem'):
            self.status[src]='Av'
            if config[src]:
                threading.Thread(target=self.loop,args=(src,),daemon=True).start()

    def loop(self,src):
        cfg=self.config
        while not self.stop.is_set():
            client=None
            try:
                self.status[src]='Ansluter'
                if src=='obs':
                    import obsws_python
                    for logger in ('obsws_python.baseclient','obsws_python.reqs'):
                        logging.getLogger(logger).setLevel(logging.CRITICAL)
                    client=obsws_python.ReqClient(host=cfg[src],port=cfg['port'],password=cfg['password'],timeout=2)
                else:
                    import PyATEMMax
                    client=PyATEMMax.ATEMMax()
                    client.connect(cfg[src])
                refresh=0
                while not self.stop.is_set():
                    if src=='obs':
                        if time.monotonic()>=refresh:
                            inputs=[i['inputName'] for i in client.get_input_list().inputs]
                            refresh=time.monotonic()+5
                        scenes,data=obs_snapshot(client,inputs)
                        self.catalog[src]=dict(scenes=scenes,inputs=inputs)
                    else:
                        if not client.connected or not client.tally.bySource.sources:
                            self.status[src]='Väntar på ATEM-tally'
                            self.data.pop(src,None)
                            if client.connected: self.catalog[src]=atem_snapshot(client)[0]
                            else: self.catalog.pop(src,None)
                            self.stop.wait(.25)
                            continue
                        self.catalog[src],data=atem_snapshot(client)
                    self.data[src]=(time.monotonic(),data)
                    self.status[src]='Ansluten'
                    self.stop.wait(.25 if src=='obs' else .08)
            except ImportError:
                self.status[src]='Kör bash mixers.sh och starta om'
                return
            except Exception:
                self.status[src]='Kontrollera anslutning och konto'
            finally:
                self.data.pop(src,None); self.catalog.pop(src,None)
                if client:
                    try: client.disconnect()
                    except Exception: pass
            self.stop.wait(4)

    def state(self,c):
        src=c['source']
        if src=='vmix':
            states=self.monitor.states
            n=c.get('number') or c['vmix']
            return states[n-1] if 0<n<=len(states) else '-'
        ts,data=self.data.get(src,(0,{}))
        if time.monotonic()-ts>3: return '-'
        key=c['input'] if src=='atem' else c['scene']
        if src=='obs' and c.get('kind')=='input': key=('input',key)
        return str(int(data.get(key,0)))

    def program(self,c):
        value=self.state(c)
        return None if value=='-' else value=='1'

class Lamp:
    def __init__(self,c,hub):
        self.c,self.hub=c,hub
        self.cam=Axis('http://'+c['ip'],c['user'],c['password'],None)
        self.lock=threading.Lock()
        self.original=self.actual=self.target=None
        self.dirty=False
        self.status='Väntar'
        self.stop=threading.Event()
        self.thread=threading.Thread(target=self.loop,daemon=True)
        self.thread.start()

    def read(self):
        text=self.cam.call('/axis-cgi/param.cgi?action=list&group=TallyLED')
        for line in text.splitlines():
            k,_,v=line.partition('=')
            if k.strip().removeprefix('root.')=='TallyLED.Usage' and v.strip() in ('on','off','auto'):
                return v.strip()
        raise ValueError('TallyLED.Usage saknas')

    def apply(self,mode):
        require(mode in ('on','off','auto'),'Okänt läge')
        if self.actual!=mode:
            self.dirty=True
            self.actual=None
            result=self.cam.call('/axis-cgi/param.cgi?action=update&TallyLED.Usage='+mode)
            require(result.strip()=='OK','Kameran nekade ändringen')
            self.actual=self.read()
            require(self.actual==mode,'Kameran bekräftade inte läget')
        self.status='Avläst · '+mode

    def manual(self,action):
        with self.lock:
            require(not self.stop.is_set(),'Kanalen stängs')
            if action=='follow':
                self.target=None
                return
            self.actual=self.read()
            if self.original is None: self.original=self.actual
            if action=='test':
                before=self.actual
                try:
                    self.apply('off' if before=='on' else 'on')
                    time.sleep(3)
                finally:
                    self.apply(before)
            elif action=='read':
                self.status='Avläst · '+self.actual
            else:
                self.apply(action)
                self.target=action

    def loop(self):
        pending=None
        since=0
        while not self.stop.is_set():
            try:
                with self.lock:
                    if self.original is None:
                        self.original=self.actual=self.read()
                        self.status='Avläst · '+self.actual
                    if self.target is None and self.c['source']!='manual':
                        live=self.hub.mix.program(self.c)
                        want='on' if live is not None and (live!=self.c['invert']) else 'off'
                        if want!=pending:
                            pending,since=want,time.monotonic()
                        if live is None or time.monotonic()-since>=self.c['delay']/1000:
                            self.apply(want)
                            if live is None: self.status='Mixer saknas · släckt'
                    else:
                        pending=None
            except Exception as e:
                self.status=error(e)
                if self.stop.wait(15): break
            self.stop.wait(.05)
        with self.lock:
            if self.original and self.dirty:
                try: self.apply(self.original)
                except Exception: print('Återställ tally manuellt',self.c['ip'],self.original,flush=True)

def error(e):
    if isinstance(e,HTTPError): return f'HTTP {e.code} · kontrollera tallykontot'
    if isinstance(e,ValueError): return str(e)[:80]
    return 'Ingen kontakt med tallyfunktionen'

class Hub:
    def __init__(self,path,monitor,rows,save):
        self.path,self.monitor,self.save=path,monitor,save
        cfg=json.loads(path.read_text()) if path.exists() else {}
        self.cfg=cfg.get('lamps',{})
        self.mix=Mixers(cfg.get('mix',MIX),monitor)
        self.lamps={}
        self.sync(rows)

    def frame(self,key,row):
        c=self.cfg.get(key,{})
        if c.get('source') not in ('obs','atem','vmix'):
            c=dict(source='vmix')
        return self.mix.state(dict(c,vmix=row['vmix']))

    def sync(self,rows):
        for k,c in list(self.cfg.items()):
            if k not in rows or c['ip']!=urlsplit(rows[k]['url']).hostname:
                self.cfg.pop(k)
                self.persist()
        desired={k:dict(c,vmix=rows[k]['vmix']) for k,c in self.cfg.items() if not c.get('visual')}
        for k,l in list(self.lamps.items()):
            if l.c!=desired.get(k):
                l.stop.set()
                l.thread.join()
                del self.lamps[k]
        for k,c in desired.items():
            if k not in self.lamps: self.lamps[k]=Lamp(c,self)

    def persist(self):
        self.save(self.path,dict(lamps=self.cfg,mix=self.mix.config))

    def settings(self,req,rows):
        if req['action']=='mixers':
            c={k:req.get(k,'') for k in MIX}
            for k in ('obs','atem'):
                if c[k]: c[k]=str(IPv4Address(c[k]))
            require(type(c['port'])==int and 0<c['port']<65536,'Ogiltig port')
            if c['obs']==self.mix.config['obs'] and c['port']==self.mix.config['port'] and not c['password']:
                c['password']=self.mix.config['password']
            if not c['obs']: c['password']=''
            self.save(self.path,dict(lamps=self.cfg,mix=c))
            self.mix.stop.set()
            self.mix=Mixers(c,self.monitor)
            return
        k=req['id']
        r=rows[k]
        require(req.get('ip')==urlsplit(r['url']).hostname,'Kameran har ändrats. Ladda om sidan.')
        if req['source']=='disabled':
            self.cfg.pop(k,None)
        else:
            c={name:req.get(name,val) for name,val in DEFAULT.items()}
            require(type(c['visual'])==bool and c['kind'] in ('scene','input') and type(c['number'])==int and 0<=c['number']<=1000,'Kontrollera val av källa')
            require(not c['visual'] or c['source']!='manual','Välj en mixer för färgramar')
            c['ip']=req['ip'] if c['visual'] else str(IPv4Address(req['ip']))
            require(c['visual'] or all(x==k or v.get('visual') or v['ip']!=c['ip'] for x,v in self.cfg.items()),'Tally finns redan för adressen')
            require(c['source'] in ('manual','obs','atem','vmix'),'Ogiltig källa')
            require(c['source']!='obs' or c['scene'].strip(),'Ange ett OBS-scennamn')
            require(c['source']!='vmix' or c['number'] or r['vmix'],'Ange vMix-ingång under Ändra')
            require(type(c['delay'])==int and 0<=c['delay']<=5000 and type(c['input'])==int and 0<=c['input']<=65535 and type(c['invert'])==bool,'Kontrollera ingång och fördröjning')
            previous=self.cfg.get(k,{})
            if not c['password'] and previous.get('user')==c['user']:
                c['password']=previous.get('password','')
            require(c['visual'] or c['user'] and c['password'],'Ange separat tallykonto och lösenord')
            self.cfg[k]=c
        self.persist()
        self.sync(rows)

    def public(self,key):
        c={**DEFAULT,**self.cfg.get(key,{})}
        lamp=self.lamps.get(key)
        return dict(**{k:c[k] for k in DEFAULT if k!='password'},status=lamp.status if lamp else ('Endast ram' if c['visual'] else 'Av'),
                    override=lamp.target if lamp else None)

    def close(self):
        self.mix.stop.set()
        for lamp in self.lamps.values(): lamp.stop.set()
        for lamp in self.lamps.values(): lamp.thread.join()
