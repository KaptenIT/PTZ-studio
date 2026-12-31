import unittest, socket,time,sys,pathlib
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import production
class Tally(unittest.TestCase):
    def test_disconnect(self):
        client,server=socket.socketpair()
        with patch('production.socket.create_connection',return_value=client):
            m=production.Monitor()
            try:
                m.host='127.0.0.1'
                server.settimeout(2)
                self.assertEqual(server.recv(100),b'TALLY\r\n')
                server.sendall(b'TALLY OK 120\r\n')
                server.recv(100)
                self.assertEqual(m.sample()['states'],'120')
                server.close()
                time.sleep(.5)
                self.assertEqual(m.states,'')
            finally:
                m.stop.set()
                m.thread.join()
                server.close()
    def test_image(self):
        with patch('production.iriz.Axis') as cam:
            cam.return_value.http.open.return_value.__enter__.return_value.read.return_value=b'\xff\xd8image\xff\xd9'
            self.assertTrue(production.snapshot(dict(url='rtsp://user:pass@127.0.0.1/stream')).endswith(b'\xff\xd9'))
