from array import array
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from velorign import cli


class TestCLI(unittest.TestCase):
    def test_version(self):
        with patch.object(cli, 'version', return_value='0.2.2'), redirect_stdout(StringIO()) as out:
            self.assertEqual(cli.main(['--version']), 0)
            self.assertEqual(out.getvalue().strip(), 'velorign 0.2.2')

    def test_device_json(self):
        with patch.object(cli.live, 'device_names', side_effect=lambda kind: [kind]), redirect_stdout(StringIO()) as out:
            self.assertEqual(cli.main(['devices-json']), 0)
            self.assertEqual(json.loads(out.getvalue()), {'sources': ['sources'], 'sinks': ['sinks']})

    def test_benchmark(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(cli.main(['benchmark', '--blocks', '2']), 0)
            self.assertIn('ms/khối', out.getvalue())

    def test_presets_preserve_overrides(self):
        with patch.object(cli.live, 'main', return_value=0) as mocked:
            cli.main(['--live', '--gain', '.02', '--preset', 'fan'])
            mocked.assert_called_once_with(['--low', '50', '--high', '250', '--gain', '0.05', '--live', '--gain', '.02'])

    def test_wav_roundtrip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as path:
            src, dst = Path(path) / 'in.wav', Path(path) / 'out.wav'
            tone = array('h', [12000] * 240 + [-12000] * 240) * 20
            with wave.open(str(src), 'wb') as out:
                out.setparams((1, 2, 48000, 0, 'NONE', 'not compressed'))
                out.writeframes(tone.tobytes())
            cli.offline(src, dst, 45, 250, .1)
            with wave.open(str(dst), 'rb') as inp:
                self.assertEqual((inp.getnframes(), inp.getframerate()), (len(tone), 48000))
                pcm = array('h'); pcm.frombytes(inp.readframes(len(tone)))
            self.assertGreater(max(map(abs, pcm)), 0)
            self.assertLessEqual(max(map(abs, pcm)), 1639)
            with self.assertRaises(ValueError):
                cli.offline(src, dst, 45, 250, .1)
