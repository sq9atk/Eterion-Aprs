"""Mały obrazek czarno-biały: kompresja i zapis znakami, które wolno wysłać w wiadomości APRS.

Obrazek to bajty po 8 punktów, wierszami bez dopełniania, 1 to czarny punkt.
"""
import binascii

# Znaki od ! do ~ bez {, | i ~, które mają w wiadomościach APRS własne znaczenie
ALPHABET = ''.join(chr(c) for c in range(33, 127) if chr(c) not in '{|~')
BASE = len(ALPHABET)
MIN_SIDE, MAX_SIDE = 8, 96
TOP = 1 << 32
# Sąsiednie, znane już punkty (dx, dy), z których zgadujemy następny. Koder wybiera najlepszy zestaw.
CONTEXTS = {
    '1': ((-1, 0), (0, -1), (-1, -1), (1, -1)),
    '2': ((-1, 0), (0, -1), (-1, -1), (1, -1), (-2, 0), (0, -2), (2, -1)),
    '3': ((-1, 0), (0, -1), (-1, -1), (1, -1), (-2, 0), (0, -2), (2, -1), (-2, -1), (-1, -2), (1, -2)),
}


def size(width, height):
    return (width * height + 7) // 8


def checksum(width, height, bits):
    return '{:08x}'.format(binascii.crc32(bytes((width, height)) + bits) & 0xffffffff)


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


def _to_text(data):
    number, out = int.from_bytes(b'\1' + data, 'big'), []
    while number:
        number, digit = divmod(number, BASE)
        out.append(ALPHABET[digit])
    return ''.join(reversed(out))


def _from_text(text):
    number = 0
    for c in text:
        number = number * BASE + ALPHABET.index(c)
    return number.to_bytes((number.bit_length() + 7) // 8, 'big')[1:]


def encode(width, height, bits):
    """(sposób zapisu, tekst): najkrótszy z możliwych. '0' to obrazek bez kompresji."""
    best = '0', bits
    for codec in sorted(CONTEXTS):
        data = _pack(width, height, bits, codec)
        if data is not None and len(data) < len(best[1]):
            best = codec, data
    return best[0], _to_text(best[1])


def decode(width, height, codec, text):
    """Zgłasza ValueError, gdy treść jest uszkodzona."""
    data = _from_text(text)
    if codec != '0':
        return _unpack(width, height, data, codec)
    if len(data) != size(width, height):
        raise ValueError('zła długość')
    return data
