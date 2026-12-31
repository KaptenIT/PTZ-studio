import tempfile, pathlib, unittest, sys, time, socket
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import bridge

class Combined(unittest.TestCase):
    def test_channels(self):
        with tempfile.TemporaryDirectory() as d, patch('iriz.Axis.ptz',return_value={'pan':'0'}), patch('bridge.ndi_available',return_value=True), patch('bridge.Stream') as video:
            m=bridge.Manager(pathlib.Path(d)/'data.json','127.0.0.1','127.0.0.1')
            try:
                for i in range(1,11):
                    m.change('add',str(i),dict(name=str(i),ptz=i,enabled=False,url=f'rtsp://ptz:pass@192.168.2.{i}/video'))
                with self.assertRaises(ValueError):
                    m.change('edit','1',dict(ptz=2))
                w=m.listeners['1']
                m.change('start','1')
                m.change('stop','1')
                self.assertIs(m.listeners['1'],w)
                with patch.object(m.proxy,"sync"):
                    m.change("edit","1",dict(relay="copy"))
                    m.change("edit","1",dict(relay="off"))
                    self.assertIs(m.listeners["1"],w)
                    self.assertEqual(video.call_count,1)
                time.sleep(.15)
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                    sock.settimeout(1)
                    for i in range(1,11):
                        sock.sendto(bytes.fromhex('81010604ff'),('127.0.0.1',52380+i))
                        self.assertEqual(sock.recv(32).hex(),'9041ff')
                        self.assertEqual(sock.recv(32).hex(),'9051ff')
                m.change('start','1')
                m.change('edit','1',dict(ptz=0))
                self.assertEqual(video.call_count,2)
                self.assertEqual(video.return_value.stop.call_count,1)
                with patch("control.interfaces",return_value={"127.0.0.2":"test"}):
                    with self.assertRaises(ValueError): m.set_network("192.0.2.1")
                    m.set_network("127.0.0.2")
                    self.assertEqual(m.listeners["2"].w.bind,"127.0.0.2")
                    self.assertEqual(video.call_count,2)
            finally: m.close()
