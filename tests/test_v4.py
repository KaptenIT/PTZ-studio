import unittest,sys,pathlib,tempfile,time,shutil
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import bridge,control,iriz,multiview
import xml.etree.ElementTree as ET

class Tests(unittest.TestCase):
    def test_positions(self):
        c=Mock()
        b=iriz.Bridge(c,2)
        b.execute(bytes.fromhex('8101060210100f0f000000000100ff'))
        c.ptz.assert_called_with(pan=-16,tilt=1,speed=67)
        b.execute(bytes.fromhex('8101043f0203ff'))
        c.ptz.assert_called_with(gotoserverpresetname='IRIZ3')
        b.execute(bytes.fromhex('810104470100000002000000ff'))
        c.lens.assert_called_with('Focus',8192)

    def test_wdr(self):
        c=iriz.Axis('http://localhost','x','y','0')
        c.options=ET.fromstring('<Options/>')
        c.soap=Mock()
        b=iriz.Bridge(c,2)
        with self.assertRaises(ValueError): b.execute(bytes.fromhex('8101043d02ff'))
        c.soap.assert_not_called()
        c.options=ET.fromstring('<Options><WideDynamicRange><Mode>ON</Mode><Mode>OFF</Mode></WideDynamicRange></Options>')
        c.settings=lambda:c.options
        b.execute(bytes.fromhex('8101043d02ff'))
        self.assertIn('<tt:Mode>ON',c.soap.call_args.args[1])
        self.assertEqual(b.execute(bytes.fromhex('8109043dff')),bytes([2]))

    @unittest.skipUnless(shutil.which('ffmpeg') and multiview.Image,'FFmpeg och Pillow')
    def test_shared_video(self):
        with tempfile.TemporaryDirectory() as d:
            stream=NS(tap_path=d+'/s',status=lambda:dict(state='live'))
            tap=bridge.FrameTap(stream.tap_path,160,90)
            row=dict(name='X',vmix=0,url='rtsp://127.0.0.1:1/test',transport='tcp')
            m=NS(streams={'a':stream},states='')
            grid=multiview.Grid(dict(multiview.DEFAULT,web=True,slots=['a','b']),{'a':row,'b':row},m,'tcp')
            grid.view_until=time.monotonic()+8
            try:
                self.assertEqual(grid.owners['b'],'a')
                for i in range(120):
                    tap.offer(bytes([128,200,128,200])*7200)
                    time.sleep(.025)
                    if 'a' in grid.frames: break
                self.assertGreater(grid.frames['a'][1].getpixel((100,100))[0],150)
            finally:
                grid.close()
                tap.server.close()

    def test_substream(self):
        import relay
        from urllib.parse import urlsplit,parse_qs
        src='rtsp://user:pw@127.0.0.1/axis-media/media.amp?camera=2&fps=50&streamprofile=full'
        cfg=bridge.validated(dict(name='Cam',url=src,ptz=1,relay='fast360',substream='640x360'))
        self.assertEqual(cfg['url'],src)
        u=urlsplit(relay.proxy_source(src,cfg['substream']))
        self.assertEqual(u.netloc,'user:pw@127.0.0.1')
        self.assertEqual(parse_qs(u.query),dict(camera=['2'],fps=['25'],resolution=['640x360'],audio=['0'],videocodec=['h264']))
        with self.assertRaises(ValueError): relay.proxy_source('rtsp://localhost/test','640x360')

    @unittest.skipUnless(multiview.Image,'Pillow')
    def test_idle_web(self):
        row=dict(name='cam',vmix=0,url='rtsp://127.0.0.1:1/test',transport='tcp')
        with patch.object(multiview.Grid,'spawn') as spawn:
            grid=multiview.Grid(dict(multiview.DEFAULT,web=True,slots=['a']),{'a':row},NS(states=''),'tcp')
            try:
                time.sleep(.2)
                self.assertFalse(grid.visible())
                spawn.assert_not_called()
                self.assertIsNone(grid.latest)
            finally: grid.close()

    def test_performance(self):
        import production,relay,os
        monitor=production.Monitor()
        proxy=relay.Relay('127.0.0.1')
        m=NS(grid=NS(jobs={}),streams={},proxy=proxy)
        fd,w=os.pipe()
        try:
            proxy.pipes['cam1']=fd
            os.write(w,b'frame=100\nfps=25.00\nspeed=1.00x\nprogress=continue\n')
            proxy.read_progress()
            self.assertEqual(proxy.progress['cam1'][1:],(100,25.0,'1.00x'))
            monitor.performance(m)
            time.sleep(1.05)
            self.assertTrue(monitor.performance(m)[0][0].startswith('PTZ Studio'))
        finally:
            os.close(w)
            proxy.close()
            monitor.stop.set()
