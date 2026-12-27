"""Dźwięki, gdy okno jest zamknięte, a program działa w tle. Przy otwartym oknie gra strona (static/dzwieki.js).

Słucha tych samych zdarzeń co strona, przez własny adres programu, więc działa też w trybie „interfejs”
(zdarzenia idą wtedy tunelem z serwera).
"""
import http.client
import json
import threading
import time

from . import dzwiek, widok

EVENTS = {'frame': 'pakiet', 'incoming': 'wiadomosc', 'bulletin': 'biuletyn'}  # zdarzenie -> dźwięk


def slim(kind, data):
    """Z ramki potrzebne jest tylko to, po czym filtruje zakładka „Ramki”."""
    if kind != 'frame':
        return {}
    return {'source': data['source'], 'kind': 'pogoda' if data.get('weather') else data['kind']}


def settings():
    """Co ma grać w tle: (zbiór dźwięków, czy głośniczek, ukryte w zakładce „Ramki”)."""
    saved = widok.load()
    try:
        options = json.loads(saved.get('dzwieki', '{}'))
        chosen = options.get('tlo') or {}
        kinds = set(k for k in dzwiek.KINDS if chosen.get(k) is True)
    except (ValueError, AttributeError):
        return set(), False, ()
    return kinds, options.get('glosniczek') is True, saved.get('ukryte', '').split(',')


class Background(threading.Thread):
    def __init__(self, server):
        super(Background, self).__init__(name='dzwieki-w-tle')
        self.daemon = True
        self.server = server
        self.last = 0
        self.waiting = None  # odebrana ramka gra chwilę później: gdy to depesza, słychać tylko depeszę

    def run(self):
        while True:
            time.sleep(2)
            if self.server.pages == 0 and settings()[0]:
                try:
                    self.listen()
                except (OSError, ValueError, http.client.HTTPException):
                    pass  # zmiana trybu albo przerwany tunel: za chwilę od nowa

    def listen(self):
        c = http.client.HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=40)
        try:
            c.request('GET', '/api/events?tlo=1', headers={'Accept': 'text/event-stream'})
            r = c.getresponse()
            if r.status != 200:
                return
            kind, checked = None, 0
            while True:
                line = r.readline()
                if not line or self.server.pages:
                    return
                if time.time() - checked > 2:
                    chosen, checked = settings(), time.time()
                    if not chosen[0]:
                        return
                if line.startswith(b'event: '):
                    kind = line[7:].strip().decode()
                elif line.startswith(b'data: ') and kind in EVENTS:
                    self.heard(kind, json.loads(line[6:].decode('utf-8')), *chosen)
        finally:
            c.close()

    def heard(self, event, data, kinds, speaker, hidden):
        kind = EVENTS[event]
        if event == 'frame':
            if data.get('source') == 'nadane':
                kind = 'nadawanie'
            elif data.get('source') in hidden or data.get('kind') in hidden:
                return
        elif self.waiting:
            self.waiting.cancel()
            self.waiting = None
        if kind not in kinds:
            return
        speaker = speaker and dzwiek.speaker_state() == 'gotowy'
        if kind != 'pakiet':
            dzwiek.play(kind, speaker)
        elif not (self.waiting and self.waiting.is_alive()) and time.time() - self.last >= 0.5:
            self.last = time.time()
            self.waiting = threading.Timer(0.2, dzwiek.play, (kind, speaker))
            self.waiting.daemon = True
            self.waiting.start()
