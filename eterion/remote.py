"""Podgląd zdalnego sterowania: kto jest podłączony w trybie „interfejs”, co ma otwarte i co zrobił.

Widok przysyła strona interfejsu, czynności serwer zapisuje sam po udanym zapytaniu. Wszystko jest tylko w pamięci.
"""
import collections
import math
import re
import threading
import time

NAME = re.compile(r'^[A-Za-z0-9._@-]{2,80}$')
TAB = re.compile(r'^[a-z]{1,12}$')
CHAT = {'clear': 'Czyści rozmowę z ',
        'delete': 'Usuwa rozmowę z ', 'cancel': 'Przerywa wysyłanie', 'retry': 'Ponawia wysłanie',
        'push': 'Nadaje obrazek bez czekania', 'path': 'Zmienia ścieżkę rozmowy z '}


def client(header):
    """Nazwa interfejsu z nagłówka. Interfejsy starsze niż 0.27.0 przysyłają samo „1”. None: to nie interfejs."""
    if not header:
        return None
    return header if NAME.match(header) else 'inny komputer'


def describe(path, data):
    """Opis czynności do pokazania na serwerze albo None, gdy nie ma o czym pisać."""
    def text(key, limit=120):
        return ' '.join(str(data.get(key) or '').split())[:limit]
    if path == '/api/message':
        return 'Wysyła depeszę do {}: {}'.format(text('to', 20).upper(), text('text'))
    if path == '/api/image':
        return 'Wysyła obrazek do ' + text('to', 20).upper()
    if path == '/api/bulletin':
        return {'stop': 'Zatrzymuje biuletyn', 'delete': 'Usuwa biuletyn', 'read': None}.get(
            data.get('action'), 'Nadaje biuletyn: ' + text('text'))
    if path == '/api/block':
        return ('Odblokowuje ' if data.get('on') is False else 'Blokuje ') + text('call', 20).upper()
    if path == '/api/chat':
        words = CHAT.get(data.get('action'))
        return words + text('peer', 20) if words and words.endswith(' ') else words
    if path == '/api/clear':
        return {'frames': 'Czyści listę ramek', 'old-frames': 'Usuwa ramki starsze niż 7 dni', 'disk-frames': 'Usuwa zapisane ramki z dysku',
                'stations': 'Czyści listę stacji', 'chats': 'Usuwa wszystkie rozmowy'}.get(data.get('what'))
    if path == '/api/serwer':
        return {'direwolf': 'Uruchamia ponownie Direwolfa', 'program': 'Uruchamia ponownie program',
                'komputer': 'Uruchamia ponownie komputer'}.get(data.get('what'))
    return {'/api/beacon': 'Nadaje beacon', '/api/query': 'Wysyła zapytanie APRS', '/api/config': 'Zapisuje ustawienia', '/api/mail/test': 'Wysyła próbny mail',
            '/api/map/start': 'Pobiera mapę Polski', '/api/map/stop': 'Wstrzymuje pobieranie mapy'}.get(path)


def view(data):
    """Sprawdzony widok albo None. Zakładka, stacja lub rozmowa i położenie mapy."""
    tab = data.get('tab')
    if not isinstance(tab, str) or not TAB.match(tab):
        return None
    out = {'tab': tab, 'name': None, 'map': None}
    if isinstance(data.get('name'), str):
        out['name'] = data['name'][:20]
    try:
        lat, lon, zoom = (float(v) for v in data['map'])
        if math.isfinite(zoom) and -90 <= lat <= 90 and -540 <= lon <= 540 and 0 <= zoom <= 25:
            out['map'] = [lat, lon, zoom]
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    return out


LIMIT = 5  # tyle interfejsów naraz
FULL = 'Do tego serwera jest już podłączonych {} interfejsów, więcej się nie da'.format(LIMIT)


class Remote(object):
    def __init__(self, publish):
        self.publish = publish  # (rodzaj, dane): wysyła zdarzenie do otwartych stron
        self.lock = threading.Lock()
        self.clients = {}
        self.log = collections.deque(maxlen=50)

    @property
    def windows(self):
        with self.lock:
            return sum(c['windows'] for c in self.clients.values())

    def full(self, name):
        """True, gdy `name` to kolejny interfejs ponad limit."""
        with self.lock:
            return name not in self.clients and len(self.clients) >= LIMIT

    def snapshot(self):
        with self.lock:
            return {'clients': [dict(c) for _, c in sorted(self.clients.items())], 'log': list(self.log)}

    def _changed(self):
        self.publish('remote', self.snapshot())

    def opened(self, name):
        with self.lock:
            c = self.clients.setdefault(name, {'name': name, 'since': time.time(), 'windows': 0, 'view': None})
            c['windows'] += 1
            if c['windows'] == 1:
                self._note(name, 'Połączono')
        self._changed()

    def closed(self, name):
        with self.lock:
            c = self.clients.get(name)
            if not c:
                return
            c['windows'] -= 1
            if not c['windows']:
                del self.clients[name]
                self._note(name, 'Rozłączono')
        self._changed()

    def look(self, name, data):
        seen = view(data)
        with self.lock:
            c = self.clients.get(name)
            if not seen or not c or c['view'] == seen:
                return
            c['view'] = seen
        self._changed()

    def action(self, name, path, data):
        words = describe(path, data if isinstance(data, dict) else {})
        if words:
            with self.lock:
                self._note(name, words)
            self._changed()

    def note(self, name, words):
        with self.lock:
            self._note(name, words)
        self._changed()

    def _note(self, name, words):
        self.log.appendleft({'ts': time.time(), 'name': name, 'text': words})
