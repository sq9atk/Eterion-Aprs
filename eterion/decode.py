"""Treść ramki APRS na słownik zrozumiały dla reszty programu."""
import os
import re
import sys
import warnings

from .ax25 import Frame, FrameError, parse_tnc2
from .programs import program

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vendor'))
with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    import aprslib  # noqa: E402

KINDS = {
    'uncompressed': 'pozycja', 'compressed': 'pozycja', 'mic-e': 'pozycja',
    'object': 'obiekt', 'message': 'wiadomosc', 'bulletin': 'biuletyn', 'announcement': 'biuletyn',
    'group-bulletin': 'biuletyn', 'status': 'status', 'wx': 'pogoda', 'telemetry-message': 'telemetria',
}
WEATHER = ('temperature', 'humidity', 'pressure', 'wind_direction', 'wind_speed', 'wind_gust',
           'rain_1h', 'rain_24h', 'rain_since_midnight')
ITEM = re.compile(r'^\)([^!_]{3,9})([!_])(.*)$', re.S)
GRID = re.compile(r'^\[([A-R]{2}[0-9]{2}([A-X]{2})?)\](.*)$', re.S | re.I)  # beacon z lokatorem (dawny typ)


def _grid(out, locator, comment):
    """Środek kwadratu lokatora."""
    a, b, c, d = locator.upper()[:4]
    lon, lat = (ord(a) - 65) * 20 - 180 + int(c) * 2, (ord(b) - 65) * 10 - 90 + int(d)
    if len(locator) == 6:
        e, f = locator.upper()[4:]
        lon, lat = lon + (ord(e) - 65 + 0.5) / 12, lat + (ord(f) - 65 + 0.5) / 24
    else:
        lon, lat = lon + 1, lat + 0.5
    out.update(kind='pozycja', lat=round(lat, 6), lon=round(lon, 6), comment=comment.strip())


def _endless(value):
    """inf, NaN albo liczba za duża na float."""
    return isinstance(value, (int, float)) and not -sys.float_info.max <= value <= sys.float_info.max


def finite(value):
    """Kopia bez takich liczb: JSON z nimi wywraca stronę. W listach zostaje po nich None."""
    if isinstance(value, dict):
        out = dict((k, finite(v)) for k, v in value.items() if not _endless(v))
        if 'EQNS' in out:  # zepsuty przelicznik kanału zastępuje „bez przeliczania”
            out['EQNS'] = [[0, 1, 0] if any(_endless(n) for n in e) else list(e) for e in value['EQNS']]
        return out
    if isinstance(value, (list, tuple)):
        return [None if _endless(v) else finite(v) for v in value]
    return value


def decode(frame):
    return finite(_decode(frame))


def _decode(frame):
    """Zwraca słownik z kluczem `kind`; `name` to stacja albo obiekt, którego ramka dotyczy."""
    text = frame.text_info()
    if text.startswith('}'):
        return _third_party(frame, text)
    out = {'kind': 'inne', 'name': frame.src, 'sender': frame.src}
    app = program(frame.dst, text)
    if app:
        out['app'] = app
    if text.startswith('$'):
        _nmea(out, text)
        return out
    if text.startswith('T#'):
        out['kind'] = 'telemetria'
        out['comment'] = text[2:].strip()
        report = _t_report(out['comment'])
        if report:
            out['telemetry'] = report
        return out
    grid = GRID.match(text)
    if grid:
        _grid(out, grid.group(1), grid.group(3))
        return out
    if text.startswith(('<', '?')):  # możliwości stacji i zapytanie: aprslib ich nie zna
        out['comment'] = text[1:].strip() if text[0] == '<' else text.strip()
        return out
    item = ITEM.match(text)
    if item:
        text = '!' + item.group(3)
    try:
        data = aprslib.parse('{}>{}:{}'.format(frame.src, frame.dst, text))
    except Exception:  # także ParseError i UnknownFormat; niezaufane dane: błąd biblioteki nie może zatrzymać odbioru
        data = {}
    out['kind'] = KINDS.get(data.get('format'), 'inne')
    _position(out, data)
    msg = _messaging(out['kind'], text, data)
    if msg is not None:
        out['msg'] = msg
    if out['kind'] == 'pozycja' and 'lat' not in out:
        out['kind'] = 'inne'
    if item:
        out['kind'] = 'obiekt'
        out['name'] = item.group(1).strip()
        out['alive'] = item.group(2) == '!'
    elif out['kind'] == 'obiekt':
        out['name'] = data['object_name'].strip() or frame.src
        out['alive'] = bool(data.get('alive', True))
    weather = dict((k, round(data['weather'][k], 1)) for k in WEATHER if k in data.get('weather', {}))
    if weather:
        out['weather'] = weather
        if out.get('symbol', '')[1:] == '_' and 'speed' in out:
            # w ramce pogodowej to pole jest wiatrem w milach na godzinę, a biblioteka czyta węzły
            weather['wind_direction'] = out.pop('course', 0)
            weather['wind_speed'] = round(data['speed'] / 1.852 * 0.44704, 1)
            del out['speed']
    report = _telemetry(data.get('telemetry'), text)
    if report:
        out['telemetry'] = report
    if out['kind'] == 'telemetria':
        # opis kanałów: ramka PARM, UNIT, EQNS albo BITS adresowana do stacji, której dotyczy
        tdef = dict((k, data['t' + k]) for k in ('PARM', 'UNIT', 'EQNS', 'BITS') if 't' + k in data)
        if tdef and data.get('addresse'):
            if 'BITS' in tdef:
                tdef['title'] = data.get('title', '')
            out['tdef'] = tdef
            out['to'] = data['addresse'].strip().upper()
    if out['kind'] == 'status':
        out['comment'] = data.get('status', '')
    if out['kind'] in ('wiadomosc', 'biuletyn'):
        out['to'] = data.get('addresse') or 'BLN' + str(data.get('bid', ''))
        out['body'] = text
        out['text'] = data.get('message_text') or data.get('response', '')
    return out


NUMBER = re.compile(r'-?(\d{1,9}(\.\d{0,6})?|\.\d{1,6})$')


def _t_report(body):
    """Ramka T#: numer, do pięciu kanałów analogowych i osiem bitów."""
    if body.startswith('MIC'):
        body = 'MIC,' + body[3:].lstrip(',')
    parts = [p.strip() for p in body.split(',')]
    vals = [float(p) if NUMBER.match(p) else None for p in parts[1:6]]
    bits = re.match(r'[01]{8}', parts[6]) if len(parts) > 6 else None
    return _report(parts[0][:5], vals, bits.group(0) if bits else None)


def _telemetry(data, text):
    """Telemetria dołączona do pozycji: base91 w komentarzu albo szesnastkowa z Mic-E."""
    if isinstance(data, list):
        # dwa kanały w Mic-E to według specyfikacji pierwszy i trzeci
        return _report('', [data[0], None, data[1]] if len(data) == 2 else data, None)
    if not data:
        return None
    # biblioteka dopełnia brakujące kanały i bity zerami, więc liczbę nadanych bierzemy z długości pola
    field = re.search(r'\|([!-{]{4,14})\|', text)
    sent = len(field.group(1)) // 2 - 1 if field else 0
    return _report(str(data.get('seq', '')), data.get('vals', [])[:sent], data.get('bits') if sent > 5 else None)


def _report(seq, vals, bits):
    while vals and vals[-1] is None:
        vals = vals[:-1]
    if not vals and not bits:
        return None
    out = {'seq': seq, 'vals': list(vals)}
    if bits:
        out['bits'] = bits
    return out


def _messaging(kind, text, data):
    """Czy nadawca przyjmuje wiadomości: True, False albo None, gdy z ramki tego nie wiadomo."""
    if kind == 'wiadomosc':
        return True  # sam pisze albo potwierdza
    if kind not in ('pozycja', 'pogoda') and data.get('format') not in ('uncompressed', 'compressed', 'mic-e'):
        return None
    if data.get('format') == 'mic-e':
        # rodzaj urządzenia zapisany na początku komentarza (mic-e-types.txt)
        mark = text[9:10]
        if mark in ('>', ']', '`'):
            return True
        return False if mark == "'" else None
    if text[:1] in ('=', '@'):
        return True
    return False if text[:1] in ('!', '/') else None


def _position(out, data):
    lat, lon = data.get('latitude'), data.get('longitude')
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return
    if abs(lat) < 0.01 and abs(lon) < 0.01:  # GPS bez pozycji
        return
    out['lat'], out['lon'] = round(lat, 6), round(lon, 6)
    out['symbol'] = (data.get('symbol_table') or '/') + (data.get('symbol') or '/')
    for key in ('course', 'speed', 'altitude'):
        if data.get(key) is not None:
            out[key] = int(round(data[key]))
    if data.get('comment'):
        out['comment'] = data['comment'].strip()


def _third_party(frame, text):
    try:
        inner = parse_tnc2(text[1:].encode('utf-8'))
    except FrameError:
        return {'kind': 'inne', 'name': frame.src, 'sender': frame.src}
    if inner.info.startswith(b'}'):
        return {'kind': 'inne', 'name': frame.src, 'sender': frame.src}
    out = decode(Frame(inner.src, inner.dst, [], inner.info))
    out['gate'] = frame.src
    return out


def _nmea(out, text):
    body = text[1:].split('*')
    if len(body) == 2:
        check = 0
        for c in body[0]:
            check ^= ord(c)
        if body[1].strip()[:2].upper() != '{:02X}'.format(check & 255):
            return
    f = body[0].split(',')
    try:
        if f[0] == 'GPRMC' and f[2] == 'A':
            pos, extra = f[3:7], {'speed': int(float(f[7] or 0) * 1.852 + .5), 'course': int(float(f[8] or 0))}
        elif f[0] == 'GPGGA' and f[6] != '0':
            pos, extra = f[2:6], {'altitude': int(float(f[9] or 0))}
        elif f[0] == 'GPGLL' and (len(f) < 7 or f[6] == 'A'):
            pos, extra = f[1:5], {}
        else:
            return
        lat = int(pos[0][:2]) + float(pos[0][2:]) / 60
        lon = int(pos[2][:3]) + float(pos[2][3:]) / 60
    except (ValueError, IndexError, OverflowError):  # Overflow: „inf” zamiast liczby
        return
    _position(out, dict(extra, latitude=-lat if pos[1] == 'S' else lat, longitude=-lon if pos[3] == 'W' else lon))
    if 'lat' in out:
        out['kind'] = 'pozycja'
