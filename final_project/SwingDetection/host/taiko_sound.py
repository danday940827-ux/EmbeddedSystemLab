"""Synthesized Taiko sounds as mono 16-bit 44100 Hz audio, stdlib only."""
import array
import io
import math
import random
import wave

RATE = 44100
PEAK = 32767


def _pcm(duration_s, sample):
    return array.array('h', (
        max(-PEAK, min(PEAK, round(sample(i / RATE) * PEAK)))
        for i in range(round(duration_s * RATE))
    ))


def don_pcm() -> bytes:
    noise = random.Random(1)

    def sample(t):
        phase = 2 * math.pi * (60 * t + 60 * 0.03 * (1 - math.exp(-t / 0.03)))
        body = math.sin(phase) + 0.35 * math.sin(2 * phase)
        attack = 0.25 * noise.uniform(-1, 1) * math.exp(-t / 0.004)
        return 0.75 * (1 - math.exp(-t / 0.002)) * math.exp(-t / 0.03) * body + attack

    return _pcm(0.12, sample).tobytes()


def ka_pcm() -> bytes:
    noise = random.Random(2)

    def sample(t):
        tone = math.sin(2 * math.pi * 2000 * t)
        return 0.8 * (1 - math.exp(-t / 0.0005)) * math.exp(-t / 0.012) * (0.55 * noise.uniform(-1, 1) + 0.45 * tone)

    return _pcm(0.06, sample).tobytes()


def _click(freq, gain):
    return _pcm(0.03, lambda t: gain * math.exp(-t / 0.006) * math.sin(2 * math.pi * freq * t))


def metronome_wav(bpm: float, first_measure_ms: float, end_ms: float) -> bytes:
    beat_ms = 60000 / bpm
    out = array.array('h', bytes(2 * round(end_ms * RATE / 1000)))
    clicks = {True: _click(1600, 0.6), False: _click(1000, 0.35)}
    k = math.ceil(round(-first_measure_ms / beat_ms, 6))
    while (t := first_measure_ms + k * beat_ms) < end_ms:
        start = max(0, round(t * RATE / 1000))
        click = clicks[k % 4 == 0][:len(out) - start]
        out[start:start + len(click)] = click
        k += 1
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(out.tobytes())
    return buffer.getvalue()
