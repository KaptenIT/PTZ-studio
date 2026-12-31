import os, json, threading, time, signal, argparse, tempfile, ipaddress
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from html import escape as h
from urllib.parse import parse_qs
from iriz import Axis, Bridge, serve, require

path=Path.home()/'.config/iriz-axis/cameras.json'
lock=threading.RLock()
workers={}
rows=[dict(name='AXIS V5915' if i==0 else '',ip='192.168.2.111' if i==0 else '',user='ptz',password='',enabled=False) for i in range(10)]

def run(w,row):
    while not w.stop.is_set():
        bridge=None
        try:
            w.status='Ansluter'
            cam=Axis('http://'+row['ip'],row['user'],row['password'],None)
            require('pan' in cam.ptz(query='position'),'PTZ saknas')
            try:
                cam.limits=cam.ptz(query='limits')
            except Exception as e:
                w.error=str(e)
            bridge=Bridge(cam,2)
            serve(w,bridge)
        except Exception as e:
            w.status='Nytt försök om 15 s'
            w.error=str(e)[:120]
        finally:
            if bridge:
                bridge.check(True)
        w.stop.wait(15)

def start(i):
    if not rows[i]['enabled']:
        return
    w=SimpleNamespace(bind=args.bind,controller=args.controller,port=52381+i,
        stop=threading.Event(),last='–',status='Startar',error='')
    workers[i]=w
    w.thread=threading.Thread(target=run,args=(w,rows[i]),daemon=True)
    w.thread.start()

def save(i,f):
    old=rows[i]
    ip=f['ip'].strip()
    if ip:
        ip=str(ipaddress.IPv4Address(ip))
    password=f.get('password','')
    if not password and ip==old['ip'] and f['user'].strip()==old['user']:
        password=old['password']
    row=dict(ip=ip,user=f['user'].strip(),password=password,name=f['name'].strip(),enabled='enabled' in f)
    if row['enabled']:
        require(ip and row['user'] and password,'Ange IP, användare och lösenord. Ny adress eller användare kräver lösenord igen.')
        require(not any(j!=i and x['enabled'] and x['ip']==ip for j,x in enumerate(rows)),'Adressen används redan.')
    new=rows.copy()
    new[i]=row
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as t:
        json.dump(new,t)
    os.replace(t.name,path)
    w=workers.pop(i,None)
    if w:
        w.stop.set()
        w.thread.join()
    rows[i]=row
    start(i)

def page(i,msg=''):
    r=rows[i]
    nav=''
    for j,x in enumerate(rows):
        w=workers.get(j)
        status=w.status if w else 'Av'
        nav+=f'<a class="{"selected" if i==j else ""}" href="/{j+1}"><b>{j+1:02}</b> {h(x["name"] or "Ledig")} <small>{h(status)}</small></a>'
    w=workers.get(i)
    port=52381+i
    return f"""<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>IRIZ / AXIS · Kamera {i+1}</title>
<style>
*{{box-sizing:border-box}}body{{margin:4vh auto;padding:0 18px;max-width:970px;background:#10171e;color:#edf4fa;font:16px/1.45 system-ui}}
header{{letter-spacing:3px;font-weight:bold;margin:26px 0}}small{{float:right;color:#9fb5c8;letter-spacing:0;font-weight:400}}
main{{display:grid;grid-template-columns:32% auto;gap:22px}}a,section{{background:#1b2632;color:inherit;border-radius:10px;padding:14px;display:block;text-decoration:none;margin-bottom:5px;overflow-wrap:anywhere}}
a b{{margin-right:10px}}a:hover,.selected{{background:#28434b}}b,strong,.selected small,output{{color:#68e4c4}}
section{{padding:24px}}h2{{margin:0 0 18px}}input,button{{background:#10171e;color:white;border:1px solid #425262;padding:10px;border-radius:6px;font:inherit}}
input:not([type=checkbox]){{display:block;width:100%;margin:5px 0 15px}}button{{background:#68e4c4;color:#10171e;font-weight:bold;cursor:pointer;margin:12px 0}}
p,label{{color:#c3d1df}}code{{overflow-wrap:anywhere}}@media(max-width:720px){{main{{display:block}}nav{{max-height:160px;overflow:auto;margin-bottom:15px}}}}
</style><header>IRIZ / AXIS <small>VISCA IP · 2.0</small></header><main><nav>{nav}</nav><div>
<section><h2>Kamera {i+1:02} <small>UDP {port}</small></h2><output>{h(msg)}</output>
<form method="post"><label>Namn<input name="name" maxlength="32" value="{h(r['name'])}"></label>
<label>Axis-kamerans IPv4-adress<input name="ip" value="{h(r['ip'])}"></label>
<label>Användare<input name="user" value="{h(r['user'])}"></label>
<label>Lösenord<input type="password" name="password" autocomplete="new-password" placeholder="{'Sparat · lämna tomt för att behålla' if r['password'] else 'Ange lösenord'}"></label>
<label><input name="enabled" type="checkbox" {'checked' if r['enabled'] else ''}> Aktivera kanal</label><br>
<button>Spara och tillämpa</button></form>
<small><a style="padding:0" href="/{i+1}">Uppdatera status ↻</a></small>
<p>Senaste paket &nbsp; {w.last if w else '–'}</p>{'Senaste fel · '+h(w.error) if w and w.error else ''}</section>
<section><strong>Inställningar i IRIZ</strong><p>VISCAIP · LAN · Payload ON<br>Brygga {h(args.bind)} · Port {port}<br>Kontroller {h(args.controller)}</p>
<code>{'rtsp://'+h(r['ip'])+':554/axis-media/media.amp' if r['ip'] else 'Spara kamerans IP för RTSP-adressen'}</code></section></div></main></html>"""

class UI(BaseHTTPRequestHandler):
    def handle_page(self,post):
        allowed=['http://'+x+':'+str(args.web) for x in ('localhost','127.0.0.1')]
        if 'http://'+self.headers.get('Host','') not in allowed or (post and self.headers.get('Origin') not in allowed):
            return self.send_error(403)
        if self.path not in ['/']+['/'+str(n) for n in range(1,11)]:
            return self.send_error(404)
        i=int(self.path[1:] or 1)-1
        msg=''
        if post:
            try:
                length=int(self.headers.get('Content-Length',0))
                require(0<length<8192)
                f={k:v[0] for k,v in parse_qs(self.rfile.read(length).decode(),keep_blank_values=True).items()}
                with lock:
                    save(i,f)
                self.send_response(303)
                self.send_header('Location','/'+str(i+1))
                self.end_headers()
                return
            except (ValueError,KeyError,OSError) as exc:
                msg='Kunde inte spara · '+str(exc)
        with lock:
            body=page(i,msg).encode()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self): self.handle_page(False)
    def do_POST(self): self.handle_page(True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--bind',default='192.168.2.78')
    parser.add_argument('--controller',default='192.168.2.119')
    parser.add_argument('--web',type=int,default=8787)
    args=parser.parse_args()
    if path.exists():
        rows=json.loads(path.read_text())
        require(len(rows)==10)
    def quit_now(*_): raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,quit_now)
    with ThreadingHTTPServer(('127.0.0.1',args.web),UI) as server:
        print(f'http://127.0.0.1:{args.web}',flush=True)
        for i in range(10): start(i)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            with lock:
                for w in workers.values(): w.stop.set()
                for w in workers.values(): w.thread.join()
