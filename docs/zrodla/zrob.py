"""Składa docs/instrukcja.pdf: python3 docs/zrodla/zrob.py KATALOG_ZRZUTÓW [plik.pdf]
Z JEZYK=en składa docs/manual.pdf z manual.html; zrzuty też trzeba wtedy zrobić z JEZYK=en.

Najpierw zrzuty (zrzuty.py), potem ten skrypt. Potrzebne: google-chrome i pdftotext. Numer wersji bierze z programu.
"""
import html, os, re, shutil, subprocess, sys, tempfile, time

TU = os.path.dirname(os.path.abspath(__file__))
ZRODLA = os.path.dirname(os.path.dirname(TU))
ZRZUTY = os.path.abspath(sys.argv[1])
EN = os.environ.get('JEZYK') == 'en'
PDF = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(TU, '..', 'manual.pdf' if EN else 'instrukcja.pdf'))
MIESIACE = 'styczeń luty marzec kwiecień maj czerwiec lipiec sierpień wrzesień październik listopad grudzień'.split()
if EN:
    MIESIACE = 'January February March April May June July August September October November December'.split()


def czytaj(*p):
    with open(os.path.join(*p), encoding='utf-8') as f:
        return f.read()


def kolory(tekst):
    """Kody ANSI 256 z powitania instalatora na HTML."""
    def rgb(n):
        n = int(n)
        if n >= 232:
            return (8 + (n - 232) * 10,) * 3
        if n < 16:
            return ((0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0), (0, 0, 238), (205, 0, 205), (0, 205, 205), (229, 229, 229),
                    (127, 127, 127), (255, 0, 0), (0, 255, 0), (255, 255, 0), (92, 92, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255))[n]
        n -= 16
        return tuple(0 if v == 0 else 55 + 40 * v for v in (n // 36, n // 6 % 6, n % 6))
    out, kolor = [], ''
    for i, kawalek in enumerate(re.split('\x1b\\[([0-9;]*)m', tekst)):
        if i % 2:
            kolor = '' if kawalek in ('', '0') else kolor
            for kod, css in (('38', 'color'), ('48', 'background')):
                m = re.search(kod + r';5;(\d+)', kawalek)
                if m:
                    kolor += '%s:rgb(%d,%d,%d);' % ((css,) + rgb(m.group(1)))
        elif kawalek:
            t = html.escape(kawalek)
            out.append('<span style="%s">%s</span>' % (kolor, t) if kolor else t)
    return ''.join(out)


wersja = re.search(r"VERSION = '(.*?)'", czytaj(ZRODLA, 'eterion', '__init__.py')).group(1)
powitanie = ('<span style="color:#5fd75f">ala@ubuntu</span>:~$ sudo apt install /tmp/eterion_%s_all.deb\nSetting up eterion (%s) ...\n' % (wersja, wersja)
             + kolory(czytaj(ZRODLA, 'eterion', 'powitanie.txt')))
t = time.localtime()
wspolne = {'WERSJA': wersja, 'DATA': '%s %d' % (MIESIACE[t.tm_mon - 1], t.tm_year), 'ZRODLA': 'file://' + ZRODLA,
           'ZRZUTY': 'file://' + ZRZUTY, 'POWITANIE': powitanie}
strona = czytaj(TU, 'manual.html' if EN else 'instrukcja.html')
rozdzialy = re.findall(r'^<h1>(.*?)</h1>', strona, re.M)
for i, tytul in enumerate(rozdzialy, 1):
    strona = strona.replace('\n<h1>%s</h1>' % tytul, '\n<h1 id="r%d"><span class="nr">%d</span>%s</h1>' % (i, i, tytul))
tmp = tempfile.mkdtemp(prefix='instrukcja-')


def zloz(numery):
    dane = dict(wspolne, SPIS=''.join('<a href="#r%d"><span>%d</span><span>%s</span><span>%s</span></a>' % (i, i, r, numery.get(i, ''))
                                      for i, r in enumerate(rozdzialy, 1)))
    for plik, tresc in (('instrukcja.html', strona), ('styl.css', czytaj(TU, 'styl.css').replace('Instrukcja użytkownika', 'User manual').replace('Wersja {{', 'Version {{') if EN else czytaj(TU, 'styl.css'))):
        with open(os.path.join(tmp, plik), 'w', encoding='utf-8') as f:
            f.write(re.sub(r'\{\{(\w+)\}\}', lambda m: dane[m.group(1)], tresc))
    subprocess.check_call(['google-chrome', '--headless=new', '--no-first-run', '--allow-file-access-from-files', '--user-data-dir=' + tmp + '/chrome',
                           '--generate-pdf-document-outline', '--print-to-pdf=' + tmp + '/i.pdf', 'file://' + tmp + '/instrukcja.html'],
                          stderr=subprocess.DEVNULL, timeout=100)
    return subprocess.check_output(['pdftotext', '-layout', tmp + '/i.pdf', '-']).decode().split('\f')


try:
    shutil.copytree(os.path.join(TU, 'przyklady'), tmp + '/przyklady')
    numery = {}
    for nr, s in enumerate(zloz({}), 1):
        for i, r in enumerate(rozdzialy, 1):
            if nr > 2 and re.search(r'^\s*%d\s+%s\s*$' % (i, re.escape(r)), s, re.M):
                numery.setdefault(i, nr)
    if len(numery) != len(rozdzialy):
        sys.exit('Nie znalazłem stron rozdziałów: %s' % (set(range(1, len(rozdzialy) + 1)) - set(numery)))
    zloz(numery)  # drugi raz, już z numerami stron w spisie
    shutil.copyfile(tmp + '/i.pdf', PDF)
    print(PDF, os.path.getsize(PDF) // 1024, 'KB', numery)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
