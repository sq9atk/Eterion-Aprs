"""Dostęp zdalny (z telefonu albo innego komputera): ta sama strona na osobnym porcie (domyślnie o jeden wyższym), po haśle.

Domyślnie wyłączony. Główny serwer dalej słucha tylko na 127.0.0.1. Ten wpuszcza adresy prywatne, a publiczne tylko
po włączeniu „z internetu”, i nie pozwala zmieniać niczego, co dotyczy samego komputera (tryb pracy, aktualizacja,
restart, ten dostęp). Połączenie nie jest szyfrowane: z internetu hasło i ciasteczko idą otwartym tekstem.
"""
import hashlib
import hmac
import http.cookies
import ipaddress
import json
import os
import socket
import subprocess
import threading
import time
import urllib.parse

from . import config, dzwiek, web
from .config import ConfigError

DAYS = 30        # tyle pamięta zalogowany telefon
DEVICES = 20     # najwyżej tylu zalogowanych
ROUNDS = 100000  # na słabym komputerze ok. pół sekundy na próbę
TRIES, TRIES_ALL = 5, 30  # błędnych haseł na minutę: z jednego adresu i razem
SHORTEST = 8
COOKIE = 'eterion'
# z plików i adresów /tryb/ telefon potrzebuje tylko tych
OPEN = ('/tryb/stan', '/tryb/pasek-tryb.js', '/tryb/wybor.js', '/tryb/wybor.css', '/tryb/aktualizacja.js', '/tryb/dostep.js',
        '/tryb/wyglad.js', '/tryb/instrukcja.pdf', '/tryb/manual.pdf')
ICONS = ('/icon.svg', '/apple-touch-icon.png')  # bez hasła, żeby zakładka miała ikonę już przy logowaniu
PAGE = '''<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Eterion APRS</title><link rel="icon" href="/icon.svg"><link rel="apple-touch-icon" href="/apple-touch-icon.png"><style>
body { margin: 0; background: #071a29; color: #e6f4fa; font: 18px/1.4 sans-serif; }
form { max-width: 20em; margin: 18vh auto 0; padding: 0 1.2em; }
input, button { box-sizing: border-box; width: 100%%; margin-top: .7em; padding: .7em; border: 1px solid #54809a; border-radius: 4px; font: inherit; }
button { border: 0; background: #ffb454; color: #071a29; font-weight: bold; }
p { color: #ffb454; min-height: 1.4em; }
</style></head><body><form method="post" action="/logowanie"><h1>Eterion APRS</h1>
<label for="h">Hasło</label><input id="h" name="haslo" type="text" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" autofocus required>
<button>Zaloguj</button><p role="alert">%s</p></form></body></html>'''


def private(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.version == 4 and (ip.is_private or ip.is_link_local)


def own(client, server):
    """Ten sam komputer wszedł przez swój adres w sieci: źródło i cel połączenia są te same."""
    return client == server and not client.startswith('127.')


def addresses():
    try:
        out = subprocess.check_output(['hostname', '-I'], stderr=subprocess.DEVNULL, timeout=5).decode()
    except (OSError, subprocess.SubprocessError):
        return []
    return [a for a in out.split() if private(a)]


def _hex(data):  # bytes.hex() jest dopiero od Pythona 3.5
    return ''.join('%02x' % b for b in data)


def _hash(password, salt):
    return _hex(hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), ROUNDS))


def _digest(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _random():
    return _hex(os.urandom(32))


class Access(object):
    def __init__(self, main, path=None):
        self.main = main
        self.path = path or os.path.join(config.DIR, 'dostep.json')
        self.lock = threading.Lock()
        self.server = None
        self.error = ''
        self.wrong = []  # (czas, adres) błędnych haseł z ostatniej minuty
        self.data = {'enabled': False, 'internet': False, 'port': 0, 'salt': '', 'hash': '', 'devices': {}}
        try:
            with open(self.path, encoding='utf-8') as f:
                saved = json.load(f)
            self.data.update((k, saved[k]) for k, v in list(self.data.items()) if type(saved.get(k)) is type(v))
        except (OSError, ValueError, AttributeError):
            pass

    def _save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        temporary = self.path + '.tmp'
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            json.dump(self.data, f)
        os.replace(temporary, self.path)

    def port(self):
        return self.data['port'] or self.default_port()

    def default_port(self):
        return self.main.server_address[1] + 1

    def status(self):
        return {'enabled': self.data['enabled'], 'internet': self.data['internet'], 'port': self.port(), 'default': self.default_port(), 'password': bool(self.data['hash']), 'error': self.error,
                'devices': len(self.data['devices']),
                'addresses': ['http://{}:{}/'.format(a, self.port()) for a in addresses()] if self.server else []}

    def change(self, data):
        password = data.get('password')
        port = data.get('port', self.data['port']) or 0  # 0: domyślny, idzie za portem strony
        if type(port) is not int or port and not 1024 <= port <= 65535 or port == self.main.server_address[1]:
            raise ConfigError('Port musi być liczbą od 1024 do 65535, inną niż {}'.format(self.main.server_address[1]))
        port = 0 if port == self.default_port() else port
        with self.lock:
            if password:
                if not isinstance(password, str) or not SHORTEST <= len(password) <= 200:
                    raise ConfigError('Hasło musi mieć co najmniej {} znaków'.format(SHORTEST))
                salt = _random()
                self.data.update(salt=salt, hash=_hash(password, salt), devices={})
            if data.get('enabled') is True and not self.data['hash']:
                raise ConfigError('Najpierw wpisz hasło')
            self.data['enabled'] = data.get('enabled') is True
            closed = self.data['internet'] and data.get('internet') is False
            self.data['internet'] = data.get('internet', self.data['internet']) is True
            moved, self.data['port'] = port != self.data['port'], port
            self._save()
        if password or closed or moved:
            self.stop()  # nowe hasło, port i odcięcie internetu rozłączają także już połączonych
        self.apply()

    def apply(self):
        if not self.data['enabled']:
            return self.stop()
        if self.server or not self.data['hash']:
            return
        self.error = ''
        try:
            self.server = LanServer(('0.0.0.0', self.port()), self)
        except OSError as e:
            self.error = 'Port {} jest zajęty: {}'.format(self.port(), e.strerror or e)
            return
        threading.Thread(target=self.server.serve_forever, name='dostep', daemon=True).start()

    def stop(self):
        server, self.server, self.error = self.server, None, ''
        if server:
            server.shutdown()
            server.server_close()
            server.drop()

    def login(self, password, address):
        """Nowy klucz do ciasteczka albo None. Zgłasza ConfigError przy zbyt wielu próbach."""
        with self.lock:  # po kolei, żeby zgadywanie nie zajęło całego procesora
            now = time.time()
            self.wrong = [w for w in self.wrong if now - w[0] < 60]
            # razem osobno dla sieci lokalnej i internetu, żeby zgadujący z zewnątrz nie zablokował domowników
            if sum(private(w[1]) == private(address) for w in self.wrong) >= TRIES_ALL or sum(w[1] == address for w in self.wrong) >= TRIES:
                raise ConfigError('Za dużo błędnych prób. Spróbuj za minutę')
            if not self.data['hash'] or len(password) > 200 \
                    or not hmac.compare_digest(_hash(password, self.data['salt']), self.data['hash']):
                self.wrong.append((now, address))
                return None
            token = _random()
            devices = sorted(((e, d) for d, e in self.data['devices'].items() if e > now), reverse=True)[:DEVICES - 1]
            self.data['devices'] = dict((d, e) for e, d in devices)
            self.data['devices'][_digest(token)] = now + DAYS * 86400
            self._save()
            return token

    def valid(self, token):
        return bool(token) and self.data['devices'].get(_digest(token), 0) > time.time()


# Połączenia naraz: z jednego adresu i razem. Każde to osobny wątek, także przed zalogowaniem.
PER_ADDRESS, CONNECTIONS = 16, 64


class LanServer(web.ThreadingMixIn, web.HTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def __init__(self, address, access):
        self.access = access
        self.open = {}  # połączenie -> adres
        super(LanServer, self).__init__(address, LanHandler)

    def __getattr__(self, name):  # silnik, tunel, mapa i reszta są wspólne z głównym serwerem
        if name in ('access', 'open'):
            raise AttributeError(name)
        return getattr(self.access.main, name)

    def verify_request(self, request, client_address):
        address = client_address[0]
        others = list(self.open.values())
        return (private(address) or self.access.data['internet']) and len(others) < CONNECTIONS and others.count(address) < PER_ADDRESS

    def process_request(self, request, client_address):
        self.open[request] = client_address[0]
        super(LanServer, self).process_request(request, client_address)

    def shutdown_request(self, request):
        self.open.pop(request, None)
        super(LanServer, self).shutdown_request(request)

    def drop(self):
        for s in list(self.open):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def handle_error(self, request, client_address):
        pass


class LanHandler(web.Handler):
    timeout = 20  # niedokończone zapytanie nie może długo zajmować miejsca

    def _client(self):
        return None

    def _allowed(self):
        """W samej sieci lokalnej tylko adres liczbowy: nazwa mogłaby należeć do obcej strony (DNS rebinding).

        Z internetu dozwolona jest każda (np. DynDNS), bo i tak można wejść wprost, a ciasteczko nie przejdzie na obcą."""
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        return (self.server.access.data['internet'] or private(urllib.parse.urlsplit('//' + host).hostname or '')) \
            and (origin is None or urllib.parse.urlsplit(origin).netloc == host)

    def _logged(self):
        try:
            cookie = http.cookies.SimpleCookie(self.headers.get('Cookie', '')).get(COOKIE)
        except http.cookies.CookieError:
            return False
        return self.server.access.valid(cookie and cookie.value)

    def _login_page(self, code=200, text=''):
        self._send(code, (PAGE % text).encode('utf-8'), 'text/html; charset=utf-8')

    def do_GET(self):
        if not self._allowed():
            return self._send(403, {'error': 'Niedozwolony adres'})
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        # na tym komputerze pełna strona lokalna, a nie okrojona i po haśle
        if path in ('/', '/index.html', '/logowanie') and own(self.client_address[0], self.connection.getsockname()[0]):
            return self.redirect('http://127.0.0.1:{}/'.format(self.server.access.main.server_address[1]))
        if not self._logged() and path not in ICONS:
            return self._login_page() if path in ('/', '/index.html', '/logowanie') else self._send(401, {'error': 'Zaloguj się'})
        if path in ('/logowanie', '/tryb', '/tryb/'):
            return self.redirect('/')
        if path == '/tryb/widok.js':  # wygląd telefonu jest jego własny, nie z okna na komputerze
            return self._send(200, b"document.documentElement.classList.add('z-telefonu');", 'application/javascript')
        if path.startswith('/tryb/') and path not in OPEN:
            return self._send(403, {'error': 'Z telefonu niedostępne'})
        if path.startswith('/dzwieki/') and path[9:-4] in dzwiek.KINDS and path.endswith('.wav'):  # gra je telefon
            with open(dzwiek.sound_file(path[9:-4]), 'rb') as f:
                return self._send(200, f.read(), 'audio/wav')
        if path == '/api/events':  # bez liczenia: przy samym telefonie dźwięki w tle grają dalej
            return self._remote() or self._get_events()
        super(LanHandler, self).do_GET()

    do_HEAD = do_GET

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == '/logowanie':
            return self._login()
        if not self._logged() or path in web.POST_HERE or path.startswith('/tryb') or path == '/api/serwer':
            self.close_connection = True
            return self._send(403 if self._logged() else 401, {'error': 'Z telefonu niedostępne' if self._logged() else 'Zaloguj się'})
        super(LanHandler, self).do_POST()

    def _login(self):
        self.close_connection = True
        try:
            length = int(self.headers.get('Content-Length', ''))
        except ValueError:
            length = -1
        if not self._allowed() or not 0 <= length <= 4096:
            return self._send(403, {'error': 'Niedozwolone zapytanie'})
        password = urllib.parse.parse_qs(self.rfile.read(length).decode('utf-8', 'replace')).get('haslo', [''])[0]
        try:
            token = self.server.access.login(password, self.client_address[0])
        except ConfigError as e:
            return self._login_page(429, str(e))
        if not token:
            return self._login_page(401, 'Złe hasło')
        self._send(303, b'', 'text/plain', [('Location', '/'), ('Cache-Control', 'no-store'), (
            'Set-Cookie', '{}={}; Path=/; Max-Age={}; HttpOnly; SameSite=Strict'.format(COOKIE, token, DAYS * 86400))])
