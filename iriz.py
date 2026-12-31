#!/usr/bin/env python3
"""IRIZ PTC-TN -> Axis V5915. Python 3.9+, standardbibliotek."""
import argparse, getpass, os, signal, socket, struct, time
import urllib.request as web
from urllib.error import HTTPError
from xml.sax.saxutils import escape
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

def require(test, why="Kommandot stöds inte"):
    if not test:
        raise ValueError(why)

def clamp(x, low, high):
    return min(high, max(low, x))

def digits(x, n=4):
    return bytes((round(x) >> (4*i)) & 15 for i in reversed(range(n)))

def number(b):
    require(len(b)==4 and max(b)<16)
    return int.from_bytes(bytes([16*b[0]+b[1],16*b[2]+b[3]]),'big')

fields = {
    0x0a: ('Exposure/ExposureTime',21),
    0x0b: ('Exposure/Iris',17),
    0x0c: ('Exposure/Gain',15),
    0x03: ('WhiteBalance/CrGain',255),
    0x04: ('WhiteBalance/CbGain',255),
    0x02: ('Sharpness',15),
    0x0d: ('Brightness',31),
}
class Axis:
    def __init__(self, base, user, password, source):
        self.base, self.source = base, source
        mgr=web.HTTPPasswordMgrWithDefaultRealm()
        mgr.add_password(None,base,user,password)
        self.http=web.build_opener(web.ProxyHandler({}),web.HTTPDigestAuthHandler(mgr))
        self.options=None
        self.limits={}

    def call(self,path,body=None):
        req=web.Request(self.base+path,body,{'Content-Type':'application/soap+xml; charset=utf-8'} if body else {})
        with self.http.open(req,timeout=1.5) as res:
            return res.read().decode('utf8','replace')

    def ptz(self,**params):
        print('VAPIX',params,flush=True)
        s=self.call('/axis-cgi/com/ptz.cgi?'+urlencode(params)).strip()
        require(not s.lower().startswith(('error','<','invalid')),s[:150])
        return dict(line.split('=',1) for line in s.splitlines() if '=' in line)

    def request_xml(self,xml,op):
        status=''
        try:
            data=self.call('/onvif/services',xml.encode())
        except HTTPError as exc:
            status=f'HTTP {exc.code} '
            with exc:
                data=exc.read(65536)
        try:
            root=ET.fromstring(data)
        except ET.ParseError:
            raise ValueError(status+op+' saknar giltigt XML-svar') from None
        for el in root.iter():
            el.tag=el.tag.split('}')[-1]
        answer=root.find('.//'+op+'Response')
        fault=root.find('.//Fault')
        if fault is not None:
            detail=' | '.join((e.text or '').strip() for e in fault.iter()
                            if e.tag in ('Value','Text','faultstring','faultcode'))
            raise ValueError(status+op+' '+detail[:400])
        require(not status and answer is not None,status+op+' oväntat svar')
        return answer

    def detect_source(self):
        if self.source is not None:
            return
        xml="""<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope">
        <s:Body><GetVideoSources xmlns="http://www.onvif.org/ver10/media/wsdl"/></s:Body></s:Envelope>"""
        try:
            sources=self.request_xml(xml,'GetVideoSources').findall('VideoSources')
            tokens=[v.attrib['token'] for v in sources]
            require(tokens,'Inga videokällor')
            self.source=tokens[0]
            print('ONVIF videokällor',tokens,'vald',self.source)
        except Exception as exc:
            print('GetVideoSources:',exc,'provar källa 0')
            self.source='0'

    def soap(self,op,content=''):
        self.detect_source()
        xml=f"""<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"
        xmlns:tt="http://www.onvif.org/ver10/schema" xmlns:i="http://www.onvif.org/ver20/imaging/wsdl">
        <s:Body><i:{op}><i:VideoSourceToken>{escape(str(self.source))}</i:VideoSourceToken>
        {content}</i:{op}></s:Body></s:Envelope>"""
        return self.request_xml(xml,op)

    def sensor(self,optional_defs=False):
        group='ImageSource.I0.Sensor'
        url='/axis-cgi/param.cgi?'
        if not hasattr(self,'sensor_defs') or not (optional_defs or self.sensor_defs):
            try:
                xml=self.call(url+'action=listdefinitions&listformat=xmlschema&group='+group)
                root=ET.fromstring(xml)
            except (ET.ParseError,HTTPError):
                require(optional_defs,'Kunde inte läsa sensorns parameterdefinitioner')
                root=ET.Element('empty')
            for el in root.iter():
                el.tag=el.tag.split('}')[-1]
            self.sensor_model=root.findtext('model','Axis')
            self.sensor_fw=root.findtext('firmwareVersion','')
            self.sensor_defs={n.get('name','').split('.')[-1].lower():n for n in root.iter('parameter')}
        text=self.call(url+'action=list&group='+group)
        values={}
        for line in text.splitlines():
            key,sep,val=line.partition('=')
            key=key.removeprefix('root.')
            if sep and key.startswith(group+'.'):
                values[key.split('.')[-1]]=val.strip()
        require(values,'VAPIX saknar läsbara sensorvärden')
        return values

    def choices(self,key):
        node=self.sensor_defs.get(key.lower())
        return {e.get('value'):e.get('niceValue',e.get('value'))
                for e in node.iter('entry')} if node is not None else {}

    def set_sensor(self,values,**changes):
        args={'action':'update'}
        for key,value in changes.items():
            value=str(value)
            require(key in values and key.lower() in self.sensor_defs,'VAPIX saknar '+key)
            num=self.sensor_defs[key.lower()].find('.//int')
            if num is None:
                require(value in self.choices(key),'Kameran saknar '+key+' '+value)
            else:
                require(int(num.get('min'))<=int(value)<=int(num.get('max')))
            args['ImageSource.I0.Sensor.'+key]=value
        require(self.call('/axis-cgi/param.cgi?'+urlencode(args)).strip()=='OK',
                'VAPIX nekade ändring av '+', '.join(changes))

    def capture(self,field=None,target=None,expected=None):
        """Read only the two capture definitions. Write one advertised choice at a time."""
        keys={'frequency':'ImageSource.I0.CaptureFrequency','mode':'ImageSource.I0.Video.CaptureMode'}
        url='/axis-cgi/param.cgi?'
        state={}
        xml=self.call(url+'action=listdefinitions&listformat=xmlschema&group=ImageSource.I0')
        root=ET.fromstring(xml)
        for name,path in keys.items():
            param,=[e for e in root.iter() if e.tag.split('}')[-1]=='parameter'
                    and e.get('name')==path.split('.')[-1]]
            options={e.get('value'):e.get('niceValue') or e.get('value') for e in param.iter()
                     if e.tag.split('}')[-1]=='entry' and e.get('value')}
            state[name]=param.attrib['value']
            state[name+'Options']=options
        if field is None:
            return state
        require(field in keys and target in state[field+'Options'],'Formatet erbjuds inte')
        require(expected==[state['frequency'],state['mode']],'Inställningarna har ändrats')
        if target!=state[field]:
            result=self.call(url+urlencode({'action':'update',keys[field]:target})).strip()
            require(result=='OK','Kameran nekade ändringen')
            state=self.capture()
            require(state[field]==target,'Ändringen är ännu inte bekräftad')
        return state

    def sensor_report(self):
        values=self.sensor()
        lines=[self.sensor_model+' · '+self.sensor_fw]
        for key in ('Exposure','ExposureAutoMode','ExposureManualMode','Shutter','Gain',
                    'Iris','Bright','Brightness','WhiteBalance','WhiteBalanceManualR',
                    'WhiteBalanceManualB','WDR','VideoRotation','AutoFocusSensitivity'):
            if key in values:
                options=self.choices(key)
                current=options.get(values[key],values[key])
                if options and len(options)<=10:
                    current+=' ('+', '.join(options)+')'
                lines.append(key+' · '+current)
        return '\n'.join(lines)

    def exposure(self,code=None):
        modes={0:('auto','auto'),3:('manual','manual'),10:('auto','shutter'),
               11:('auto','iris'),13:('manual','bright')}
        if not getattr(self,'no_imaging',False) and code in (None,0,3):
            try:
                if code is None:
                    return {'AUTO':0,'MANUAL':3}[self.settings().findtext('Exposure/Mode')]
                return self.write('Exposure',{0:'AUTO',3:'MANUAL'}[code])
            except ValueError as exc:
                if 'NoImagingForSource' not in str(exc):
                    raise
                self.no_imaging=True
        v=self.sensor()
        if code is None:
            mode=v['Exposure']
            sub=v['Exposure'+mode.title()+'Mode']
            if (mode,sub)==('manual','shutter'):
                return 3
            return {pair:k for k,pair in modes.items()}[mode,sub]
        require(code in modes,'Okänt exponeringsläge')
        mode,sub=modes[code]
        self.set_sensor(v,Exposure=mode,**{'Exposure'+mode.title()+'Mode':sub})

    def level(self,k,action=None):
        if not getattr(self,'no_imaging',False):
            try:
                return self.image(k,action)
            except ValueError as exc:
                if 'NoImagingForSource' not in str(exc):
                    raise
                self.no_imaging=True
        v=self.sensor()
        key={10:'Shutter',12:'Gain',2:'Sharpness'}[k]
        steps=list(self.choices(key))
        if key=='Sharpness':
            steps=[str(round(i*100/15)) for i in range(16)]
        require(steps and key in v,'Sensor saknar '+key)
        if key=='Shutter':
            require(len(steps)==22 and steps[0]=='100' and steps[-1]=='0',
                    'Okänd slutartidsskala')
        idx=min(range(len(steps)),key=lambda i:abs(int(steps[i])-int(v[key])))
        if action is None:
            return digits(idx)
        if key in ('Shutter','Gain'):
            manual=v.get('Exposure')=='manual'
            priority=v.get('ExposureAutoMode')=='shutter' and key=='Shutter'
            require((manual and v.get('ExposureManualMode') in (('manual','shutter') if key=='Shutter' else ('manual',))) or
                    (not manual and priority),'Välj Mode-M eller lämpligt prioritetsläge först')
        if action in ('+','-'):
            idx=clamp(idx+(1 if action=='+' else -1),0,len(steps)-1)
        elif action=='reset':
            raise ValueError('Kameran anger inget standardvärde för '+key)
        else:
            require(0<=action<len(steps))
            idx=action
        self.set_sensor(v,**{key:steps[idx]})

    def panel(self,op,p=None):
        v=self.sensor()
        if op==0xa1:
            val=int(v['Brightness'])
            if p is None:
                return digits(val)
            require(number(p) in (0,1))
            self.set_sensor(v,Brightness=clamp(val+(1 if number(p) else -1),0,100))
            return
        key,modes={0x58:('AutoFocusSensitivity',{1:'high',2:'normal',3:'low'}),
                   0xa4:('VideoRotation',{0:'0',3:'180'})}[op]
        if p is None:
            return bytes([{value:code for code,value in modes.items()}[v[key]]])
        require(len(p)==1 and p[0] in modes,'Läget stöds inte för '+key)
        self.set_sensor(v,**{key:modes[p[0]]})


    def wdr(self,mode=None):
        if not getattr(self,'no_imaging',False):
            try:
                return self.onvif_wdr(mode)
            except ValueError as exc:
                if 'NoImagingForSource' not in str(exc):
                    raise
                self.no_imaging=True
        v=self.sensor()
        if mode is not None:
            require(mode in ('ON','OFF'))
            self.set_sensor(v,WDR=mode.lower())
            v=self.sensor()
        result=v['WDR'].upper()
        require(result in ('ON','OFF') and mode in (None,result),'WDR kunde inte bekräftas')
        return result

    def onvif_wdr(self,mode=None):
        group='WideDynamicRange'
        if mode is not None:
            require(mode in ('ON','OFF'))
            self.write(group,mode)
        actual=self.settings().findtext(group+'/Mode')
        require(actual in ('ON','OFF'),'Kameran rapporterar inget WDR-läge')
        require(mode is None or actual==mode,'Kameran bekräftade inte WDR')
        return actual

    def image_params(self):
        data=self.call('/axis-cgi/param.cgi?action=list&group=ImageSource.I0.Sensor')
        for line in data.splitlines():
            key,sep,val=line.partition('=')
            if sep and key.lower().startswith(('root.imagesource.i0.sensor.', 'imagesource.i0.sensor.')) and any(
                word in key.lower() for word in ('gain','whitebalance','shutter','exposure','iris','balance','sharpness')):
                print(key, '=', val[:80])

    def opts(self):
        if self.options is None:
            self.options=self.soap('GetOptions').find('ImagingOptions')
        require(self.options is not None,'Inga ImagingOptions')
        return self.options

    def settings(self):
        return self.soap('GetImagingSettings').find('ImagingSettings')

    def write(self,group,mode='',key='',value=None):
        inner=f'<tt:Mode>{mode}</tt:Mode>' if mode else ''
        if key:
            inner+=f'<tt:{key}>{value:g}</tt:{key}>'
        elif value is not None:
            inner=f'{value:g}'
        if mode:
            require(mode in [e.text for e in self.opts().findall(group+'/Mode')],group+' '+mode+' saknas')
        print('ONVIF',group,inner,flush=True)
        self.soap('SetImagingSettings',f'<i:ImagingSettings><tt:{group}>{inner}</tt:{group}></i:ImagingSettings><i:ForcePersistence>false</i:ForcePersistence>')

    def white(self,k,action=None):
        """Use the VAPIX sensor only for an explicit unsupported-source fault."""
        if not k and action in (1,2):
            v=self.sensor()
            self.set_sensor(v,WhiteBalance={1:'fixed_indoor',2:'fixed_outdoor1'}[action])
            self.vapix_wb=True
            return
        if not getattr(self,'no_imaging',False) and not getattr(self,'vapix_wb',False):
            try:
                if k in (3,4):
                    return self.image(k,action)
                if action is None:
                    return {'AUTO':0,'MANUAL':5}[self.settings().findtext('WhiteBalance/Mode')]
                if action=='lock':
                    return self.lock_white()
                if action in ('measure','select'):
                    modes={e.text for e in self.opts().findall('WhiteBalance/Mode')}
                    require({'AUTO','MANUAL'}<=modes, 'One Push kräver AUTO och MANUAL')
                if action=='select': return
                return self.write('WhiteBalance','MANUAL' if action==5 else 'AUTO')
            except ValueError as exc:
                if 'NoImagingForSource' not in str(exc):
                    raise
                self.no_imaging=True
        return self.sensor_white(k,action)

    def sensor_white(self,k,action):
        group='ImageSource.I0.Sensor'
        url='/axis-cgi/param.cgi?'
        values={k.lower():(group+'.'+k,v) for k,v in self.sensor(optional_defs=True).items()}
        require('whitebalance' in values,'VAPIX saknar WhiteBalance för kontot. Kontrollera Sensor och behörighet.')
        mode_key,mode=values['whitebalance']
        if not k and action is None:
            return {'auto':0,'manual':5,'hold':3,'fixed_indoor':1,'fixed_outdoor1':2,'fixed_outdoor2':2}[mode.lower()]
        wb=self.sensor_defs.get('whitebalance',ET.Element('empty'))
        modes={e.get('value','').lower():e.get('value') for e in wb.iter('entry')}
        v59={'whitebalancemanualr','whitebalancemanualb'}<=values.keys()
        if not modes and v59:
            modes={'manual':'manual','auto':'auto'}
        target='manual' if k or action==5 else 'hold' if action=='lock' else 'auto'
        if action in ('measure','select'):
            require('hold' in modes and 'auto' in modes,'VAPIX saknar auto eller hold för One Push')
            if action=='select': return
        require(target in modes,'VAPIX saknar vitbalansläget '+target)
        updates={mode_key:modes[target]}
        if k:
            key='whitebalancemanualr' if k==3 else 'whitebalancemanualb'
            require(key in values,'VAPIX saknar '+('R-Gain' if k==3 else 'B-Gain'))
            name,raw=values[key]
            definition=self.sensor_defs.get(key,ET.Element('empty'))
            rng=definition.find('.//int')
            if rng is not None and 'min' in rng.attrib and 'max' in rng.attrib:
                lo,hi=int(rng.get('min')),int(rng.get('max'))
            else:
                require(v59 and 0<=int(raw)<=255,'VAPIX saknar gainintervall')
                lo,hi=0,255
            require(hi>lo)
            cur=int(raw)
            if action is None:
                return digits(round(255*clamp((cur-lo)/(hi-lo),0,1)))
            if action in ('+','-'):
                value=cur+(1 if action=='+' else -1)*max(1,round((hi-lo)/255))
            elif action=='reset':
                require('defaultValue' in definition.attrib,'VAPIX saknar standardvärde')
                value=int(definition.attrib['defaultValue'])
            else:
                value=round(lo+(hi-lo)*action/255)
            updates[name]=clamp(value,lo,hi)
        result=self.call(url+'action=update&'+urlencode(updates)).strip()
        require(result=='OK','VAPIX nekade vitbalans. Kontrollera operatörsbehörigheten.')

    def lock_white(self):
        wb=self.settings().find('WhiteBalance')
        require(wb is not None, 'Vitbalans saknas')
        red,blue=wb.findtext('CrGain'),wb.findtext('CbGain')
        require(red is not None and blue is not None,
                'One Push kan inte låsa färgerna. Kameran saknar gainvärden i AUTO.')
        values=f'<tt:CrGain>{float(red):g}</tt:CrGain><tt:CbGain>{float(blue):g}</tt:CbGain>'
        self.soap('SetImagingSettings','<i:ImagingSettings><tt:WhiteBalance>'
                  '<tt:Mode>MANUAL</tt:Mode>'+values+'</tt:WhiteBalance>'
                  '</i:ImagingSettings><i:ForcePersistence>false</i:ForcePersistence>')

    def image(self,k,action=None):
        path,steps=fields[k]
        node=self.opts().find(path)
        # ONVIF WhiteBalanceOptions20 uses Yr/Yb, settings use Cr/Cb.
        if node is None and k in (3,4):
            node=self.opts().find('WhiteBalance/'+('YrGain' if k==3 else 'YbGain'))
        require(node is not None,'Kameran annonserar inte '+path)
        lo,hi=float(node.findtext('Min')),float(node.findtext('Max'))
        require(hi>lo,'Låst intervall '+path)
        # Exponeringstid i mikrosekunder. Högre VISCA-index ger kortare tid.
        if k==10:
            scale=[1e6/h for h in (1,2,3,6,12,25,50,75,100,120,150,215,300,425,600,1000,1250,1750,2500,3500,6000,10000)]
            scale=sorted(set(clamp(t,lo,hi) for t in scale),reverse=True)
        else:
            scale=[lo+(hi-lo)*i/steps for i in range(steps+1)]
        if action is None or action in ('+','-'):
            cur=self.settings().findtext(path)
            require(cur is not None,'Välj manuellt läge först för '+path)
            idx=min(range(len(scale)),key=lambda i:abs(scale[i]-float(cur)))
            if action is None:
                return digits(idx)
            idx+=1 if action=='+' else -1
        else:
            idx=len(scale)//2 if action=='reset' else action
        value=scale[clamp(idx,0,len(scale)-1)]
        if '/' in path:
            group,key=path.split('/')
            self.write(group,'MANUAL',key,value)
        else:
            self.write(path,value=value)

    def lens(self,name,value=None):
        lo=float(self.limits['Min'+name])
        hi=float(self.limits['Max'+name])
        require(hi>lo)
        low,high={'Zoom':(0,0x4000),'Focus':(0x1000,0xc000),'Iris':(0,17),'Brightness':(0,31)}[name]
        key=name.lower()
        if value is None:
            v=float(self.ptz(query='position')[key])
            return digits(low+(high-low)*clamp((v-lo)/(hi-lo),0,1))
        v=round(lo+(hi-lo)*clamp((value-low)/(high-low),0,1))
        self.ptz(**{key:v})

class Bridge:
    def __init__(self,cam,timeout):
        self.cam,self.timeout=cam,timeout
        self.running={}
        self.focus_step=0
        self.one_push=False
        self.lock_at=None
        self.wb_result=""
        self.manual_until=0

    def stop_focus(self):
        if 'continuousfocusmove' in self.running:
            self.drive('continuousfocusmove',0)

    def drive(self,key,value):
        stop='0,0' if key=='continuouspantiltmove' else '0'
        self.running[key]=(time.monotonic()+self.timeout,stop)
        self.cam.ptz(**{key:value})
        if str(value)==stop:
            self.running.pop(key,None)

    def check(self,force=False):
        for key,(deadline,stop) in list(self.running.items()):
            if force or time.monotonic()>=deadline:
                try:
                    self.drive(key,stop)
                except Exception as e:
                    print('STOPP misslyckades',key,e,flush=True)
                    self.running[key]=(time.monotonic()+0.3,stop)

        if self.lock_at is not None and not self.running and time.monotonic()>=self.lock_at:
            self.lock_at=None
            try:
                self.cam.white(0,'lock')
                self.wb_result="One Push · manuella värden skickade"
            except Exception as exc:
                self.one_push=False
                self.wb_result="One Push misslyckades · kontrollera AWB · "+str(exc)[:120]
                print(self.wb_result,flush=True)

    def execute(self,b):
        c=self.cam
        if b==bytes.fromhex('883001ff'):
            return bytes.fromhex('883002ff')
        if b==bytes.fromhex('88010001ff'):
            self.check(True)
            return bytes.fromhex('88010001ff')
        require(len(b)>=5 and 129<=b[0]<=135 and b[-1]==255)
        typ,cat,op=b[1:4]
        p=b[4:-1]
        if typ==9:
            if (cat,op)==(0,2):
                return bytes.fromhex('00010001010002')
            if (cat,op)==(4,0):
                return b'\x02'
            if (cat,op)==(6,0x11) and not p:
                return bytes([24,20])
            if (cat,op)==(6,0x12):
                pos=c.ptz(query='position')
                return digits(float(pos['pan'])*16)+digits(float(pos['tilt'])*16)
            require(cat==4)
            if op==0x3d:
                require(not p)
                return bytes([2 if c.wdr()=='ON' else 3])
            if op in (0x47,0x48):
                return c.lens('Zoom' if op==0x47 else 'Focus')
            if op in (0x38,0x33):
                key={0x38:'autofocus',0x33:'backlight'}[op]
                state=c.ptz(query='position').get(key)
                require(state in ('on','off'),'Kameran rapporterar inte '+key)
                return bytes([2 if state=='on' else 3])
            if op in (0x35,0x39):
                wb=op==0x35
                if wb:
                    return bytes([3 if self.one_push else c.white(0)])
                return bytes([c.exposure()])
            if op in (0x58,0xa1,0xa4):
                require(not p)
                return c.panel(op)
            if op in (0x42,0x4a,0x4c):
                return c.level(op-64)
            if op-64 in fields:
                if op==0x4b and 'MinIris' in c.limits:
                    return c.lens('Iris')
                if op==0x4d and 'MinBrightness' in c.limits:
                    return c.lens('Brightness')
                return c.white(op-64) if op in (0x43,0x44) else c.image(op-64)
            raise ValueError('Okänd fråga')
        require(typ==1)
        if cat==6:
            if op==1:
                x,y,h,v=p
                require(h in (1,2,3) and v in (1,2,3))
                pan=round(min(x,24)*100/24)*[0,-1,1,0][h]
                tilt=round(min(y,20)*5)*[0,1,-1,0][v]
                self.drive('continuouspantiltmove',f'{pan},{tilt}')
            elif op in (2,3):
                require(len(p)==10)
                a,d=number(p[2:6]),number(p[6:])
                def signed(n):
                    return (n-65536 if n>=32768 else n)/16
                prefix='r' if op==3 else ''
                c.ptz(**{prefix+'pan':signed(a),prefix+'tilt':signed(d),'speed':clamp(round(p[0]*100/24),1,100)})
            elif op==4:
                c.ptz(move='home')
            else:
                raise ValueError('Okänt rörelsekommando')
            return
        require(cat==4)
        if op in (7,8):
            val,=p
            require(val in (0,2,3) or 32<=val<=39 or 48<=val<=55)
            speed=0 if val==0 else (50 if val<4 else round(((val&7)+1)*12.5))*(-1 if val==3 or val>=48 else 1)
            if op==8 and self.focus_step:
                if not speed:
                    return
                if time.monotonic() >= self.manual_until:
                    c.ptz(autofocus='off')
                delta=round(self.focus_step*speed/50)
                c.ptz(rfocus=delta)
                self.manual_until=time.monotonic()+.75
                return
            if op==8 and speed and 'continuousfocusmove' not in self.running:
                c.ptz(autofocus='off')
            self.drive('continuouszoommove' if op==7 else 'continuousfocusmove',speed)
        elif op==0x47 and len(p)==8:
            zoom,focus=number(p[:4]),number(p[4:])
            self.stop_focus()
            c.ptz(autofocus='off')
            c.lens('Zoom',zoom)
            c.lens('Focus',focus)
        elif op in (0x47,0x48):
            n=number(p)
            if op==0x48:
                self.stop_focus()
                c.ptz(autofocus='off')
            c.lens('Zoom' if op==0x47 else 'Focus',n)
        elif op==0x38:
            val,=p
            self.stop_focus()
            self.manual_until=0
            if val==16:
                val=3 if c.ptz(query='position')['autofocus']=='on' else 2
            c.ptz(autofocus={2:'on',3:'off'}[val])
        elif op==0x18 and p==b'\x01':
            self.stop_focus()
            self.manual_until=0
            c.ptz(autofocus='on')
            time.sleep(.45)
            c.ptz(autofocus='off')
        elif op==0x3d:
            require(p in (bytes([2]),bytes([3])))
            c.wdr('ON' if p[0]==2 else 'OFF')
        elif op==0x23:
            require(p in (bytes([1]),bytes([2])),'Flicker Off ändrar inte kamerafrekvensen')
            hz={1:'50Hz',2:'60Hz'}[p[0]]
            gate=getattr(self,'gate',None)
            require(gate is not None,'Aktivera frekvensbyte i webbpanelen')
            require(gate.cap_lock.acquire(blocking=False),'Formatkontroll pågår')
            try:
                grant=gate.grant
                require(grant and grant[0]==hz and time.monotonic()<grant[1],
                        'Tillåt vald frekvens i webbpanelen först')
                gate.grant=None
                require(not self.running,'Stoppa rörelsen före formatbyte')
                c.capture('frequency',hz,grant[2])
            finally:
                gate.cap_lock.release()
        elif op==0x33:
            c.ptz(backlight={2:'on',3:'off'}[p[0]])
        elif op==0x3f:
            mode,n=p
            require(n<128)
            if mode==2:
                c.ptz(gotoserverpresetname=f'IRIZ{n}')
            else:
                key={0:'removeserverpresetname',1:'setserverpresetname'}[mode]
                res=c.call('/axis-cgi/com/ptzconfig.cgi?'+urlencode({key:f'IRIZ{n}'}))
                require(not res.strip().lower().startswith(('error','<')),res[:120])
        elif op==0x35:
            require(len(p)==1 and p[0] in (0,1,2,3,5), 'Okänt WB-läge')
            if p==b'\x03':
                c.white(0,'select')
                self.one_push=True
            else:
                c.white(0,p[0])
                self.one_push=False
                self.lock_at=None
            self.wb_result=""
        elif op==0x10 and p==b'\x05':
            c.white(0,'measure')
            self.one_push=True
            self.lock_at=time.monotonic()+2
            self.wb_result="One Push · mäter i AUTO"
        elif op==0x39:
            require(len(p)==1)
            c.exposure(p[0])
        elif op in (0x58,0xa1,0xa4):
            c.panel(op,p)
        elif op in fields or op-64 in fields:
            k=op%64
            action=number(p) if op>=64 else {0:'reset',2:'+',3:'-'}[p[0]]
            name={11:'Iris',13:'Brightness'}.get(k)
            if name and 'Min'+name in c.limits and 'Max'+name in c.limits:
                steps=fields[k][1]
                if action in ('+','-'):
                    lo,hi=int(c.limits['Min'+name]),int(c.limits['Max'+name])
                    current=int(c.ptz(query='position')[name.lower()])
                    value=clamp(current+round((hi-lo)/steps)*(1 if action=='+' else -1),lo,hi)
                if name=='Iris':
                    c.ptz(autoiris='off')
                if action in ('+','-'):
                    c.ptz(**{name.lower():value})
                else:
                    c.lens(name,steps/2 if action=='reset' else action)
            else:
                if k in (3,4):
                    c.white(k,action)
                    self.lock_at=None
                    self.one_push=False
                    self.wb_result=""
                elif k in (2,10,12):
                    c.level(k,action)
                else:
                    c.image(k,action)
        else:
            raise ValueError('Okänt bildkommando')

def serve(a,bridge):
    cache={}
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.bind((a.bind,a.port))
        sock.settimeout(.08)
        print(f'UDP {a.bind}:{a.port} tar emot från {a.controller}',flush=True)
        if hasattr(a,"status"): a.status="Lyssnar"
        while not getattr(a,"stop",None) or not a.stop.is_set():
            if bridge:
                bridge.check()
                if isinstance(bridge,Bridge):
                    a.wb_result=bridge.wb_result
            try:
                raw,addr=sock.recvfrom(1024)
            except socket.timeout:
                continue
            if addr[0]!=a.controller or not raw:
                continue
            if hasattr(a,"last"): a.last=time.strftime("%H:%M:%S")
            print('RX',addr,raw.hex(' '),flush=True)
            if not bridge:
                continue
            framed=raw[0] in (1,2)
            b=raw
            if framed:
                if len(raw)<8:
                    continue
                kind,size,seq=struct.unpack('!HHI',raw[:8])
                b=raw[8:]
                if size!=len(b):
                    continue
                if kind==0x200 and b==b'\x01':
                    cache.clear()
                    sock.sendto(struct.pack('!HHI',0x201,1,seq)+b,addr)
                    continue
                if kind not in (0x100,0x110):
                    continue
                now=time.monotonic()
                cache={k:v for k,v in cache.items() if now-v[0]<3}
                if len(b)>1 and b[1]==1 and (addr,raw) in cache:
                    sock.sendto(cache[addr,raw][1],addr)
                    continue
            if len(b)<3 or b[-1]!=255:
                continue
            def frame(payload):
                return (struct.pack('!HHI',0x111,len(payload),seq) if framed else b'')+payload
            reply=bytes([((b[0]&7)+8)<<4])
            cmd=b[1]==1 and b[0]!=136
            if cmd:
                sock.sendto(frame(reply+b'\x41\xff'),addr)
            try:
                result=bridge.execute(b)
                payload=result if b[0]==136 else reply+(b'\x51' if cmd else b'\x50')+(result or b'')+b'\xff'
            except Exception as e:
                if hasattr(a,"error"): a.error=str(e)[:120]
                print('Avvisat:',e,flush=True)
                payload=reply+(b'\x61' if cmd else b'\x60')+b'\x41\xff'
            data=frame(payload)
            if framed and cmd:
                cache[addr,raw]=(time.monotonic(),data)
            sock.sendto(data,addr)
            if isinstance(bridge,Bridge) and len(b)>=5 and b[2]==4:
                name={0x23:"Kamerafrekvens",0x39:"Exponering",0x58:"AF-känslighet",0xa1:"Ljusstyrka",0xa4:"Rotation",
                      0x0a:"Slutarratt",0x0c:"Gainratt",0x4c:"Gain",0x3d:"WDR",8:"Fokusratt",0x38:"AF",0x48:"Fokus",0x35:"WB",0x10:"One Push",
                      3:"R-ratt",4:"B-ratt",0x43:"R-Gain",0x44:"B-Gain",
                      0x4a:"Slutartid",0x4b:"Iris"}.get(b[3])
                if name:
                    label=name+(" · fråga" if not cmd else " · kommando")
                    value=("avvisat · "+getattr(a,'error','')) if payload[1]>=0x60 else "OK"
                    if payload[1]==0x50:
                        fields_out=payload[2:-1]
                        if len(fields_out)==4 and max(fields_out)<16:
                            value=str(number(fields_out))
                        elif len(fields_out)==1:
                            value=str(fields_out[0])
                    a.feedback={**getattr(a,"feedback",{}),label:
                                f"{time.strftime('%H:%M:%S')} · {value} · {b.hex(' ')} → {payload.hex(' ')}"}
            print('TX',data.hex(' '),flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bind',default='192.168.2.78')
    parser.add_argument('--controller',default='192.168.2.119')
    parser.add_argument('--port',type=int,default=52381)
    parser.add_argument('--camera',default='http://192.168.2.111')
    parser.add_argument('--source')
    parser.add_argument('--user',default='ptz')
    parser.add_argument('--timeout',type=float,default=2.0)
    parser.add_argument('--listen',action='store_true',help='Visa bara UDP-paket')
    parser.add_argument('--probe',action='store_true',help='Läs kamerans funktioner och avsluta')
    a=parser.parse_args()
    require(.3<=a.timeout<=10,'Timeout 0.3–10 s')
    if a.listen:
        return serve(a,None)
    cam=Axis(a.camera.rstrip('/'),a.user,os.getenv('AXIS_PASSWORD') or getpass.getpass('Axis-lösenord: '),a.source)
    pos=cam.ptz(query='position')
    require('pan' in pos,'Kontrollera VAPIX-kontots PTZ-behörighet')
    print(pos)
    try:
        cam.limits=cam.ptz(query='limits')
        print(cam.limits)
    except Exception as e:
        print('Gränser saknas:',e)
    if a.probe:
        try:
            print('VAPIX bildparametrar')
            cam.image_params()
        except Exception as exc:
            print('Sensorparametrar:',exc)
        for fn in (cam.opts,cam.settings):
            try:
                root=fn()
                ET.indent(root)
                print(ET.tostring(root,encoding='unicode'))
            except Exception as e:
                print('ONVIF Imaging:',e)
        return
    bridge=Bridge(cam,a.timeout)
    def stop(*args):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    try:
        serve(a,bridge)
    except KeyboardInterrupt:
        pass
    finally:
        bridge.check(True)

if __name__=='__main__':
    main()
