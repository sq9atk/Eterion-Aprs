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
W = ' fill="#fff"'
FACE = '<circle cx="32" cy="32" r="27"/>'
EYES = '<circle cx="22" cy="25" r="4"' + F + '/><circle cx="42" cy="25" r="4"' + F + '/>'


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
    ('gp', 'Antena pionowa', '<path d="M32 4V60M32 36L12 48M32 36L52 48M24 60h16"/><rect x="28" y="32" width="8" height="8"' + F + '/>'
     '<path d="M22 8a12 12 0 0 0 0 16M42 8a12 12 0 0 1 0 16"/>'),
    ('talerz', 'Antena satelitarna', '<path d="M9 13C5 36 24 53 47 48Z"/><path d="M27 31L43 15M29 49L20 60H46L37 49"/><circle cx="44" cy="14" r="4"' + F + '/>'
     '<path d="M50 24a14 14 0 0 0-14-17" transform="rotate(8 44 14)" stroke-width="0"/><path d="M53 5q6 5 6 14"/>'),
    ('satelita', 'Satelita', '<g transform="rotate(-35 32 32)"><rect x="24" y="22" width="16" height="20"/><rect x="2" y="25" width="16" height="14"/><rect x="46" y="25" width="16" height="14"/>'
     '<path d="M18 32h6M40 32h6M10 25v14M54 25v14M32 42v6M25 52a8 8 0 0 1 14 0"/></g>'),
    ('fale', 'Nadawanie', '<circle cx="32" cy="24" r="5"' + F + '/><path d="M32 28V60M22 60h20M22 14a14 14 0 0 0 0 20M42 14a14 14 0 0 1 0 20M14 6a25 25 0 0 0 0 36M50 6a25 25 0 0 1 0 36"/>'),
    ('reczne', 'Radio ręczne', '<rect x="18" y="22" width="28" height="39" rx="3"/><path d="M24 22V3" stroke-width="5"/><path d="M37 22v-5h5v5"/><rect x="24" y="28" width="16" height="9"/>'
     '<path d="M25 44h14M25 49h14M25 54h14"/>'),
    ('stacja', 'Radiostacja', '<rect x="3" y="16" width="58" height="32" rx="3"/><rect x="9" y="22" width="25" height="11"/><circle cx="47" cy="32" r="8"/><path d="M47 32v-6M11 41h4M20 41h4M29 41h4M10 48v5M54 48v5"/>'),
    ('mikrofon', 'Mikrofon', '<rect x="22" y="4" width="20" height="32" rx="10"/><path d="M23 14h18M23 20h18M23 26h18" stroke-width="2"/><path d="M14 26v4a18 18 0 0 0 36 0v-4M32 48V60M20 60h24"/>'),
    ('klucz', 'Klucz telegraficzny', '<rect x="4" y="48" width="56" height="9"' + F + '/><path d="M12 28L56 34" stroke-width="4"/><path d="M34 31V48M27 48L34 38L41 48M53 36V46M18 31V46"/><path d="M4 24h18" stroke-width="7"/>'
     '<path d="M30 12h3M41 12h11" stroke-width="5"/>'),
    ('sluchawki', 'Słuchawki', '<path d="M10 40V32a22 22 0 0 1 44 0V40"/><rect x="5" y="36" width="12" height="20" rx="4"' + F + '/><rect x="47" y="36" width="12" height="20" rx="4"' + F + '/><path d="M52 55q0 6-14 6"/>'),
    ('miernik', 'Miernik SWR', '<rect x="4" y="8" width="56" height="48" rx="3"/><path d="M12 32a27 27 0 0 1 40 0M32 46L45 23M18 27l3 4M32 22v5"/><circle cx="32" cy="46" r="4"' + F + '/>'),
    ('fala', 'Przebieg sygnału', '<rect x="4" y="8" width="56" height="48" rx="3"/><path d="M9 32c4-24 8-24 12 0s8 24 12 0s8-24 12 0s7 20 10 4"/>'),
    ('lutownica', 'Lutownica', '<path d="M6 58L20 44"/><path d="M20 44L30 34" stroke-width="6"/><path d="M32 32L46 18" stroke-width="13" stroke-linecap="butt"/><path d="M46 18q12-14 14 2t-10 18"/><path d="M8 44q-5-5 0-10t0-10"/>'),
    ('bateria', 'Zasilanie z baterii', '<rect x="4" y="18" width="50" height="28" rx="3"/><rect x="55" y="26" width="6" height="12"' + F + '/><rect x="10" y="24" width="8" height="16"' + F + '/><rect x="22" y="24" width="8" height="16"' + F + '/><rect x="34" y="24" width="8" height="16"' + F + '/>'),
    ('auto', 'W samochodzie', '<path d="M4 48V36L14 33L22 22H42L51 33L60 36V48Z"/><path d="M20 33H45M32 22V33M12 22L16 32M12 22V5"/><circle cx="17" cy="49" r="6"' + W + '/><circle cx="47" cy="49" r="6"' + W + '/>'),
    ('dom', 'W domu', '<path d="M4 34L26 14L48 34M10 30V60H42V30"/><rect x="21" y="42" width="10" height="18"/><path d="M54 60V8M46 12h16M48 18h12M42 52h12"/>'),
    ('namiot', 'Praca w terenie', '<path d="M4 58L26 20L48 58ZM26 34L18 58M26 34L34 58M56 58V8M56 8L48 20M56 8L63 20"/>'),
    ('gora', 'Na szczycie', '<path d="M2 58L28 22L40 38L46 31L62 58ZM18 36l6 4l4-5l6 5"/><path d="M28 22V4"/><path d="M28 4L42 9L28 14Z"' + F + '/>'),
    ('globus', 'Łączność DX', '<circle cx="32" cy="32" r="27"/><ellipse cx="32" cy="32" rx="12" ry="27"/><path d="M5 32H59M10 18H54M10 46H54"/>'),
    ('burza', 'Burza', '<path d="M16 34a10 10 0 0 1 1-20a15 15 0 0 1 28-2a11 11 0 0 1 3 22"/><path d="M34 24L22 42H31L26 60L44 36H34L40 24Z"' + F + '/>'),
    ('usmiech', 'Uśmiech', FACE + EYES + '<path d="M17 38a16 16 0 0 0 30 0"/>'),
    ('mrugniecie', 'Mrugnięcie', FACE + '<circle cx="22" cy="25" r="4"' + F + '/><path d="M36 26h12M17 38a16 16 0 0 0 30 0"/>'),
    ('smutek', 'Smutek', FACE + EYES + '<path d="M19 47a14 14 0 0 1 26 0"/>'),
    ('kciuk', 'Kciuk w górę', '<rect x="4" y="30" width="12" height="28"' + F + '/><path d="M20 32L32 16V7q8-3 9 6L39 25H55q6 1 4 7L53 53q-2 5-7 5H28L20 54Z"/>'),
    ('serce', 'Serce', '<path d="M32 58C-8 32 10 0 32 18C54 0 72 32 32 58Z"' + F + '/>'),
]


def main():
    static = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'aprs_panel', 'static')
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
