"""Wired anti-noise experiments and offline recording cleanup."""
import argparse
from array import array
from contextlib import contextmanager
from importlib.metadata import version
import math
import os
from pathlib import Path
import sys
import tempfile
import wave

from . import __main__ as live, commands


def db(value):
    return round(20 * math.log10(value), 3) if value > 0 else None


@contextmanager
def wav_input(path):
    with wave.open(str(path), 'rb') as src:
        if (src.getsampwidth(), src.getcomptype()) != (2, 'NONE') or src.getnchannels() not in (1, 2):
            raise ValueError('Chỉ hỗ trợ WAV PCM16 mono/stereo.')
        if not 8000 <= src.getframerate() <= 96000 or not src.getnframes():
            raise ValueError('Cần WAV không rỗng, 8–96 kHz.')
        yield src


def blocks(src, limit=None):
    n = src.getnframes() if limit is None else min(limit, src.getnframes())
    channels = src.getnchannels()
    while n:
        count = min(n, 4096)
        raw = src.readframes(count)
        if len(raw) != count * channels * 2:
            raise ValueError('Tệp WAV thiếu dữ liệu.')
        pcm = array('h')
        pcm.frombytes(raw)
        if sys.byteorder != 'little':
            pcm.byteswap()
        yield pcm
        n -= count


class Biquad:
    def __init__(self, kind, hz, rate, q):
        w = 2 * math.pi * hz / rate
        c, a = math.cos(w), math.sin(w) / (2 * q)
        if kind == 'notch':
            b = (1, -2*c, 1)
        elif kind == 'lowpass':
            b = ((1-c)/2, 1-c, (1-c)/2)
        else:
            b = ((1+c)/2, -1-c, (1+c)/2)
        self.b0, self.b1, self.b2 = (v / (1+a) for v in b)
        self.a1, self.a2 = -2*c/(1+a), (1-a)/(1+a)
        self.s1 = self.s2 = 0.

    def step(self, x):
        y = self.b0*x + self.s1
        self.s1, self.s2 = self.b1*x - self.a1*y + self.s2, self.b2*x - self.a2*y
        return y


class Gate:
    def __init__(self, rate, threshold, floor):
        self.threshold, self.floor = threshold, floor
        self.attack, self.release = (math.exp(-1/(rate*t)) for t in (.005, .08))
        self.envelope = 0.
        self.gain = 1.

    def step(self, value, detector):
        peak = abs(detector)
        self.envelope = max(peak, self.envelope*self.release)
        target = 1. if self.envelope >= self.threshold else self.floor
        speed = self.attack if target > self.gain else self.release
        self.gain = target + speed*(self.gain-target)
        return value*self.gain


def denoise(argv):
    p = argparse.ArgumentParser(prog='velorign denoise', description='Lọc ù/rung và giảm nền ở khoảng nghỉ trong WAV.')
    p.add_argument('input', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--hum', type=int, choices=(50, 60), help='Lọc ù lưới điện')
    p.add_argument('--harmonics', type=int, choices=range(1, 6), default=1)
    p.add_argument('--highpass', type=int, choices=range(20, 201), metavar='20–200')
    p.add_argument('--gate-db', type=float, metavar='DBFS')
    p.add_argument('--reduction-db', type=float, default=18.)
    a = p.parse_args(argv)
    if not (a.hum or a.highpass or a.gate_db is not None):
        p.error('Chọn --hum, --highpass hoặc --gate-db.')
    if a.gate_db is not None and not -80 <= a.gate_db <= -15:
        p.error('--gate-db cần trong khoảng -80 đến -15 dBFS.')
    if not 0 <= a.reduction_db <= 48:
        p.error('--reduction-db cần trong khoảng 0–48.')
    if a.output.exists() or a.input.resolve() == a.output.resolve():
        raise ValueError('Tệp đích phải mới và khác tệp nguồn.')
    tmp = None
    try:
        with wav_input(a.input) as src, tempfile.NamedTemporaryFile(dir=a.output.parent, delete=False) as f:
            tmp = f.name
            rate, channels = src.getframerate(), src.getnchannels()
            specs = [('highpass', a.highpass, .707)] if a.highpass else []
            if a.hum:
                specs += [('notch', a.hum*i, 15.) for i in range(1, a.harmonics+1)]
            filters = [[Biquad(kind, hz, rate, q) for kind, hz, q in specs] for _ in range(channels)]
            gate = Gate(rate, 10**(a.gate_db/20), 10**(-a.reduction_db/20)) if a.gate_db is not None else None
            with wave.open(f, 'wb') as dst:
                dst.setparams(src.getparams())
                for pcm in blocks(src):
                    for frame in range(0, len(pcm), channels):
                        samples = [pcm[frame+c]/32768 for c in range(channels)]
                        for i, chain in enumerate(filters):
                            for stage in chain:
                                samples[i] = stage.step(samples[i])
                        if gate:
                            g = gate.step(1., max(map(abs, samples)))
                            samples = [v*g for v in samples]
                        for i, value in enumerate(samples):
                            pcm[frame+i] = max(-32768, min(32767, round(value*32768)))
                    if sys.byteorder != 'little':
                        pcm.byteswap()
                    dst.writeframesraw(pcm.tobytes())
        os.link(tmp, a.output)
    finally:
        if tmp is not None:
            os.unlink(tmp)
    print(a.output)
    return 0


def metrics(path, trim_seconds=0.):
    with wav_input(path) as src:
        ch, rate = src.getnchannels(), src.getframerate()
        if trim_seconds >= src.getnframes()/rate:
            raise ValueError('Khoảng bỏ qua dài hơn bản ghi.')
        skip = round(trim_seconds*rate)
        if skip >= src.getnframes():
            raise ValueError('Khoảng bỏ qua dài hơn bản ghi.')
        src.setpos(skip)
        frames = src.getnframes() - skip
        if skip:
            # blocks() uses a limit because the reader already advanced.
            stream = blocks(src, frames)
        else:
            stream = blocks(src)
        energy, band_energy, peak = ([0.]*ch for _ in range(3))
        clips = [0]*ch
        # Two cascaded 2nd-order sections: a consistent 40–250 Hz metric, not SPL.
        filters = [[Biquad('highpass', 40, rate, .707), Biquad('lowpass', 250, rate, .707)] for _ in range(ch)]
        for pcm in stream:
            for c in range(ch):
                hp, lp = filters[c]
                for value in pcm[c::ch]:
                    x = value/32768
                    energy[c] += x*x
                    z = lp.step(hp.step(x))
                    band_energy[c] += z*z
                    peak[c] = max(peak[c], abs(x))
                    clips[c] += value <= -32768 or value >= 32767
        return {'rate_hz': rate, 'seconds': frames/rate, 'channels': [
            {'rms_dbfs': db(math.sqrt(energy[c]/frames)), 'band_40_250_dbfs': db(math.sqrt(band_energy[c]/frames)),
             'peak_dbfs': db(peak[c]), 'clipped_samples': clips[c]} for c in range(ch)]}


def analyze(argv, compare=False):
    p = argparse.ArgumentParser(prog='velorign ' + ('anc-compare' if compare else 'wav-inspect'))
    p.add_argument('input', type=Path, help='Bản ghi ANC tắt' if compare else 'WAV PCM16')
    if compare:
        p.add_argument('on', type=Path, help='Bản ghi ANC bật')
    p.add_argument('--skip', type=float, default=0., help='Bỏ đoạn đầu, đơn vị giây')
    a = p.parse_args(argv)
    if not math.isfinite(a.skip) or a.skip < 0:
        p.error('--skip phải hữu hạn và >= 0.')
    off = metrics(a.input, a.skip)
    if not compare:
        commands.show(off)
        return 0
    on = metrics(a.on, a.skip)
    if off['rate_hz'] != on['rate_hz'] or len(off['channels']) != len(on['channels']):
        raise ValueError('Hai bản ghi phải cùng tần số lấy mẫu và số kênh.')
    keys = ('rms_dbfs', 'band_40_250_dbfs')
    delta = [{k: round(b[k]-a[k], 3) if a[k] is not None and b[k] is not None else None for k in keys}
             for a, b in zip(off['channels'], on['channels'])]
    warnings = []
    if abs(off['seconds']-on['seconds']) > .1:
        warnings.append('Thời lượng lệch quá 0,1 giây.')
    if any(c['clipped_samples'] for report in (off, on) for c in report['channels']):
        warnings.append('Có mẫu chạm biên PCM; phép đo có thể sai.')
    commands.show({'off': off, 'on': on, 'on_minus_off_db': delta, 'warnings': warnings,
                   'note': 'Âm là giảm mức ghi; chỉ so sánh khi cùng mic, gain, vị trí và tiếng nguồn ổn định.'})
    return 0


def hum_scan(argv):
    p = argparse.ArgumentParser(prog='velorign hum-scan', description='Ước lượng đỉnh 50/60 Hz từ 1–4 giây WAV.')
    p.add_argument('input', type=Path)
    a = p.parse_args(argv)
    with wav_input(a.input) as src:
        rate, ch = src.getframerate(), src.getnchannels()
        frames = min(src.getnframes(), rate*4)
        if frames < rate:
            raise ValueError('Cần ít nhất 1 giây âm nền ổn định.')
        scores = [[0.]*ch for _ in range(2)]
        for i, hz in enumerate((50, 60)):
            src.rewind()
            coeff = 2*math.cos(2*math.pi*hz/rate)
            s1, s2 = [0.]*ch, [0.]*ch
            n = 0
            for pcm in blocks(src, frames):
                for j in range(0, len(pcm), ch):
                    win = .5-.5*math.cos(2*math.pi*n/(frames-1))
                    for c in range(ch):
                        s1[c], s2[c] = win*pcm[j+c]/32768 + coeff*s1[c]-s2[c], s1[c]
                    n += 1
            scores[i] = [4*math.sqrt(max(0, x*x+y*y-coeff*x*y))/frames for x,y in zip(s1,s2)]
    a50, a60 = map(max, scores)
    winner = (50 if a50 > a60 else 60) if max(a50,a60) > max(.001, 2*min(a50,a60)) else None
    commands.show({'50_hz_peak_dbfs': [db(v) for v in scores[0]], '60_hz_peak_dbfs': [db(v) for v in scores[1]],
                   'suggested_hum_hz': winner, 'seconds': frames/rate})
    return 0


def pulse_delay(argv):
    p = argparse.ArgumentParser(prog='velorign pulse-delay', description='Đo độ lệch hai kênh từ một xung thử trong WAV stereo.')
    p.add_argument('input', type=Path)
    p.add_argument('--threshold-db', type=float, default=-30.)
    a = p.parse_args(argv)
    if not -80 <= a.threshold_db <= -3:
        p.error('--threshold-db cần trong khoảng -80 đến -3.')
    hit, threshold = [None, None], 32768*10**(a.threshold_db/20)
    with wav_input(a.input) as src:
        rate = src.getframerate()
        if src.getnchannels() != 2:
            raise ValueError('Cần WAV stereo: trái = tham chiếu, phải = mic đo.')
        frame = 0
        for pcm in blocks(src, rate*5):
            for i in range(0, len(pcm), 2):
                for c in (0, 1):
                    if hit[c] is None and abs(pcm[i+c]) >= threshold:
                        hit[c] = frame
                frame += 1
            if None not in hit:
                break
    if None in hit:
        raise ValueError('Không tìm thấy xung trên cả hai kênh trong 5 giây đầu.')
    commands.show({'left_frame': hit[0], 'right_frame': hit[1],
                   'right_minus_left_ms': round(1000*(hit[1]-hit[0])/rate, 3),
                   'method': 'first threshold crossing; not a hardware latency measurement without a reference channel'})
    return 0


def anc(argv):
    p = argparse.ArgumentParser(prog='velorign anc', description='Thử A/B đảo cực dải trầm với loa có dây; chưa phải ANC thích nghi.')
    p.add_argument('--source', required=True)
    p.add_argument('--sink', required=True)
    p.add_argument('--wired', action='store_true', help='Xác nhận đã chọn loa có dây trên thiết bị')
    p.add_argument('--check', action='store_true', help='Kiểm tra cấu hình, không mở mic hoặc phát')
    p.add_argument('--gain', type=float, default=.01)
    p.add_argument('--rounds', type=int, choices=range(1, 5), default=2)
    p.add_argument('--phase-seconds', type=float, default=2.)
    p.add_argument('--low', type=float, default=45.)
    p.add_argument('--high', type=float, default=125.)
    p.add_argument('--buffer-ms', type=int, choices=range(10, 51), metavar='10–50', default=15)
    a = p.parse_args(argv)
    if not a.wired:
        p.error('Cần --wired sau khi chọn loa có dây và ngắt Bluetooth.')
    if not (0 < a.gain <= .03 and 1 <= a.phase_seconds <= 5 and 20 <= a.low < a.high <= 300):
        p.error('Cần gain 0–0.03 (không gồm 0), pha 1–5 giây, dải 20–300 Hz.')
    sink = live.output_device(a.sink, live.device_names('sinks'))
    if commands.is_bluetooth(sink) or any(x in sink.lower() for x in ('bluetooth', 'a2dp', 'bluez')):
        raise ValueError('ANC thử nghiệm chỉ hỗ trợ đường có dây, không dùng Bluetooth.')
    source = live.input_device(a.source, live.device_names('sources'))
    if a.check:
        commands.show({'source': source, 'sink': sink, 'wired_confirmed_by_user': True,
                       'physical_route_verified': False, 'buffer_request_ms': a.buffer_ms})
        return 0
    print('Thử A/B, không bảo đảm giảm ồn. Để loa xa mic, bắt đầu âm lượng thấp, Ctrl+C nếu nghe hú.', file=sys.stderr, flush=True)
    return live.main(['--ab', '--source', source, '--sink', sink, '--seconds', str(a.rounds*2*a.phase_seconds),
                      '--phase-seconds', str(a.phase_seconds), '--gain', str(a.gain), '--low', str(a.low),
                      '--high', str(a.high), '--buffer-ms', str(a.buffer_ms)])


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    features = {'anc': anc, 'anc-compare': lambda a: analyze(a, True), 'wav-inspect': analyze,
                'hum-scan': hum_scan, 'pulse-delay': pulse_delay, 'denoise': denoise}
    try:
        if args and args[0] in features:
            return features[args[0]](args[1:])
        if not args or args in (['--help'], ['-h']):
            print('Velorign ' + version('velorign') + ': ' + ' | '.join(features), flush=True)
            print('Lệnh khác: doctor-json | bluetooth | wav --stats')
            return commands.cli.main(args)
        return commands.main(args)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, EOFError, wave.Error, live.sp.SubprocessError) as exc:
        print(f'Lỗi: {exc}', file=sys.stderr)
        return 1
