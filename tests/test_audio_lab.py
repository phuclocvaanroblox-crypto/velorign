from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import wave

from velorign import audio_lab as lab


class LabTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def wav(self, name, values, ch=1):
        path = self.folder / name
        data = list(values)
        with wave.open(str(path), 'wb') as f:
            f.setparams((ch, 2, 8000, 0, 'NONE', 'not compressed'))
            f.writeframes(struct.pack(f'<{len(data)}h', *data))
        return str(path)

    def sine(self, name, hz, level):
        return self.wav(name, (round(level*math.sin(2*math.pi*hz*i/8000)) for i in range(16000)))

    def call(self, *args):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            rc = lab.main(args)
        return rc, out.getvalue(), err.getvalue()

    def test_hum_scan(self):
        rc, data, _ = self.call('hum-scan', self.sine('hum.wav', 60, 3000))
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(data)['suggested_hum_hz'], 60)

    def test_notch_reduces_hum(self):
        src, dst = self.sine('in.wav', 50, 5000), str(self.folder / 'out.wav')
        self.assertEqual(self.call('denoise', src, dst, '--hum', '50')[0], 0)
        self.assertLess(lab.metrics(dst, 1)['channels'][0]['rms_dbfs'], -55)
        self.assertEqual(self.call('denoise', src, dst, '--hum', '50')[0], 1)

    def test_highpass_and_gate(self):
        src, dst = self.sine('in.wav', 10, 5000), str(self.folder / 'out.wav')
        self.assertEqual(self.call('denoise', src, dst, '--highpass', '80')[0], 0)
        self.assertLess(lab.metrics(dst, 1)['channels'][0]['rms_dbfs'], -55)
        src, dst = self.sine('quiet.wav', 400, 100), str(self.folder / 'gate.wav')
        self.assertEqual(self.call('denoise', src, dst, '--gate-db', '-40')[0], 0)
        before, after = [lab.metrics(p, 1)['channels'][0]['rms_dbfs'] for p in (src, dst)]
        self.assertAlmostEqual(after-before, -18, delta=1)

    def test_compare_and_band(self):
        path = self.sine('a.wav', 100, 5000)
        other = self.sine('b.wav', 100, 2500)
        rc, data, _ = self.call('anc-compare', path, other, '--skip', '0.5')
        self.assertEqual(rc, 0)
        delta = json.loads(data)['on_minus_off_db'][0]
        self.assertAlmostEqual(delta['band_40_250_dbfs'], -6.02, delta=.03)
        _, data, _ = self.call('wav-inspect', self.sine('high.wav', 1500, 5000))
        report = json.loads(data)['channels'][0]
        self.assertLess(report['band_40_250_dbfs'], report['rms_dbfs']-25)

    def test_clipping_and_pulse(self):
        src = self.wav('p.wav', (v for i in range(100) for v in (32767 if i == 10 else 0, 32000 if i == 34 else 0)), 2)
        self.assertEqual(json.loads(self.call('pulse-delay', src)[1])['right_minus_left_ms'], 3.)
        self.assertEqual(lab.metrics(src)['channels'][0]['clipped_samples'], 1)

    def test_wired_check_and_trial(self):
        def names(kind):
            return ['alsa.test', 'bluez_output.test'] if kind == 'sinks' else ['mic']
        with patch.object(lab.live, 'device_names', side_effect=names), patch.object(lab.live, 'main', return_value=0) as run:
            args = ('anc', '--wired', '--source', 'mic', '--sink')
            self.assertEqual(self.call(*args, 'bluez_output.test')[0], 1)
            self.assertEqual(self.call(*args, 'alsa.test', '--check')[0], 0)
            run.assert_not_called()
            self.assertEqual(self.call(*args, 'alsa.test', '--rounds', '3')[0], 0)
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[cmd.index('--seconds') + 1], '12.0')
