"""Rozmowy: wiadomości APRS z numerami, potwierdzeniami i ponawianiem."""
import re
import time

from .images import Images, add_route
from .store import chat_key, split_chat

MAX_TEXT = 67
# Odstępy po kolejnych nadaniach. Nie krótsze niż 30 s, bo przekaźniki odrzucają szybsze powtórki.
RETRY = (30, 60, 120, 240, 480)
ACK_GAP = 28
LATE = 3600  # po dłuższej przerwie (wyłączony komputer albo nadawanie) treść może być nieaktualna: nie nadajemy sami
MESSAGE = re.compile(r'^:(.{9}):(.*)$', re.S)
RESPONSE = re.compile(r'^(ack|rej)([A-Za-z0-9]{1,5}|[A-Za-z0-9]{2}\}[A-Za-z0-9]{0,2})\s*$', re.I)
NUMBER = re.compile(r'\{([A-Za-z0-9]{1,5}|[A-Za-z0-9]{2}\}[A-Za-z0-9]{0,2})\s*$')
PENDING = ('czeka', 'przekazano', 'nadano')


def parse(text):
    """(adresat, rodzaj, treść, numer) albo None, gdy to nie wiadomość."""
    m = MESSAGE.match(text)
    if not m:
        return None
    to, body = m.group(1).strip().upper(), m.group(2)
    r = RESPONSE.match(body)
    # „Rejon” i „rejs” to zwykłe słowa: numer ma cyfrę albo jest wielkimi literami po małym ack/rej
    if r and (re.search('[0-9]', r.group(2)) or r.group(1).islower() and r.group(2).isupper()):
        return to, r.group(1).lower(), '', r.group(2)
    n = NUMBER.search(body)
    if n:
        return to, 'tekst', body[:n.start()].strip(), n.group(1)
    return to, 'tekst', body.strip(), None


def in_parts(row):
    """Obrazek albo skompresowany tekst: przesyła go images.py."""
    return 'image' in row or 'packed' in row


def split(text, limit=MAX_TEXT):
    """Dzieli tekst na wiadomości, najchętniej na spacjach."""
    out = []
    text = ' '.join(text.split())
    while len(text) > limit:
        cut = text.rfind(' ', 0, limit + 1)
        if cut < limit // 2:
            cut = limit
        out.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        out.append(text)
    return out


class Chat(object):
    """Wszystkie metody woła Engine, trzymając swoją blokadę."""

    def __init__(self, engine):
        self.engine = engine
        self.store = engine.store
        self.images = Images(engine)
        self.acked = {}
        self.next_send = 0

    # `chat` to klucz rozmowy: znak rozmówcy, a w rozmowie ze znaku beacona „ROZMÓWCA>BEACON”

    def path(self, chat):
        own = self.store.chat(chat)['path']
        return self.engine.config['path'] if own is None else own

    def source(self, mine):
        """Znak, którym piszemy: beacon `mine`, dopóki odbiera depesze, inaczej znak stacji."""
        return mine if mine in self.engine.message_calls() else self.engine.config['call']

    def own(self, chat):
        """Mój znak w tej rozmowie."""
        return self.source(split_chat(chat)[1])

    def ways(self, chat, src=None):
        """Którędy teraz idzie ta rozmowa: to, co program może nadać, zawężone do wyboru „eter” / „net”.
        Pusta lista znaczy, że wybrana droga jest niedostępna."""
        chosen = self.store.chat(chat)['ways']
        return [way for way in self.engine.ways_for(src or self.own(chat)) if not chosen or way == chosen]

    @staticmethod
    def route_after(row, used):
        """Droga wysłanej wiadomości po nadaniu drogami `used`."""
        return add_route(row['route'], '+'.join('eter' if way == 'radio' else 'net' for way in used))

    def _publish(self, row):
        self.engine._publish('message', row)
        self.engine._publish('chat', self.store.chat(chat_key(row['peer'], row['mine'])))

    # --- odbiór ---

    def receive(self, source, sender, text, now, route=None):
        parsed = parse(text)
        mine = self.engine.config['call']
        if not parsed or not mine or parsed[0] not in self.engine.message_calls() or sender in (mine, parsed[0]):
            return
        to, kind, body, number = parsed
        if kind == 'tekst' and not number:
            if to != mine:
                if self.images.is_frame(body):  # obrazki i kompresja działają tylko ze znakiem stacji
                    return
            elif self.images.receive(source, sender, body, now, route):
                return
        beacon = None if to == mine else to
        if kind != 'tekst':
            self._answered(sender, number.partition('}')[0], 'potwierdzono' if kind == 'ack' else 'odrzucono')
            return
        if number:
            if '}' in number and number.partition('}')[2]:  # potwierdzenie doklejone do odpowiedzi
                self._answered(sender, number.partition('}')[2], 'potwierdzono')
            self._ack(source, sender, number, to, now)
        if not body:
            return
        seen = self.store.seen_message(chat_key(sender, beacon), body, number, now - (3600 if number else 60))
        if seen:  # ta sama depesza drugą drogą: dopisujemy tylko drogę
            row = self.store.message(seen)
            if route and add_route(row['route'], route) != row['route']:
                self._publish(self.store.update_message(seen, route=add_route(row['route'], route)))
            return
        self._publish(self.store.add_message(sender, 'in', now, body, number, 'odebrano', source, route, beacon))
        self.engine._publish('incoming', sender)  # tylko dla dźwięku: nowa, nie powtórka

    def heard_own(self, text):
        """Wiadomość na własny znak wróciła przez digi albo z internetu."""
        parsed = parse(text)
        if parsed and parsed[0] in self.engine.message_calls() and parsed[3]:
            for row in self.store.pending(('wyslano',)):
                if row['peer'] == parsed[0] and row['number'] == parsed[3]:
                    self._publish(self.store.update_message(row['id'], state='wrocilo'))

    def _ack(self, source, peer, number, src, now):
        # potwierdzamy tylko to, co przyszło drogą, którą sami nadajemy
        if source not in self.engine.ways_for(src) or now - self.acked.get((peer, number, src), 0) < ACK_GAP:
            return
        chat = chat_key(peer, None if src == self.engine.config['call'] else src)
        replies = self.images.replies  # wspólny limit z odpowiedziami o obrazkach
        if replies.allows(peer, now) and self.engine.transmit(
                ':{:<9}:ack{}'.format(peer, number), self.path(chat), ways=self.ways(chat, src), src=src):
            replies.add(peer, now)
            self.acked = dict((k, t) for k, t in self.acked.items() if now - t < ACK_GAP)
            self.acked[peer, number, src] = now

    def _answered(self, peer, number, state):
        for row in self.store.pending(PENDING + ('brak',)):
            if row['peer'] == peer and row['number'] == number:
                self._publish(self.store.update_message(row['id'], state=state))

    def drop(self, hidden):
        """Kończy po cichu wszystko, co jeszcze czeka na nadanie do zablokowanych."""
        for row in self.store.pending(PENDING):
            if hidden(row['peer']) and not in_parts(row):
                self._publish(self.store.update_message(row['id'], state='anulowano'))
        self.images.drop(hidden)

    # --- nadawanie ---

    def send(self, chat, text):
        rows, peer, src = [], split_chat(chat)[0], self.own(chat)
        mine = None if src == self.engine.config['call'] else src
        for part in split(self.engine.clean(text)):
            number = str(self.store.next_number())
            row = self.store.add_message(peer, 'out', time.time(), part, number, 'czeka', (self.ways(chat, src) or [self.engine.via()])[0], mine=mine)
            rows.append(row)
            self._publish(row)
        return rows

    def tick(self, now):
        if now < self.next_send:
            return
        for row in self.store.pending(PENDING):
            if row['due'] > now:
                continue
            if now - (row['due'] or row['ts']) > LATE:
                self._publish(self.store.update_message(row['id'], state='brak' if row['tries'] else 'anulowano'))
                continue
            if row['tries'] >= len(RETRY):
                self._publish(self.store.update_message(row['id'], state='brak'))
                continue
            src = self.source(row['mine'])
            chat = chat_key(row['peer'], row['mine'])
            ways = self.ways(chat, src)
            if not ways:  # droga tej rozmowy niedostępna: nie wstrzymujemy pozostałych
                continue
            info = ':{:<9}:{}{{{}'.format(row['peer'], row['text'], row['number'])
            used = self.engine.transmit(info, self.path(chat), row['id'], ways, src)
            if not used:
                self.next_send = now + 5
                return
            if row['peer'] in self.engine.message_calls():
                # Na własny znak (stacji albo beacona): nikt nie potwierdzi, więc nadajemy raz i od razu pokazujemy
                # jako odebraną, w rozmowie ze znakiem, z którego poszła
                self._publish(self.store.update_message(row['id'], state='wyslano', tries=1,
                                                        route=self.route_after(row, used)))
                route = ','.join('eter→eter' if way == 'radio' else 'net→net' for way in used)
                mine = None if row['peer'] == self.engine.config['call'] else row['peer']
                self._publish(self.store.add_message(
                    src, 'in', now, row['text'], row['number'], 'odebrano', 'wlasne', route, mine))
                self.engine._publish('incoming', src)
            else:
                self._publish(self.store.update_message(
                    row['id'], state='przekazano' if 'radio' in used else 'nadano',
                    route=self.route_after(row, used),
                    tries=row['tries'] + 1, due=now + RETRY[row['tries']]))
            self.next_send = now + 3
            return
        # obrazki dopiero, gdy żadna wiadomość nie czeka na nadanie
        self.next_send = now + self.images.tick(now)

    def sent(self, message_id):
        row = self.store.message(message_id)
        if row and row['state'] == 'przekazano':
            self._publish(self.store.update_message(message_id, state='nadano'))

    def cancel(self, message_id):
        row = self.store.message(message_id)
        if row and in_parts(row):
            self.images.cancel(row)
        elif row and row['state'] in PENDING:
            self._publish(self.store.update_message(message_id, state='anulowano'))

    def retry(self, message_id):
        row = self.store.message(message_id)
        if row and in_parts(row):
            self.images.retry(row)
        elif row and row['dir'] == 'out' and row['state'] in ('brak', 'anulowano', 'odrzucono'):
            self._publish(self.store.update_message(message_id, state='czeka', tries=0, due=time.time()))

    def push(self, message_id):
        row = self.store.message(message_id)
        if row and in_parts(row):
            self.images.push(row)
