"""Kreator ramek: treść ramki APRS z pól formularza (specyfikacja 1.01), podgląd, nadanie i zapisane ramki.

Depesz i biuletynów tu nie ma, mają własne zakładki. Nadawane są tylko typy ze specyfikacji."""
import re
import time

from . import beacon, config as cfg, query
from .ax25 import Frame
from .config import ConfigError
from .decode import decode
from .programs import TOCALL

AGAIN = 30  # ta sama treść od tego samego znaku nie częściej, w sekundach
COMMENT = 43  # komentarz przy pozycji, obiekcie i przedmiocie
STATUS = 62  # status bez czasu; z czasem o 7 mniej
NAME = re.compile(r'^[ -~]{1,9}$')
TOKEN = re.compile(r'^[A-Z0-9_]{1,12}(=[A-Za-z0-9_.-]{1,12})?$')
DEFINITIONS = ('PARM', 'UNIT', 'EQNS', 'BITS')
POSITIONED = ('position', 'object', 'item', 'weather')
# pola zapisywane razem z ramką; reszta zapytania z przeglądarki przepada
FIELDS = ('kind', 'src', 'path', 'radio', 'net', 'lat', 'lon', 'symbol', 'comment', 'stamp', 'messaging', 'course',
          'speed', 'altitude', 'name', 'alive', 'text', 'temperature', 'wind_direction', 'wind_speed', 'wind_gust',
          'rain_1h', 'rain_24h', 'rain_midnight', 'humidity', 'pressure', 'sequence', 'a1', 'a2', 'a3', 'a4', 'a5',
          'bits', 'definition', 'to', 'code', 'heard')


def _text(data, key):
    value = data.get(key)
    return '' if value is None else str(value).strip()


def _number(data, key, label, low, high, required=False):
    value = _text(data, key).replace(',', '.')
    if not value:
        if required:
            raise ConfigError('{}: wpisz liczbę'.format(label))
        return None
    try:
        number = float(value)
    except ValueError:
        number = None
    if number is None or not low <= number <= high:  # także inf i nan
        raise ConfigError('{}: liczba od {} do {}'.format(label, low, high))
    return number


def _comment(data, most, key='comment', label='Komentarz'):
    text = beacon.clean(_text(data, key))
    if len(text) > most:
        raise ConfigError('{}: najwyżej {} znaków'.format(label, most))
    return text


def _stamp(now):
    return time.strftime('%d%H%Mz', time.gmtime(now))


def _place(data):
    """(szerokość, długość, symbol) w kolejności, w jakiej idą w ramce."""
    lat = _number(data, 'lat', 'Szerokość', -90, 90, True)
    lon = _number(data, 'lon', 'Długość', -180, 180, True)
    symbol = str(data.get('symbol') or '/-')
    if len(symbol) != 2 or not all(' ' < c < '{' or c == '{' for c in symbol):
        raise ConfigError('Wybierz ikonę')
    return lat, lon, symbol


def _name(data, least):
    name = _text(data, 'name')
    if len(name) < least or not NAME.match(name):
        raise ConfigError('Nazwa: od {} do 9 znaków, bez polskich liter'.format(least))
    return name


def _motion(data):
    """Kurs i prędkość (km/h, w ramce węzły) oraz wysokość (m, w ramce stopy)."""
    course = _number(data, 'course', 'Kurs', 0, 360)
    speed = _number(data, 'speed', 'Prędkość', 0, 1800)
    altitude = _number(data, 'altitude', 'Wysokość', -300, 30000)
    front = back = ''
    if course is not None or speed is not None:
        if course is None or speed is None:
            raise ConfigError('Kurs i prędkość podaje się razem')
        front = '{:03d}/{:03d}'.format(int(round(course)) or 360, int(round(speed / 1.852)))
    if altitude is not None:
        feet = int(round(altitude / 0.3048))
        back = '/A={:0{w}d}'.format(feet, w=6)
    return front, back


def position(data, now):
    lat, lon, symbol = _place(data)
    front, back = _motion(data)
    stamp, messaging = data.get('stamp') is True, data.get('messaging') is True
    body = beacon.position(lat, lon, symbol, front + _comment(data, COMMENT) + back)[1:]
    if stamp:
        return ('@' if messaging else '/') + _stamp(now) + body
    return ('=' if messaging else '!') + body


def object_(data, now):
    lat, lon, symbol = _place(data)
    front, back = _motion(data)
    body = beacon.position(lat, lon, symbol, front + _comment(data, COMMENT) + back)[1:]
    return ';{:<9}{}{}{}'.format(_name(data, 1), '_' if data.get('alive') is False else '*', _stamp(now), body)


def item(data, now):
    lat, lon, symbol = _place(data)
    name = _name(data, 3)
    if '!' in name or '_' in name:
        raise ConfigError('Nazwa przedmiotu nie może mieć znaków „!” ani „_”')
    body = beacon.position(lat, lon, symbol, _comment(data, COMMENT))[1:]
    return ')' + name + ('_' if data.get('alive') is False else '!') + body


def status(data, now):
    stamp = data.get('stamp') is True
    text = _comment(data, STATUS - 7 if stamp else STATUS, 'text', 'Status')
    if not text:
        raise ConfigError('Wpisz treść statusu')
    return '>' + (_stamp(now) if stamp else '') + text


def weather(data, now):
    """Pogoda z pozycją. Pola w jednostkach metrycznych, w ramce idą jednostki ze specyfikacji."""
    lat, lon, _ = _place(data)

    def field(key, label, low, high, factor=1, width=3):
        value = _number(data, key, label, low, high)
        return None if value is None else '{:0{w}d}'.format(int(round(value * factor)), w=width)

    mph = 2.236936  # z m/s
    inch = 100 / 25.4  # setne cala z mm
    direction = field('wind_direction', 'Kierunek wiatru', 0, 360)
    speed = field('wind_speed', 'Wiatr', 0, 140, mph)
    gust = field('wind_gust', 'Porywy', 0, 140, mph)
    temperature = _number(data, 'temperature', 'Temperatura', -72, 60)
    humidity = _number(data, 'humidity', 'Wilgotność', 0, 100)
    parts = ['{}/{}g{}'.format(direction or '...', speed or '...', gust or '...'),
             't' + ('...' if temperature is None else '{:03d}'.format(int(round(temperature * 9 / 5 + 32))))]
    for letter, key, label in (('r', 'rain_1h', 'Deszcz z godziny'), ('p', 'rain_24h', 'Deszcz z doby'),
                               ('P', 'rain_midnight', 'Deszcz od północy')):
        rain = field(key, label, 0, 253, inch)
        if rain:
            parts.append(letter + rain)
    if humidity is not None:
        parts.append('h{:02d}'.format(int(round(humidity)) % 100))  # 00 znaczy 100%
    pressure = field('pressure', 'Ciśnienie', 500, 1100, 10, 5)
    if pressure:
        parts.append('b' + pressure)
    if not any((direction, speed, gust, temperature is not None, humidity is not None, pressure, len(parts) > 2)):
        raise ConfigError('Wpisz przynajmniej jeden odczyt')
    return beacon.position(lat, lon, '/_', ''.join(parts) + _comment(data, COMMENT))


def telemetry(data, now):
    sequence = _number(data, 'sequence', 'Numer', 0, 999, True)
    values = []
    for i in range(1, 6):
        value = _number(data, 'a{}'.format(i), 'Kanał {}'.format(i), 0, 255)
        values.append('{:03d}'.format(int(round(value or 0))))
    bits = _text(data, 'bits') or '00000000'
    if not re.match(r'^[01]{8}$', bits):
        raise ConfigError('Bity: osiem cyfr 0 albo 1')
    return 'T#{:03d},{},{}'.format(int(sequence), ','.join(values), bits) + _comment(data, COMMENT)


def definition(data, now, to):
    """Opis kanałów telemetrii: wiadomość bez numeru do stacji, której dotyczy."""
    which = _text(data, 'definition')
    if which not in DEFINITIONS:
        raise ConfigError('Wybierz, co opisujesz')
    text = _comment(data, 67 - 5, 'text', 'Treść')
    if not text:
        raise ConfigError('Wpisz treść opisu')
    if which == 'EQNS' and not re.match(r'^-?[0-9.]+(,-?[0-9.]+){2,14}$', text):
        raise ConfigError('EQNS: liczby po przecinku, po trzy na kanał')
    if which == 'BITS' and not re.match(r'^[01]{8}(,.*)?$', text):
        raise ConfigError('BITS: osiem cyfr 0 albo 1, potem po przecinku nazwa projektu')
    return ':{:<9}:{}.{}'.format(to, which, text)


def capabilities(data, now):
    tokens = [t.strip() for t in _text(data, 'text').split(',') if t.strip()]
    if not tokens or not all(TOKEN.match(t) for t in tokens) or len(','.join(tokens)) > 200:
        raise ConfigError('Możliwości: hasła po przecinku, np. IGATE,MSG_CNT=0')
    return '<' + ','.join(tokens)


BUILDERS = {'position': position, 'object': object_, 'item': item, 'status': status, 'weather': weather,
            'telemetry': telemetry, 'capabilities': capabilities}


class Composer(object):
    def __init__(self, engine):
        self.engine = engine
        self.sent = {}  # (znak, treść) -> czas

    def build(self, data, now):
        """(znak nadawcy, treść ramki, ścieżka). Błąd w polach to ConfigError."""
        engine = self.engine
        kind = _text(data, 'kind')
        own = [engine.config['call']] + [b['call'] for b in engine.config['beacons']]
        src = _text(data, 'src').upper() or engine.config['call']
        if not src:
            raise ConfigError('Najpierw wpisz znak stacji')
        if src not in own:
            raise ConfigError('Nadawać można tylko własnym znakiem stacji albo beacona')
        path = cfg.valid_path(_text(data, 'path'))
        if kind in BUILDERS:
            info = BUILDERS[kind](data, now)
        elif kind == 'definition':
            info = definition(data, now, engine._peer(_text(data, 'to') or src))
        elif kind == 'query':
            info = self._query(data, src)
        else:
            raise ConfigError('Wybierz typ ramki')
        return src, info, path

    def _query(self, data, src):
        code, to = _text(data, 'code'), _text(data, 'to') or None
        if code in query.GENERAL:
            query.check(code, None)
            return query.general(code)
        if to is None:
            raise ConfigError('To zapytanie wymaga adresata')
        to = self.engine._peer(to)
        query.check(code, to)
        if to == src:
            raise ConfigError('To Twoja własna stacja')
        self.engine._not_blocked(to)
        heard = self.engine._peer(_text(data, 'heard')) if code == 'APRSH' else None
        return query.directed(code, to, heard)

    def preview(self, data):
        src, info, path = self.build(data, time.time())
        frame = Frame(src, TOCALL, [p for p in path.split(',') if p], info.encode('utf-8'))
        seen = decode(frame)
        return {'raw': frame.tnc2(), 'bytes': len(frame.info), 'kind': seen['kind'], 'name': seen['name']}

    def send(self, data):
        """Nadaje i zapisuje ramkę. `data['id']` to zapisana ramka, którą to nadanie zastępuje."""
        engine = self.engine
        now = time.time()
        src, info, path = self.build(data, now)
        engine._may_transmit(engine._is_foreign(src))
        wanted = [way for way, on in (('radio', data.get('radio')), ('aprsis', data.get('net'))) if on is True]
        if not wanted:
            raise ConfigError('Zaznacz „eter” albo „net”')
        ways = [w for w in engine.ways_for(src) if w in wanted]
        if not ways:
            raise ConfigError('Wybraną drogą nie da się teraz nadać')
        with engine.lock:
            key = self._key(src, info)
            self.sent = dict((k, t) for k, t in self.sent.items() if now - t < AGAIN)
            if key in self.sent:
                raise ConfigError('Tę ramkę można znów nadać za {} s'.format(int(self.sent[key] + AGAIN - now) + 1))
            asked = self._asked(data)
            if asked:
                left = query.wait(engine.queries, asked[0], asked[1], now)
                if left:
                    raise ConfigError('To zapytanie można powtórzyć za {} s'.format(left))
            used = engine.transmit(info, path, ways=ways, src=src)
            if not used:
                raise ConfigError('Nie ma połączenia, ramka nie wyszła')
            self.sent[key] = now
            if asked:
                engine.queries[asked] = now
        saved = self.save(data, sent=now)
        return {'ways': used, 'id': saved}

    @staticmethod
    def _key(src, info):
        # czas w obiekcie i pozycji zmienia się co minutę, a to nadal ta sama ramka
        return src, re.sub(r'[0-9]{6}z', '', info)

    @staticmethod
    def _asked(data):
        if _text(data, 'kind') != 'query':
            return None
        code = _text(data, 'code')
        return code, None if code in query.GENERAL else _text(data, 'to').upper()

    def save(self, data, sent=None):
        """Zapisuje pola formularza. Szkic może być niekompletny, sprawdzany jest dopiero przy nadaniu."""
        fields = {}
        for key in FIELDS:
            value = data.get(key)
            if isinstance(value, bool) or value is None:
                fields[key] = value
            else:
                fields[key] = str(value)[:200]
        row_id = data.get('id') if isinstance(data.get('id'), int) else None
        return self.engine.store.save_composed(row_id, fields, time.time(), sent)

    def action(self, data):
        what = data.get('action')
        if what == 'preview':
            return self.preview(data)
        if what == 'send':
            out = self.send(data)
        elif what == 'save':
            out = {'id': self.save(data)}
        elif what == 'delete' and isinstance(data.get('id'), int):
            self.engine.store.drop_composed(data['id'])
            out = {}
        else:
            raise ConfigError('Złe zapytanie')
        out['rows'] = self.engine.store.composed()
        return out
