#!/usr/bin/env python3
"""Robi dźwięki programu (eterion/wav/). Wszystkie są liczone tutaj, nie ma cudzych nagrań."""
import math
import os
import struct
import wave

RATE = 22050
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'eterion', 'wav')


def tone(hz, seconds, volume=0.5, decay=0.0, to=None, overtone=0.0):
    """Ton z miękkim początkiem i końcem. to: płynne przejście do drugiej częstotliwości."""
    count = int(RATE * seconds)
    edge = int(RATE * 0.004)
    out, phase = [], 0.0
    for n in range(count):
        t = n / RATE
        phase += 2 * math.pi * (hz + ((to or hz) - hz) * n / count) / RATE
        value = math.sin(phase) + overtone * math.sin(2 * phase)
        soft = min(1.0, n / edge, (count - n) / edge)
        out.append(volume * soft * math.exp(-decay * t) * value / (1 + overtone))
    return out


def quiet(seconds):
    return [0.0] * int(RATE * seconds)


# komunikatorowe: miękkie, z wybrzmieniem
SOUNDS = {
    'wiadomosc': (tone(784, 0.09, 0.6, 8, overtone=0.3) + tone(1047, 0.09, 0.6, 8, overtone=0.3) +
                  tone(1568, 0.35, 0.6, 9, overtone=0.3)),
    'biuletyn': tone(988, 0.08, 0.55, 8, overtone=0.3) + tone(1319, 0.22, 0.55, 9, overtone=0.3),
    'pakiet': tone(1400, 0.018, 0.35, 120),
    'nadawanie': tone(520, 0.11, 0.45, 6, to=1040),
}


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, samples in SOUNDS.items():
        with wave.open(os.path.join(OUT, name + '.wav'), 'wb') as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes(b''.join(struct.pack('<h', int(s * 32000)) for s in samples + quiet(0.02)))


if __name__ == '__main__':
    main()
