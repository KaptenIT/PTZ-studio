import studio as s
import tempfile, socket, urllib.request, urllib.parse, threading, time
from pathlib import Path
from unittest.mock import patch

class Fake:
    hits=[]
    def __init__(self,url,*args):
        self.url=url
    def ptz(self,**params):
        if 'move' in params: self.hits.append(self.url)
        return {'pan':'0'}

def test():
    with tempfile.TemporaryDirectory() as tmp, patch.object(s,'Axis',Fake), s.ThreadingHTTPServer(('127.0.0.1',0),s.UI) as server:
        s.path=Path(tmp)/'test.json'
        s.args=s.SimpleNamespace(bind='127.0.0.1',controller='127.0.0.1',web=server.server_port)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        url='http://127.0.0.1:'+str(server.server_port)
        def add(i):
            data=urllib.parse.urlencode(dict(ip='192.168.2.'+str(i),user='ptz',password='privateTest',enabled='on',name='Cam')).encode()
            req=urllib.request.Request(url+'/'+str(i),data,{'Origin':url})
            assert b'privateTest' not in urllib.request.urlopen(req).read()
        try:
            for i in range(1,11): add(i)
            time.sleep(.15)
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                sock.settimeout(1)
                for i in range(1,11):
                    sock.sendto(bytes.fromhex('81010604ff'),('127.0.0.1',52380+i))
                    assert sock.recv(32).hex()=='9041ff'
                    assert sock.recv(32).hex()=='9051ff'
                    assert Fake.hits[-1]=='http://192.168.2.'+str(i)
            w=s.workers[0]
            add(10)
            assert w is s.workers[0] and w.thread.is_alive()
            assert s.path.stat().st_mode & 0o777 == 0o600
            print('10 kanaler OK')
        finally:
            server.shutdown()
            for w in s.workers.values(): w.stop.set()
            for w in s.workers.values(): w.thread.join()
if __name__=='__main__': test()
