"""Mały obrazek: kompresja i zapis znakami, które wolno wysłać w wiadomości APRS.

Czarno-biały (2 odcienie) to bajty po 8 punktów, wierszami bez dopełniania, 1 to czarny punkt.
W szarościach (3-6 odcieni) to bajt na punkt: 0 biały, odcienie-1 czarny.
"""
import binascii
import os
import subprocess
import sys
import threading
import math
from bisect import bisect_left

# Znaki od ! do ~ bez {, | i ~, które mają w wiadomościach APRS własne znaczenie
ALPHABET = ''.join(chr(c) for c in range(33, 127) if chr(c) not in '{|~')
BASE = len(ALPHABET)
MIN_SIDE, MAX_SIDE = 8, 600
MAX_LEVELS = 6
TOP = 1 << 32
# Sąsiednie, znane już punkty (dx, dy), z których zgadujemy następny. Koder wybiera najlepszy zestaw.
CONTEXTS = {
    '1': ((-1, 0), (0, -1), (-1, -1), (1, -1)),
    '2': ((-1, 0), (0, -1), (-1, -1), (1, -1), (-2, 0), (0, -2), (2, -1)),
    '3': ((-1, 0), (0, -1), (-1, -1), (1, -1), (-2, 0), (0, -2), (2, -1), (-2, -1), (-1, -2), (1, -2)),
}


def size(width, height, levels=2):
    return (width * height + 7) // 8 if levels == 2 else width * height


def max_text(width, height, levels=2):
    """Najdłuższa treść, jaką może dać `encode`: obrazek bez kompresji."""
    return int((size(width, height, levels) * 8 + 1) / math.log(BASE, 2)) + 1


def checksum(width, height, bits, levels=2):
    head = (width, height) if levels == 2 else (width, height, levels)
    # bok od 256 nie mieści się w bajcie; reszta z dzielenia zostawia sumy mniejszych obrazków bez zmian
    return '{:08x}'.format(binascii.crc32(bytes(n & 255 for n in head) + bits) & 0xffffffff)


class _Model(object):
    """Szansa na biały punkt przy danym sąsiedztwie, liczona z tego, co już było."""

    def __init__(self, width, height, codec):
        self.width = width
        self.near = CONTEXTS[codec]
        self.rows = [[0] * (width + 4) for _ in range(height + 2)]
        self.counts = [[1, 1] for _ in range(1 << len(self.near))]

    def look(self, x, y):
        key = 0
        for dx, dy in self.near:
            key = key << 1 | self.rows[y + dy + 2][x + dx + 2]
        self.seen = self.counts[key]
        return self.seen

    def learn(self, x, y, bit):
        self.rows[y + 2][x + 2] = bit
        self.seen[bit] += 2


def _pack(width, height, bits, codec):
    """Koder arytmetyczny. Tylko liczby całkowite, więc wynik jest wszędzie taki sam."""
    model = _Model(width, height, codec)
    low, span, length = 0, TOP, 4
    for i in range(width * height):
        x, y, bit = i % width, i // width, bits[i >> 3] >> (7 - (i & 7)) & 1
        white, black = model.look(x, y)
        part = span * white // (white + black)
        if bit:
            low += part
            span -= part
        else:
            span = part
        model.learn(x, y, bit)
        while span < 1 << 24:
            low, span, length = low << 8, span << 8, length + 1
    return _finish(low, span, length)


def _finish(low, span, length):
    # Z przedziału bierzemy liczbę z największą liczbą zer na końcu, bo zer nie trzeba wysyłać
    for zeros in range(32, -1, -1):
        value = (low + (1 << zeros) - 1) >> zeros << zeros
        if value < low + span:
            break
    return value.to_bytes(length + 1, 'big')[1:].rstrip(b'\0') if value < 1 << 8 * length else None


def _unpack(width, height, data, codec):
    model = _Model(width, height, codec)
    out = bytearray(size(width, height))
    code, span, place = int.from_bytes(data[:4].ljust(4, b'\0'), 'big'), TOP, 4
    for i in range(width * height):
        x, y = i % width, i // width
        white, black = model.look(x, y)
        part = span * white // (white + black)
        bit = int(code >= part)
        if bit:
            code -= part
            span -= part
            out[i >> 3] |= 128 >> (i & 7)
        else:
            span = part
        model.learn(x, y, bit)
        while span < 1 << 24:
            code = code << 8 | (data[place] if place < len(data) else 0)
            span, place = span << 8, place + 1
    return bytes(out)


MIXED = '4'  # sposób z mieszaniem zgadywań, tylko na życzenie nadawcy; szarości liczy _mixed_gray
# Czarno-białe: sąsiedztwo to 16 bitów: 4 punkty z lewej, 7 z wiersza wyżej (dx od -3 do 3), 4 sprzed dwóch (od -1 do 2)
# i jeden sprzed trzech. Zgadujemy z 4 i 10 najbliższych oraz ze wszystkich.
NEAR_4, NEAR_10 = 0b0000000111000001, 0b0111001111100011
NEAR_2 = 0b0000000010000001  # punkt z lewej i u góry wybierają wagi


_TABLES = []


def _mix_tables():
    if not _TABLES:
        _TABLES.append(_build_tables())
    return _TABLES[0]


def _build_tables():
    """(szansa na 65536 z logitu, logit stanu, następny stan po białym, następny po czarnym).

    Logit to ln(szansa / (1 - szansa)) razy 256, od -2047 do 2047. Stan to liczba białych i czarnych punktów
    widzianych przy danym sąsiedztwie. Same liczby całkowite, żeby na każdym komputerze wyszło to samo.
    """
    one = 1 << 48
    powers = [one]  # e do potęgi z/256
    for _ in range(2047):
        powers.append(powers[-1] * 4311777323 >> 32)
    chance = [16] * 4096
    for z, power in enumerate(powers):
        up = min((power << 16) // (power + one), 65520)
        chance[2048 + z], chance[2048 - z] = up, 65536 - up
    states, numbers = [(0, 0)], {(0, 0): 0}
    logit, after = [], ([], [])
    for white, black in states:  # lista rośnie w trakcie
        big, small = 5 * max(white, black) + 2, 5 * min(white, black) + 2
        z = bisect_left(powers, big * one // small)
        logit.append(z if black > white else -z)
        for bit, following in enumerate(after):
            state = white + 1 - bit, black + bit
            if sum(state) > 30:  # dawne punkty liczą się coraz mniej
                state = state[0] // 2, state[1] // 2
            if state not in numbers:
                numbers[state] = len(states)
                states.append(state)
            following.append(numbers[state])
    return chance, logit, after[0], after[1]


def _mixed(width, height, bits, data=None):
    """Koduje `bits`, a gdy jest `data`, odczytuje je. Jedna pętla, żeby obie strony zgadywały tak samo.

    Trzy zgadywania łączy suma logitów z wagami, które po każdym punkcie przesuwają się ku trafniejszym.
    """
    chance, logit, after_white, after_black = _mix_tables()
    seen_4, seen_10, seen_16 = ([0] * 65536 for _ in range(3))
    all_weights = dict((key, [21845] * 3) for key in (0, 1, 128, 129))
    encoding = data is None
    low, span, length = 0, TOP, 4
    if not encoding:
        bits, code = bytearray(size(width, height)), int.from_bytes(data[:4].ljust(4, b'\0'), 'big')
    i, blank = 0, [0] * (width + 3)
    above = above_2 = above_3 = blank  # trzy ostatnie wiersze
    for _ in range(height):
        row, left = blank[:], 0
        near, near_2 = above[0] << 2 | above[1] << 1 | above[2], above_2[0] << 1 | above_2[1]
        for x in range(width):
            near = (near << 1 | above[x + 3]) & 127
            near_2 = (near_2 << 1 | above_2[x + 2]) & 15
            key = left | near << 4 | near_2 << 11 | above_3[x] << 15
            key_4, key_10 = key & NEAR_4, key & NEAR_10
            state_4, state_10, state_16 = seen_4[key_4], seen_10[key_10], seen_16[key]
            guess_4, guess_10, guess_16 = logit[state_4], logit[state_10], logit[state_16]
            weights = all_weights[key & NEAR_2]
            weight_4, weight_10, weight_16 = weights
            z = weight_4 * guess_4 + weight_10 * guess_10 + weight_16 * guess_16 >> 16
            black = chance[2048 + z if -2048 < z < 2048 else 1 if z < 0 else 4095]
            part = span * (65536 - black) >> 16
            if bits[i >> 3] >> (7 - (i & 7)) & 1 if encoding else code >= part:
                if encoding:
                    low += part
                else:
                    code -= part
                    bits[i >> 3] |= 128 >> (i & 7)
                span -= part
                row[x] = 1
                left = (left << 1 | 1) & 15
                error, after = 3 * (65536 - black), after_black
            else:
                span = part
                left = left << 1 & 15
                error, after = -3 * black, after_white
            weights[:] = (weight_4 + (guess_4 * error + 32768 >> 16), weight_10 + (guess_10 * error + 32768 >> 16),
                          weight_16 + (guess_16 * error + 32768 >> 16))
            seen_4[key_4], seen_10[key_10], seen_16[key] = after[state_4], after[state_10], after[state_16]
            i += 1
            while span < 1 << 24:
                if encoding:
                    low <<= 8
                else:
                    code = code << 8 | (data[length] if length < len(data) else 0)
                span, length = span << 8, length + 1
        above_3, above_2, above = above_2, above, row
    return _finish(low, span, length) if encoding else bytes(bits)


# Szarości: przy pytaniu „ciemniejszy niż k?” sąsiedztwo to po 10 bitów, które mówią to samo o sąsiadach: 2 punkty z lewej,
# 5 z wiersza wyżej (dx od -2 do 2) i 3 sprzed dwóch (od -1 do 1). Bity dla kolejnych k leżą obok siebie w jednej liczbie,
# od dziesiątego, więc jedno przesunięcie zmienia je wszystkie, a wycinek 20 bitów porównuje sąsiadów z k-1 i z k.
FIELD = 10
KEEP = sum(0b0110111101 << FIELD * k for k in range(1, MAX_LEVELS)) << 1  # bity, które po przesunięciu zostają w swoim rzędzie
NEAR_7 = 0b01001111110100111111  # bez trzech najdalszych punktów


def _mixed_gray(width, height, levels, pixels, data=None):
    """To samo co _mixed dla szarości, z pytaniami jak w _GrayModel. Zgadujemy z czterech sąsiedztw:
    odcieni po lewej i u góry, odcienia przewidzianego z gradientu, 7 sąsiadów wobec k-1 i k, 10 sąsiadów wobec k."""
    chance, logit, after_white, after_black = _mix_tables()
    seen_shade, seen_7, seen_10 = [0] * 1024, {}, [0] * (levels << FIELD)
    all_weights = [[22938] * 4 for _ in range(3 * levels)]
    masks = [sum(1 << FIELD * k for k in range(1, value + 1)) for value in range(levels)]
    top = levels - 1
    encoding = data is None
    low, span, length = 0, TOP, 4
    if not encoding:
        pixels, code = bytearray(width * height), int.from_bytes(data[:4].ljust(4, b'\0'), 'big')
    i, above, above_2 = 0, [0] * (width + 3), [0] * (width + 3)  # dwa ostatnie wiersze, punkt x pod x + 1
    for _ in range(height):
        row, left = [0] * (width + 3), 0
        near = masks[above[1]] << 3 | masks[above[2]] << 2 | masks[above_2[1]] << 7
        for x in range(width):
            up, right = above[x + 1], above[x + 2]
            near = near << 1 & KEEP | masks[left] | masks[above[x + 3]] << 2 | masks[above_2[x + 2]] << 7
            slope = left + up - above[x]
            shades = left << 6 | up << 3
            slopes = 512 | (0 if slope < 0 else top if slope > top else slope) << 6 | right << 3
            value, planes = top, near
            for k in range(top):
                key_7 = (planes & NEAR_7) << 3 | k
                planes >>= FIELD
                field = planes & 1023
                key_10 = k << FIELD | field
                state_1, state_2 = seen_shade[shades | k], seen_shade[slopes | k]
                state_7, state_10 = seen_7.get(key_7, 0), seen_10[key_10]
                guess_1, guess_2, guess_7, guess_10 = logit[state_1], logit[state_2], logit[state_7], logit[state_10]
                weights = all_weights[3 * k + (field & 1) + (field >> 4 & 1)]
                weight_1, weight_2, weight_7, weight_10 = weights
                z = weight_1 * guess_1 + weight_2 * guess_2 + weight_7 * guess_7 + weight_10 * guess_10 >> 16
                black = chance[2048 + z if -2048 < z < 2048 else 1 if z < 0 else 4095]
                part = span * (65536 - black) >> 16
                darker = pixels[i] > k if encoding else code >= part
                if darker:
                    if encoding:
                        low += part
                    else:
                        code -= part
                    span -= part
                    error, after = 2 * (65536 - black), after_black
                else:
                    span = part
                    error, after = -2 * black, after_white
                weights[:] = (weight_1 + (guess_1 * error + 32768 >> 16), weight_2 + (guess_2 * error + 32768 >> 16),
                              weight_7 + (guess_7 * error + 32768 >> 16), weight_10 + (guess_10 * error + 32768 >> 16))
                seen_shade[shades | k], seen_shade[slopes | k] = after[state_1], after[state_2]
                seen_7[key_7], seen_10[key_10] = after[state_7], after[state_10]
                while span < 1 << 24:
                    if encoding:
                        low <<= 8
                    else:
                        code = code << 8 | (data[length] if length < len(data) else 0)
                    span, length = span << 8, length + 1
                if not darker:
                    value = k
                    break
            left = row[x + 1] = value
            if not encoding:
                pixels[i] = value
            i += 1
        above_2, above = above, row
    return _finish(low, span, length) if encoding else bytes(pixels)


class _GrayModel(object):
    """Odcień zapisany jako pytania „ciemniejszy niż k?”, od k=0 do pierwszego „nie”. Sąsiedztwo dla każdego k osobno."""

    def __init__(self, width, height, codec):
        self.width = width
        self.coarse = codec == '2'
        self.rows = [[0] * (width + 2) for _ in range(height + 1)]
        self.counts = {}

    def near(self, x, y):
        above = self.rows[y]
        return self.rows[y + 1][x], above[x + 1], above[x], above[x + 2]

    def seen(self, k, near):
        left, up, corner, right = near
        if self.coarse:  # sąsiedzi po lewej i u góry: jaśniejszy, równy czy ciemniejszy, dalsi tylko czy ciemniejsi
            key = k, (left > k) + (left >= k), (up > k) + (up >= k), corner > k, right > k
        else:
            key = k, left, up, corner, right
        return self.counts.setdefault(key, [1, 1])


GRAY_CODECS = '1', '2'


def _pack_gray(width, height, levels, pixels, codec):
    model = _GrayModel(width, height, codec)
    low, span, length = 0, TOP, 4
    for i in range(width * height):
        x, y, value = i % width, i // width, pixels[i]
        near = model.near(x, y)
        for k in range(levels - 1):
            seen, bit = model.seen(k, near), int(value > k)
            part = span * seen[0] // (seen[0] + seen[1])
            if bit:
                low += part
                span -= part
            else:
                span = part
            seen[bit] += 2
            while span < 1 << 24:
                low, span, length = low << 8, span << 8, length + 1
            if not bit:
                break
        model.rows[y + 1][x + 1] = value
    return _finish(low, span, length)


def _unpack_gray(width, height, levels, data, codec):
    model = _GrayModel(width, height, codec)
    out = bytearray(width * height)
    code, span, place = int.from_bytes(data[:4].ljust(4, b'\0'), 'big'), TOP, 4
    for i in range(width * height):
        x, y = i % width, i // width
        near, value = model.near(x, y), 0
        for k in range(levels - 1):
            seen = model.seen(k, near)
            part = span * seen[0] // (seen[0] + seen[1])
            bit = int(code >= part)
            if bit:
                code -= part
                span -= part
            else:
                span = part
            seen[bit] += 2
            while span < 1 << 24:
                code = code << 8 | (data[place] if place < len(data) else 0)
                span, place = span << 8, place + 1
            if not bit:
                break
            value = k + 1
        out[i] = model.rows[y + 1][x + 1] = value
    return bytes(out)


def to_text(data):
    number, out = int.from_bytes(b'\1' + data, 'big'), []
    while number:
        number, digit = divmod(number, BASE)
        out.append(ALPHABET[digit])
    return ''.join(reversed(out))


def from_text(text):
    number = 0
    for c in text:
        number = number * BASE + ALPHABET.index(c)
    return number.to_bytes((number.bit_length() + 7) // 8, 'big')[1:]


# Ostatnie wyniki: ten sam obrazek liczy podgląd, a potem wysłanie. Nie functools.lru_cache, bo w Pythonie 3.5
# wysypuje się KeyError, gdy dwa wątki liczą naraz.
_last = []
_busy = threading.Lock()  # liczy się jeden obrazek naraz, i tak zajmuje wszystkie rdzenie
APART = 200 * 200  # od tylu punktów każdy sposób zapisu liczy osobny proces; mniejsze szybciej policzyć na miejscu


class Stale(Exception):
    """Wynik nie jest już potrzebny."""


def _candidate(width, height, bits, levels, codec):
    if codec == MIXED:
        return _mixed(width, height, bits) if levels == 2 else _mixed_gray(width, height, levels, bits)
    return _pack(width, height, bits, codec) if levels == 2 else _pack_gray(width, height, levels, bits, codec)


def child():
    """Jeden sposób zapisu w osobnym procesie (Python liczy w jednym procesie tylko na jednym rdzeniu)."""
    width, height, levels, codec = sys.argv[1:5]
    data = _candidate(int(width), int(height), sys.stdin.buffer.read(), int(levels), codec)
    sys.stdout.buffer.write(b'' if data is None else b'+' + data)


def _apart(width, height, bits, levels, codecs, stale):
    """Wyniki `codecs` liczone naraz. Przy `stale()` procesy giną i leci Stale; gdy się nie da, wynik to None."""
    home = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ, PYTHONPATH=home)
    started = []
    try:
        for codec in codecs:
            process = subprocess.Popen([sys.executable, '-B', '-c', 'from eterion import bitmap; bitmap.child()',
                                        str(width), str(height), str(levels), codec],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, cwd=home)
            started.append(process)
            process.stdin.write(bits)
            process.stdin.close()
            process.stdin = None
        found = []
        for process in started:
            while True:
                if stale and stale():
                    raise Stale()
                try:
                    out = process.communicate(timeout=.1)[0]
                    break
                except subprocess.TimeoutExpired:
                    pass
            if process.returncode:
                return None
            found.append(out[1:] if out else None)
        return found
    except OSError:
        return None
    finally:
        for process in started:
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdout.close()


def _cached(key):
    for known, found in list(_last):
        if known == key:
            return found


def encode(width, height, bits, levels=2, strong=False, stale=None):
    """(sposób zapisu, tekst): najkrótszy z możliwych. '0' to obrazek bez kompresji.

    `strong` dokłada do wyboru MIXED, `stale` mówi, czy wynik jest jeszcze potrzebny."""
    key = width, height, bits, levels, strong
    if _cached(key):
        return _cached(key)
    with _busy:
        if _cached(key):
            return _cached(key)
        codecs = list(sorted(CONTEXTS) if levels == 2 else GRAY_CODECS) + ([MIXED] if strong else [])
        datas = None
        if width * height >= APART and (os.cpu_count() or 1) > 1:
            datas = _apart(width, height, bits, levels, codecs, stale)
        if datas is None:
            datas = []
            for codec in codecs:
                if stale and stale():
                    raise Stale()
                datas.append(_candidate(width, height, bits, levels, codec))
        best = '0', bits
        for codec, data in zip(codecs, datas):
            if data is not None and len(data) < len(best[1]):
                best = codec, data
        found = best[0], to_text(best[1])
        _last.append((key, found))
        del _last[:-2]
        return found


def decode(width, height, codec, text, levels=2):
    """Zgłasza ValueError, gdy treść jest uszkodzona."""
    data = from_text(text)
    if codec != '0':
        if levels == 2:
            if codec == MIXED:
                return _mixed(width, height, None, data)
            return _unpack(width, height, data, codec)
        if codec == MIXED:
            return _mixed_gray(width, height, levels, None, data)
        if codec not in GRAY_CODECS:
            raise ValueError('nieznany sposób zapisu')
        return _unpack_gray(width, height, levels, data, codec)
    if len(data) != size(width, height, levels):
        raise ValueError('zła długość')
    return data
