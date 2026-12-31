from unittest import TestCase
from unittest.mock import Mock,call
import iriz

class Focus(TestCase):
    def test_pulses(self):
        c=Mock()
        b=iriz.Bridge(c,2)
        b.focus_step=40
        for n in (3,0,2,0):
            b.execute(bytes([129,1,4,8,n,255]))
        self.assertEqual(c.ptz.call_args_list,[call(autofocus='off'),call(rfocus=-40),call(rfocus=40)])
        b.execute(bytes.fromhex('8101043802ff'))
        b.focus_step=-40
        b.execute(bytes.fromhex('8101040803ff'))
        self.assertEqual(c.ptz.call_args_list[-3:],[call(autofocus='on'),call(autofocus='off'),call(rfocus=40)])

    def test_af(self):
        c=Mock()
        b=iriz.Bridge(c,2)
        b.execute(bytes.fromhex('8101040802ff'))
        b.execute(bytes.fromhex('8101043802ff'))
        self.assertEqual(c.ptz.call_args_list[-2:],[call(continuousfocusmove=0),call(autofocus='on')])
        self.assertFalse(b.running)
