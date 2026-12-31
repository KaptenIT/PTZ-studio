"""Offline smoke tests. Uses real FFmpeg and a simulated NDI sender."""
import contextlib
import ctypes
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import urlopen, Request
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bridge

BASE = {"name":"Axis test","url":"rtsp://user:secret@127.0.0.1:1/axis-media/media.amp","enabled":False}

class FakeNDI:
    video = audio = 0
    @property
    def lib(self): return self
    def bridge_create(self, _): return 1
    def bridge_destroy(self, _): pass
    def close(self): pass
    def bridge_video(self, _, pixels, w, h, n, d):
        assert (w,h,n,d) == (320,180,25,1)
        assert len(pixels) == 320*180*2
        FakeNDI.video += 1
        return 1
    def bridge_audio(self, _, samples, count):
        assert count == 960 and len(samples) == 960*2*4
        FakeNDI.audio += 1
        return 1

class Tests(unittest.TestCase):
    def test_validation(self):
        c = bridge.validated(BASE)
        self.assertEqual(c["transport"], "tcp")
        for bad in ["file:///etc/passwd","http://host","rtsp://","rtsp://host:99999"]:
            with self.assertRaises(ValueError): bridge.validated({**BASE,"url":bad})
        with self.assertRaises(ValueError): bridge.validated({**BASE,"name":"A/B"})
        with self.assertRaises(ValueError): bridge.validated({**BASE,"audio":"false"})

    def test_config_and_api(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"cameras.json"
            mgr=bridge.Manager(path)
            http=bridge.ThreadingHTTPServer(("127.0.0.1",0),bridge.Handler)
            http.manager=mgr;http.password=""
            t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
            base="http://127.0.0.1:"+str(http.server_port)
            def post(action, key="axis", camera=None):
                req=Request(base+"/api/change",json.dumps({"action":action,"id":key,"camera":camera}).encode(),
                    {"Content-Type":"application/json","X-Bridge-Request":"1"})
                return json.load(urlopen(req))
            try:
                self.assertIn(b"PTZ Studio",urlopen(base).read())
                options=dict(action="access",ips=["127.0.0.1","192.168.2.0/24"],auth=True,user="test",password="private123")
                def access():
                    return urlopen(Request(base+"/api/change",json.dumps(options).encode(),{"Content-Type":"application/json","X-Bridge-Request":"1"})).read()
                access()
                self.assertNotIn(b"private123",urlopen(base+"/api/network").read())
                options["ips"]=[]
                with self.assertRaises(HTTPError): access()
                self.assertTrue(mgr.network()["access"]["auth"])
                self.assertTrue(post("add",camera=BASE)["ok"])
                data=json.load(urlopen(base+"/api/cameras"))
                self.assertEqual(data[0]["state"],"stopped")
                self.assertNotIn("secret",json.dumps(data))
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                post("edit",camera={"name":"New name","url":""})
                self.assertEqual(bridge.load_config(path)["axis"]["url"],BASE["url"])
                self.assertEqual(bridge.load_config(path)["axis"]["name"],"New name")
                with self.assertRaises(HTTPError): post("add",key="duplicate",camera={**BASE,"name":"New name"})
                with self.assertRaises(HTTPError): urlopen(Request(base+"/api/cameras",headers={"Host":"evil.example"}))
                with self.assertRaises(HTTPError): urlopen(Request(base+"/api/change",b"{}",{"Content-Type":"application/json"}))
                self.assertEqual(post("read-url")["url"],BASE["url"])
                updated=BASE["url"]+"?fps=25&audio=0"
                post("edit",camera={"url":updated})
                self.assertEqual(post("read-url")["url"],updated)
                self.assertNotIn("secret",json.dumps(json.load(urlopen(base+"/api/cameras"))))
                post("delete")
                self.assertEqual(bridge.load_config(path),{})
                http.password="a-long-test-password"
                with self.assertRaises(HTTPError) as err: urlopen(base)
                self.assertEqual(err.exception.code,401)
                import base64
                auth="Basic "+base64.b64encode(b"bridge:a-long-test-password").decode()
                self.assertEqual(urlopen(Request(base,headers={"Authorization":auth})).status,200)
            finally:
                http.shutdown();http.server_close();t.join();mgr.close()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed")
    def test_video_audio_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            fixture=Path(d)/"fixture.mkv"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=320x180:r=25",
                 "-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","1.2",
                 "-c:v","libx264","-c:a","aac",str(fixture)],check=True,timeout=20)
            c={**bridge.validated(BASE),"url":str(fixture)}
            FakeNDI.video=FakeNDI.audio=0
            with patch.object(bridge,"NDI",FakeNDI),contextlib.redirect_stdout(io.StringIO()) as events:
                with self.assertRaisesRegex(RuntimeError,"avbröts"): bridge.worker(c)
            self.assertGreaterEqual(FakeNDI.video,25)
            self.assertGreaterEqual(FakeNDI.audio,45)
            self.assertIn('"state": "live"',events.getvalue())
            FakeNDI.video=FakeNDI.audio=0
            with patch.object(bridge,"NDI",FakeNDI),contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError,"avbröts"): bridge.worker({**c,"audio":False})
            self.assertGreaterEqual(FakeNDI.video,25)
            self.assertEqual(FakeNDI.audio,0)

    @unittest.skipUnless(shutil.which("ffprobe"), "FFprobe needed")
    def test_failed_rtsp_retries_and_stops(self):
        s=bridge.Stream(bridge.validated({**BASE,"enabled":True}))
        try:
            deadline=time.monotonic()+15
            while time.monotonic()<deadline and s.status()["state"]!="retrying":
                time.sleep(.1)
            self.assertEqual(s.status()["state"],"retrying")
            self.assertGreaterEqual(s.status()["retries"],1)
            self.assertNotIn("secret",str(s.status()))
        finally:
            self.assertTrue(s.stop())
        self.assertEqual(s.status()["state"],"stopped")

if __name__=="__main__":
    unittest.main(verbosity=2)
