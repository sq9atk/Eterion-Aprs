"""Odpowiedzi na cudze zapytania APRS (specyfikacja 1.01, rozdział 15).

Odpowiada znak stacji (włącznik `answer`) i włączone beacony z własnym zaznaczeniem. Odpowiedź wraca tą drogą,
którą przyszło pytanie, więc internet nie kluczuje radia."""
import random
import re

from . import beacon, config as cfg
from .chat import PENDING, in_parts, parse

GENERAL_GAP = 300  # pytanie do wszystkich: najwyżej jedna odpowiedź w tym czasie, ktokolwiek pyta
DIRECTED_GAP = 30  # to samo pytanie tej samej stacji
PER_MINUTE = 10  # wszystkie odpowiedzi razem, żeby nie dało się nami zasypać kanału
HEARD = 1800  # „kogo słyszysz?”: tyle sekund wstecz
FOOTPRINT = re.compile(r'^\?APRS\?\s+(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?),\s*(\d+)')  # krąg, promień w milach


class Answers(object):
    def __init__(self, engine):
        self.engine = engine
        self.queue = []  # (kiedy, mój znak, treść, ścieżka, droga)
        self.last = {}  # (kod, pytający albo None, mój znak) -> czas
        self.times = []

    def calls(self):
        """Znaki, które teraz odpowiadają."""
        c = self.engine.config
        calls = [b['call'] for b in c['beacons'] if b['enabled'] and b['answer'] and b['call'] != c['call']]
        return ([c['call']] if c['call'] and c['answer'] else []) + calls

    def receive(self, source, frame, sender, now):
        c = self.engine.config
        if not c['transmit'] or source not in ('radio', 'aprsis') or sender in self.engine._own_calls():
            return
        info = frame.info
        if info.startswith(b'}'):  # przyniesione przez bramkę: właściwa treść jest za nagłówkiem
            info = info.partition(b':')[2]
        text = info.decode('utf-8', 'replace')
        if text.startswith('?APRS?'):
            if not self._inside(text):
                return
            for me in self.calls():
                self._add(now, random.uniform(5, 30), ('APRS', None, me), GENERAL_GAP, me, self._position(me), source)
            return
        # ?IGATE? i ?WX? zostają bez odpowiedzi: program nie liczy tego, co przekazał, i nie jest stacją pogodową
        parsed = parse(text)
        if not parsed or parsed[1] != 'tekst' or parsed[3] or not parsed[2].startswith('?'):
            return
        me, words = parsed[0], parsed[2][1:].split()
        if me not in self.calls() or not words:
            return
        code = words[0].rstrip('?').upper()
        key = (code, sender, me)
        if now - self.last.get(key, 0) < DIRECTED_GAP:
            return
        if code in ('APRS', 'APRSP'):
            info = self._position(me)
        elif code == 'APRSS':
            item = self._beacon(me)
            info = '>' + (beacon.clean(item['comment']) if item and item['comment'] else 'Eterion APRS')
        elif code == 'APRSD':
            info = self._message(sender, self._directs(now))
        elif code == 'APRSH' and len(words) > 1:
            info = self._message(sender, self._heard(words[1].upper(), now))
        elif code == 'APRSM':
            info = None if self._resend(sender, me, now) else self._message(sender, 'No messages')
        elif code == 'APRSO':
            info = self._message(sender, 'No objects')
        elif code in ('APRST', 'PING'):
            info = self._message(sender, '{}>{}:'.format(sender, ','.join([frame.dst] + list(frame.path))))
        else:
            return
        self._add(now, 2, key, DIRECTED_GAP, me, info, source)

    def tick(self, now):
        for item in [i for i in self.queue if i[0] <= now]:
            self.queue.remove(item)
            _, me, info, path, way = item
            if way in self.engine.ways_for(me):
                self.engine.transmit(info, path, ways=[way], src=me)

    def _add(self, now, delay, key, gap, me, info, way):
        self.times = [t for t in self.times if now - t < 60]
        if info is None or now - self.last.get(key, 0) < gap or len(self.times) >= PER_MINUTE:
            return
        self.last = dict((k, t) for k, t in self.last.items() if now - t < GENERAL_GAP)
        self.last[key] = now
        self.times.append(now)
        item = self._beacon(me)
        self.queue.append((now + delay, me, info, item['path'] if item else self.engine.config['path'], way))

    def _beacon(self, me):
        return next((b for b in self.engine.config['beacons'] if b['call'] == me), None)

    def _position(self, me):
        item, c = self._beacon(me), self.engine.config
        if item:
            return beacon.position(item['lat'], item['lon'], item['symbol'], beacon.clean(item['comment']))
        if c['lat'] is None:
            return None
        return beacon.position(c['lat'], c['lon'], '/-', '')

    def _inside(self, text):
        m, c = FOOTPRINT.match(text), self.engine.config
        if not m or c['lat'] is None:
            return True
        from .core import distance  # core importuje ten moduł
        return distance(c['lat'], c['lon'], float(m.group(1)), float(m.group(2)))[0] <= int(m.group(3)) * 1.609

    @staticmethod
    def _message(to, text):
        return ':{:<9}:{}'.format(to, text[:67])

    def _directs(self, now):
        heard = [(s['heard']['radio'], name) for name, s in self.engine.stations.items()
                 if s.get('direct') and s['kind'] == 'stacja' and now - s['heard'].get('radio', 0) < HEARD]
        text = 'Directs='
        for _, name in sorted(heard, reverse=True):
            if len(text) + len(name) > 66:
                break
            text += name + ' '
        return text.strip()

    def _heard(self, call, now):
        station = self.engine.stations.get(call)
        when = station and station['heard'].get('radio')
        if not when or not cfg.CALL.match(call):
            return '{} not heard'.format(call[:9])
        return '{} heard {} min ago{}'.format(call, int((now - when) / 60), ' direct' if station.get('direct') else '')

    def _resend(self, sender, me, now):
        """Nada od nowa wiadomości, których pytający nie potwierdził."""
        rows = [r for r in self.engine.store.pending(PENDING + ('brak',))
                if r['peer'] == sender and self.engine.chat.source(r.get('mine')) == me and not in_parts(r)]
        for row in rows:
            if row['state'] == 'brak':
                self.engine.chat.retry(row['id'])
            else:
                self.engine.chat._publish(self.engine.store.update_message(row['id'], due=now))
        return bool(rows)
