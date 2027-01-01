"""Obrazki i skompresowane długie wiadomości, między dwoma programami Eterion APRS.

Wszystkie ramki to zwykłe wiadomości bez numeru, więc inne programy ich nie potwierdzają:

    Obrazek 64x64 z Eterion #%k7=052d1a2b3c4d   zapowiedź: nr obrazka, liczba części, zapis, droga, suma
    #%k7?1f                                        odbiorca prosi o części (maska szesnastkowa)
    #%k7:!....                                     jedna część: jej numer i treść
    #%k7+    #%k7!    #%k7-                        mam cały / nie chcę / nadawca przerwał

Długa wiadomość idzie tak samo, tylko z inną zapowiedzią: „Tekst 812++ z Eterion #%k7=05Zd1a2b3c4d” (812 znaków, zapis
z tekst.py). W bazie to też „obrazek”, z kind='tekst'; treść trafia do wiadomości, gdy dojdzie w całości.

W szarościach zapowiedź ma po rozmiarze liczbę odcieni: „Obrazek 64x64/4 z Eterion …”.

Dłuższe ramki (wybór nadawcy) niosą po 200, 239, 495 albo 1007 znaków treści zamiast 61, czyli więcej niż 67 znaków
wiadomości ze specyfikacji APRS. W zapowiedzi jest wtedy po rozmiarze od jednego do czterech „+”: „Obrazek 64x64+ z Eterion …”.
239 daje ramkę 256 bajtów, którą AX.25 i APRS-IS jeszcze mieszczą. 495 daje 512 bajtów, a 1007 daje 1024: to próby. Idą tylko radiem i wprost, bez digi:
APRS-IS przyjmuje linie do 512 znaków razem z nagłówkiem, a takie ramki przez internet nie przechodziły. Przerwa między nimi
rośnie o czas ich nadawania.

Nadawca wybiera ramkę 32, 64, 128 albo 256 bajtów (FRAMES). Liczba „+” mówi wtedy tylko, ile znaków część ma najwyżej, a części
bywają krótsze. Wersje do 1.7.3 odrzucają zapowiedź, gdy części jest więcej, niż wychodzi z najdłuższych.

Zapis to sposób kompresji z bitmap.py. „4” (mocniejsza) idzie dopiero z wyboru nadawcy,
bo starsze wersje programu go nie znają. Odbiorca rozpoznaje sposób sam, z zapowiedzi.

Odebrane obrazki lądują też jako PNG w katalogu `obrazki` obok historia.db (~/.eterion/obrazki).
Części idą dopiero po prośbie. Gdy rozmówca nie ma tego programu albo nie słyszy, w eter idzie tylko zapowiedź.
Rozmowa ze znaku beacona działa tak samo: ramki nadaje i odbiera jego znak (`mine`; None to znak stacji).
Na własny znak (stacji albo odbierającego beacona) nic nie idzie w eter: wiadomość od razu ląduje w drugiej rozmowie.
Z przycisku „Nie czekaj” (`blind`) idzie zapowiedź i od razu wszystkie części, żeby odebrała je stacja, która nie nadaje.
"""
import base64
import logging
import os
import re
import time

from . import bitmap, png, tekst
from .programs import TOCALL
from .store import chat_key, split_chat

# znaków treści w jednej części, po jednym na każdą długość ramek; 61 to 67 ze specyfikacji bez #%k7:!
PARTS = (61, 200, 239, 495, 1007)
FRAMES = (32, 64, 128, 256)  # bajtów w ramce, do wyboru dla nadawcy
HEAD = 17  # tyle z ramki zajmuje adres wiadomości i numer części
MAX_INFO = 256  # dłuższa ramka to próba: tylko radiem wprost
MAX_PARTS = 90  # numer części musi zmieścić się w jednym znaku
GAP = 5  # przerwa między częściami, żeby inni też mogli nadawać
SAME_GAP = 30  # przekaźniki odrzucają szybsze powtórki tej samej treści
OFFER = (30, 60, 120, 240)  # odstępy po kolejnych zapowiedziach
ASK = (45, 60, 120, 240)  # odstępy po kolejnych prośbach bez odpowiedzi
SILENCE = 25  # tyle bez następnej części znaczy, że reszta przepadła
ROUNDS = 12  # tyle próśb o części spełniamy; dalej dopiero po kliknięciu, żeby nikt nie nadawał naszym radiem bez końca
AFTER = 60  # tyle nadawca czeka po ostatniej części
ANSWER_GAP = 10  # kopie tej samej ramki przez kilka przekaźników
EXPIRE = 1800  # przerwany dawno obrazek nie rusza sam, na przykład po włączeniu komputera
MAX_INCOMING = 4  # odbierane naraz, żeby nikt nie zmusił stacji do ciągłego nadawania
MAX_BROKEN = 3  # tyle złych sum i dalsze części dopiero po ręcznym ponowieniu
# automatyczne odpowiedzi (potwierdzenia i odpowiedzi o obrazkach) na minutę, żeby nikt nie kluczował nimi radia
PEER_REPLIES, ALL_REPLIES = 6, 15
UNKNOWN_GAP = 300  # o nieznany obrazek odpowiadamy nadawcy najwyżej raz na tyle
OUT, IN = ('zapowiedz', 'wysylanie'), ('odbieranie',)
DIGITS = '0123456789abcdefghijklmnopqrstuvwxyz'

# nazwa w zapowiedzi to część protokołu
START = re.compile(r'^Obrazek (\d{1,3})x(\d{1,3})(?:/([3-6]))?(\+{1,4})? z Eterion #%([0-9a-z]{2})=(\d\d)([0-4])([db])([0-9a-f]{8})$')
TEXT = re.compile(r'^Tekst (\d{1,4})(\+{1,4})? z Eterion #%([0-9a-z]{2})=(\d\d)([ZW])([db])([0-9a-f]{8})$')
OTHER = re.compile(r'^#%([0-9a-z]{2})(?:([+!-])|\?([0-9a-f]{1,23})|:([!-z}])([!-z}]{1,1007}))$')


def add_route(old, new):
    """Drogi jednej depeszy po przecinku, bez powtórek."""
    routes = old.split(',') if old else []
    return ','.join(routes + [r for r in new.split(',') if r not in routes])


def frame_parts(frame):
    """(numer w PARTS, znaków treści w części) dla ramki o tylu bajtach."""
    size = frame - HEAD
    return next(i for i, most in enumerate(PARTS) if most >= size), size


def part_count(text, size):
    return -(-len(text) // size)


def _shortest(long):
    """Najkrótsza część, jaką nadawca dzieli treść przy tylu „+”."""
    return PARTS[long - 1] + 1 if long else FRAMES[0] - HEAD


def gap(long):
    """Sekundy od części do części. Próbne długości nadają się kilka sekund (ok. 150 bajtów na sekundę)."""
    return GAP + (PARTS[long] // 150 if PARTS[long] > MAX_INFO else 0)


def _title(width, height, levels):
    return 'Obrazek {}x{}'.format(width, height) + (', odcieni: {}'.format(levels) if levels > 2 else '')


def ours(text):
    return bool(START.match(text) or TEXT.match(text) or OTHER.match(text))


def text_frames(text, size):
    """Ile ramek zajmie skompresowany tekst razem z zapowiedzią; None, gdy się nie zmieści."""
    parts = part_count(tekst.pack(text)[1], size)
    return parts + 1 if parts <= MAX_PARTS and len(text) <= tekst.MAX_CHARS else None


def _parts(text, size):
    return [text[i:i + size] for i in range(0, len(text), size)]


def _mask(numbers):
    return '{:x}'.format(sum(1 << i for i in numbers))


class Replies(object):
    """Limit automatycznych odpowiedzi: na nadawcę i łącznie."""

    def __init__(self):
        self.sent = []  # (kiedy, nadawca) z ostatniej minuty

    def allows(self, peer, now):
        self.sent = [s for s in self.sent if now - s[0] < 60]
        return len(self.sent) < ALL_REPLIES and sum(s[1] == peer for s in self.sent) < PEER_REPLIES

    def add(self, peer, now):
        self.sent.append((now, peer))


class Images(object):
    """Wszystkie metody woła Engine albo Chat, trzymając blokadę silnika."""

    def __init__(self, engine):
        self.engine = engine
        self.store = engine.store
        self.answers = []  # krótkie odpowiedzi do nadania: (kiedy, rozmówca, mój znak, ścieżka, treść)
        self.answered = {}  # (rozmówca, mój znak, treść) -> kiedy, żeby nie odpowiadać na każdą kopię
        self.replies = Replies()
        self.unknown = {}  # nadawca -> kiedy odpowiedzieliśmy o nieznanym obrazku
        path = self.store.path
        self.folder = None if path == ':memory:' else os.path.join(os.path.dirname(path), 'obrazki')
        self.store.drop_empty_images()
        for row, image in self.store.active_images(('odebrano',)):  # odebrane przez starszą wersję
            if row['dir'] == 'in' and 'file' not in image and 'kind' not in image:
                self._export(row, image)
                self.store.save_image(row['id'], image)

    # --- wspólne ---

    def _path(self, peer, mine, image):
        return self.engine.chat.path(chat_key(peer, mine)) if image['via'] == 'd' else ''

    def _save(self, row, image, state=None):
        """Zapisuje i pokazuje zmianę. Bez `state` stan rozmowy zostaje."""
        if row['dir'] == 'in' and state == 'odebrano' and 'kind' not in image:
            self._export(row, image)
            if image.get('file'):
                self.engine.mail.whole(row['peer'], row['mine'], row['text'], time.time(), os.path.join(self.folder, image['file']))
        self.store.save_image(row['id'], image)
        self.engine.chat._publish(self.store.update_message(row['id'], state=state or row['state']))

    def _export(self, row, image):
        """Plik raz na obrazek: skasowany przez użytkownika nie wraca."""
        if self.folder:
            try:
                image['file'] = png.save(self.folder, row['peer'], row['ts'], image)
            except (OSError, ValueError, IndexError) as error:
                logging.getLogger(__name__).warning('Nie zapisano obrazka do pliku: %s', error)

    def _answer(self, peer, mine, image, body, now, asked=True):
        """`asked`: na ramkę z eteru, więc z limitem; False po kliknięciu użytkownika."""
        text = '#%{}{}'.format(image['ref'], body)
        if now - self.answered.get((peer, mine, text), 0) < ANSWER_GAP:
            return
        if asked:
            if not self.replies.allows(peer, now):
                return
            self.replies.add(peer, now)
        self.answered = dict((k, t) for k, t in self.answered.items() if now - t < ANSWER_GAP)
        self.answered[peer, mine, text] = now
        self.answers = self.answers[-20:] + [(now, peer, mine, self._path(peer, mine, image), text)]

    def _sent(self, row, used):
        """Zapisuje, którędy poszła ramka wysyłanego obrazka."""
        row['route'] = self.engine.chat.route_after(row, used)
        self.store.update_message(row['id'], route=row['route'])

    def _transmit(self, peer, mine, path, text):
        if mine and mine not in self.engine.message_calls():
            return []  # beacon wyłączony w trakcie: odpowiedzi na innym moim znaku nikt by nie skojarzył
        src = mine or self.engine.config['call']
        info = ':{:<9}:{}'.format(peer, text)
        ways = self.engine.chat.ways(chat_key(peer, mine), src)
        if len(info) > MAX_INFO:
            ways = [way for way in ways if way == 'radio']
        return self.engine.transmit(info, path, ways=ways, src=src)

    # --- nadawca ---

    def send(self, chat, width, height, bits, via, levels=2, long=0, strong=False, size=None):
        now = time.time()
        if PARTS[long] > MAX_INFO:
            via = 'b'
        codec, text = bitmap.encode(width, height, bits, levels, strong)
        title = _title(width, height, levels)
        return self._start(chat, title, now, {
            'w': width, 'h': height, 'codec': codec, 'levels': levels, 'via': via, 'crc': bitmap.checksum(width, height, bits, levels),
            'parts': _parts(text, size or PARTS[long]), 'long': long, 'bits': base64.b64encode(bits).decode('ascii')})

    def send_text(self, chat, text, long, size):
        codec, body = tekst.pack(text)
        return self._start(chat, text, time.time(), {
            'kind': 'tekst', 'size': len(text), 'codec': codec, 'via': 'b' if PARTS[long] > MAX_INFO else 'd',
            'crc': tekst.checksum(text), 'parts': _parts(body, size), 'long': long, 'bits': None})

    def _start(self, chat, title, now, image):
        peer, mine = split_chat(chat)
        row = self.store.add_message(peer, 'out', now, title, None, 'zapowiedz', 'radio', mine=mine)
        image.update(ref=DIGITS[row['id'] // 36 % 36] + DIGITS[row['id'] % 36], want=[], sent={}, tries=0, due=0, last=now,
                     left=len(image['parts']))
        if not self._delivered(row, image):
            self._save(row, image)
        return self.store.message(row['id'])

    def _delivered(self, row, image):
        """Na własny znak nie ma kto poprosić o części: bez nadawania trafia prosto do rozmowy tego znaku."""
        me, peer = self.engine.config['call'], row['peer']
        if peer not in self.engine.message_calls():
            return False
        image.update(left=0, want=[], blind='')
        self._save(row, image, 'bez_nadawania')
        src = row['mine'] or me
        copy = self.store.add_message(src, 'in', time.time(), row['text'], None, 'odbieranie', 'wlasne',
                                      mine=None if peer == me else peer)
        self._save(copy, image, 'odebrano')
        self.engine._publish('incoming', src)
        return True

    @staticmethod
    def _announcement(image):
        if 'kind' in image:
            return 'Tekst {size}{plus} z Eterion #%{ref}={n:02d}{codec}{via}{crc}'.format(
                n=len(image['parts']), plus='+' * image['long'], **image)
        levels = image.get('levels', 2)
        text = 'Obrazek {w}x{h}{gray}{plus} z Eterion #%{ref}={n:02d}{codec}{via}{crc}'.format(
            n=len(image['parts']), gray='/{}'.format(levels) if levels > 2 else '',
            plus='+' * image.get('long', 0), **image)
        return text

    @staticmethod
    def _part_text(image, index):
        return '#%{}:{}{}'.format(image['ref'], bitmap.ALPHABET[index], image['parts'][index])

    def _send(self, row, image, text):
        """Nadaje ramkę w rozmowie, do której należy `row`."""
        return self._transmit(row['peer'], row['mine'], self._path(row['peer'], row['mine'], image), text)

    def _announce(self, row, image):
        used = self._send(row, image, self._announcement(image))
        if used:
            self._sent(row, used)
            image['announced'] = time.time()
        return used

    def received(self, row, image):
        """Odebrane ramki obrazka do podglądu, z dziennika: zapowiedzi i części, każda droga i powtórka osobno."""
        mark = '#%' + image['ref']
        head, sender = ':{:<9}:'.format(row['mine'] or self.engine.config['call']), row['peer'] + '>'
        frames = self.store.frames_between(row['ts'] - 60, image.get('last', row['ts']) + 60)
        return [{'raw': f['raw'], 'sent': f['ts']} for f in frames
                if f['source'] != 'nadane' and sender in f['raw'] and any(
                    head + start in f['raw'] and middle in f['raw'] for start, middle in (
                        (mark + ':', ''), ('Obrazek ', ' ' + mark + '='), ('Tekst ', ' ' + mark + '=')))]

    def packets(self, row, image):
        """Ramki wysyłanego obrazka do podglądu: zapowiedź i części, z godziną ostatniego nadania."""
        src = row['mine'] or self.engine.config['call']
        path = self._path(row['peer'], row['mine'], image)
        if self.engine.chat.ways(chat_key(row['peer'], row['mine']), src) == ['aprsis']:
            path = 'TCPIP*'
        head = '{}>{}{}::{:<9}:'.format(src, TOCALL, ',' + path if path else '', row['peer'])
        texts = [(self._announcement(image), image.get('announced'))]
        texts += [(self._part_text(image, i), image['sent'].get(str(i))) for i in range(len(image['parts']))]
        return [{'raw': head + text, 'sent': sent} for text, sent in texts]

    def _offer(self, row, image, now):
        if image['tries'] >= len(OFFER):
            self._save(row, image, 'brak')
            return False
        if not self._announce(row, image):
            return None
        image.update(due=now + OFFER[image['tries']], tries=image['tries'] + 1, last=now)
        self._save(row, image)
        return True

    def _tick_out(self, row, image, now):
        """True: nadano, None: nie da się nadać, False: nic do zrobienia."""
        if image['last'] < now - EXPIRE:
            self._save(row, image, 'brak')
            return False
        if image.get('blind') == 'zapowiedz':  # bez niej odbiorca nie wie, co składa
            if not self._announce(row, image):
                return None
            image.update(blind='czesci', last=now)
            self._save(row, image)
            return True
        if not image['want']:
            return self._offer(row, image, now) if image['due'] <= now else False
        for i in image['want']:
            if now - image['sent'].get(str(i), 0) >= SAME_GAP:
                break
        else:
            return False
        text = self._part_text(image, i)
        used = self._send(row, image, text)
        if not used:
            return None
        self._sent(row, used)
        image['want'].remove(i)
        image['sent'][str(i)] = image['last'] = now
        image['left'] = len(image['want'])
        image.update(due=now + AFTER, tries=0)
        # bez czekania na odpowiedź po ostatniej części nie ma już nic do zrobienia
        self._save(row, image, 'bez_odpowiedzi' if image.get('blind') and not image['want'] else None)
        return True

    def _asked(self, peer, mine, ref, mask, now):
        row, image = self.store.find_image(peer, 'out', ref, mine)
        want = [i for i in range(len(image['parts']) if image else 0) if mask >> i & 1]
        if image and image.get('rounds', 0) >= ROUNDS:
            return
        if not row:
            self.unknown = dict((k, t) for k, t in self.unknown.items() if now - t < UNKNOWN_GAP)
            if peer not in self.unknown and self.replies.allows(peer, now):
                self.unknown[peer] = now
                self._answer(peer, mine, {'ref': ref, 'via': 'b'}, '-', now)
        elif row['state'] in ('anulowano', 'odrzucono'):
            self._answer(peer, mine, image, '-', now)
        elif want and row['state'] != 'potwierdzono' and not (  # kopia tej samej prośby z przekaźnika
                mask == image.get('mask') and now - image['asked'] < ANSWER_GAP):
            image.update(want=want, left=len(want), mask=mask, asked=now, last=now, tries=0, blind='',
                         rounds=image.get('rounds', 0) + 1)
            self._save(row, image, 'wysylanie')

    # --- odbiorca ---

    def _came(self, row, route):
        """Zapisuje, którędy przyszła ramka odbieranego obrazka."""
        known = add_route(row['route'], route) if route else row['route']
        if known != row['route']:
            row['route'] = known
            self.store.update_message(row['id'], route=known)

    def _offered(self, source, peer, mine, found, now, route):
        if found.re is TEXT:
            size, plus, ref, count, codec, via, crc = found.groups()
            size, count, long, title = int(size), int(count), len(plus or ''), 'Długa wiadomość, znaków: ' + size
            if not (1 <= size <= tekst.MAX_CHARS and 1 <= count <= MAX_PARTS):
                return
            fresh = {'kind': 'tekst', 'size': size}
        else:
            width, height, levels, count = (int(found.group(n) or 2) for n in (1, 2, 3, 6))
            ref, codec, via, crc = (found.group(n) for n in (5, 7, 8, 9))
            long, title = len(found.group(4) or ''), _title(width, height, levels)
            if not (all(bitmap.MIN_SIDE <= s <= bitmap.MAX_SIDE for s in (width, height))
                    and 1 <= count <= MAX_PARTS
                    and (count - 1) * _shortest(long) < bitmap.max_text(width, height, levels)):
                return
            fresh = {'w': width, 'h': height, 'levels': levels}
        fresh.update(long=long, codec=codec, crc=crc)
        row, image = self.store.find_image(peer, 'in', ref, mine)
        # obrazki z bazy starszych wersji nie mają odcieni ani długości ramek
        same = image and len(image['parts']) == count and all(
            image.get(k, {'levels': 2, 'long': 0}.get(k)) == v for k, v in fresh.items())
        if same and row['state'] == 'odebrano':
            return self._answer(peer, mine, image, '+', now)
        if same and row['state'] == 'anulowano':
            return self._answer(peer, mine, image, '!', now)
        if same and row['state'] == 'niepelny' and image.get('broken', 0) >= MAX_BROKEN:
            return
        if not same or row['state'] != 'odbieranie':
            if len(self.store.active_images(IN)) >= MAX_INCOMING:
                return
        if not same:
            row = self.store.add_message(
                peer, 'in', now, title, None, 'odbieranie', source, route, mine)
            self.engine._publish('incoming', peer)
            image = dict(fresh, ref=ref, parts=[None] * count, left=count, asked=0, bits=None)
        self._came(row, route)
        if now - image['asked'] < ANSWER_GAP:
            return
        image.update(via=via, due=now, tries=0, last=now)
        self._save(row, image, 'odbieranie')

    def _part(self, peer, mine, ref, index, text, now, route):
        row, image = self.store.find_image(peer, 'in', ref, mine)
        if not row or row['state'] not in ('odbieranie', 'niepelny') or index >= len(image['parts']):
            return
        if row['state'] == 'niepelny' and image.get('broken', 0) >= MAX_BROKEN:
            return
        if len(text) > PARTS[image.get('long', 0)]:
            return
        if image['parts'][index] is not None:
            return
        self._came(row, route)
        image['parts'][index] = text
        image.update(left=image['parts'].count(None), last=now, tries=0)
        if image['left']:
            # po ostatniej z zamówionych części nie ma na co czekać
            image['due'] = now + (SILENCE if None in image['parts'][index:] else 3)
            return self._save(row, image, 'odbieranie')
        if not (self._whole_text if 'kind' in image else self._whole_picture)(row, image, now):
            image.update(parts=[None] * len(image['parts']), left=len(image['parts']), due=now + 3)
            image['broken'] = image.get('broken', 0) + 1
            return self._save(row, image, 'odbieranie' if image['broken'] < MAX_BROKEN else 'niepelny')
        self._save(row, image, 'odebrano')
        self._answer(peer, mine, image, '+', now)

    def _whole_text(self, row, image, now):
        """Składa wiadomość z części. False, gdy suma się nie zgadza."""
        try:
            text = tekst.unpack(image['codec'], ''.join(image['parts']))
        except (ValueError, OverflowError):
            return False
        if tekst.checksum(text) != image['crc']:
            return False
        self.store.update_message(row['id'], text=text)
        self.engine.mail.whole(row['peer'], row['mine'], text, now)
        return True

    def _whole_picture(self, row, image, now):
        levels = image.get('levels', 2)
        try:
            bits = bitmap.decode(image['w'], image['h'], image['codec'], ''.join(image['parts']), levels)
        except (ValueError, OverflowError):
            bits = b''
        if bitmap.checksum(image['w'], image['h'], bits, levels) != image['crc']:
            return False
        image['bits'] = base64.b64encode(bits).decode('ascii')
        return True

    def _tick_in(self, row, image, now):
        if image['last'] < now - EXPIRE or image['tries'] >= len(ASK) and image['due'] <= now:
            self._save(row, image, 'niepelny')
            return False
        if image['due'] > now:
            return False
        missing = _mask(i for i, p in enumerate(image['parts']) if p is None)
        if not self._send(row, image, '#%{}?{}'.format(image['ref'], missing)):
            return None
        image.update(asked=now, due=now + ASK[image['tries']], tries=image['tries'] + 1)
        self.store.save_image(row['id'], image)
        return True

    # --- wejścia ---

    def receive(self, source, peer, text, now, route=None, mine=None):
        """True, gdy to ramka obrazka, a nie zwykła wiadomość. `mine`: beacon, na którego znak przyszła."""
        ours_way = source in self.engine.ways_for(mine or self.engine.config['call'])  # odpowiadamy tylko na to, co przyszło drogą, którą nadajemy
        start = START.match(text) or TEXT.match(text)
        if start:
            if ours_way:
                self._offered(source, peer, mine, start, now, route)
            return True
        found = OTHER.match(text)
        if not found:
            return False
        if not ours_way:
            return True
        ref, sign, mask, index, body = found.groups()
        if body:
            self._part(peer, mine, ref, bitmap.ALPHABET.index(index), body, now, route)
        elif mask:
            self._asked(peer, mine, ref, int(mask, 16), now)
        elif sign == '-':
            row, image = self.store.find_image(peer, 'in', ref, mine)
            if row and row['state'] == 'odbieranie':
                self._save(row, image, 'niepelny')
        else:
            row, image = self.store.find_image(peer, 'out', ref, mine)
            if row and row['state'] in OUT + ('brak', 'bez_odpowiedzi'):
                image.update(want=[], left=0 if sign == '+' else image['left'])
                self._save(row, image, 'potwierdzono' if sign == '+' else 'odrzucono')
        return True

    def tick(self, now):
        """Nadaje najwyżej jedną ramkę. Zwraca, ile sekund odczekać, albo 0."""
        self.answers = [a for a in self.answers if now - a[0] < 60]
        # rozmowy mają różne drogi (beacon z innym znakiem ma własne logowanie): niedostępna nie wstrzymuje pozostałych
        blocked = False
        for answer in self.answers:
            if self._transmit(*answer[1:]):
                self.answers.remove(answer)
                return 3
            blocked = True
        for row, image in self.store.active_images(IN + OUT):
            done = (self._tick_in if row['dir'] == 'in' else self._tick_out)(row, image, now)
            if done:
                return gap(image.get('long', 0)) if row['dir'] == 'out' else GAP
            blocked = blocked or done is None
        return GAP if blocked else 0

    def cancel(self, row):
        image = self.store.image(row['id'])
        if row['state'] in OUT + IN:
            told = row['state'] != 'zapowiedz'  # rozmówca jeszcze nie odpowiedział, więc nie czeka
            image['want'] = []
            self._save(row, image, 'anulowano')
            if told:
                self._answer(row['peer'], row['mine'], image, '!' if row['dir'] == 'in' else '-', time.time(), False)

    def drop(self, hidden):
        """Jak cancel, ale bez zawiadamiania rozmówcy."""
        self.answers = [a for a in self.answers if not hidden(a[1])]
        for row, image in self.store.active_images(IN + OUT):
            if hidden(row['peer']):
                image['want'] = []
                self._save(row, image, 'anulowano')

    def retry(self, row):
        image, now = self.store.image(row['id']), time.time()
        if row['dir'] == 'out' and row['state'] in ('brak', 'anulowano', 'odrzucono'):
            image.update(tries=0, due=0, want=[], last=now, blind='', rounds=0)
            if not self._delivered(row, image):
                self._save(row, image, 'zapowiedz')
        elif row['dir'] == 'in' and row['state'] in ('niepelny', 'anulowano'):
            image.update(tries=0, due=0, last=now, broken=0)
            self._save(row, image, 'odbieranie')

    def push(self, row):
        """Wysyła wszystkie części od razu, także do kogoś, kto tylko odbiera i o nie nie poprosi."""
        image, now = self.store.image(row['id']), time.time()
        if row['dir'] == 'out' and row['state'] in ('zapowiedz', 'brak', 'bez_odpowiedzi') and not self._delivered(row, image):
            want = list(range(len(image['parts'])))
            image.update(blind='zapowiedz', want=want, left=len(want), tries=0, due=0, last=now,
                         rounds=0)
            self._save(row, image, 'wysylanie')
