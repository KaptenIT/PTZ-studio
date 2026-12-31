import socket
import struct
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qsl,urlsplit
from xml.etree import ElementTree as ET

import iriz


class Feedback(unittest.TestCase):
    def setUp(self):
        self.cam=iriz.Axis('http://localhost','demo','demo',0)
        self.bridge=iriz.Bridge(self.cam,2)
        self.cam.soap=Mock(side_effect=ValueError('HTTP 500 ter:NoImagingForSource'))
        self.sensor=dict(WhiteBalance='manual',WhiteBalanceManualR='212',
                         WhiteBalanceManualB='146',Gain='7')
        self.cam.call=self.vapix
        self.modes=['hold','manual','auto']

    def vapix(self,url):
        args=dict(parse_qsl(urlsplit(url).query))
        op=args.pop('action')
        if op=='list':
            return '\n'.join(f'root.ImageSource.I0.Sensor.{k}={v}' for k,v in self.sensor.items())
        if op=='listdefinitions':
            modes=''.join(f'<entry value="{k}"/>' for k in self.modes)
            defs=''.join(f'<parameter name="WhiteBalanceManual{k}"><type><int min="0" max="255"/></type></parameter>' for k in 'RB')
            return f'<group><parameter name="WhiteBalance"><type><enum>{modes}</enum></type></parameter>{defs}</group>'
        self.assertEqual(op,'update')
        for k,v in args.items():
            self.assertTrue(k.startswith('ImageSource.I0.Sensor.WhiteBalance'))
            self.sensor[k.split('.')[-1]]=v
        return 'OK'

    def send(self,b):
        return self.bridge.execute(bytes.fromhex(b))

    def test_gain(self):
        self.send('8101043505ff')
        self.send('8101040302ff')
        self.send('8101040403ff')
        self.assertEqual(self.sensor['WhiteBalanceManualR'],'213')
        self.assertEqual(self.sensor['WhiteBalanceManualB'],'145')
        self.assertEqual(self.sensor['Gain'],'7')
        self.assertEqual(iriz.number(self.send('81090443ff')),213)
        self.assertEqual(iriz.number(self.send('81090444ff')),145)
        self.assertEqual(self.cam.soap.call_count,1)

    def test_awb_and_push(self):
        self.send('8101043500ff')
        self.assertEqual(self.send('81090435ff'),bytes([0]))
        self.send('8101043503ff')
        self.send('8101041005ff')
        self.assertEqual(self.sensor['WhiteBalance'],'auto')
        self.bridge.lock_at=0
        self.bridge.check()
        self.assertEqual(self.sensor['WhiteBalance'],'hold')

    def test_no_hold(self):
        self.modes.remove('hold')
        with self.assertRaises(ValueError):
            self.send('8101041005ff')
        self.assertEqual(self.sensor['WhiteBalance'],'manual')

    def test_onvif(self):
        self.cam.options=ET.fromstring('<Options><WhiteBalance><Mode>MANUAL</Mode><YrGain><Min>0</Min><Max>255</Max></YrGain></WhiteBalance></Options>')
        self.cam.settings=lambda:ET.fromstring('<Settings><WhiteBalance><CrGain>70</CrGain></WhiteBalance></Settings>')
        self.assertEqual(iriz.number(self.send('81090443ff')),70)

    def test_repeated_focus(self):
        self.cam.limits={'MinFocus':770,'MaxFocus':9999}
        self.cam.ptz=Mock(side_effect=[{'focus':770},{'focus':9999},{'focus':770}])
        host='127.0.0.1'
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as tmp:
            tmp.bind((host,0))
            addr=tmp.getsockname()
        a=SimpleNamespace(bind=host,controller=host,port=addr[1],stop=threading.Event(),status='')
        t=threading.Thread(target=iriz.serve,args=(a,self.bridge))
        t.start()
        try:
            for _ in range(100):
                if a.status: break
                time.sleep(.01)
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                sock.settimeout(2)
                for header,n in [(True,4096),(True,49152),(False,4096)]:
                    req=struct.pack('!HHI',0x110,5,42) if header else b''
                    resp=struct.pack('!HHI',0x111,7,42) if header else b''
                    sock.sendto(req+bytes.fromhex('81090448ff'),addr)
                    self.assertEqual(sock.recv(64),resp+b'\x90\x50'+iriz.digits(n)+b'\xff')
        finally:
            a.stop.set()
            t.join(3)
        self.assertIn('4096',a.feedback['Fokus · fråga'])
