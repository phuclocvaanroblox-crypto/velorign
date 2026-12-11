from array import array
import math
import unittest

from velorign import PhaseInverter


def tone(hz, amplitude=.1):
    return array('f', (amplitude * math.sin(2 * math.pi * hz * i / 48000) for i in range(24000)))


def rms(values):
    return math.sqrt(sum(x*x for x in values) / len(values))


class TestDSP(unittest.TestCase):
    def test_inversion_in_band(self):
        inp = tone(100)
        out = PhaseInverter().process(inp[:])
        after = slice(8000, None)
        a, b = inp[after], out[after]
        corr = sum(x*y for x, y in zip(a, b)) / len(a) / rms(a) / rms(b)
        self.assertLess(corr, -.95)
        self.assertGreater(rms(b), .004)

    def test_band_rejects_dc_and_high_frequency(self):
        self.assertLess(rms(PhaseInverter().process(array('f', [0.4]*24000))[8000:]), 1e-5)
        bass = PhaseInverter().process(tone(100))[8000:]
        treble = PhaseInverter().process(tone(5000))[8000:]
        self.assertLess(rms(treble), rms(bass) * .10)

    def test_cap_and_nonfinite_samples(self):
        pcm = tone(100, 1)
        pcm[130] = math.nan
        pcm[1000] = math.inf
        out = PhaseInverter(gain=.5).process(pcm)
        self.assertIs(out, pcm)
        self.assertEqual(out[0], 0)
        self.assertAlmostEqual(max(map(abs, out)), .05, places=6)
        self.assertTrue(all(math.isfinite(x) for x in out))

    def test_block_continuity(self):
        pcm = tone(100)
        whole = PhaseInverter().process(pcm[:])
        proc = PhaseInverter()
        a, b = pcm[:2222], pcm[2222:]
        self.assertEqual(proc.process(a) + proc.process(b), whole)

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            PhaseInverter(gain=math.nan)
        with self.assertRaises(ValueError):
            PhaseInverter(low=250, high=45)
        with self.assertRaises(TypeError):
            PhaseInverter().process([.4])


if __name__ == '__main__':
    unittest.main()
