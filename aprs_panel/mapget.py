"""Wycina mapę Polski z dziennego pliku Protomaps (dane OpenStreetMap) do jednego pliku PMTiles.

Pobieranie można przerwać; ponowne uruchomienie dokończy plik.
"""
import bisect
import gzip
import json
import math
import os
import struct
import time
import urllib.error
import urllib.request

BUILDS = 'https://build.protomaps.com/{}.pmtiles'
MIRROR = 'https://s3.us-west-2.amazonaws.com/us-west-2.opendata.source.coop/protomaps/openstreetmap/v4.pmtiles'
HEADER = struct.Struct('<7sB11QBBBBBBiiiiBii')
GAP = 512 * 1024      # tyle zbędnych bajtów wolno pobrać, żeby połączyć dwa kawałki
CHUNK = 16 * 1024 * 1024
LEAF = 4096
# Zgrubny obrys Polski z zapasem kilkunastu kilometrów (długość, szerokość)
POLAND = (
    (13.8, 53.6), (14.0, 54.2), (15.3, 54.6), (16.7, 54.95), (18.3, 55.05), (19.2, 54.7), (19.9, 54.65),
    (22.8, 54.6), (23.6, 54.25), (24.0, 53.5), (24.2, 52.7), (23.95, 52.1), (23.9, 51.4), (24.4, 50.9),
    (24.3, 50.4), (23.3, 49.9), (23.1, 49.3), (23.0, 48.85), (22.3, 48.9), (21.4, 49.2), (20.8, 49.1),
    (20.1, 49.0), (19.2, 49.2), (18.6, 49.3), (17.9, 49.8), (17.4, 50.05), (16.6, 49.95), (16.0, 50.35),
    (15.2, 50.6), (14.6, 50.7), (14.65, 51.6), (14.4, 52.2), (13.95, 52.7), (13.95, 53.1), (14.2, 53.4),
)


class MapError(Exception):
    pass


def _inside(x, y, polygon):
    result = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            result = not result
        j = i
    return result


def tile_id(z, x, y):
    """Numer kafelka na krzywej Hilberta, wg specyfikacji PMTiles 3."""
    total = ((1 << (2 * z)) - 1) // 3
    d = 0
    s = (1 << z) >> 1
    while s:
        rx = 1 if x & s else 0
        ry = 1 if y & s else 0
        d += s * s * ((3 * rx) ^ ry)
        if not ry:
            if rx:
                x, y = s - 1 - x, s - 1 - y
            x, y = y, x
        s >>= 1
    return total + d


def wanted_tiles(polygon, maxzoom):
    """Kafelki stykające się z obrysem (małe skale: cały prostokąt)."""
    out = []
    for z in range(maxzoom + 1):
        n = 1 << z
        pts = [((lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
               for lon, lat in polygon]
        x0, x1 = int(min(p[0] for p in pts)), int(max(p[0] for p in pts))
        y0, y1 = int(min(p[1] for p in pts)), int(max(p[1] for p in pts))
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                if z < 9 or _inside(x + .5, y + .5, pts):
                    out.append(tile_id(z, x, y))
    out.sort()
    return out


def read_directory(data):
    data = gzip.decompress(data)
    pos = 0

    def number():
        nonlocal pos
        shift = value = 0
        while True:
            b = data[pos]
            pos += 1
            value |= (b & 127) << shift
            if b < 128:
                return value
            shift += 7
    count = number()
    ids, last = [], 0
    for _ in range(count):
        last += number()
        ids.append(last)
    runs = [number() for _ in range(count)]
    lengths = [number() for _ in range(count)]
    entries = []
    for i in range(count):
        v = number()
        offset = entries[-1][1] + entries[-1][2] if v == 0 and i else v - 1
        entries.append((ids[i], offset, lengths[i], runs[i]))
    return entries


def write_directory(entries):
    out = bytearray()

    def number(v):
        while v > 127:
            out.append(v & 127 | 128)
            v >>= 7
        out.append(v)
    number(len(entries))
    last = 0
    for e in entries:
        number(e[0] - last)
        last = e[0]
    for column in (3, 2):
        for e in entries:
            number(e[column])
    end = None
    for e in entries:
        number(0 if e[1] == end else e[1] + 1)
        end = e[1] + e[2]
    return gzip.compress(bytes(out))


class Remote(object):
    def __init__(self, url):
        self.url = url

    def read(self, offset, length, tries=6):
        request = urllib.request.Request(self.url, headers={
            'Range': 'bytes={}-{}'.format(offset, offset + length - 1), 'User-Agent': 'aprs-panel'})
        for attempt in range(tries):
            try:
                with urllib.request.urlopen(request, timeout=60) as r:
                    if r.status != 206:
                        raise MapError('Serwer map nie obsługuje pobierania fragmentów')
                    data = r.read()
                if len(data) == length:
                    return data
            except urllib.error.HTTPError as e:
                if e.code < 500:
                    raise MapError('Serwer map odpowiedział kodem {}'.format(e.code))
            except OSError as e:
                if attempt == tries - 1:
                    raise MapError('Brak połączenia z serwerem map: {}'.format(e))
            time.sleep(min(2 ** attempt, 20))
        raise MapError('Pobieranie wciąż się urywa, spróbuj później')


def latest_build():
    """Najnowszy plik dzienny, a gdy ich serwer nie działa, starsza kopia zapasowa."""
    days = [time.strftime('%Y%m%d', time.gmtime(time.time() - d * 86400)) for d in range(4)]
    for url in [BUILDS.format(d) for d in days] + [MIRROR]:
        try:
            Remote(url).read(0, 7, tries=1)
            return url
        except MapError as e:
            error = e
    raise error


def plan(remote, polygon, maxzoom):
    """Zwraca (początek pliku, lista kawałków (skąd, dokąd, ile)), wszystko deterministycznie."""
    h = list(HEADER.unpack(remote.read(0, 127)))
    if h[0] != b'PMTiles' or h[1] != 3 or h[14] != 2:
        raise MapError('Nieznany format pliku z mapą')
    root_at, root_len, meta_at, meta_len, leaf_at, _, data_at = h[2:9]
    maxzoom = min(maxzoom, h[18])
    wanted = wanted_tiles(polygon, maxzoom)
    metadata = remote.read(meta_at, meta_len)
    picked = []

    def overlaps(first, after):
        i = bisect.bisect_left(wanted, first)
        return i < len(wanted) and wanted[i] < after

    def walk(directory):
        leaves = []
        for i, (tid, offset, length, run) in enumerate(directory):
            if run:
                a = bisect.bisect_left(wanted, tid)
                b = bisect.bisect_left(wanted, tid + run)
                for t in wanted[a:b]:
                    if picked and picked[-1][1] == offset and picked[-1][0] + picked[-1][3] == t:
                        picked[-1][3] += 1
                    else:
                        picked.append([t, offset, length, 1])
            else:
                after = directory[i + 1][0] if i + 1 < len(directory) else 1 << 63
                if overlaps(tid, after):
                    leaves.append((leaf_at + offset, length))
        for start, size, parts in merge(leaves):
            block = remote.read(start, size)
            for at, length in parts:
                walk(read_directory(block[at - start:at - start + length]))
    walk(read_directory(remote.read(root_at, root_len)))
    if not picked:
        raise MapError('W pliku z mapą nie ma tego obszaru')

    places, pieces, end = {}, [], 0
    entries = []
    for t, offset, length, run in picked:
        if offset not in places:
            places[offset] = end
            pieces.append((data_at + offset, end, length))
            end += length
        entries.append((t, places[offset], length, run))
    leaves, root = b'', []
    for i in range(0, len(entries), LEAF):
        leaf = write_directory(entries[i:i + LEAF])
        root.append((entries[i][0], len(leaves), len(leaf), 0))
        leaves += leaf
    root = write_directory(root)
    lons, lats = [p[0] for p in polygon], [p[1] for p in polygon]
    h[2:13] = [127, len(root), 127 + len(root), meta_len, 127 + len(root) + meta_len, len(leaves),
               127 + len(root) + meta_len + len(leaves), end, len(wanted), len(entries), len(pieces)]
    h[13] = 1
    h[17:19] = [0, maxzoom]
    h[19:23] = [int(v * 1e7) for v in (min(lons), min(lats), max(lons), max(lats))]
    h[23:26] = [6, int(sum(lons) / len(lons) * 1e7), int(sum(lats) / len(lats) * 1e7)]
    return HEADER.pack(*h) + root + metadata + leaves, pieces


def merge(parts, gap=GAP, limit=CHUNK):
    """Łączy bliskie kawałki (początek, długość) w jedno zapytanie."""
    group = []
    for part in parts:
        if group:
            start, end = group[0][0], group[-1][0] + group[-1][1]
            if not 0 <= part[0] - end <= gap or part[0] + part[1] - start > limit:
                yield start, end - start, group
                group = []
        group.append(part)
    if group:
        yield group[0][0], group[-1][0] + group[-1][1] - group[0][0], group


def download(target, maxzoom=14, url=None, polygon=POLAND, progress=None, stopped=lambda: False):
    """`progress(pobrane, całość)` w bajtach. Zwraca False, gdy przerwano."""
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    part, note = target + '.part', target + '.json'
    try:
        with open(note) as f:
            saved = json.load(f)
        if saved['zoom'] == maxzoom and (url is None or url == saved['url']):
            Remote(saved['url']).read(0, 7, tries=2)
            url = saved['url']
        else:
            raise ValueError
    except (OSError, ValueError, KeyError, MapError):
        if os.path.exists(part):
            os.remove(part)
        url = url or latest_build()
    remote = Remote(url)
    head, pieces = plan(remote, polygon, maxzoom)
    total = len(head) + pieces[-1][1] + pieces[-1][2]
    free = os.statvfs(os.path.dirname(os.path.abspath(target)))
    done = os.path.getsize(part) if os.path.exists(part) else 0
    if free.f_bavail * free.f_frsize < total - done + 50 * 1024 * 1024:
        raise MapError('Za mało miejsca na dysku, mapa potrzebuje {:.1f} GB'.format(total / 1e9))
    with open(note, 'w') as f:
        json.dump({'url': url, 'zoom': maxzoom}, f)
    with open(part, 'r+b' if done else 'wb') as f:
        # wznawiamy od ostatniego kafelka zapisanego w całości
        first = 0
        if done > len(head):
            first = bisect.bisect_right([p[1] + p[2] for p in pieces], done - len(head))
        position = len(head) + (pieces[first][1] if first < len(pieces) else total - len(head))
        f.seek(0)
        f.write(head)
        f.seek(position)
        f.truncate()
        for start, size, group in merge([(p[0], p[2]) for p in pieces[first:]]):
            if stopped():
                return False
            block = remote.read(start, size)
            for at, length in group:
                f.write(block[at - start:at - start + length])
                position += length
            f.flush()
            if progress:
                progress(position, total)
        os.fsync(f.fileno())
    if position != total:
        raise MapError('Plik z mapą jest niekompletny')
    os.replace(part, target)
    os.remove(note)
    return True
