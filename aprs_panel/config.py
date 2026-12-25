"""Ustawienia w pliku JSON."""
import json
import os
import re

HOME = os.path.expanduser('~')
CONFIG_DIR = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.join(HOME, '.config'), 'aprs-panel')
DATA_DIR = os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.join(HOME, '.local', 'share'), 'aprs-panel')

# dziennik ramek i stacji: w katalogu domowym, żeby łatwo go znaleźć
LOG_DIR = os.path.join(HOME, 'aprs-panel')

DEFAULTS = {
    'call': '',
    'lat': None,
    'lon': None,
    'direwolf': {'enabled': True, 'type': 'agwpe', 'host': '127.0.0.1', 'port': 8000},
    'aprsis': {'enabled': False, 'host': 'euro.aprs2.net', 'port': 14580, 'radius': 100},
    'path': 'WIDE2-1',
    'ascii': True,
    'transmit': False,
    'beacon': {'enabled': False, 'minutes': 30, 'symbol': '/-', 'comment': ''},
    'mail': {'enabled': False, 'url': ''},
    'map': 'offline',
    'theme': 'jasny',
    'station_hours': 24,
    'blocked': [],  # znaki, których program nie pokazuje; zmienia je tylko zakładka Blokady
}
CALL = re.compile(r'^[A-Z0-9]{3,6}(-([1-9]|1[0-5]))?$')
HOP = re.compile(r'^[A-Z0-9]{1,6}(-([0-9]|1[0-5]))?$')
URL = re.compile(r'^https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[!-~]*)?$')
HOST = re.compile(r'^[A-Za-z0-9.:_-]{1,253}$')
# nazwy obiektów i znaki z APRS-IS mają różne kształty, więc wystarczy 1-9 drukowalnych znaków
BLOCKED = re.compile(r'^[!-~]([ -~]{0,7}[!-~])?$')
MAX_BLOCKED = 200


class ConfigError(ValueError):
    pass


def _number(value, low, high, name, kind=int):
    try:
        if isinstance(value, bool):
            raise ValueError
        number = kind(value)
    except (TypeError, ValueError, OverflowError):
        raise ConfigError(name + ': wpisz liczbę')
    if not low <= number <= high:
        raise ConfigError('{}: dozwolone od {} do {}'.format(name, low, high))
    return number


def _choice(value, allowed, name):
    if value not in allowed:
        raise ConfigError(name + ': nieznana wartość')
    return value


def _host(value, name):
    value = str(value).strip()
    if not HOST.match(value):
        raise ConfigError(name + ': zły adres')
    return value


def valid_path(value, name='Ścieżka'):
    hops = [h.strip() for h in str(value or '').upper().split(',') if h.strip()]
    if len(hops) > 8 or not all(HOP.match(h) for h in hops):
        raise ConfigError(name + ': wpisz np. WIDE1-1,WIDE2-1')
    total = sum(int(h[-1]) for h in hops if re.match(r'^[A-Z]+[1-7]-[1-7]$', h))
    if total > 3:
        raise ConfigError(name + ': najwyżej 3 powtórzenia, dłuższa ścieżka zapycha kanał')
    return ','.join(hops)


def valid_call(value, name='Znak'):
    call = str(value or '').strip().upper()
    if not CALL.match(call):
        raise ConfigError(name + ': wpisz np. SP3ABC albo SP3ABC-7')
    return call


def valid_blocked(value):
    name = str(value or '').strip().upper()
    if not BLOCKED.match(name):
        raise ConfigError('Blokada: wpisz znak, np. SP3ABC albo SP3ABC-7')
    return name


def is_blocked(blocked, name):
    """Wpis bez końcówki (SP3ABC) obejmuje wszystkie SSID, z końcówką tylko tę jedną."""
    name = str(name or '').upper()
    return bool(name) and (name in blocked or name.partition('-')[0] in blocked)


def validate(raw):
    """Zwraca pełne, sprawdzone ustawienia. Brakujące pola dostają wartości domyślne."""
    if not isinstance(raw, dict):
        raise ConfigError('Złe ustawienia')
    parts = {}
    for key in ('direwolf', 'aprsis', 'beacon', 'mail'):
        part = raw.get(key, {})
        if not isinstance(part, dict):
            raise ConfigError('Złe ustawienia')
        parts[key] = dict(DEFAULTS[key], **part)
    c = dict(DEFAULTS, **raw)
    d, i, b = parts['direwolf'], parts['aprsis'], parts['beacon']
    call = valid_call(c['call']) if str(c['call'] or '').strip() else ''
    symbol, comment = str(b['symbol']), str(b['comment'] or '').strip()
    if not re.match(r'^[/\\0-9A-Z][!-}]$', symbol):
        raise ConfigError('Ikona: nieznany symbol')
    if len(comment) > 43:
        raise ConfigError('Opis beacona: najwyżej 43 znaki')
    mail = {'enabled': bool(parts['mail']['enabled']), 'url': str(parts['mail']['url'] or '').strip()}
    if mail['url'] and not URL.match(mail['url']):
        raise ConfigError('Adres maili: wpisz pełny adres, zaczynający się od https://')
    if mail['enabled'] and not (call and mail['url']):
        raise ConfigError('Maile wymagają znaku i adresu')
    if not isinstance(c['blocked'], list) or len(c['blocked']) > MAX_BLOCKED:
        raise ConfigError('Blokady: najwyżej {} znaków'.format(MAX_BLOCKED))
    lat = lon = None
    if c['lat'] is not None and c['lon'] is not None:
        lat = round(_number(c['lat'], -90, 90, 'Szerokość', float), 6)
        lon = round(_number(c['lon'], -180, 180, 'Długość', float), 6)
    out = {
        'call': call, 'lat': lat, 'lon': lon,
        'direwolf': {
            'enabled': bool(d['enabled']),
            'type': _choice(d['type'], ('agwpe', 'kiss'), 'Rodzaj połączenia'),
            'host': _host(d['host'], 'Adres Direwolfa'),
            'port': _number(d['port'], 1, 65535, 'Port Direwolfa'),
        },
        'aprsis': {
            'enabled': bool(i['enabled']),
            'host': _host(i['host'], 'Serwer APRS-IS'),
            'port': _number(i['port'], 1, 65535, 'Port APRS-IS'),
            'radius': _number(i['radius'], 1, 1000, 'Promień'),
        },
        'path': valid_path(c['path']),
        'ascii': bool(c['ascii']),
        'transmit': bool(c['transmit']),
        'beacon': {
            'enabled': bool(b['enabled']),
            'minutes': _number(b['minutes'], 10, 1440, 'Odstęp beacona'),
            'symbol': symbol,
            'comment': comment,
        },
        'mail': mail,
        'blocked': sorted(set(valid_blocked(n) for n in c['blocked'])),
        'map': _choice(c['map'], ('offline', 'online', 'prosta'), 'Mapa'),
        'theme': _choice(c['theme'], ('jasny', 'ciemny', 'aprsdroid', 'wojskowy'), 'Wygląd'),
        'station_hours': _number(c['station_hours'], 1, 168, 'Czas pamiętania stacji'),
    }
    if out['aprsis']['enabled'] and (not call or lat is None):
        raise ConfigError('APRS-IS wymaga znaku i pozycji stacji')
    if out['transmit'] and not call:
        raise ConfigError('Nadawanie wymaga znaku')
    if out['beacon']['enabled'] and (not call or lat is None):
        raise ConfigError('Beacon wymaga znaku i pozycji stacji')
    return out


def load(path):
    try:
        with open(path, encoding='utf-8') as f:
            return validate(json.load(f))
    except FileNotFoundError:
        return validate({})
    except (ValueError, OSError) as e:
        print('Pomijam uszkodzone ustawienia {}: {}'.format(path, e))
        return validate({})


def save(path, config):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
