"""Rysuje gotowe obrazki do wysyłania (static/obrazki/*.png i spis w static/obrazki.js).

Użycie: python3 tools/obrazki.py [przeglądarka]   (Chrome lub Chromium; potrzebny Pillow)
Rysunki mają pole 64x64 i kreskę 3, żeby były czytelne także po zmniejszeniu do 32 punktów.
"""
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image

SIZE = 192

F = ' fill="#000" stroke="none"'


def words(text, size, y):
    return '<text x="32" y="{}" font-size="{}" font-family="DejaVu Sans" font-weight="bold" text-anchor="middle"{}>{}</text>'.format(
        y, size, F, text)


PICTURES = [
    ('cq', 'Wywołanie CQ', '<path d="M6 6h52v34H34L22 56V40H6z"/>' + words('CQ', 25, 32)),
    ('73', 'Pozdrowienia 73', '<circle cx="32" cy="32" r="28"/><circle cx="32" cy="32" r="22" stroke-width="2"/>' + words('73', 25, 41)),
    ('qsl', 'Karta QSL', '<rect x="4" y="12" width="56" height="40"/><rect x="45" y="17" width="10" height="11" stroke-width="2"/>'
     '<path d="M10 40h44M10 46h28" stroke-width="2"/>' + words('QSL', 16, 33).replace('x="32"', 'x="26"')),
    ('maszt', 'Maszt z antenami', '<path d="M22 60L32 14L42 60M25 47L40 51M39 47L24 51M28 33L37 37M36 33L27 37M32 14V4M14 60h36"/>'
     '<path d="M14 14h36M18 8v12M46 8v12M20 24h24"/>'),
    ('yagi', 'Antena Yagi', '<path d="M6 26h52M10 8v36M22 11v30M34 14v24M45 16v20M55 18v16M28 27v33M18 60h20"/>'),
    ('dipol', 'Antena drutowa', '<path d="M8 60V12M56 60V12M4 60h8M52 60h8M8 14L29 22M56 14L35 22"/><circle cx="32" cy="23" r="3.5"' + F + '/><path d="M32 26V42q0 8 8 8t8 10"/>'),
    ('stacja', 'Radiostacja', '<rect x="3" y="16" width="58" height="32" rx="3"/><rect x="9" y="22" width="25" height="11"/><circle cx="47" cy="32" r="8"/><path d="M47 32v-6M11 41h4M20 41h4M29 41h4M10 48v5M54 48v5"/>'),
    ('reczne', 'Radio ręczne', '<rect x="18" y="22" width="28" height="39" rx="3"/><path d="M24 22V3" stroke-width="5"/><path d="M37 22v-5h5v5"/><rect x="24" y="28" width="16" height="9"/>'
     '<path d="M25 44h14M25 49h14M25 54h14"/>'),
    ('mikrofon', 'Mikrofon', '<rect x="22" y="4" width="20" height="32" rx="10"/><path d="M23 14h18M23 20h18M23 26h18" stroke-width="2"/><path d="M14 26v4a18 18 0 0 0 36 0v-4M32 48V60M20 60h24"/>'),
    ('klucz', 'Klucz telegraficzny', '<rect x="4" y="48" width="56" height="9"' + F + '/><path d="M12 28L56 34" stroke-width="4"/><path d="M34 31V48M27 48L34 38L41 48M53 36V46M18 31V46"/><path d="M4 24h18" stroke-width="7"/>'
     '<path d="M30 12h3M41 12h11" stroke-width="5"/>'),
]


def main():
    static = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'eterion', 'static')
    browser = sys.argv[1] if len(sys.argv) > 1 else 'google-chrome'
    with tempfile.TemporaryDirectory() as tmp:
        page, shot = os.path.join(tmp, 'x.html'), os.path.join(tmp, 'x.png')
        with open(page, 'w', encoding='utf-8') as f:
            f.write('<meta charset=utf-8><body style="margin:0;background:#fff">')
            for i, (_, _, svg) in enumerate(PICTURES):
                f.write('<svg width="192" height="192" viewBox="0 0 64 64" style="position:absolute;left:{}px;top:{}px" '
                        'fill="none" stroke="#000" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">{}</svg>'
                        .format(i % 6 * SIZE, i // 6 * SIZE, svg))
        subprocess.check_call([
            browser, '--headless', '--no-sandbox', '--hide-scrollbars', '--window-size=1300,1300',
            '--user-data-dir=' + tmp + '/p', '--screenshot=' + shot, 'file://' + page],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        sheet = Image.open(shot).convert('L')
        for i, (name, _, _) in enumerate(PICTURES):
            x, y = i % 6 * SIZE, i // 6 * SIZE
            sheet.crop((x, y, x + SIZE, y + SIZE)).quantize(16).save(os.path.join(static, 'obrazki', name + '.png'))
    with open(os.path.join(static, 'obrazki.js'), 'w', encoding='utf-8') as f:
        f.write('// Robi to tools/obrazki.py: nazwa pliku i opis\nwindow.OBRAZKI = ' + json.dumps(
            [p[:2] for p in PICTURES], ensure_ascii=False, separators=(',', ':')) + ';\n')


if __name__ == '__main__':
    main()
