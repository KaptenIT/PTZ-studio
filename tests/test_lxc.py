import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import relay


class RenderTest(TestCase):
    @patch('relay.subprocess.run')
    @patch('relay.subprocess.check_output',return_value=b'sample')
    @patch('relay.Path.read_text',side_effect=FileNotFoundError)
    @patch('relay.Path.glob',return_value=[Path('/dev/dri/renderD128')])
    def test_explicit_node_without_sysfs(self,glob,read,sample,run):
        self.addCleanup(relay.decoder.cache_clear)
        with patch.dict(os.environ,PTZ_INTEL_RENDER='/dev/dri/renderD129'):
            relay.decoder.cache_clear()
            self.assertEqual(relay.decoder('intel'),())
        with patch.dict(os.environ,PTZ_INTEL_RENDER='/dev/dri/renderD128'):
            relay.decoder.cache_clear()
            self.assertEqual(relay.decoder('intel')[-1],'/dev/dri/renderD128')
            run.side_effect=OSError()
            relay.decoder.cache_clear()
            self.assertEqual(relay.decoder('intel'),())
