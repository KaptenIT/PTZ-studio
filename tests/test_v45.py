import unittest
from unittest.mock import Mock
from urllib.parse import parse_qsl,urlsplit

import iriz


class SensorTest(unittest.TestCase):
    def setUp(self):
        self.cam=iriz.Axis('http://localhost','test','test','0')
        self.cam.soap=Mock(side_effect=ValueError('ter:NoImagingForSource'))
        self.bridge=iriz.Bridge(self.cam,2)
        self.enums=dict(Exposure='manual auto',ExposureManualMode='shutter manual bright',
                        ExposureAutoMode='auto iris shutter',Gain='1 7 14',
                        Shutter='100 95 90 86 81 76 71 67 62 57 52 48 43 38 33 29 24 19 14 10 5 0',
                        WhiteBalance='manual auto fixed_indoor fixed_outdoor1',
                        WDR='off on',AutoFocusSensitivity='normal low',VideoRotation='0 180')
        self.v={k:v.split()[0] for k,v in self.enums.items()}
        self.v.update(Brightness='54',Shutter='67')
        self.cam.call=self.call

    def call(self,path):
        args=dict(parse_qsl(urlsplit(path).query))
        op=args.pop('action')
        if op=='listdefinitions':
            params='<parameter name="Brightness"><int min="0" max="100"/></parameter>'
            for k,options in self.enums.items():
                entries=''.join(f'<entry value="{x}"/>' for x in options.split())
                params+=f'<parameter name="{k}"><type><enum>{entries}</enum></type></parameter>'
            return '<group xmlns="urn:example">'+params+'</group>'
        if op=='list':
            return '\n'.join('root.ImageSource.I0.Sensor.'+k+'='+v for k,v in self.v.items())
        self.assertEqual(op,'update')
        for k,v in args.items():
            self.assertTrue(k.startswith('ImageSource.I0.Sensor.'))
            self.v[k.split('.')[-1]]=v
        return 'OK'

    def send(self,s):
        return self.bridge.execute(bytes.fromhex('81'+s+'ff'))

    def test_exposure(self):
        self.assertEqual(self.send('090439'),bytes([3]))
        for mode in ('00','03','0a','0b','0d'):
            self.send('010439'+mode)
            self.assertEqual(self.send('090439'),bytes.fromhex(mode))
        self.assertEqual(self.cam.soap.call_count,1)

    def test_shutter(self):
        self.assertEqual(iriz.number(self.send('09044a')),7)
        self.send('01040a02')
        self.assertEqual(self.v['Shutter'],'62')
        self.send('01043900')
        with self.assertRaises(ValueError): self.send('01040a03')
        self.assertEqual(self.v['Shutter'],'62')

    def test_picture(self):
        self.send('0104a100000001')
        self.assertEqual(self.v['Brightness'],'55')
        self.send('0104a403')
        self.assertEqual(self.v['VideoRotation'],'180')
        self.send('01045803')
        self.assertEqual(self.v['AutoFocusSensitivity'],'low')
        for cmd in ('0104a401','01045801','0104a100000002'):
            with self.assertRaises(ValueError): self.send(cmd)

    def test_color(self):
        self.send('01043501')
        self.assertEqual(self.v['WhiteBalance'],'fixed_indoor')
        self.send('01043502')
        self.assertEqual(self.send('090435'),bytes([2]))
        with self.assertRaises(ValueError): self.send('01043503')
        self.assertFalse(self.bridge.one_push)
        self.assertEqual(self.v['WhiteBalance'],'fixed_outdoor1')

    def test_wdr(self):
        self.send('01043d02')
        self.assertEqual(self.v['WDR'],'on')
        self.assertIn('WDR · on',self.cam.sensor_report())
