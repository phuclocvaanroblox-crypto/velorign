"""Extended Velorign command line: diagnostics, Bluetooth, and WAV tools."""
import argparse
from array import array
from contextlib import ExitStack
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
import wave

from . import PhaseInverter, cli
from . import __main__ as live
from .measurement import MicLevels


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def is_bluetooth(name):
    return bool(name and name.startswith(('bluez_sink.', 'bluez_output.')))


def diagnostics(argv):
    p = argparse.ArgumentParser(prog='velorign doctor-json')
    p.add_argument('--source')
    p.add_argument('--sink')
    a = p.parse_args(argv)
    report = {'version': version('velorign'), 'platform': sys.platform, 'arch': platform.machine(),
              'tools': {name: bool(shutil.which(name)) for name in ('pactl', 'pacat')},
              'dsp_ok': False, 'pulse_ok': False, 'source_ok': False, 'sink_ok': False,
              'errors': [], 'capture_tested': False, 'playback_tested': False}
    try:
        PhaseInverter()
        report['dsp_ok'] = True
    except (OSError, RuntimeError) as exc:
        report['errors'].append(str(exc))
    try:
        live.pactl('info')
        report['pulse_ok'] = True
    except (OSError, live.sp.SubprocessError) as exc:
        report['errors'].append(f'PulseAudio: {exc}')
    if report['pulse_ok']:
        for kind, check in [('source', live.input_device), ('sink', live.output_device)]:
            try:
                names = live.device_names(kind + 's')
                name = getattr(a, kind) or live.pactl('get-default-' + kind)
                report[kind + 's'] = names
                report[kind] = name
                check(name, names)
                report[kind + '_ok'] = True
            except (OSError, RuntimeError, live.sp.SubprocessError) as exc:
                report['errors'].append(f'{kind}: {exc}')
    report['ok'] = all(report[key] for key in ('dsp_ok', 'pulse_ok', 'source_ok', 'sink_ok')) and all(report['tools'].values())
    show(report)
    return 0 if report['ok'] else 1


def config_path():
    root = os.environ.get('XDG_CONFIG_HOME')
    return (Path(root) if root and Path(root).is_absolute() else Path.home() / '.config') / 'velorign' / 'bluetooth.json'


def profile(a):
    keys = ('source', 'sink', 'preset', 'gain', 'seconds')
    path = config_path()
    try:
        saved = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        saved = {}
    if not isinstance(saved, dict) or any(key not in keys for key in saved):
        raise ValueError('Cấu hình Bluetooth không hợp lệ.')
    result = dict(source=None, sink=None, preset='fan', gain=.02, seconds=5.)
    result.update(saved)
    result.update({k: getattr(a, k) for k in keys if getattr(a, k) is not None})
    for k in ('source', 'sink'):
        if result[k] is not None and (not isinstance(result[k], str) or not result[k]):
            raise ValueError(f'{k} không hợp lệ.')
    if not isinstance(result['preset'], str) or result['preset'] not in cli.PRESETS:
        raise ValueError('Preset không hợp lệ.')
    for k, low, high in [('gain', .0, .05), ('seconds', .5, 60.)]:
        val = result[k]
        if type(val) not in (int, float) or not low <= val <= high or (k == 'gain' and not val):
            raise ValueError(f'{k} phải trong khoảng {low}–{high} (gain phải > 0).')
    return result


def save_profile(settings):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf-8', delete=False) as out:
            tmp = out.name
            json.dump(settings, out, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            os.unlink(tmp)
    print(path)


def select_sink(explicit, android_media):
    sinks = live.device_names('sinks')
    names = [name for name in sinks if is_bluetooth(name)]
    if explicit:
        sink = live.output_device(explicit, sinks)
    elif len(names) == 1:
        sink = names[0]
    elif len(names) > 1:
        raise ValueError('Có nhiều đầu ra Bluetooth; chọn bằng --sink.')
    elif android_media:
        sink = live.output_device(live.pactl('get-default-sink'), sinks)
    else:
        raise ValueError('Không thấy đầu ra Bluetooth. Trên Android hãy chọn loa rồi dùng --android-media.')
    if not is_bluetooth(sink) and not android_media:
        raise ValueError('Đầu ra không phải BlueZ; chỉ dùng --android-media sau khi đã chọn loa Bluetooth.')
    return sink


def test_tone(sink):
    rate, frames, edge = 48000, 24000, 480
    pcm = array('h', (round(320 * min(1, i / edge, (frames - 1 - i) / edge)
                            * math.sin(2 * math.pi * 440 * i / rate)) for i in range(frames)))
    if sys.byteorder != 'little':
        pcm.byteswap()
    live.sp.run(['pacat', '--playback', '--raw', '--format=s16le', '--channels=1',
                 f'--rate={rate}', f'--device={sink}'], input=pcm.tobytes(), check=True, timeout=8)


def bluetooth(argv):
    p = argparse.ArgumentParser(prog='velorign bluetooth')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--save', action='store_true', help='Lưu cấu hình, không phát')
    mode.add_argument('--check', action='store_true', help='Báo cáo đầu ra JSON, không phát')
    mode.add_argument('--test-tone', action='store_true', help='Phát âm thử 0,5 giây, không mở mic')
    p.add_argument('--source')
    p.add_argument('--sink')
    p.add_argument('--preset', choices=cli.PRESETS)
    p.add_argument('--seconds', type=float)
    p.add_argument('--gain', type=float)
    p.add_argument('--android-media', action='store_true', help='Xác nhận đã chọn loa Bluetooth trên Android cho lần chạy này')
    a = p.parse_args(argv)
    settings = profile(a)
    if a.save:
        save_profile(settings)
        return 0
    sink = select_sink(settings['sink'], a.android_media)
    if a.check:
        show({'sink': sink, 'route': 'bluez' if is_bluetooth(sink) else 'android-media',
              'playback_tested': False})
        return 0
    if not is_bluetooth(sink):
        print('Android có thể đổi đầu ra khi loa ngắt. Dừng ngay nếu loa ngắt hoặc nghe hú.', file=sys.stderr, flush=True)
    if a.test_tone:
        print('Phát âm thử nhỏ. Kiểm tra âm có ra đúng loa không.', file=sys.stderr, flush=True)
        test_tone(sink)
        return 0
    print('Giữ âm lượng thấp. Bluetooth có độ trễ; đây không phải chế độ khử ồn.', file=sys.stderr, flush=True)
    lo, hi, _ = cli.PRESETS[settings['preset']]
    cmd = ['--live', '--sink', sink, '--seconds', str(settings['seconds']), '--gain', str(settings['gain']),
           '--low', str(lo), '--high', str(hi), '--block-ms', '10', '--buffer-ms', '60']
    if settings['source']:
        cmd += ['--source', settings['source']]
    return live.main(cmd)


def wav(argv):
    p = argparse.ArgumentParser(prog='velorign wav', description='Xử lý WAV PCM16 mono hoặc stereo.')
    p.add_argument('input', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--preset', choices=cli.PRESETS)
    p.add_argument('--low', type=float)
    p.add_argument('--high', type=float)
    p.add_argument('--gain', type=float)
    p.add_argument('--stats', action='store_true', help='Xuất JSON thống kê RMS và peak trước/sau')
    a = p.parse_args(argv)
    if a.input.resolve() == a.output.resolve() or a.output.exists():
        raise ValueError('Tệp đích phải mới và khác tệp nguồn.')
    defaults = cli.PRESETS.get(a.preset, (45, 250, .10))
    params = [d if v is None else v for d, v in zip(defaults, (a.low, a.high, a.gain))]
    tmp = None
    try:
        with ExitStack() as stack:
            inp = stack.enter_context(wave.open(str(a.input), 'rb'))
            channels, rate = inp.getnchannels(), inp.getframerate()
            if channels not in (1, 2) or (inp.getsampwidth(), inp.getcomptype()) != (2, 'NONE'):
                raise ValueError('Chỉ hỗ trợ WAV PCM 16-bit mono hoặc stereo.')
            dsp = [PhaseInverter(rate, *params) for _ in range(channels)]
            before, after = [[MicLevels() for _ in dsp] for _ in range(2)]
            f = stack.enter_context(tempfile.NamedTemporaryFile(dir=a.output.parent, delete=False))
            tmp = f.name
            out = stack.enter_context(wave.open(f, 'wb'))
            out.setparams((channels, 2, rate, 0, 'NONE', 'not compressed'))
            frames = 0
            while raw := inp.readframes(4096):
                if len(raw) % (channels * 2):
                    raise ValueError('Khung WAV không đầy đủ.')
                pcm = array('h')
                pcm.frombytes(raw)
                if sys.byteorder != 'little':
                    pcm.byteswap()
                frames += len(pcm) // channels
                for i, proc in enumerate(dsp):
                    samples = array('f', (v / 32768 for v in pcm[i::channels]))
                    if a.stats:
                        before[i].add(samples)
                    proc.process(samples)
                    encoded = array('h', (round(v * 32767) for v in samples))
                    if a.stats:
                        after[i].add([v / 32768 for v in encoded])
                    pcm[i::channels] = encoded
                if sys.byteorder != 'little':
                    pcm.byteswap()
                out.writeframesraw(pcm.tobytes())
            if frames != inp.getnframes():
                raise ValueError('WAV bị thiếu dữ liệu PCM.')
        os.link(tmp, a.output)
    finally:
        if tmp is not None:
            os.unlink(tmp)
    if a.stats:
        def levels(x):
            return {'rms': math.sqrt(x.energy / x.valid) if x.valid else 0., 'peak': x.peak}
        show({'output': str(a.output), 'rate_hz': rate, 'frames': frames, 'duration_seconds': frames / rate,
              'channels': [{'input': levels(b), 'output': levels(c)} for b, c in zip(before, after)]})
    else:
        print(a.output)
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    commands = {'wav': wav, 'bluetooth': bluetooth, 'doctor-json': diagnostics}
    try:
        if args and args[0] in commands:
            return commands[args[0]](args[1:])
        if not args or args == ['--help'] or args == ['-h']:
            print('Velorign 0.3.0: bluetooth | doctor-json | wav --stats (mono/stereo)')
        return cli.main(args)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, EOFError, wave.Error, live.sp.SubprocessError) as exc:
        print(f'Lỗi: {exc}', file=sys.stderr)
        return 1
