#!/usr/bin/env python3
"""Robi dźwięki programu (eterion/wav/). Wszystkie są liczone tutaj, nie ma cudzych nagrań."""
import math
import os
import random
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


def noise(seconds, volume):
    random.seed(1)
    count = int(RATE * seconds)
    return [volume * (random.random() * 2 - 1) * (1 - n / count) for n in range(count)]


def echo(samples, delay, volume):
    """Dokłada jedno słabsze odbicie po delay sekundach."""
    shift = int(RATE * delay)
    out = samples + [0.0] * shift
    for n, value in enumerate(samples):
        out[n + shift] += volume * value
    return out


def quiet(seconds):
    return [0.0] * int(RATE * seconds)


SOUNDS = {
    # komunikatorowe: miękkie, z wybrzmieniem
    'zwykly': {
        'wiadomosc': (tone(784, 0.09, 0.6, 8, overtone=0.3) + tone(1047, 0.09, 0.6, 8, overtone=0.3) +
                      tone(1568, 0.35, 0.6, 9, overtone=0.3)),
        'pakiet': tone(1400, 0.018, 0.35, 120),
        'nadawanie': tone(520, 0.11, 0.45, 6, to=1040),
    },
    # radiostacja: suche, krótkie tony i szum blokady
    'wojskowy': {
        # sonar: dwa miękkie sygnały z echem, drugi wyżej
        'wiadomosc': echo(tone(880, 0.3, 0.55, 11, overtone=0.15) + tone(1175, 0.55, 0.55, 8, overtone=0.15), 0.19, 0.22),
        'pakiet': noise(0.008, 0.35) + tone(2400, 0.012, 0.3),
        'nadawanie': tone(1750, 0.06, 0.45) + tone(1200, 0.08, 0.45) + noise(0.1, 0.25),
    },
}


def main():
    for theme, sounds in SOUNDS.items():
        directory = os.path.join(OUT, theme)
        os.makedirs(directory, exist_ok=True)
        for name, samples in sounds.items():
            with wave.open(os.path.join(directory, name + '.wav'), 'wb') as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(RATE)
                f.writeframes(b''.join(struct.pack('<h', int(s * 32000)) for s in samples + quiet(0.02)))


if __name__ == '__main__':
    main()
