import os, socket, struct, subprocess, sys, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from iriz import Axis, Bridge

class Sim(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if not self.headers.get('Authorization','').startswith('Digest '):
            self.send_response(401)
            self.send_header('WWW-Authenticate','Digest realm="sim", nonce="abc", qop="auth", algorithm=MD5')
            self.end_headers()
            return
        self.server.calls.append(self.path)
        self.send_response(200)
        self.end_headers()
        if 'query=position' in self.path:
            self.wfile.write(b'pan=0\ntilt=0\nautofocus=on\n')

class Tests(unittest.TestCase):
    def test_udp(self):
        host='127.0.0.1'
        with HTTPServer((host,0),Sim) as sim, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            sim.calls=[]
            threading.Thread(target=sim.serve_forever,daemon=True).start()
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as tmp:
                tmp.bind((host,0))
                addr=tmp.getsockname()
            p=subprocess.Popen([sys.executable,'iriz.py','--camera','http://127.0.0.1:'+str(sim.server_port),'--bind',host,'--controller',host,'--port',str(addr[1]),'--timeout','0.4'],env=dict(os.environ,AXIS_PASSWORD='fake'),stdout=subprocess.PIPE)
            try:
                while True:
                    line=p.stdout.readline()
                    self.assertTrue(line)
                    if line.startswith(b'UDP'): break
                s.settimeout(2)
                def exchange(msg,*answers):
                    s.sendto(bytes.fromhex(msg),addr)
                    for answer in answers:
                        self.assertEqual(s.recv(512).hex(),answer)
                exchange('020000010000000001','020100010000000001')
                exchange('81090438ff','905002ff')
                exchange('810106010a050201ff','9041ff','9051ff')
                time.sleep(.65)
                self.assertIn('continuouspantiltmove=0%2C0',sim.calls[-1])
                pkt='01000006000000018101040723ff'
                exchange(pkt,'01110003000000019041ff','01110003000000019051ff')
                exchange(pkt,'01110003000000019051ff')
                self.assertEqual(sum('zoommove=50' in x for x in sim.calls),1)
                exchange('8101040700ff','9041ff','9051ff')
                exchange('810104fe00ff','9041ff','906141ff')
            finally:
                p.terminate()
                p.wait(timeout=4)
                p.stdout.close()
                sim.shutdown()
    def test_image(self):
        cam=Axis('http://localhost','u','p',0)
        calls=[]
        def fake(path,body):
            calls.append(body.decode())
            if b'<i:GetOptions>' in body:
                r='<GetOptionsResponse><ImagingOptions>'
                for group,keys in [('Exposure',['ExposureTime','Gain','Iris']),('WhiteBalance',['CbGain','CrGain'])]:
                    r+=f'<{group}><Mode>MANUAL</Mode>'+''.join(f'<{k}><Min>0</Min><Max>10000</Max></{k}>' for k in keys)+f'</{group}>'
                r+='</ImagingOptions></GetOptionsResponse>'
            else:
                r='<SetImagingSettingsResponse/>'
            return '<Envelope>'+r+'</Envelope>'
        cam.call=fake
        bridge=Bridge(cam,2)
        for k,name in [(3,'CrGain'),(4,'CbGain'),(10,'ExposureTime'),(11,'Iris'),(12,'Gain')]:
            bridge.execute(bytes([129,1,4,64+k,0,0,0,9,255]))
            self.assertIn('<tt:'+name+'>',calls[-1])
if __name__=='__main__': unittest.main()
