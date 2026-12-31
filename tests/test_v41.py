import os,sys,pathlib,tempfile,json,time,unittest
from unittest.mock import patch,Mock
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import bridge,relay,multiview
from types import SimpleNamespace as NS

class Tests(unittest.TestCase):
    def test_selected(self):
        row=dict(name='Example',url='rtsp://user:pass@127.0.0.1/axis-media/media.amp')
        self.assertFalse(bridge.validated(row)['enabled'])
        with self.assertRaises(ValueError): bridge.validated(dict(row,feed='shared'))
        with self.assertRaises(ValueError): bridge.validated(dict(row,gpu='no'))
        chosen=bridge.validated(dict(row,ptz=1,feed='shared',substream='640x360',relay='fast360',gpu='auto'))
        with tempfile.TemporaryDirectory() as d:
            f=pathlib.Path(d)/'data.json'
            bridge.save_config(f,dict(cam1=chosen))
            self.assertEqual(bridge.load_config(f)['cam1'],chosen)
            bridge.save_config(f,dict(cam1=row))
            self.assertTrue(bridge.load_config(f)['cam1']['enabled'])

    def test_isolation(self):
        r=relay.Relay('127.0.0.1')
        r.child=Mock()
        r.api='127.0.0.1:19097'
        try:
            r.sync(dict(a=dict(transport='tcp',ptz=1,relay='fast360',feed='shared',url='rtsp://127.0.0.1/axis-media/media.amp',substream='640x360')))
            cfg=json.loads((pathlib.Path(r.temp.name)/'server.yml').read_text())
            self.assertIn('resolution=640x360',cfg['paths']['shared1']['source'])
            self.assertTrue(cfg['paths']['shared1']['sourceOnDemand'])
            self.assertIn('127.0.0.1:8554/shared1',r.inputs['cam1']['url'])
            self.assertNotIn('shared',cfg['authInternalUsers'][-1]['permissions'][0]['path'])
        finally:r.close()

    def test_idle_ndi(self):
        ndi=Mock()
        ndi.receivers.side_effect=[0,0,1]
        with patch.object(bridge,'NDI',return_value=ndi),patch.object(bridge,'send_camera',side_effect=RuntimeError('test')) as send,patch.object(bridge,'emit') as emit,patch.object(bridge.os,'nice'),patch.object(bridge.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'test'):bridge.worker(dict(standby=True,name='test'))
            send.assert_called_once()
            self.assertEqual([x.kwargs['state'] for x in emit.call_args_list],['idle','idle','connecting'])
            ndi.lib.bridge_destroy.assert_called_once()

    def test_idle_rtsp(self):
        m=NS(proxy=relay.Relay('127.0.0.1'))
        g=multiview.Grid(dict(multiview.DEFAULT,sleep=True),{},m,'tcp')
        g.c['rtsp']=True
        self.assertFalse(g.visible())
        m.proxy.grid_requested=time.monotonic()+2
        self.assertTrue(g.visible())
        g.close()

    def test_gpu_fallback(self):
        relay.decoder.cache_clear()
        with patch('relay.Path.exists',return_value=False):
            self.assertEqual(relay.decoder('nvidia'),())
        relay.decoder.cache_clear()
        with patch('relay.Path.exists',return_value=True),patch('relay.subprocess.check_output',return_value=b'frame'),patch('relay.subprocess.run'):
            self.assertEqual(relay.accelerated(['ffmpeg','-i','url'],'nvidia'),['ffmpeg','-hwaccel','cuda','-i','url'])
        relay.decoder.cache_clear()
