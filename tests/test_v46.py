import threading
import time
import unittest
from types import SimpleNamespace
from urllib.parse import parse_qs,urlsplit
from unittest.mock import patch
import control,iriz


class Capture(unittest.TestCase):
    def setUp(self):
        self.cam=iriz.Axis('http://localhost','x','y',None)
        self.cam.call=self.call
        self.hz='50Hz'
        self.mode='1080p50'
        self.expected=[self.hz,self.mode]
        self.writes=[]
        self.gate=SimpleNamespace(cap_lock=threading.Lock(),grant=None)
        self.bridge=iriz.Bridge(self.cam,2)
        self.bridge.gate=self.gate

    def call(self,url):
        args=parse_qs(urlsplit(url).query)
        if args.pop('action')==['update']:
            self.writes.append(args)
            if 'ImageSource.I0.CaptureFrequency' in args:
                self.hz=args['ImageSource.I0.CaptureFrequency'][0]
                self.mode='720p59.94'
            else:
                self.mode=args['ImageSource.I0.Video.CaptureMode'][0]
            return 'OK'
        modes=['1080p50','720p50'] if self.hz=='50Hz' else ['720p59.94','1080p59.94']
        entries=''.join(f'<entry value="{m}"/>' for m in modes)
        return f'<group xmlns="urn:test"><parameter name="CaptureFrequency" value="{self.hz}"><entry value="50Hz"/><entry value="60Hz"/></parameter><parameter name="CaptureMode" value="{self.mode}">{entries}</parameter></group>'

    def test_change(self):
        result=self.cam.capture('frequency','60Hz',self.expected)
        self.assertIn('1080p59.94',result['modeOptions'])
        self.cam.capture('mode','1080p59.94',['60Hz','720p59.94'])
        self.assertEqual(self.mode,'1080p59.94')
        self.assertEqual(len(self.writes),2)

    def test_block(self):
        for target in ['1080p60','1080p59.94','unknown']:
            with self.assertRaises(ValueError):
                self.cam.capture('mode',target,self.expected)
        with self.assertRaises(ValueError):
            self.cam.capture('frequency','60Hz',['50Hz','720p50'])
        self.assertFalse(self.writes)

    def test_arm(self):
        cfg=dict(url='rtsp://demo:demo@127.0.0.1/live',protocol='axis',control_port=80)
        req=dict(cmd='set-capture',field='arm',target='60Hz',expected=self.expected,confirm=True)
        with patch.object(iriz,'Axis',return_value=self.cam):
            control.camera_command(cfg,req,self.gate)
        with self.assertRaises(ValueError):self.bridge.execute(bytes.fromhex('8101042301ff'))
        self.bridge.execute(bytes.fromhex('8101042302ff'))
        with self.assertRaises(ValueError):self.bridge.execute(bytes.fromhex('8101042302ff'))
        self.gate.grant=('50Hz',time.monotonic()-1,[self.hz,self.mode])
        with self.assertRaises(ValueError):self.bridge.execute(bytes.fromhex('8101042301ff'))
        self.assertEqual(len(self.writes),1)
