#!/usr/bin/env python3
"""Robi eterion/static/czcionka.js z czcionek punktowych X11 „misc-fixed” (domena publiczna, pakiet xfonts-base).

    python3 tools/czcionka.py
"""
import gzip
import os
import struct

FONTS = '/usr/share/fonts/X11/misc/'
NAMES = ('4x6', '5x7', '6x10', '7x14B', '9x15B', '10x20')
CHARS = ''.join(chr(c) for c in range(33, 127)) + 'ąćęłńóśźżĄĆĘŁŃÓŚŹŻ°'
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'eterion', 'static', 'czcionka.js')

ACCELERATORS, METRICS, BITMAPS, ENCODINGS = 2, 4, 8, 32


def read(path):
    """{znak: wiersze jako liczby} i wysokość oraz szerokość kratki."""
    with gzip.open(path) as f:
        data = f.read()
    tables = {}
    for i in range(struct.unpack_from('<I', data, 4)[0]):
        kind, _, _, offset = struct.unpack_from('<4I', data, 8 + 16 * i)
        tables[kind] = offset

    def table(kind):
        offset = tables[kind]
        form = struct.unpack_from('<I', data, offset)[0]
        return offset + 4, form, '>' if form & 4 else '<'

    at, form, end = table(ACCELERATORS)
    ascent, descent = struct.unpack_from(end + '2i', data, at + 8)

    at, form, end = table(ENCODINGS)
    low2, high2, low1, high1, _ = struct.unpack_from(end + '5h', data, at)
    codes = at + 10

    at, form, end = table(METRICS)
    compressed = form & 0x100

    def metrics(n):  # lsb, rsb, szerokość, nad linią, pod linią
        if compressed:
            return [b - 0x80 for b in data[at + 2 + 5 * n:at + 7 + 5 * n]]
        return struct.unpack_from(end + '5h', data, at + 4 + 12 * n)

    at_bits, form_bits, end_bits = table(BITMAPS)
    count = struct.unpack_from(end_bits + 'I', data, at_bits)[0]
    offsets = struct.unpack_from(end_bits + '{}I'.format(count), data, at_bits + 4)
    start = at_bits + 4 + 4 * count + 16
    pad = 1 << (form_bits & 3)
    assert form_bits & 8, 'spodziewana kolejność bitów od najstarszego'

    glyphs, width = {}, 0
    for char in CHARS:
        high, low = divmod(ord(char), 256)
        cell = (high - low1) * (high2 - low2 + 1) + low - low2
        n = struct.unpack_from(end + 'H', data, codes + 2 * cell)[0]
        lsb, rsb, advance, up, down = metrics(n)
        width = max(width, advance)
        stride = ((rsb - lsb + 7) // 8 + pad - 1) // pad * pad
        rows = [0] * (ascent + descent)
        for y in range(up + down):
            begin = start + offsets[n] + y * stride
            bits = int.from_bytes(data[begin:begin + stride], 'big')
            for x in range(rsb - lsb):
                if bits >> (stride * 8 - 1 - x) & 1:
                    rows[ascent - up + y] |= 1 << (advance - 1 - lsb - x)
        glyphs[char] = rows
    return glyphs, width, ascent + descent


def main():
    fonts = []
    for name in NAMES:
        glyphs, width, height = read(FONTS + name + '.pcf.gz')
        digits = (width + 3) // 4
        rows = ''.join('{:0{}x}'.format(row, digits) for char in CHARS for row in glyphs[char])
        fonts.append("  '{}': {{ w: {}, h: {}, rows: '{}' }}".format(name, width, height, rows))
    chars = CHARS.replace('\\', '\\\\').replace('"', '\\"')
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write('// Czcionki punktowe X11 „misc-fixed” (domena publiczna), robi je tools/czcionka.py.\n'
                '// Każdy wiersz znaku to liczba szesnastkowa po jednej cyfrze na cztery punkty szerokości.\n'
                'window.CZCIONKA = {{\n  znaki: "{}",\n{}\n}};\n'.format(chars, ',\n'.join(fonts)))


if __name__ == '__main__':
    main()
