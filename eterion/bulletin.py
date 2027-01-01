"""Biuletyny: wiadomości do wszystkich, bez potwierdzeń, za to z zaplanowanymi powtórkami."""
import re
import time

from . import config as cfg

HEAD = re.compile(r'^:(BLN[0-9A-Z][0-9A-Z_ -]{5}):(.*)$', re.S)
SLOT = re.compile(r'^[0-9A-Z][A-Z0-9]{0,5}$')
REPEATS = {'0x1': (0, 1), '30x4': (30, 4), '60x12': (60, 12)}  # odstęp w minutach i liczba nadań
MAX_TEXT = 67
LATE = 3600  # po dłuższej przerwie treść może być nieaktualna, więc nie wznawiamy
FORGET = 86400  # tyle skasowany biuletyn nie wraca z powtórkami (najdłuższa seria trwa 12 godzin)


class Bulletins(object):
    """Wszystkie metody woła Engine, trzymając swoją blokadę."""

    def __init__(self, engine):
        self.engine = engine
        self.store = engine.store
        self.deleted = {}  # (nadawca, numer, treść) odebranego i skasowanego -> kiedy

    def _publish(self):
        self.engine._publish('bulletins', self.store.bulletins())

    def receive(self, source, sender, body, path, now):
        m = HEAD.match(body)
        if not m or not m.group(2).strip():
            return
        slot, text = m.group(1)[3:].strip(), m.group(2).strip()
        if now - self.deleted.get((sender, slot, text), 0) < FORGET:
            return
        old = self.store.received_bulletin(sender, slot)
        fresh = not old or old['text'] != text  # nowy, nie powtórka
        self.store.add_bulletin('in', sender, slot, text, path, source, now, unread=1 if fresh else old['unread'])
        self._publish()
        if fresh and not self.engine.hidden(sender):
            self.engine._publish('bulletin', sender)  # tylko dla dźwięku

    def send(self, slot, text, path, repeat, way=None):
        """`way`: jedyna droga, także dla powtórek; None to wszystkie."""
        slot, text = str(slot or '').strip().upper(), ' '.join(self.engine.clean(str(text or '')).split())
        if not SLOT.match(slot):
            raise cfg.ConfigError('Numer biuletynu: od 0 do 9 albo litera, można dopisać nazwę grupy')
        if not text:
            raise cfg.ConfigError('Wpisz treść biuletynu')
        if len(text) > MAX_TEXT:
            raise cfg.ConfigError('Biuletyn może mieć najwyżej {} znaków'.format(MAX_TEXT))
        if repeat not in REPEATS:
            raise cfg.ConfigError('Nieznany sposób powtarzania')
        if way and way not in self.engine.ways():
            raise cfg.ConfigError('Wybrana droga (eter lub net) jest teraz niedostępna')
        path = self.engine.config['path'] if path is None else cfg.valid_path(path)
        every, times = REPEATS[repeat]
        now = time.time()
        self.store.add_bulletin('out', self.engine.config['call'], slot, text, path, way or self.engine.via(), now, every,
                                times, now, ways=way)
        self._publish()

    def stop(self, bulletin_id):
        self.store.update_bulletin(bulletin_id, 0, 0)
        self._publish()

    def read(self):
        self.store.read_bulletins()
        self._publish()

    def delete(self, bulletin_id):
        """Usuwa z listy; własny przestaje być nadawany."""
        row = self.store.bulletin(bulletin_id)
        if row and row['dir'] == 'in':
            self.deleted[row['sender'], row['slot'], row['text']] = time.time()
        self.store.delete_bulletin(bulletin_id)
        self._publish()

    def tick(self, now):
        for row in self.store.bulletins_due(now):
            if now - row['due'] > LATE:
                self.stop(row['id'])
                continue
            ways = [way for way in self.engine.ways() if row['ways'] in (None, way)]
            if not self.engine.transmit(':{:<9}:{}'.format('BLN' + row['slot'], row['text']), row['path'], ways=ways):
                continue  # jego droga teraz nie działa: nie wstrzymuje pozostałych
            self.store.update_bulletin(row['id'], row['left'] - 1, now + row['every'] * 60, now)
            self._publish()
            return
