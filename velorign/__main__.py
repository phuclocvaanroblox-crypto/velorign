import argparse
from array import array
from contextlib import ExitStack
import platform
import shutil
import struct
import os
import selectors
import subprocess as sp
import sys
import time

from . import PhaseInverter
from .measurement import ABGate, MicLevels


def pactl(*args):
    return sp.check_output(['pactl', *args], text=True, timeout=5).strip()


def open_pipe(stack, cmd, **kwargs):
    child = sp.Popen(cmd, bufsize=0, **kwargs)

    def stop():
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=0.4)
            except sp.TimeoutExpired:
                child.kill()
                child.wait()
        for stream in (child.stdin, child.stdout):
            if stream is not None:
                stream.close()

    stack.callback(stop)
    return child


def transfer(sel, fd, event, payload, count, deadline):
    """Bounded I/O; keep a stalled capture or playback from hanging the CLI."""
    sel.register(fd, event)
    try:
        while count:
            left = deadline - time.monotonic()
            if left <= 0 or not sel.select(left):
                side = 'thu mic' if event == selectors.EVENT_READ else 'phát loa'
                raise TimeoutError(f'Luồng {side} không phản hồi đúng hạn.')
            try:
                if event == selectors.EVENT_READ:
                    data = os.read(fd, count)
                    if not data:
                        raise RuntimeError('Mic đã đóng luồng PCM.')
                    payload.extend(data)
                    count -= len(data)
                else:
                    wrote = os.write(fd, payload)
                    payload = payload[wrote:]
                    count -= wrote
            except BlockingIOError:
                continue
    finally:
        sel.unregister(fd)


def device_names(kind):
    rows = pactl('list', 'short', kind).splitlines()
    parts = (row.split('\t') for row in rows)
    return [fields[1] for fields in parts if len(fields) > 1]


def input_device(name, names):
    if not name or name not in names or name.endswith('.monitor'):
        raise RuntimeError('Chọn nguồn mic thật bằng --source; không dùng nguồn .monitor. '
                           'Xem velorign --devices.')
    return name


def output_device(name, names):
    if not name or name not in names or name == 'auto_null':
        raise RuntimeError('Không có đầu ra thật; xem --devices và chỉ định --sink.')
    return name


def doctor(args):
    print(f'Hệ thống: {sys.platform} | CPU: {platform.machine()} | Python: {struct.calcsize("P") * 8}-bit')
    ok = True
    try:
        PhaseInverter()
        print('Lõi GCC: OK')
    except (OSError, RuntimeError) as exc:
        ok = False
        print(f'Lõi GCC: lỗi — {exc}')
    missing = [tool for tool in ('pactl', 'pacat') if not shutil.which(tool)]
    if missing:
        print(f'Thiếu {", ".join(missing)}. Trên Termux: pkg install pulseaudio')
        return 1
    try:
        pactl('info')
    except (OSError, sp.SubprocessError):
        print('Không kết nối được PulseAudio. Trên Termux thử: pulseaudio --start')
        return 1
    print('PulseAudio: đã kết nối')
    try:
        sink = output_device(args.sink or pactl('get-default-sink'), device_names('sinks'))
        print(f'Đầu ra: {sink} (chỉ kiểm tra cấu hình, không phát thử)')
    except (OSError, RuntimeError, sp.SubprocessError) as exc:
        ok = False
        print(f'Đầu ra: lỗi — {exc}')
    try:
        source = input_device(args.source or pactl('get-default-source'), device_names('sources'))
        result = audio(argparse.Namespace(**{**vars(args), 'probe': True, 'source': source,
                                             'seconds': 1.0}))
        print('Mic: đã đọc PCM.' if result and result.peak >= 0.0005 else
              'Mic: đã đọc PCM nhưng mức rất thấp; chưa xác nhận mic bắt được tiếng.')
        ok = ok and bool(result and result.peak >= 0.0005)
    except (OSError, RuntimeError, sp.SubprocessError) as exc:
        ok = False
        print(f'Mic: lỗi — {exc} Kiểm tra quyền mic của Termux:API và module-sles-source.')
    return 0 if ok else 1


def audio(args):
    measure = args.probe or args.meter
    proc = None if measure else PhaseInverter(args.rate, args.low, args.high, args.gain)
    source = input_device(args.source or pactl('get-default-source'), device_names('sources'))
    sink = None if measure else output_device(args.sink or pactl('get-default-sink'), device_names('sinks'))
    total_frames = round(args.rate * args.seconds)
    gate = ABGate(round(args.rate * args.phase_seconds), total_frames, round(args.rate * .03)) if args.ab else None
    meter_frames = max(1, round(args.rate * args.interval))
    common = ['pacat', '--raw', '--format=float32le', '--channels=1',
              f'--rate={args.rate}', f'--latency-msec={args.buffer_ms}']
    with ExitStack() as stack, selectors.DefaultSelector() as sel:
        rec = open_pipe(stack, [*common, '--record', f'--device={source}',
                                '--stream-name=Velorign mic'], stdout=sp.PIPE)
        mic = rec.stdout.fileno()
        os.set_blocking(mic, False)
        speaker = None
        if not measure:
            play = open_pipe(stack, [*common, '--playback', f'--device={sink}',
                                     f'--process-time-msec={args.block_ms}',
                                     '--stream-name=Velorign experiment'], stdin=sp.PIPE)
            speaker = play.stdin.fileno()
            os.set_blocking(speaker, False)
        print(f'Mic: {source} | Đầu ra: {sink or "tắt (chỉ đo mic)"}', flush=True)
        frames = args.rate * args.block_ms // 1000
        meter, session = MicLevels(), MicLevels()
        count, position = 0, 0
        wall_end = time.monotonic() + args.seconds + 5
        while count < total_frames:
            chunk = min(frames, total_frames - count)
            if args.meter:
                chunk = min(chunk, meter_frames - meter.frames)
            if gate:
                if count % gate.phase_frames == 0:
                    phase = gate.phase(count)
                    print(f'{count / args.rate:.2f}s | {phase}: ' +
                          ('tắt tín hiệu đảo cực' if phase == 'A' else 'bật tín hiệu đảo cực'), flush=True)
                chunk = min(chunk, gate.phase_frames - count % gate.phase_frames)
            raw = bytearray()
            transfer(sel, mic, selectors.EVENT_READ, raw, chunk * 4,
                     min(wall_end, time.monotonic() + (3.0 if not count else 1.0)))
            samples = array('f')
            samples.frombytes(raw)
            if sys.byteorder != 'little':
                samples.byteswap()
            if measure:
                session.add(samples)
                if args.meter:
                    meter.add(samples)
                    if meter.frames == meter_frames or count + chunk == total_frames:
                        position += meter.frames
                        print(f'{position / args.rate:.2f}s | {meter.summary()}', flush=True)
                        meter = MicLevels()
            else:
                proc.process(samples)
                if gate:
                    gate.apply(samples, count)
                if sys.byteorder != 'little':
                    samples.byteswap()
                pcm = memoryview(samples).cast('B')
                transfer(sel, speaker, selectors.EVENT_WRITE, pcm, len(pcm),
                         min(wall_end, time.monotonic() + 0.5))
            count += chunk
        if measure:
            print(f'Đã đọc {session.frames} mẫu | {session.summary()}', flush=True)
            if session.peak < 0.0005:
                print('Tín hiệu rất thấp: thử nói gần mic và kiểm tra quyền / nút tắt mic.')
            return session
    return None


def main(argv=None):
    p = argparse.ArgumentParser(description='Velorign: thử nghiệm mic → đảo cực → loa.')
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--doctor', action='store_true', help='Chẩn đoán lõi GCC, PulseAudio, đầu ra và thử đọc mic 1 giây')
    mode.add_argument('--meter', action='store_true', help='Hiện RMS và peak theo từng khoảng, không phát loa')
    mode.add_argument('--ab', action='store_true', help='Luân phiên A: tắt / B: bật tín hiệu đảo cực')
    mode.add_argument('--devices', action='store_true', help='Liệt kê nguồn và đầu ra PulseAudio')
    mode.add_argument('--probe', action='store_true', help='Đo mức mic, không phát ra loa')
    mode.add_argument('--live', action='store_true', help='Phát tín hiệu đảo cực (thử ở âm lượng thấp)')
    p.add_argument('--source', help='Tên nguồn mic từ --devices')
    p.add_argument('--sink', help='Tên đầu ra từ --devices; Android quyết định jack/Bluetooth')
    p.add_argument('--seconds', type=float, default=5.0)
    p.add_argument('--interval', type=float, default=1.0, help='Khoảng báo số đo của --meter (giây)')
    p.add_argument('--phase-seconds', type=float, default=2.0, help='Thời lượng một pha A hoặc B (giây)')
    p.add_argument('--rate', type=int, default=48000)
    p.add_argument('--low', type=float, default=45.0)
    p.add_argument('--high', type=float, default=250.0)
    p.add_argument('--gain', type=float, default=0.10)
    p.add_argument('--block-ms', type=int, default=5)
    p.add_argument('--buffer-ms', type=int, default=15, help='Buffer yêu cầu, không phải độ trễ thực đo')
    a = p.parse_args(argv)
    if not (0.5 <= a.seconds <= 60 and 8000 <= a.rate <= 96000
            and 2 <= a.block_ms <= 30 and a.block_ms <= a.buffer_ms <= 200):
        p.error('Cần 0.5–60 giây, 8000–96000 Hz, block 2–30 ms, block ≤ buffer ≤ 200 ms.')
    if not .1 <= a.interval <= 10 or not .25 <= a.phase_seconds <= 20:
        p.error('Cần --interval 0.1–10 giây và --phase-seconds 0.25–20 giây.')
    if a.ab and a.seconds < 2 * a.phase_seconds:
        p.error('--ab cần --seconds đủ cho ít nhất một cặp A/B (2 × --phase-seconds).')
    try:
        if a.doctor:
            return doctor(a)
        if a.devices:
            print('NGUỒN THU:'); print(pactl('list', 'short', 'sources'))
            print('ĐẦU RA:'); print(pactl('list', 'short', 'sinks'))
        else:
            audio(a)
    except KeyboardInterrupt:
        print('\nĐã dừng.')
        return 130
    except (OSError, RuntimeError, ValueError, sp.SubprocessError) as exc:
        print(f'Lỗi: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
