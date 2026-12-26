"""Biblioteka wysłanych obrazków: oryginały plików i małe miniatury do listy w okienku wysyłania."""
import base64
import hashlib
import os
import re

MAX = 25 * 1024 * 1024  # największy oryginał
MAX_THUMB = 100 * 1024
KINDS = {'png': 'image/png', 'jpg': 'image/jpeg', 'gif': 'image/gif', 'bmp': 'image/bmp',
         'webp': 'image/webp', 'svg': 'image/svg+xml'}
NAME = re.compile(r'^([0-9a-f]{16})(?:-([A-Za-z0-9 _-]{1,60}))?\.(png|jpg|gif|bmp|webp|svg)$')
ASCII = str.maketrans('ąćęłńóśźżĄĆĘŁŃÓŚŹŻ', 'acelnoszzACELNOSZZ')  # nazwy plików bez względu na ustawienia języka


def kind(data):
    """Rodzaj obrazka po zawartości, nie po nazwie; None, gdy to nie obrazek."""
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if data.startswith((b'GIF87a', b'GIF89a')):
        return 'gif'
    if data.startswith(b'BM'):
        return 'bmp'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    head = data[:1024].lstrip()
    if head.startswith(b'<') and b'<svg' in head:
        return 'svg'
    return None


def _decode(text, most):
    if not isinstance(text, str) or len(text) > (most + 2) // 3 * 4:
        raise ValueError('Plik jest za duży')
    try:
        return base64.b64decode(text.encode('ascii'), validate=True)
    except ValueError:  # binascii.Error to jego odmiana
        raise ValueError('Uszkodzone dane pliku')


def _stored(folder):
    try:
        return [n for n in os.listdir(folder) if NAME.match(n)]
    except OSError:
        return []


def _thumb(folder, name):
    return os.path.join(folder, 'mini', name + '.jpg')


def _write(path, data):
    with open(path + '.part', 'wb') as f:
        f.write(data)
    os.replace(path + '.part', path)


def add(folder, title, data, thumb):
    """Zapisuje oryginał (ten sam plik tylko raz, wraca na początek listy). Zwraca nazwę."""
    data, thumb = _decode(data, MAX), _decode(thumb, MAX_THUMB)
    ext = kind(data)
    if not ext or kind(thumb) != 'jpg':
        raise ValueError('Tego rodzaju pliku nie przechowuję')
    stem = hashlib.sha256(data).hexdigest()[:16]
    name = next((n for n in _stored(folder) if n.startswith(stem)), None)
    if not name:
        title = os.path.splitext(title if isinstance(title, str) else '')[0].translate(ASCII)
        title = re.sub(r'[^A-Za-z0-9 _-]+', '_', title).strip()[:60]
        name = stem + ('-' + title if title else '') + '.' + ext
    os.makedirs(os.path.join(folder, 'mini'), exist_ok=True)
    path = os.path.join(folder, name)
    if os.path.exists(path):
        os.utime(path, None)
    else:
        _write(path, data)
    _write(_thumb(folder, name), thumb)
    return name


def entries(folder):
    """Od ostatnio wysłanego."""
    found = []
    for name in _stored(folder):
        try:
            found.append((os.path.getmtime(os.path.join(folder, name)), name))
        except OSError:
            pass
    return [{'name': name, 'title': NAME.match(name).group(2) or 'bez nazwy'} for _, name in sorted(found, reverse=True)]


def read(folder, name, thumb=False):
    """Zwraca (treść, typ) albo None. Nazwa musi pasować do wzorca, więc nie wyjdzie poza katalog."""
    match = NAME.match(name)
    if not match:
        return None
    try:
        with open(_thumb(folder, name) if thumb else os.path.join(folder, name), 'rb') as f:
            return f.read(), 'image/jpeg' if thumb else KINDS[match.group(3)]
    except OSError:
        return None


def remove(folder, name):
    if not isinstance(name, str) or not NAME.match(name):
        return
    for path in (os.path.join(folder, name), _thumb(folder, name)):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
