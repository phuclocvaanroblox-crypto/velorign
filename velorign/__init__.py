"""Velorign: GCC polarity inversion for a live audio experiment."""
from array import array
import ctypes as C
from importlib.machinery import EXTENSION_SUFFIXES
import math
from pathlib import Path

__all__ = ['PhaseInverter']


class _State(C.Structure):
    _fields_ = [('prev', C.c_float), ('hp', C.c_float), ('lp', C.c_float),
                ('seen', C.c_uint)]


class PhaseInverter:
    """Stateful mono float32 bandpass + polarity inversion, limited to ±0.05.

    Call process() with consecutive PCM blocks; it overwrites the array in place.
    Use one instance per stream. Not thread-safe. Samples are normalized ±1.
    """

    def __init__(self, rate=48000, low=45.0, high=250.0, gain=0.10):
        if not isinstance(rate, int) or not 8000 <= rate <= 96000:
            raise ValueError('rate phải là số nguyên trong khoảng 8000–96000 Hz')
        if not 10 <= low < high <= min(1000, rate / 4):
            raise ValueError('dải tần phải thỏa 10 ≤ low < high ≤ 1000 Hz')
        if not 0 < gain <= 0.5:
            raise ValueError('gain phải lớn hơn 0 và không vượt 0.5')
        try:
            root = Path(__file__).resolve().parent
            options = [root / f'libvelorign{suffix}' for suffix in EXTENSION_SUFFIXES]
            artifact = next((option for option in options if option.is_file()), options[0])
            self._lib = C.CDLL(str(artifact))
        except OSError as exc:
            raise RuntimeError('Không mở được lõi C. Hãy cài lại velorign bằng pip và GCC '
                               f'trên đúng kiến trúc. Chi tiết: {exc}') from exc
        self._lib.pj_abi.restype = C.c_uint
        self._lib.pj_state_size.restype = C.c_uint
        if self._lib.pj_abi() != 1 or self._lib.pj_state_size() != C.sizeof(_State):
            raise RuntimeError('ABI lõi C không khớp. Hãy build lại.')
        self._process = self._lib.pj_process
        self._process.argtypes = [C.POINTER(_State), C.POINTER(C.c_float), C.c_uint,
                                  C.c_float, C.c_float, C.c_float, C.c_uint]
        self._process.restype = None
        self._state = _State()
        self._params = (math.exp(-2 * math.pi * low / rate),
                        -math.expm1(-2 * math.pi * high / rate), gain, round(rate * 0.06))

    def process(self, samples):
        """Process an array('f') in place and return that same array."""
        if not isinstance(samples, array) or samples.typecode != 'f' or samples.itemsize != 4:
            raise TypeError("samples phải là array('f') 32-bit")
        n = len(samples)
        if n:
            if n > 2**32 - 1:
                raise ValueError('Khối PCM quá lớn')
            buf = (C.c_float * n).from_buffer(samples)
            self._process(C.byref(self._state), buf, n, *self._params)
        return samples
