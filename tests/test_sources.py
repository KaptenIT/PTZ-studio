import unittest,sys,pathlib,time,io
from types import SimpleNamespace as NS
from unittest.mock import patch,MagicMock
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import tally,production

class Sources(unittest.TestCase):
    def test_obs(self):
        def item(name,on=True,group=False):
            return dict(sourceName=name,sceneItemEnabled=on,isGroup=group)
        c=NS(get_scene_list=lambda:NS(scenes=[dict(sceneName=n) for n in ('A','B','C')],
              current_program_scene_name='A',current_preview_scene_name='B'),
             get_scene_item_list=lambda n:NS(scene_items={'A':[item('C')],'C':[item('Group',True,True)],
               'B':[item('cam'),item('cam2')]}[n]),
             get_group_scene_item_list=lambda n:NS(scene_items=[item('cam'),item('hidden',False)]))
        names,d=tally.obs_snapshot(c,['cam','cam2','hidden'])
        self.assertEqual(d,{'A':1,'B':2,('input','cam'):1,('input','cam2'):2})
    def test_atem(self):
        c=NS(inputProperties=MagicMock(),tally=NS(bySource=NS(flags={1:NS(program=False,preview=True)})))
        c.inputProperties.itemDict=[NS(value=1)]
        c.inputProperties[1].longName='SDI 1'
        self.assertEqual(tally.atem_snapshot(c),([[1,'SDI 1']],{1:2}))
    def test_vmix(self):
        xml=b'<vmix><inputs><input number="2" title="Cam &amp; PiP"/></inputs></vmix>\r\n'
        with patch('production.socket.create_connection') as connect:
            sock=connect.return_value.__enter__.return_value
            sock.makefile.return_value.__enter__.return_value=io.BytesIO(b'XML %d\r\n'%len(xml)+xml)
            self.assertEqual(production.vmix_inputs('localhost'),[[2,'Cam & PiP']])
        m=tally.Mixers(tally.MIX,NS(states='12'))
        c=dict(source='vmix',number=2,vmix=1)
        self.assertEqual(m.state(c),'2')
        self.assertFalse(m.program(c))

    def test_layouts(self):
        import multiview as mv
        if mv.Image is None: self.skipTest('Pillow')
        rows={k:dict(name=k,vmix=n) for n,k in enumerate('ab',1)}
        monitor=NS(states='12')
        for layout,count in [('pv4',4),('pv8',8),('pv16',16)]:
            config=mv.validate(dict(layout=layout,slots=['a','b']+['']*count),rows)
            grid=mv.Grid(config,rows,monitor,None)
            grid.frames={k:(10,mv.Image.new('RGB',(640,360),color)) for k,color in zip('ab',['red','blue'])}
            def colors():
                image=grid.render(10,mv.ImageFont.load_default())
                return [image.getpixel((x,240)) for x in (300,900)]
            self.assertEqual(colors(),[(0,0,255),(255,0,0)])
            grid.fixed=['a','b']
            self.assertEqual(colors(),[(255,0,0),(0,0,255)])
