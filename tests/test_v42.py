import sys,pathlib,tempfile,threading,socket,time,json,unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import bridge,control,capacity,ptz_outputs as ptz,iriz

class Bench(unittest.TestCase):
    def test_budget(self):
        def row(n,cpu=53,frames=200,skip=0):
            return capacity.assess('360p25',n,8,cpu,dict(cam1=frames),200,skip,'CPU')
        self.assertTrue(row(1,70,190,4)['ok'])
        results=[row(10,71),row(8,frames=188),row(7,skip=5)]
        self.assertIsNone(capacity.recommend(results))
        self.assertEqual(capacity.recommend(results+[row(2),row(4)])['n'],4)

    def test_adaptive(self):
        with tempfile.TemporaryDirectory() as d:
            path=pathlib.Path(d)/'result.json'
            test=capacity.Test(path,bridge.save_config)
            test.clip=lambda *a:None
            test.trial=lambda folder,p,n,g,c:capacity.assess(p,n,8,10*n,dict(cam1=200),200,0,'CPU')
            with patch('capacity.relay.decoder',return_value=()):
                test.start(dict(profiles=['360p25']))
                test.thread.join(3)
            self.assertEqual(test.snapshot()['best']['n'],7)
            self.assertEqual(capacity.Test(path,bridge.save_config).snapshot()['best']['n'],7)
            with self.assertRaises(ValueError):test.start(dict(count=11))
            with self.assertRaises(ValueError):test.start(dict(profiles=['invalid']))

    def test_one_run(self):
        with tempfile.TemporaryDirectory() as d:
            test=capacity.Test(pathlib.Path(d)/'out.json',bridge.save_config)
            test.clip=lambda *a:test.wait(4)
            with patch('capacity.relay.decoder',return_value=()):
                test.start({})
                with self.assertRaises(ValueError):test.start({})
                test.cancel()
                test.thread.join(3)
            self.assertEqual(test.snapshot()['state'],'cancelled')

class Outputs(unittest.TestCase):
    def test_credentials(self):
        row=bridge.validated(dict(name='A',url='rtsp://other:pw@127.0.0.2/test',ptz=32,
           protocol='onvif',control_host='127.0.0.1',control_user='control',control_secret='different'))
        self.assertEqual(control.credentials(row),('127.0.0.1','control','different'))
        self.assertEqual(control.merge(row,dict(control_secret=''))['control_secret'],'different')
        changed=control.merge(row,dict(control_host='127.0.0.3'))
        with self.assertRaises(ValueError):control.credentials(changed)
        with tempfile.TemporaryDirectory() as d,patch('control.Listener.loop'):
            manager=bridge.Manager(pathlib.Path(d)/'test.json')
            try:
                manager.change('add','a',row)
                self.assertNotIn('different',json.dumps(manager.list()))
            finally:manager.close()

    def test_onvif(self):
        calls=[]
        def soap(obj,path,body):
            calls.append((obj.path,body))
            if b'GetCapabilities' in body:
                data='<GetCapabilitiesResponse><Media><XAddr>http://127.0.0.1/media</XAddr></Media><PTZ><XAddr>http://127.0.0.1/motion</XAddr></PTZ></GetCapabilitiesResponse>'
            elif b'GetProfiles' in body:data='<GetProfilesResponse><Profiles token="cam"><PTZConfiguration/></Profiles></GetProfilesResponse>'
            elif b'ContinuousMove' in body:data='<ContinuousMoveResponse/>'
            elif b'GetPresets' in body:data='<GetPresetsResponse><Preset token="pr3"><Name>IRIZ3</Name></Preset></GetPresetsResponse>'
            elif b'GotoPreset' in body:data='<GotoPresetResponse/>'
            else:data='<StopResponse/>'
            return '<Envelope>'+data+'</Envelope>'
        with patch.object(iriz.Axis,'call',soap):
            cam=ptz.Onvif('http://127.0.0.1','x','y','')
            cam.execute(bytes.fromhex('8101060118140201ff'))
            self.assertEqual(calls[-1][0],'/motion')
            self.assertIn(b'x="1" y="1"',calls[-1][1])
            cam.check(True)
            self.assertIn(b'<t:Stop>',calls[-1][1])
            cam.execute(bytes.fromhex('8101043f0203ff'))
            self.assertIn(b'>pr3<',calls[-1][1])

    def loopback(self,mode):
        host='127.0.0.1'
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as ctrl,socket.socket(socket.AF_INET,socket.SOCK_STREAM if mode=='tcp' else socket.SOCK_DGRAM) as peer:
            ctrl.settimeout(2)
            peer.bind((host,0))
            peer.settimeout(2)
            if mode=='tcp':peer.listen()
            worker=SimpleNamespace(bind=host,port=0,controller=host,stop=threading.Event(),status='')
            relay=ptz.Forward(worker,peer.getsockname(),mode)
            thread=threading.Thread(target=relay.serve,daemon=True)
            thread.start()
            for _ in range(100):
                if worker.status:break
                time.sleep(.01)
            dest=relay.local.getsockname()
            payload=bytes.fromhex('81010604ff')
            req=ptz.packet(0x100,42,payload)
            ctrl.sendto(req,dest)
            try:
                ack=bytes.fromhex('9041ff')
                done=bytes.fromhex('9051ff')
                if mode=='tcp':
                    conn,_=peer.accept()
                    with conn:
                        self.assertEqual(conn.recv(5),payload)
                        conn.sendall(ack[:1])
                        conn.sendall(ack[1:]+done)
                        self.assertEqual(ctrl.recv(1024),ptz.packet(0x111,42,ack))
                        self.assertEqual(ctrl.recv(1024),ptz.packet(0x111,42,done))
                        worker.stop.set()
                        thread.join(.3)
                else:
                    wire,addr=peer.recvfrom(1024)
                    kind,num,msg=ptz.unpack(wire)
                    self.assertEqual(msg,payload)
                    self.assertEqual(kind,0x100 if mode=='visca' else None)
                    for reply in [ack,done]:
                        peer.sendto(ptz.packet(0x111,num,reply) if mode=='visca' else reply,addr)
                        self.assertEqual(ctrl.recv(1024),ptz.packet(0x111,42,reply))
                    ctrl.sendto(req,dest)
                    self.assertEqual(ctrl.recv(1024),ptz.packet(0x111,42,done))
            finally:
                worker.stop.set()
                thread.join(2)
                self.assertFalse(thread.is_alive())
    def test_udp(self):self.loopback('udp')
    def test_visca(self):self.loopback('visca')
    def test_tcp(self):self.loopback('tcp')
