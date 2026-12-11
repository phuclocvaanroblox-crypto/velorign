"""Digital mic levels and sample-accurate A/B playback switching."""
import math


class MicLevels:
    def __init__(self):
        self.frames = self.valid = 0
        self.energy = self.peak = 0.0

    def add(self, samples):
        self.frames += len(samples)
        for value in samples:
            if not math.isfinite(value):
                continue
            self.valid += 1
            self.energy += value * value
            self.peak = max(self.peak, abs(value))

    def summary(self):
        rms = math.sqrt(self.energy / self.valid) if self.valid else 0.0
        db = f'{20 * math.log10(rms):.1f}' if rms else '-inf'
        return f'RMS={rms:.6f} | peak={self.peak:.6f} | RMS {db} dBFS | mẫu={self.frames}'


class ABGate:
    """A is silent; B sends the processed signal with soft transitions."""
    def __init__(self, phase_frames, total_frames, fade_frames):
        self.phase_frames = phase_frames
        self.total_frames = total_frames
        self.fade = max(1, min(fade_frames, phase_frames // 2))

    def phase(self, frame):
        return 'B' if (frame // self.phase_frames) % 2 else 'A'

    def apply(self, samples, start):
        for i, value in enumerate(samples):
            frame = start + i
            if frame >= self.total_frames or self.phase(frame) == 'A':
                samples[i] = 0.0
            else:
                pos = frame % self.phase_frames
                edge = min(pos, self.phase_frames - pos - 1, self.total_frames - frame - 1)
                if edge < self.fade:
                    samples[i] = value * edge / self.fade
