"""Extra command-line tools for Velorign."""
import argparse
from array import array
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import wave

from . import PhaseInverter
from . import __main__ as live

PRESETS = {
    'hum': (45, 125, .05),
    'fan': (50, 250, .05),
    'bass': (35, 350, .05),
}


def offline(source, destination, low, high, gain):
    """Write an inverted mono PCM16 WAV without touching the audio devices."""
    if source.resolve() == destination.resolve() or destination.exists():
        raise ValueError('Tệp đích phải mới và khác tệp nguồn.')
    tmp = None
    try:
        with wave.open(str(source), 'rb') as inp:
            if (inp.getnchannels(), inp.getsampwidth(), inp.getcomptype()) != (1, 2, 'NONE'):
                raise ValueError('Chỉ hỗ trợ WAV PCM 16-bit mono.')
            rate = inp.getframerate()
            dsp = PhaseInverter(rate, low, high, gain)
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as file:
                tmp = file.name
                with wave.open(file, 'wb') as out:
                    out.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
                    while raw := inp.readframes(4096):
                        pcm = array('h')
                        pcm.frombytes(raw)
                        if sys.byteorder != 'little':
                            pcm.byteswap()
                        result = dsp.process(array('f', (v / 32768 for v in pcm)))
                        encoded = array('h', (round(v * 32767) for v in result))
                        if sys.byteorder != 'little':
                            encoded.byteswap()
                        out.writeframesraw(encoded.tobytes())
        os.link(tmp, destination)  # Atomic and never overwrites an existing file.
    finally:
        if tmp is not None:
            os.unlink(tmp)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    names = {'devices-json', 'benchmark', 'wav'}
    if argv and argv[0] in names:
        p = argparse.ArgumentParser(prog='velorign ' + argv[0])
        if argv[0] == 'benchmark':
            p.add_argument('--blocks', type=int, default=1000)
        elif argv[0] == 'wav':
            p.add_argument('input', type=Path)
            p.add_argument('output', type=Path)
            p.add_argument('--preset', choices=PRESETS)
            p.add_argument('--low', type=float)
            p.add_argument('--high', type=float)
            p.add_argument('--gain', type=float)
        args = p.parse_args(argv[1:])
        try:
            if argv[0] == 'devices-json':
                print(json.dumps({kind: live.device_names(kind) for kind in ('sources', 'sinks')}, ensure_ascii=False))
            elif argv[0] == 'benchmark':
                if not 1 <= args.blocks <= 100000:
                    p.error('--blocks phải trong khoảng 1–100000')
                block = array('f', [.1, -.1] * 120)
                dsp = PhaseInverter()
                start = time.perf_counter()
                for _ in range(args.blocks):
                    dsp.process(block[:])
                elapsed = time.perf_counter() - start
                print(f'{args.blocks} khối × 240 mẫu | {1000 * elapsed / args.blocks:.4f} ms/khối (không đo độ trễ mic/loa)')
            else:
                defaults = PRESETS.get(args.preset, (45, 250, .10))
                params = [v if v is not None else d for v, d in zip((args.low, args.high, args.gain), defaults)]
                offline(args.input, args.output, *params)
                print(args.output)
        except (OSError, ValueError, RuntimeError, wave.Error, EOFError, live.sp.SubprocessError) as exc:
            print(f'Lỗi: {exc}', file=sys.stderr)
            return 1
        return 0
    if argv == ['--version']:
        print('velorign ' + version('velorign'))
        return 0
    if not argv or any(arg in ('-h', '--help') for arg in argv):
        print('Lệnh bổ sung: --version | devices-json | benchmark | wav INPUT OUTPUT\n'
              'Preset chơi trực tiếp: --preset hum|fan|bass (dùng cùng --live hoặc --ab).\n')
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--preset', choices=PRESETS)
    opts, rest = p.parse_known_args(argv)
    if opts.preset:
        if not any(arg in ('--live', '--ab') for arg in rest):
            p.error('--preset cần --live hoặc --ab')
        defaults = [item for key, val in zip(('--low', '--high', '--gain'), PRESETS[opts.preset]) for item in (key, str(val))]
        rest = defaults + rest  # Values explicitly supplied by the user win.
    return live.main(rest)
