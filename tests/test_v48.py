import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import multiview as mv


class ResourceTests(unittest.TestCase):
    def setUp(self):
        rows={k:dict(name=k,url=k,vmix=0,gpu='intel') for k in 'abc'}
        rows['alias']=rows['a']
        slots=['a','b','c']+['']*13+['alias','b']
        self.grid=mv.Grid(dict(mv.DEFAULT,layout='pv16',height=1080,slots=slots),rows,None,'tcp')

    def test_fixed_and_dynamic(self):
        grid=self.grid
        self.assertEqual(grid.input_size('a'),(960,540))
        self.assertEqual(grid.input_size('c'),(240,135))
        grid.fixed[0]=''
        self.assertEqual(grid.input_size('c'),(960,540))
        grid.rows['c'].update(feed='shared',substream='640x360')
        self.assertEqual(grid.input_size('c'),(640,360))

    @patch('multiview.sp.check_output')
    @patch('relay.decoder',return_value=('-hwaccel','vaapi','-hwaccel_device','/dev/dri/renderD128'))
    def test_vaapi_guard(self,decoder,probe):
        grid=self.grid
        self.assertIsNone(grid.intel_encoder())
        decoder.assert_not_called()
        grid.c['economy']=True
        probe.return_value=bytes.fromhex('0000016764')
        self.assertIsNone(grid.intel_encoder())
        probe.return_value=bytes.fromhex('000000016742')
        self.assertIn('h264_vaapi',grid.intel_encoder()[1])
        probe.side_effect=OSError()
        self.assertIsNone(grid.intel_encoder())

    @unittest.skipUnless(mv.Image,'Pillow')
    def test_web_with_sleeping_rtsp(self):
        monitor=SimpleNamespace(proxy=SimpleNamespace(grid_active=lambda:False))
        grid=mv.Grid(dict(mv.DEFAULT,web=True,rtsp=True,sleep=True),{},monitor,'tcp')
        try:
            grid.view_until=time.monotonic()+5
            with grid.ready:
                self.assertTrue(grid.ready.wait_for(lambda:grid.jpeg is not None,3))
                self.assertIsNone(grid.latest[2])
        finally:
            grid.close()
