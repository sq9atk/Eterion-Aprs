#!/usr/bin/env python3
"""Robi eterion/static/czcionka.js: dwa najmniejsze kroje z czcionek punktowych X11 „misc-fixed” (domena publiczna,
pakiet xfonts-base), większe z DejaVu Sans Mono Bold (licencja Bitstream Vera, pakiet fonts-dejavu-core) liczonej
bez wygładzania i drugi raz z wygładzeniem (cztery odcienie krawędzi, dla obrazków w szarościach). Potrzebuje Pillow, tylko do tego skryptu.

    python3 tools/czcionka.py
"""
import gzip
import os
import struct

from PIL import Image, ImageDraw, ImageFont

FONTS = '/usr/share/fonts/X11/misc/'
NAMES = ('4x6', '5x7')
PRINTED = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'
HEIGHTS = (10, 12, 14, 17, 20, 26, 32, 40, 52)  # największa kratka każdego kroju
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


def printed(most):
    """Jak read(), z największego rozmiaru DejaVu, który mieści się w kratce o wysokości `most`. Do tego ten sam
    krój wygładzony: wiersze po dwa bity na punkt."""
    for size in range(most + 4, 5, -1):
        font = ImageFont.truetype(PRINTED, size)
        boxes = [font.getbbox(char, mode='1') for char in CHARS]
        top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
        if bottom - top <= most:
            break
    width, height = int(round(font.getlength('M'))), bottom - top

    def rows(char, mode, bits, value):
        image = Image.new(mode, (width, height))
        draw = ImageDraw.Draw(image)
        draw.fontmode = mode
        draw.text((0, -top), char, font=font, fill=255)
        return [sum(value(image.getpixel((x, y))) << bits * (width - 1 - x) for x in range(width)) for y in range(height)]

    glyphs = {char: rows(char, '1', 1, lambda v: int(bool(v))) for char in CHARS}
    smooth = {char: rows(char, 'L', 2, lambda v: (v * 3 + 127) // 255) for char in CHARS}
    return glyphs, width, height, smooth


def main():
    fonts = []
    read_all = [(name, read(FONTS + name + '.pcf.gz')) for name in NAMES]
    read_all += [(str(most), printed(most)) for most in HEIGHTS]
    def packed(glyphs, digits):
        return ''.join('{:0{}x}'.format(row, digits) for char in CHARS for row in glyphs[char])

    for name, (glyphs, width, height, *smooth) in read_all:
        entry = "w: {}, h: {}, rows: '{}'".format(width, height, packed(glyphs, (width + 3) // 4))
        if smooth:
            entry += ", smooth: '{}'".format(packed(smooth[0], (width + 1) // 2))
        fonts.append("  '{}': {{ {} }}".format(name, entry))
    chars = CHARS.replace('\\', '\\\\').replace('"', '\\"')
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write('// Kroje punktowe: X11 „misc-fixed” i DejaVu Sans Mono, robi je tools/czcionka.py.\n'
                '// Każdy wiersz znaku to liczba szesnastkowa: w rows bit na punkt, w smooth dwa bity (krycie 0–3).\n'
                'window.CZCIONKA = {{\n  znaki: "{}",\n{}\n}};\n'.format(chars, ',\n'.join(fonts)))


if __name__ == '__main__':
    main()
