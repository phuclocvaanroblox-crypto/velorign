from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import wave

from velorign import commands as c


class TestCommands(unittest.TestCase):
    def test_stereo_wav_no_crosstalk_and_stats(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()) as text:
            src, dst = [Path(folder) / f'{name}.wav' for name in ('in', 'out')]
            with wave.open(str(src), 'wb') as f:
                f.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                f.writeframes(struct.pack('<hh', 12000, 0) * 240 * 20)
            self.assertEqual(c.main(['wav', str(src), str(dst), '--stats']), 0)
            stats = json.loads(text.getvalue())
            self.assertEqual(stats['frames'], 4800)
            self.assertGreater(stats['channels'][0]['output']['peak'], 0)
            self.assertEqual(stats['channels'][1]['output']['peak'], 0)
            with wave.open(str(dst), 'rb') as f:
                self.assertEqual((f.getnchannels(), f.getnframes()), (2, 4800))
                self.assertTrue(all(r == 0 for _, r in struct.iter_unpack('<hh', f.readframes(4800))))

    def test_diagnostics_flags_invalid_devices(self):
        with patch.object(c.live, 'pactl', return_value=''), \
             patch.object(c.live, 'device_names', side_effect=[['mic.monitor'], ['auto_null']]), \
             patch.object(c.shutil, 'which', return_value='/bin/mock'), redirect_stdout(StringIO()) as text:
            self.assertEqual(c.main(['doctor-json', '--source', 'mic.monitor', '--sink', 'auto_null']), 1)
            report = json.loads(text.getvalue())
            self.assertTrue(report['pulse_ok'] and report['dsp_ok'])
            self.assertFalse(report['source_ok'] or report['sink_ok'] or report['playback_tested'])

    def test_profile_save_run_and_one_time_android_confirmation(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(c, 'config_path', return_value=Path(folder) / 'bt.json'), \
             patch.object(c.live, 'device_names', return_value=['android']), \
             patch.object(c.live, 'main', return_value=0) as run, redirect_stdout(StringIO()):
            self.assertEqual(c.main(['bluetooth', '--save', '--sink', 'android', '--source', 'phone',
                                     '--gain', '.01', '--android-media']), 0)
            self.assertEqual(c.main(['bluetooth', '--check']), 1)
            run.assert_not_called()
            self.assertEqual(c.main(['bluetooth', '--android-media', '--gain', '.03']), 0)
            args = run.call_args.args[0]
            self.assertEqual(args[args.index('--gain') + 1], '0.03')
            self.assertEqual(args[args.index('--source') + 1], 'phone')
            self.assertNotIn('android_media', json.loads(c.config_path().read_text()))

    def test_check_never_plays(self):
        with patch.object(c, 'profile', return_value={'sink': None}), \
             patch.object(c.live, 'device_names', return_value=['bluez_output.speaker']), \
             patch.object(c.live, 'main') as run, patch.object(c, 'test_tone') as tone, redirect_stdout(StringIO()) as out:
            self.assertEqual(c.main(['bluetooth', '--check']), 0)
            self.assertEqual(json.loads(out.getvalue())['sink'], 'bluez_output.speaker')
            run.assert_not_called()
            tone.assert_not_called()

    def test_tone_bounded_and_no_mic(self):
        with patch.object(c, 'profile', return_value={'sink': None}), \
             patch.object(c.live, 'device_names', return_value=['bluez_sink.speaker']), \
             patch.object(c.live, 'main') as run, patch.object(c.live.sp, 'run') as play:
            self.assertEqual(c.main(['bluetooth', '--test-tone']), 0)
            args, kwargs = play.call_args
            self.assertIn('--playback', args[0])
            self.assertIn('--device=bluez_sink.speaker', args[0])
            self.assertEqual(len(kwargs['input']), 48000)
            self.assertLessEqual(max(abs(v) for v, in struct.iter_unpack('<h', kwargs['input'])), 320)
            run.assert_not_called()
