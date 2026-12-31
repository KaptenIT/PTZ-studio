import unittest,sys,pathlib,tempfile,time,json
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import bridge,tally

class Camera:
    mode='auto'
    writes=[]
    def __init__(self,url,user,password,source):
        assert user=='light' and password=='lamp_secret'
    def call(self,path):
        if 'update' in path:
            self.mode=path.split('=')[-1]
            self.writes.append(self.mode)
            return 'OK'
        return 'root.TallyLED.Usage='+self.mode

class Tests(unittest.TestCase):
    def setUp(self):
        Camera.writes=[]
        self.dir=tempfile.TemporaryDirectory()
        self.mock=patch('tally.Axis',Camera)
        self.mock.start()
        self.m=bridge.Manager(pathlib.Path(self.dir.name)/'cams.json')
        self.m.change('add','a',dict(name='axis',url='rtsp://ptz:pass@127.0.0.1/test',enabled=False,vmix=1))
        self.h=self.m.tally
    def configure(self,src='manual',**kw):
        self.h.settings(dict(id='a',action='lamp-config',ip='127.0.0.1',user='light',password='lamp_secret',source=src,**kw),self.m.cameras)
        return self.h.lamps['a']
    def tearDown(self):
        self.m.close()
        self.mock.stop()
        self.dir.cleanup()
    def test_manual(self):
        l=self.configure()
        l.manual('on')
        l.manual('on')
        with patch('tally.time.sleep'):
            l.manual('test')
        self.assertEqual(Camera.writes,['on','off','on'])
        self.assertNotIn('lamp_secret',json.dumps(self.m.list()))
        self.m.change('edit','a',dict(url='rtsp://ptz:pass@127.0.0.2/test'))
        self.assertEqual(Camera.writes[-1],'auto')
        self.assertFalse(self.h.cfg)
    def test_vmix(self):
        self.m.monitor.states='1'
        l=self.configure('vmix',delay=80)
        time.sleep(.25)
        self.assertEqual(Camera.writes,['on'])
        self.m.monitor.states=''
        time.sleep(.15)
        self.assertEqual(Camera.writes,['on','off'])
        l.manual('on')
        time.sleep(.15)
        self.assertEqual(l.actual,'on')
        l.manual('follow')
        time.sleep(.15)
        self.assertEqual(l.actual,'off')
    def test_mixer(self):
        for src,key in [('obs','Left'),('atem',2)]:
            config=dict(source=src,scene='Left',input=2)
            self.h.mix.data[src]=(time.monotonic(),{key:True})
            self.assertTrue(self.h.mix.program(config))
            self.h.mix.data[src]=(0,{key:True})
            self.assertIsNone(self.h.mix.program(config))
