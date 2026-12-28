"""Tryb „interfejs”: tunel SSH do panelu na innym komputerze i przekazywanie do niego zapytań strony.

Hasło jest tylko w pamięci: nie trafia do pliku, logu ani do listy procesów. Klucz założony przez program
pozwala wyłącznie na połączenie z portem panelu, nie daje dostępu do powłoki serwera.
"""
import base64
import collections
import getpass
import hashlib
import http.client
import os
import re
import socket
import subprocess
import sys
import threading

from . import SERVER_NAMES
from .config import ConfigError, _number

ASKPASS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'askpass.sh')
SSH_HOST = re.compile(r'^[A-Za-z0-9][A-Za-z0-9.:_-]{0,252}$')
SSH_USER = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9._-]{0,63}$')
HOP_HEADERS = ('connection', 'keep-alive', 'transfer-encoding', 'te', 'trailer', 'upgrade', 'server', 'date')
MARK = 'X-Aprs-Panel-Interfejs'


def own_name():
    """Nazwa tego komputera, którą zobaczy serwer w podglądzie zdalnego sterowania."""
    try:
        user = getpass.getuser()
    except Exception:  # brak wpisu użytkownika w systemie
        user = 'interfejs'
    return re.sub(r'[^A-Za-z0-9._@-]', '_', user + '@' + socket.gethostname())[:80]


SNIPPET = b'<script src="/tryb/wstawka.js"></script>\n<script src="/tryb/pasek-tryb.js"></script>\n</body>'
# Dopisuje klucz raz, także gdy ostatni wiersz pliku nie kończy się znakiem nowej linii
ADD_KEY = ("exec sh -c 'umask 077; IFS= read -r L; mkdir -p ~/.ssh && cd ~/.ssh && touch authorized_keys || exit 1; "
           'grep -qxF "$L" authorized_keys && exit 0; '
           '[ -z "$(tail -c 1 authorized_keys)" ] || echo >> authorized_keys; '
           "printf \"%s\\n\" \"$L\" >> authorized_keys'")


def validate(raw):
    if not isinstance(raw, dict):
        raise ConfigError('Wpisz dane serwera')
    host, user = str(raw.get('host') or '').strip(), str(raw.get('user') or '').strip()
    if not SSH_HOST.match(host):
        raise ConfigError('Adres serwera: wpisz np. 192.168.1.10')
    if not SSH_USER.match(user):
        raise ConfigError('Użytkownik: wpisz nazwę konta na serwerze')
    port, panel_port = (d if raw.get(k) in (None, '') else raw[k] for k, d in (('port', 22), ('panel_port', 8073)))
    return {'host': host, 'user': user, 'port': _number(port, 1, 65535, 'Port SSH'),
            'panel_port': _number(panel_port, 1, 65535, 'Port panelu')}


def classify(text):
    """Stan, przy którym nie ma sensu ponawiać bez decyzji użytkownika, albo None."""
    if 'IDENTIFICATION HAS CHANGED' in text:
        return 'zmieniony'
    if 'Host key verification failed' in text or 'host key is known for' in text:
        return 'nieznany'
    if 'Permission denied' in text or 'Too many authentication failures' in text:
        return 'haslo'
    return None


class Tunnel(object):
    """Stany: laczenie, polaczono, blad (ponawia sam) oraz haslo, nieznany, zmieniony (czeka na użytkownika)."""

    retry = 5

    def __init__(self, ssh, directory):
        self.ssh = ssh
        self.directory = directory
        self.known = os.path.join(directory, 'known_hosts')
        name = re.sub(r'[^A-Za-z0-9.-]', '_', '{user}@{host}_{port}_{panel_port}'.format(**ssh))
        self.key = os.path.join(directory, 'klucze', name)
        self.state, self.text, self.note, self.fingerprint = 'laczenie', '', '', ''
        self.port = None
        self._scanned = []
        self._password = None
        self._remember = False
        self._stop = threading.Event()
        self._lost = threading.Event()
        self._lock = threading.Lock()
        self._processes = set()
        self._thread = None

    def status(self):
        return dict(self.ssh, state=self.state, text=self.text, note=self.note, fingerprint=self.fingerprint,
                    key=os.path.exists(self.key))

    # --- sterowanie ---

    def start(self, password=None, remember=False):
        self._password = password or None
        self._remember = bool(remember and password)
        self._set('laczenie', 'Łączę z {user}@{host}'.format(**self.ssh))
        self._thread = threading.Thread(target=self._run, name='tunel')
        self._thread.daemon = True
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._lost.set()
        with self._lock:
            for p in self._processes:
                p.terminate()
        if self._thread:
            self._thread.join(5)
        self._password = None

    def waiting(self):
        return self.state in ('haslo', 'nieznany', 'zmieniony')

    def trust(self, fingerprint):
        """Zapisuje klucz serwera, ale tylko ten, którego odcisk użytkownik widział (_scan pokazuje pierwszy)."""
        if self.state != 'nieznany' or not self._scanned or fingerprint != self.fingerprint:
            raise ConfigError('Odcisk klucza zmienił się, sprawdź go jeszcze raz')
        os.makedirs(self.directory, exist_ok=True)
        with open(self.known, 'a', encoding='ascii') as f:
            f.write(self._scanned[0] + '\n')

    def failed(self):
        """Zapytanie do serwera nie przeszło: sprawdź połączenie od razu."""
        if self.state == 'polaczono':
            self._set('blad', 'Panel na serwerze nie odpowiada, próbuję ponownie')
            self._lost.set()

    # --- wątek połączenia ---

    def _set(self, state, text=''):
        self.state, self.text = state, text

    def _run(self):
        while not self._stop.is_set():
            try:
                if self._remember:
                    self._remember = False
                    result = self._install_key()
                    if result:
                        return self._ask(result)
                error = self._connect()
            except FileNotFoundError:
                return self._set('blad', 'Brakuje programu ssh. Zainstaluj go: sudo apt install openssh-client')
            except OSError as e:
                error = str(e)
            if self._stop.is_set():
                return
            result = classify(error)
            if result:
                return self._ask(result)
            lines = [l.strip() for l in error.splitlines() if l.strip()]
            self._set('blad', 'Nie udało się połączyć: {}. Próbuję ponownie.'.format(
                (lines[-1] if lines else 'połączenie przerwane').rstrip('.')))
            self._stop.wait(self.retry)

    def _ask(self, state):
        """Kończy próby i mówi, czego potrzeba od użytkownika."""
        where = '{host}:{port}'.format(**self.ssh)
        if state == 'haslo':
            text = ('Serwer nie przyjął hasła' if self._password else 'Serwer prosi o hasło') + \
                ' (konto {user} na {host})'.format(**self.ssh)
            self._password = None
        elif state == 'zmieniony':
            text = ('Klucz serwera {} jest inny niż poprzednio. Jeśli system na serwerze był instalowany od nowa, usuń '
                    'stary wpis: ssh-keygen -R "[{host}]:{port}" oraz to samo z -f "{}". Jeśli nie, nie łącz się.'
                    ).format(where, self.known, **self.ssh)
        else:
            self._scan()
            if not self._scanned:
                self._set('blad', 'Nie udało się odczytać klucza serwera ' + where)
                return
            text = 'Pierwsze połączenie z tym serwerem'
        if not self._stop.is_set():
            self._set(state, text)

    def _scan(self):
        out, _, _ = self._call(['ssh-keyscan', '-T', '8', '-p', str(self.ssh['port']), '-t', 'ed25519,ecdsa,rsa',
                                self.ssh['host']])
        self._scanned = [l for l in out.splitlines() if re.match(r'^\S+ [a-z0-9@.-]+ [A-Za-z0-9+/=]+$', l)]
        self._scanned.sort(key=lambda l: 'ed25519' not in l)
        self.fingerprint = ''
        if self._scanned:
            digest = hashlib.sha256(base64.b64decode(self._scanned[0].split()[2])).digest()
            self.fingerprint = 'SHA256:' + base64.b64encode(digest).decode('ascii').rstrip('=')

    def _command(self, *options):
        s = self.ssh
        c = ['ssh', '-T', '-a', '-x', '-p', str(s['port']), '-l', s['user'],
             '-o', 'StrictHostKeyChecking=yes',
             '-o', 'UserKnownHostsFile="{}" "{}"'.format(os.path.expanduser('~/.ssh/known_hosts'), self.known),
             '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3',
             '-o', 'ControlMaster=no', '-o', 'ControlPath=none', '-o', 'NumberOfPasswordPrompts=1',
             '-o', 'PreferredAuthentications=publickey,password,keyboard-interactive',
             '-o', 'BatchMode=' + ('no' if self._password else 'yes')]
        if os.path.exists(self.key):
            for path in [self.key] + [os.path.expanduser('~/.ssh/id_' + k) for k in ('ed25519', 'ecdsa', 'rsa')]:
                if os.path.exists(path):
                    c += ['-i', path]
        return c + list(options) + ['--', s['host']]

    def _spawn(self, command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL):
        env = dict(os.environ, LC_ALL='C')
        if self._password:
            env.update(SSH_ASKPASS=ASKPASS, SSH_ASKPASS_REQUIRE='force', ETERION_SSH=self._password)
            env.setdefault('DISPLAY', ':0')  # starsze ssh bez tego nie pyta przez SSH_ASKPASS
        with self._lock:
            if self._stop.is_set():
                raise OSError('przerwano')
            # nowa sesja: bez terminala, więc ssh nie zapyta o hasło w konsoli
            p = subprocess.Popen(command, stdin=stdin, stdout=stdout, stderr=subprocess.PIPE, env=env,
                                 start_new_session=True)
            self._processes.add(p)
            return p

    def _forget(self, p):
        with self._lock:
            self._processes.discard(p)

    def _call(self, command, data=''):
        p = self._spawn(command, subprocess.PIPE, subprocess.PIPE)
        try:
            out, err = p.communicate(data.encode('utf-8'), timeout=40)
        except subprocess.TimeoutExpired:
            p.kill()
            out, err = p.communicate()
        finally:
            self._forget(p)
        return out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace'), p.returncode

    def _install_key(self):
        """Zakłada klucz i dopisuje go na serwerze. Zwraca stan wymagający użytkownika albo None."""
        self.note = ''
        if not os.path.exists(self.key):
            os.makedirs(os.path.dirname(self.key), mode=0o700, exist_ok=True)
            _, err, code = self._call(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'eterion', '-f', self.key])
            if code:
                self.note = 'Nie udało się założyć klucza: ' + err.strip()
                return None
        with open(self.key + '.pub', encoding='ascii') as f:
            line = 'restrict,port-forwarding,permitopen="127.0.0.1:{}",command="/bin/false" {}\n'.format(self.ssh['panel_port'], f.read().strip())
        _, err, code = self._call(self._command('-o', 'PubkeyAuthentication=no') + [ADD_KEY], line)
        if not code:
            self.note = 'Klucz założony, następnym razem hasło nie będzie potrzebne'
            return None
        state = classify(err)
        if not state:
            self.note = 'Nie udało się dopisać klucza na serwerze, połączenie idzie na hasło'
        if state != 'zmieniony':  # klucz, którego serwer nie zna, tylko by przeszkadzał
            for path in (self.key, self.key + '.pub'):
                os.remove(path)
        return state

    def _connect(self):
        """Trzyma tunel, dopóki działa. Zwraca tekst błędu ssh."""
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        p = self._spawn(self._command('-N', '-o', 'ExitOnForwardFailure=yes', '-L',
                                      '127.0.0.1:{}:127.0.0.1:{}'.format(port, self.ssh['panel_port'])))
        lines = collections.deque(maxlen=40)  # ssh pisze tu przy każdym nieudanym połączeniu, więc trzeba czytać

        def read():
            for line in p.stderr:
                lines.append(line.decode('utf-8', 'replace'))
        reader = threading.Thread(target=read, name='ssh-log')
        reader.daemon = True
        reader.start()
        try:
            while p.poll() is None and not self._stop.is_set():
                self._lost.clear()
                error = self._check(port)
                if error is None:
                    self.port = port
                    self._set('polaczono', 'Połączono z {user}@{host}'.format(**self.ssh))
                    while p.poll() is None and not self._lost.wait(.5):
                        pass
                elif error:
                    self._set('blad', error)
                    self._stop.wait(2)
                else:
                    self._stop.wait(.2)
        finally:
            self.port = None
            if p.poll() is None:
                p.terminate()
            p.wait()
            self._forget(p)
            reader.join(1)
            p.stderr.close()
        return ''.join(lines)

    def _check(self, port):
        """None: panel odpowiada. Pusty tekst: tunel jeszcze nie gotowy."""
        try:
            socket.create_connection(('127.0.0.1', port), 2).close()
        except OSError:
            return ''
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        try:
            c.request('HEAD', '/', headers={'Host': '127.0.0.1:{}'.format(self.ssh['panel_port']), MARK: own_name()})
            r = c.getresponse()
            if not (r.getheader('Server') or '').startswith(SERVER_NAMES):
                return 'Na porcie {panel_port} serwera działa inny program niż Eterion APRS'.format(**self.ssh)
            if r.status == 409:
                return 'Na serwerze ustaw tryb „Serwer”, teraz nie przyjmuje interfejsów'
            if r.status == 503:
                return 'Na serwerze jest już najwięcej interfejsów naraz (5)'
            if r.status != 200:
                return 'Panel na serwerze sam działa jako interfejs. Ustaw go tam jako serwer'
            return None
        except (OSError, http.client.HTTPException):
            return 'SSH działa, ale na serwerze nie odpowiada panel na porcie {panel_port}. Uruchom go tam'.format(**self.ssh)
        finally:
            c.close()


def forward(handler, tunnel, body=None):
    """Przekazuje zapytanie strony do panelu na serwerze i odsyła odpowiedź na bieżąco."""
    page = handler.path.split('?')[0] in ('/', '/index.html')
    port = tunnel.port
    if tunnel.state != 'polaczono' or port is None:
        return _broken(handler, tunnel, page)
    headers = dict((k, v) for k, v in handler.headers.items()
                   if k.lower() in ('content-type', 'range', 'if-none-match', 'if-modified-since', 'accept'))
    headers.update({'Host': '127.0.0.1:{}'.format(tunnel.ssh['panel_port']), 'Connection': 'close', MARK: own_name()})
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
    try:
        try:
            c.request(handler.command, handler.path, body, headers)
            r = c.getresponse()
            html = page and handler.command == 'GET' and r.status == 200
            if html:
                content = r.read().replace(b'</body>', SNIPPET, 1)
        except (OSError, http.client.HTTPException):
            tunnel.failed()
            return _broken(handler, tunnel, page)
        length = r.getheader('Content-Length')
        handler.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in HOP_HEADERS and k.lower() != 'content-length':
                handler.send_header(k, v)
        if html:
            length = len(content)
        if length is None:
            handler.close_connection = True
            handler.send_header('Connection', 'close')
        else:
            handler.send_header('Content-Length', str(length))
        handler.end_headers()
        if html:
            return handler.wfile.write(content)
        if handler.command == 'HEAD':
            return
        left = None if length is None else int(length)
        # Python 3.4 (Ubuntu 14.04) nie ma jeszcze r.read1; serwer nie dzieli odpowiedzi na kawałki, więc wystarczy fp
        read = r.read1 if sys.version_info >= (3, 5) else r.fp.read1
        while left is None or left:
            try:
                data = read(65536 if left is None else min(left, 65536))
            except (OSError, http.client.HTTPException):
                data = b''
            if not data:
                handler.close_connection = True  # urwane w połowie: przeglądarka ma to zauważyć
                return
            handler.wfile.write(data)
            handler.wfile.flush()
            if left is not None:
                left -= len(data)
    finally:
        c.close()


def _broken(handler, tunnel, page):
    if page:
        return handler.redirect('/tryb/?czekam')
    handler._send(502, {'error': 'Brak połączenia z serwerem. ' + tunnel.text})
