import json
import tempfile
import unittest
from pathlib import Path
from bridge import save_config


class BackupTest(unittest.TestCase):
    def test_previous_distinct_and_private(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"cameras.json"
            bak = Path(str(p)+".bak")
            save_config(p, {"name":"Å"})
            self.assertFalse(bak.exists())
            for n in (2, 2):
                save_config(p, {"name":n})
            self.assertEqual(json.loads(bak.read_text()), {"name":"Å"})
            self.assertEqual(bak.stat().st_mode & 0o777, 0o600)
            p.write_text("{")
            save_config(p, {})
            self.assertEqual(json.loads(bak.read_text()), {"name":"Å"})

    def test_backup_failure_preserves_current(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"cameras.grid.json"
            save_config(p, {"fps":25})
            Path(str(p)+".bak").mkdir()
            with self.assertRaises(OSError):
                save_config(p, {})
            self.assertEqual(json.loads(p.read_text()), {"fps":25})
