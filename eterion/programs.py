"""Z jakiego programu albo urządzenia wyszła ramka: po adresie docelowym (tocall) albo po znacznikach Mic-E.

Spis: vendor/aprs_deviceid/tocalls.json (aprs-deviceid, CC BY-SA 2.0), robi go tools/urzadzenia.py.
"""
import json
import os
import re

CLASSES = {
    'wx': 'stacja pogodowa', 'tracker': 'tracker', 'gadget': 'urządzenie', 'rig': 'radio przewoźne',
    'ht': 'radio ręczne', 'app': 'aplikacja mobilna', 'software': 'program na komputer', 'daemon': 'program w tle',
    'service': 'usługa', 'network': 'urządzenie sieciowe', 'digi': 'digi', 'igate': 'bramka iGate',
    'dstar': 'radio D-Star', 'satellite': 'satelita',
}
TOCALL = 'APZETR'  # nasz znak w ramkach; zakres APZ: programy w fazie prób
OWN_TOCALLS = (TOCALL, 'APZPNL')  # APZPNL: wersje do 0.95; spis nie rozróżnia zakresu APZ
WILDCARDS = {'?': '.', 'n': '[0-9]', '*': '.*'}

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vendor', 'aprs_deviceid', 'tocalls.json'),
          encoding='utf-8') as _f:
    _DATA = json.load(_f)

# od najdokładniejszego: im więcej stałych znaków, tym pierwszeństwo
_TOCALLS = [(re.compile(''.join(WILDCARDS.get(c, re.escape(c)) for c in pattern) + r'\Z'), found)
            for pattern, found in sorted(_DATA['tocalls'].items(),
                                         key=lambda p: (-sum(c not in WILDCARDS for c in p[0]), p[0].count('*'), p[0]))]
_LEGACY = sorted(_DATA['legacy'], key=lambda p: -len(p[1]))


def program(dst, text):
    """Opis do pokazania, np. „APRSdroid (aplikacja mobilna)”, albo None, gdy z ramki tego nie wiadomo.

    `dst` to adres docelowy ramki, `text` to jej treść.
    """
    if text[:1] in ('`', "'", '\x1c', '\x1d'):  # Mic-E: adres docelowy to pozycja, nie tocall
        return _label(_mice(text[9:].rstrip('\r\n')))
    name = dst.partition('-')[0]
    if name in OWN_TOCALLS:
        return 'Eterion APRS'
    return _by_tocall(name)


_seen = {}  # wzorów są setki, a nazwy w ramkach stale te same; nie lru_cache (Python 3.5, dwa wątki)


def _by_tocall(name):
    label = _seen.get(name, False)
    if label is False:
        label = _label(next((found for pattern, found in _TOCALLS if pattern.match(name)), None))
        if len(_seen) >= 1000:
            _seen.clear()
        _seen[name] = label
    return label


def _mice(comment):
    """Pierwszy znak komentarza mówi o rodzaju, dwa ostatnie (albo jeden w starszych radiach) o modelu."""
    mark, rest = comment[:1], comment[1:]
    if mark in ('`', "'"):
        return _DATA['mice'].get(rest[-2:]) if len(rest) >= 2 else None
    return next((found for prefix, suffix, found in _LEGACY if mark == prefix and rest.endswith(suffix)), None)


def _label(found):
    if not found:
        return None
    name, kind = found
    kind = CLASSES.get(kind)
    return '{} ({})'.format(name, kind) if kind else name
