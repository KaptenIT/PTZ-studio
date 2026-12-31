"""Private on-demand MediaMTX instance. Only the server and IRIZ can read."""
import json, os, platform, shutil, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def local_ip(controller):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((controller,52381))
            return sock.getsockname()[0]
    except OSError:
        return '0.0.0.0'

def publish(folder, name):
    cfg = json.loads((Path(folder)/'inputs.json').read_text())[name]
    args = ['ffmpeg','-nostdin','-loglevel','error','-rtsp_transport',cfg['transport'],
            '-timeout','8000000','-i',cfg['url'],'-map','0:v:0','-an']
    if cfg['relay']=='copy':
        args += ['-c:v','copy']
    else:
        args += ['-vf','fps=25,scale=1280:720:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p',
                 '-c:v','libx264','-preset','veryfast','-tune','zerolatency','-profile:v','baseline',
                 '-level:v','3.1','-g','25','-sc_threshold','0','-b:v','2M','-maxrate','2M','-bufsize','2M']
    args += ['-f','rtsp','-rtsp_transport','tcp','rtsp://127.0.0.1:8554/'+name]
    os.execvp(args[0],args)

class Relay:
    def __init__(self, controller):
        self.controller=controller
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

    def sync(self, cameras):
        inputs={'cam'+str(c['ptz']):{k:c[k] for k in ('url','transport','relay')}
                for c in cameras.values() if c['relay']!='off'}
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
        self.write('inputs.json',inputs)
        users=[dict(user='any',ips=['127.0.0.1'],permissions=[dict(action='publish'),dict(action='read')]),
               dict(user='any',ips=[self.controller],permissions=[dict(action='read')])]
        paths={k:dict(runOnDemand=f'python3 relay.py {k} {self.rev[k]}',
                      runOnDemandCloseAfter='5s',runOnDemandStartTimeout='18s',
                      overridePublisher=False) for k in inputs}
        self.write('server.yml',dict(rtspAddress='0.0.0.0:8554',rtspTransports=['tcp','udp'],
                    rtpAddress='0.0.0.0:8000',rtcpAddress='0.0.0.0:8001',
                    rtmp=False,hls=False,webrtc=False,srt=False,authInternalUsers=users,paths=paths))
        self.inputs=inputs
        if not self.child:
            self.stop.clear()
            self.child=threading.Thread(target=self.monitor,daemon=True)
            self.child.start()

    def monitor(self):
        binary=ROOT/'mediamtx' if platform.machine()=='x86_64' else Path(shutil.which('mediamtx') or '/usr/bin/mediamtx')
        env={k:v for k,v in os.environ.items() if not k.startswith('MTX_')}
        env['PTZ_RELAY_HOME']=self.temp.name
        while not self.stop.is_set():
            self.state='Startar'
            try:
                with subprocess.Popen([binary,str(Path(self.temp.name)/'server.yml')],cwd=ROOT,
                       env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True) as proc:
                    while not self.stop.wait(.5) and proc.poll() is None:
                        self.state='Server igång'
                    if self.stop.is_set():
                        if proc.poll() is None:
                            proc.send_signal(2)
                            try: proc.wait(5)
                            except subprocess.TimeoutExpired: proc.kill()
                        return
                self.state='Kontrollera portarna 8554, 8000 och 8001'
            except OSError:
                self.state='Kunde inte starta MediaMTX'
            self.stop.wait(5)

    def close(self):
        self.stop.set()
        if self.child:
            self.child.join()
            self.child=None
        if self.temp:
            self.temp.cleanup()
            self.temp=None
        self.state='Av'

if __name__=='__main__':
    publish(os.environ['PTZ_RELAY_HOME'],sys.argv[1])
