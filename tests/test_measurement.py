from array import array
import math
import unittest
from unittest.mock import patch

from velorign.measurement import ABGate, MicLevels
from velorign.__main__ import main, input_device, output_device


class TestMeasurement(unittest.TestCase):
    def test_levels_and_nan(self):
        level = MicLevels()
        level.add([.5, -.5, math.nan, math.inf])
        self.assertEqual(level.summary(), 'RMS=0.500000 | peak=0.500000 | RMS -6.0 dBFS | mẫu=4')

    def test_silence_has_negative_infinite_dbfs(self):
        level = MicLevels()
        level.add([0, 0])
        self.assertIn('-inf dBFS', level.summary())

    def test_ab_envelope_and_truncated_last_phase(self):
        gate = ABGate(8, 29, 2)
        data = array('f', [1] * 32)
        gate.apply(data, 0)
        self.assertEqual(list(data[:8]), [0] * 8)
        self.assertEqual(list(data[8:16]), [0, .5, 1, 1, 1, 1, .5, 0])
        self.assertEqual(list(data[16:24]), [0] * 8)
        self.assertEqual(list(data[24:]), [0, .5, 1, .5, 0, 0, 0, 0])
        chunk = array('f', [1] * 4)
        gate.apply(chunk, 14)
        self.assertEqual(list(chunk), list(data[14:18]))

    def test_reject_loopback_and_dummy_sink(self):
        with self.assertRaises(RuntimeError):
            input_device('speaker.monitor', ['speaker.monitor'])
        with self.assertRaises(RuntimeError):
            output_device('auto_null', ['auto_null'])

    def test_ab_requires_both_phases(self):
        with patch('sys.stderr'), self.assertRaises(SystemExit) as error:
            main(['--ab', '--seconds', '2', '--phase-seconds', '1.5'])
        self.assertEqual(error.exception.code, 2)
