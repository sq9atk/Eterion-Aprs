"""Jak Direwolf odebrał ramkę: poziom dźwięku i wynik każdego z jego dekoderów, z direwolf.log.

Port AGWPE i KISS dają samą ramkę. Do logu Direwolf pisze tuż przed jej oddaniem:
    Digipeater WIDE2 (probably SP9DLM) audio level = 58(29/18)   [NONE]   _|||||:__
    [0.3] SQ6NCR-2>APRS,SP9DLM,WIDE2*:!5104.36N/01659.53E-
Znak na dekoder: | bez błędu, : po naprawie jednego bitu, . po większej, _ nic; cyfra albo + to FX.25 i IL2P.
"""
import re

from . import console

ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
HEARD = re.compile(r' audio level = (\S+)\s*(?:.*\s)?([_|:.0-9+]*)\s*$')
FRAME = re.compile(r'\[\d+(?:\.\d+)*(?: [^\]]*)?\] (.+)')  # nadane mają [0L] albo [0H]
NOT_PLAIN = re.compile(r'<0x[0-9a-fA-F]{2}>|[^!-~]')  # Direwolf zapisuje tak znaki sterujące i spację na końcu
WAITING = 50


def _plain(text):
    return NOT_PLAIN.sub('', text)


class Reception(object):
    def __init__(self, path):
        self.path = path
        self.position = self.file_id = None
        self._read()  # to, co już jest w logu, dotyczy dawnych ramek
        self._forget()

    def _forget(self):
        self.level = None  # (poziom, dekodery) z linii, po której ma przyjść ramka
        self.waiting = []  # (ramka, poziom, dekodery)

    def _read(self):
        data = console.read(self.path, self.position, self.file_id)
        self.position, self.file_id = (data['pos'], data['id']) if data['exists'] else (None, None)
        return data['lines']

    def of(self, raw):
        """Co dopisać do ramki `raw` (TNC2). Pusty słownik, gdy nie ma pewności, że to o niej."""
        for line in self._read():
            line = ANSI.sub('', line)
            heard, frame = HEARD.search(line), FRAME.match(line)
            if heard:
                self.level = heard.groups()
            elif line.startswith('['):  # przed ramką może stać jeszcze ostrzeżenie o zbyt głośnym sygnale
                if frame and self.level:
                    self.waiting.append((_plain(frame.group(1)),) + self.level)
                self.level = None
        self.waiting = self.waiting[-WAITING:]
        raw = _plain(raw)
        found = [i for i, w in enumerate(self.waiting) if w[0] == raw]
        if not found:
            return {}
        _, level, decoders = self.waiting[found[0]]
        del self.waiting[:found[0] + 1]  # ramki przychodzą w kolejności z logu
        if len(found) > 1:
            return {}
        return {'audio': level, 'decoders': decoders} if decoders else {'audio': level}
