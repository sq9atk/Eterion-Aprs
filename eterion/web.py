"""Interfejs w przeglądarce: pliki, API i strumień zdarzeń (Server-Sent Events)."""
import json
import mimetypes
import os
import queue
import re
import shutil
import sqlite3
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

from . import autostart, SERVER_NAMES, VERSION, console, dzwiek, komputer, mapget, modes, podsluch, remote, szukaj, tunnel, widok
from .config import DATA_DIR, ConfigError

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
mimetypes.add_type('application/javascript', '.js')
mimetypes.add_type('font/woff', '.woff')
RANGE = re.compile(r'^bytes=(\d+)-(\d*)$')


class MapFile(object):
    """Plik mapy offline i jego pobieranie."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.running = False
        self.cancel = False
        self.message = ''
        self.done = self.total = 0

    def status(self):
        try:
            size = os.path.getsize(self.path)
            version = int(os.path.getmtime(self.path))
        except OSError:
            size = version = 0
        return {'size': size, 'version': version, 'running': self.running, 'message': self.message,
                'done': self.done, 'total': self.total, 'path': self.path,
                'partial': os.path.exists(self.path + '.part')}

    def start(self):
        with self.lock:
            if self.running:
                return
            self.running, self.cancel, self.done, self.total = True, False, 0, 0
            self.message = 'Sprawdzam, co trzeba pobrać'
        thread = threading.Thread(target=self._run, name='mapa')
        thread.daemon = True
        thread.start()

    def _run(self):
        def progress(done, total):
            self.done, self.total, self.message = done, total, 'Pobieram mapę Polski'
        try:
            finished = mapget.download(self.path, progress=progress, stopped=lambda: self.cancel)
            self.message = 'Mapa jest gotowa' if finished else 'Pobieranie wstrzymane'
        except Exception as e:  # wątek w tle: błąd ma zobaczyć użytkownik
            self.message = str(e) or type(e).__name__
        self.running = False


class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def __init__(self, address, engine, map_path):
        self.engine = engine  # None w trybie „interfejs” i przed wyborem trybu
        self.tunnel = None
        self.remote = remote.Remote(self._publish)  # podłączone interfejsy z innych komputerów
        self.panel = None  # modes.Panel, gdy można zmieniać tryb pracy
        self.map = MapFile(map_path)
        self.console_path = os.path.join(DATA_DIR, 'direwolf.log')
        super(Server, self).__init__(address, Handler)

    def _publish(self, kind, data):
        engine = self.engine
        if engine:
            engine._publish(kind, data)

    def handle_error(self, request, client_address):
        pass  # zerwane połączenia przeglądarki


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = SERVER_NAMES[0] + VERSION
    timeout = 60

    def log_message(self, *args):
        pass

    def _allowed(self):
        """Broni przed obcą stroną otwartą w tej samej przeglądarce (DNS rebinding, CSRF)."""
        name = urllib.parse.urlsplit('//' + self.headers.get('Host', '')).hostname
        if name not in ('localhost', '127.0.0.1', self.server.server_address[0]):
            return False
        origin = self.headers.get('Origin')
        return origin is None or urllib.parse.urlsplit(origin).netloc == self.headers.get('Host')

    def _send(self, code, body, kind='application/json; charset=utf-8', headers=()):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode('utf-8')
        self.code = code
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        for k, v in headers or (('Cache-Control', 'no-store'),):
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def do_GET(self):
        if not self._allowed():
            return self._send(403, {'error': 'Niedozwolony adres'})
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        if path == '/tryb':
            return self.redirect('/tryb/')
        if path == '/tryb/stan' and self.server.panel:
            return self._send(200, dict(self.server.panel.status(), version=VERSION,
                                        port=self.server.server_address[1], remote=self.server.remote.windows,
                                        autostart=autostart.enabled()))
        if path == '/tryb/dzwiek':
            panel = self.server.panel
            return self._send(200, dict(dzwiek.status(), mode=panel.mode if panel else 'normalny'))
        if path == '/tryb/podsluch':
            return self._listen()
        if path == '/tryb/widok.js':  # zapisany stan kontrolek, a za nim skrypt, który go przywraca
            with open(os.path.join(STATIC, 'tryb', 'widok.js'), 'rb') as f:
                body = 'window.zapisanyWidok = {};\n'.format(json.dumps(widok.load())).encode('utf-8') + f.read()
            return self._send(200, body, 'application/javascript; charset=utf-8')
        if path.startswith('/tryb/'):  # zawsze z tego komputera, także gdy reszta strony idzie z serwera
            return self._static('/tryb/index.html' if path == '/tryb/' else path)
        if self._remote():
            return
        if path == '/api/state':
            panel = self.server.panel
            return self._send(200, dict(
                self.server.engine.snapshot(), map=self.server.map.status(), version=VERSION, boot=modes.BOOT,
                mode=panel.mode if panel else 'normalny',
                remote=dict(self.server.remote.snapshot(), me=self._client())))
        if path == '/api/events':
            return self._events()
        if path == '/api/podsluch':
            return self._sound()
        if path == '/api/serwer':
            return self._send(200, self._abilities())
        if path.startswith('/api/frames/'):  # starsze ramki przy przewijaniu listy
            before = path[len('/api/frames/'):]
            if not re.match(r'^[0-9]{1,15}$', before):
                return self._send(404, {'error': 'Nie ma takiej ramki'})
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            hidden = query.get('ukryte', [''])[0].split(',')
            frames, following = self.server.engine.store.older_frames(
                int(before), hidden, skip=self.server.engine._hidden_row)
            return self._send(200, {'frames': frames, 'next': following})
        if path == '/api/spammers':
            return self._send(200, self.server.engine.spammers())
        if path == '/api/console':
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            position = query.get('od', [''])[0]
            position = int(position) if re.match(r'^[0-9]{1,15}$', position) else None
            return self._send(200, console.read(self.server.console_path, position, query.get('plik', [''])[0]))
        if path == '/api/map':
            return self._send(200, self.server.map.status())
        if path.startswith('/api/station/'):
            data = self.server.engine.station(path[len('/api/station/'):])
            return self._send(200 if data else 404, data or {'error': 'Nie ma takiej stacji'})
        if path == '/api/paths' or path.startswith('/api/paths/'):
            return self._send(200, self.server.engine.paths(path[len('/api/paths/'):].upper() or None))
        if path.startswith('/api/chat/'):
            return self._send(200, self.server.engine.chat_messages(path[len('/api/chat/'):]))
        if path == '/map.pmtiles':
            return self._map()
        self._static(path)

    do_HEAD = do_GET

    def _client(self):
        return remote.client(self.headers.get(tunnel.MARK))

    def do_POST(self):
        self.code, self.posted = None, None
        try:
            self._post()
        except sqlite3.Error as e:  # np. pełny dysk
            if self.code is None:
                self._send(500, {'error': 'Nie można zapisać w bazie: {}'.format(e)})
        if self.code == 200 and self._client() and self.server.engine:
            self.server.remote.action(self._client(), self.path, self.posted)

    def _post(self):
        try:
            length = int(self.headers.get('Content-Length', ''))
        except ValueError:
            length = -1
        if not 0 <= length <= 65536:
            self.close_connection = True
            return self._send(400, {'error': 'Złe zapytanie'})
        body = self.rfile.read(length)
        if not self._allowed() or not self.headers.get('Content-Type', '').startswith('application/json'):
            return self._send(403, {'error': 'Niedozwolone zapytanie'})
        try:
            data = self.posted = json.loads(body.decode('utf-8'))
        except ValueError:
            return self._send(400, {'error': 'Złe zapytanie'})
        if self.path == '/api/quit':  # w trybie „interfejs” zamyka tylko interfejs, serwer działa dalej
            self._send(200, {})
            threading.Thread(target=self.server.shutdown).start()
            return
        if self.path == '/tryb/widok':  # stan kontrolek tego komputera
            try:
                widok.save(data)
            except OSError as e:
                return self._send(500, {'error': 'Nie udało się zapisać: {}'.format(e)})
            return self._send(200, {})
        if self.path == '/tryb/autostart' and self.server.panel:  # zawsze tego komputera
            try:
                autostart.set_enabled(isinstance(data, dict) and data.get('on') is True)
            except OSError as e:
                return self._send(500, {'error': 'Nie udało się zapisać autostartu: {}'.format(e)})
            return self._send(200, {'autostart': autostart.enabled()})
        if self.path == '/tryb/dzwiek':  # gra na tym komputerze, nie na serwerze
            data = data if isinstance(data, dict) else {}
            played = dzwiek.play(data.get('kind'), data.get('theme'), data.get('speaker') is True)
            return self._send(200, {'played': played})
        if self.path == '/tryb/szukaj':  # serwery w sieci, dla strony wyboru trybu
            try:
                return self._send(200, {'servers': szukaj.search()})
            except OSError:
                return self._send(503, {'error': 'Ten komputer nie jest podłączony do sieci'})
        if self.path in ('/tryb/ustaw', '/tryb/zaufaj') and self.server.panel:
            return self._mode(data if isinstance(data, dict) else {})
        if self._remote(body):
            return
        if self.path == '/api/remote':  # co ma otwarte interfejs z innego komputera
            if self._client() and isinstance(data, dict):
                self.server.remote.look(self._client(), data)
            return self._send(200, {})
        if self.path == '/api/serwer':
            return self._restart(data.get('what') if isinstance(data, dict) else None)
        if self.path == '/api/clear':
            data = data if isinstance(data, dict) else {}
            if data.get('what') == 'frames':
                name = data.get('name')
                self.server.engine.clear_frames(name if isinstance(name, str) else None)
                return self._send(200, {})
            if data.get('what') == 'chats':
                self.server.engine.clear_chats()
                return self._send(200, {})
            return self._send(400, {'error': 'Złe zapytanie'})
        if self.path == '/api/config':
            try:
                return self._send(200, self.server.engine.set_config(data))
            except ConfigError as e:
                return self._send(400, {'error': str(e)})
            except OSError as e:
                return self._send(500, {'error': 'Nie udało się zapisać ustawień: {}'.format(e)})
        if self.path == '/api/block':
            data = data if isinstance(data, dict) else {}
            try:
                return self._send(200, {'blocked': self.server.engine.block(data.get('call'), data.get('on') is not False)})
            except ConfigError as e:
                return self._send(400, {'error': str(e)})
            except OSError as e:
                return self._send(500, {'error': 'Nie udało się zapisać ustawień: {}'.format(e)})
        if self.path in ('/api/beacon', '/api/message', '/api/chat', '/api/image', '/api/image/size',
                         '/api/mail/test', '/api/bulletin', '/api/query'):
            return self._transmit(self.path, data if isinstance(data, dict) else {})
        if self.path == '/api/map/start':
            self.server.map.start()
            return self._send(200, self.server.map.status())
        if self.path == '/api/map/stop':
            self.server.map.cancel = True
            return self._send(200, self.server.map.status())
        self._send(404, {'error': 'Nie ma takiego adresu'})

    def redirect(self, where):
        self._send(302, b'', 'text/plain', [('Location', where), ('Cache-Control', 'no-store')])

    def _remote(self, body=None):
        """Zwraca True, gdy odpowiedział serwer albo gdy nie ma jeszcze kto odpowiadać."""
        there = self.server.tunnel
        if there is None and self.server.engine is not None:
            return False
        if there is None or self.headers.get(tunnel.MARK):  # znacznik: interfejs połączony sam ze sobą
            if self.path == '/':
                self.redirect('/tryb/?czekam')
            else:
                self._send(503, {'error': 'Wybierz tryb pracy'})
        else:
            tunnel.forward(self, there, body)
        return True

    def _mode(self, data):
        try:
            restart = False
            if self.path == '/tryb/zaufaj':
                self.server.panel.trust(data)
            else:
                restart = self.server.panel.choose(data)
            self._send(200, dict(self.server.panel.status(), restart=restart))
            if restart:
                threading.Thread(target=self.server.shutdown).start()
            return
        except ConfigError as e:
            return self._send(400, {'error': str(e)})
        except Exception as e:  # np. baza albo zapis pliku: powód ma zobaczyć użytkownik
            return self._send(500, {'error': 'Nie udało się zmienić trybu: {}'.format(e)})

    def _transmit(self, path, data):
        engine = self.server.engine
        try:
            if path == '/api/beacon':
                return self._send(200, engine.send_beacon())
            if path == '/api/mail/test':
                engine.mail_test()
                return self._send(200, {})
            if path == '/api/bulletin':
                if data.get('action') == 'stop':
                    engine.bulletin_stop(data.get('id') if isinstance(data.get('id'), int) else None)
                else:
                    engine.bulletin_send(data.get('slot'), data.get('text'), data.get('path'), data.get('repeat'))
                return self._send(200, {})
            if path == '/api/query':
                return self._send(200, engine.query(str(data.get('code')), data.get('to'), data.get('heard'),
                                                    data.get('digi') is True))
            if path == '/api/image/size':
                return self._send(200, engine.image_size(data))
            if path == '/api/image':
                return self._send(200, engine.image_send(data.get('to'), data))
            if path == '/api/message':
                return self._send(200, engine.chat_send(data.get('to'), data.get('text') or ''))
            if data.get('action') not in ('path', 'read', 'clear', 'delete', 'cancel', 'retry', 'push'):
                return self._send(400, {'error': 'Złe zapytanie'})
            message_id = data.get('id')
            engine.chat_action(data['action'], data.get('peer'), data.get('path'),
                               message_id if isinstance(message_id, int) else None)
            return self._send(200, {})
        except ConfigError as e:
            return self._send(400, {'error': str(e)})

    def _events(self):
        engine = self.server.engine
        q = engine.subscribe()
        self.close_connection = True
        name = self._client()
        if name:
            self.server.remote.opened(name)
        try:
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(b'retry: 2000\n\n')
            self.wfile.flush()
            while not getattr(q, 'closed', False):
                try:
                    kind, data = q.get(timeout=15)
                    text = 'event: {}\ndata: {}\n\n'.format(kind, json.dumps(data))
                except queue.Empty:
                    text = ': \n\n'
                self.wfile.write(text.encode('utf-8'))
                self.wfile.flush()
        except OSError:
            pass
        finally:
            engine.unsubscribe(q)
            if name:
                self.server.remote.closed(name)

    def _abilities(self):
        """Co da się uruchomić ponownie na tym komputerze: None albo powód, dla którego się nie da."""
        wolf, panel = self.server.engine.direwolf, self.server.panel
        return {'direwolf': wolf.obstacle() if wolf else 'Direwolf nie działa na tym komputerze',
                'program': None if panel and panel.restart else 'Program nie może sam się uruchomić ponownie',
                'komputer': None if komputer.can_reboot() else 'System na to nie pozwala. Eterion musi być uruchomiony '
                                                               'z pulpitu zalogowanego użytkownika',
                'autostart': autostart.enabled()}

    def _restart(self, what):
        able = self._abilities()
        if what not in ('direwolf', 'program', 'komputer'):
            return self._send(400, {'error': 'Złe zapytanie'})
        if able[what]:
            return self._send(400, {'error': able[what]})
        if what == 'direwolf':
            self.server.engine.direwolf.restart()
        elif what == 'komputer' and not komputer.reboot():
            return self._send(500, {'error': 'System odmówił ponownego uruchomienia komputera'})
        self._send(200, {'boot': modes.BOOT})
        if what == 'program':
            self.server.panel.restart(None, False)
            threading.Thread(target=self.server.shutdown).start()

    def _sound(self):
        """Dźwięk z radia dla programu na innym komputerze."""
        try:
            recording = podsluch.Recording()
        except podsluch.AudioError as e:
            return self._send(503, {'error': str(e)})
        self.close_connection = True
        name = self._client()
        if name:
            self.server.remote.note(name, 'Słucha radia')
        try:
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Connection', 'close')
            self.end_headers()
            data = recording.first
            while data:
                self.wfile.write(data)
                self.wfile.flush()
                data = recording.read()
        except OSError:
            pass
        finally:
            recording.close()
            if name:
                self.server.remote.note(name, 'Przestał słuchać radia')

    def _listen(self):
        """Gra tutaj dźwięk z serwera, dopóki strona trzyma to połączenie; w nim idzie poziom dźwięku."""
        if self.command != 'GET' or self.headers.get('Accept') != 'text/event-stream':  # nie z obrazka na obcej stronie
            return self._send(400, {'error': 'Złe zapytanie'})
        self.close_connection = True

        def tell(kind, data):
            self.wfile.write('event: {}\ndata: {}\n\n'.format(kind, json.dumps(data)).encode('utf-8'))
            self.wfile.flush()
        try:
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Connection', 'close')
            self.end_headers()
            try:
                podsluch.listen(self.server.tunnel, lambda value: tell('poziom', value))
            except podsluch.AudioError as e:
                tell('koniec', str(e))
        except OSError:
            pass  # zamknięta strona

    def _map(self):
        match = RANGE.match(self.headers.get('Range', ''))
        try:
            f = open(self.server.map.path, 'rb')
        except OSError:
            return self._send(404, {'error': 'Brak pliku z mapą'})
        with f:
            stat = os.fstat(f.fileno())
            start = int(match.group(1)) if match else 0
            end = min(int(match.group(2)) if match and match.group(2) else stat.st_size - 1, stat.st_size - 1)
            if start > end:
                return self._send(416, {'error': 'Zły zakres'})
            self.send_response(206 if match else 200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(end - start + 1))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('ETag', '"{}-{}"'.format(int(stat.st_mtime), stat.st_size))
            self.send_header('Cache-Control', 'no-cache')
            if match:
                self.send_header('Content-Range', 'bytes {}-{}/{}'.format(start, end, stat.st_size))
            self.end_headers()
            if self.command == 'HEAD':
                return
            f.seek(start)
            if end - start < 1 << 20:
                self.wfile.write(f.read(end - start + 1))
            elif not match:
                shutil.copyfileobj(f, self.wfile)
            else:
                left = end - start + 1
                while left:
                    data = f.read(min(left, 65536))
                    if not data:
                        break
                    self.wfile.write(data)
                    left -= len(data)

    def _static(self, path):
        full = os.path.normpath(os.path.join(STATIC, (path.lstrip('/') or 'index.html')))
        if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
            return self._send(404, {'error': 'Nie ma takiej strony'})
        with open(full, 'rb') as f:
            body = f.read()
        kind = mimetypes.guess_type(full)[0] or 'application/octet-stream'
        if kind.startswith('text/') or kind == 'application/javascript':
            kind += '; charset=utf-8'
        headers = [('Cache-Control', 'max-age=86400' if path.startswith('/vendor/') else 'no-cache')]
        if kind.startswith('text/html'):
            headers.append(('Content-Security-Policy',
                            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                            "img-src 'self' data: blob: https://tile.openstreetmap.org; worker-src 'self' blob:"))
        self._send(200, body, kind, headers)
