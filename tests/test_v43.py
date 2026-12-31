import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import bridge


class OptionalNDI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "cameras.json"
        self.camera = dict(name="Studio", url="rtsp://127.0.0.1/test", enabled=True)

    def test_missing_and_broken(self):
        lib = self.path.with_name("libbridge.so")
        with patch.object(bridge, "LIB", lib):
            self.assertFalse(bridge.ndi_available())
            lib.write_bytes(b"bad")
            with patch.object(bridge.sp, "run", side_effect=bridge.sp.TimeoutExpired("doctor", 15)):
                self.assertFalse(bridge.ndi_available())

    @patch.object(bridge, "ndi_available", return_value=False)
    @patch.object(bridge, "Stream")
    def test_no_senders(self, stream, probe):
        self.path.write_text(json.dumps({"cam": self.camera}))
        self.path.with_suffix(".grid.json").write_text('{"ndi":true}')
        m = bridge.Manager(self.path, bind="127.0.0.1")
        self.addCleanup(m.close)
        self.assertFalse(m.gridcfg["ndi"])
        self.assertFalse(m.list()[0]["enabled"])
        with self.assertRaisesRegex(ValueError, "NDI"):
            m.set_grid({"ndi": True})
        with self.assertRaisesRegex(ValueError, "NDI"):
            m.change("start", "cam")
        m.change("add", "cam2", dict(self.camera, name="Studio 2"))
        m.change("edit", "cam", {"enabled": True})
        self.assertFalse(any(c["enabled"] for c in m.list()))
        stream.assert_not_called()

    @patch.object(bridge, "ndi_available", return_value=True)
    @patch.object(bridge, "Stream")
    def test_sender_available(self, stream, probe):
        m = bridge.Manager(self.path, bind="127.0.0.1")
        self.addCleanup(m.close)
        m.change("add", "cam", self.camera)
        stream.assert_called_once()
