"""Ustawienia w pliku JSON."""
import json
import os
import re

HOME = os.path.expanduser('~')
CONFIG_DIR = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.join(HOME, '.config'), 'aprs-panel')
DATA_DIR = os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.join(HOME, '.local', 'share'), 'aprs-panel')

DEFAULTS = {
    'call': '',
    'lat': None,
    'lon': None,
    'direwolf': {'enabled': True, 'type': 'agwpe', 'host': '127.0.0.1', 'port': 8000},
    'aprsis': {'enabled': False, 'host': 'euro.aprs2.net', 'port': 14580, 'radius': 100},
    'map': 'offline',
    'theme': 'jasny',
    'station_hours': 24,
}
CALL = re.compile(r'^[A-Z0-9]{3,6}(-([1-9]|1[0-5]))?$')
HOST = re.compile(r'^[A-Za-z0-9.:_-]{1,253}$')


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


def validate(raw):
    """Zwraca pełne, sprawdzone ustawienia. Brakujące pola dostają wartości domyślne."""
    if not isinstance(raw, dict):
        raise ConfigError('Złe ustawienia')
    parts = {}
    for key in ('direwolf', 'aprsis'):
        part = raw.get(key, {})
        if not isinstance(part, dict):
            raise ConfigError('Złe ustawienia')
        parts[key] = dict(DEFAULTS[key], **part)
    c = dict(DEFAULTS, **raw)
    d, i = parts['direwolf'], parts['aprsis']
    call = str(c['call'] or '').strip().upper()
    if call and not CALL.match(call):
        raise ConfigError('Znak: wpisz np. SP3ABC albo SP3ABC-7')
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
        'map': _choice(c['map'], ('offline', 'online'), 'Mapa'),
        'theme': _choice(c['theme'], ('jasny', 'ciemny'), 'Wygląd'),
        'station_hours': _number(c['station_hours'], 1, 168, 'Czas pamiętania stacji'),
    }
    if out['aprsis']['enabled'] and (not call or lat is None):
        raise ConfigError('APRS-IS wymaga znaku i pozycji stacji')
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
