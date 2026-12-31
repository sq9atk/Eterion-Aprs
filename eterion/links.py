"""Połączenia, z których przychodzą ramki. Każde działa we własnym wątku i samo się wznawia."""
import socket
import sqlite3
import struct
import threading
import traceback

from . import VERSION
from .ax25 import FrameError, decode_ax25, encode_ax25, parse_tnc2

FEND, FESC, TFEND, TFESC = 0xC0, 0xDB, 0xDC, 0xDD
MAX_FRAME = 4096


class LinkError(Exception):
    pass


class Link(object):
    """`on_frame(source, frame)` i `on_state(source, state, text)` są wołane z wątku połączenia."""

    source = 'radio'
    timeout = None
    on_sent = None  # wołane z (znak, bajty opisu), gdy TNC potwierdzi nadanie

    def __init__(self, host, port, on_frame, on_state):
        self.host = host
        self.port = port
        self.on_frame = on_frame
        self.on_state = on_state
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._sock = None
        self.ready = False
        self._shown = ('laczenie', '')  # stan połączenia, do którego wracamy po kłopotach z bazą
        self._failed = ''
        self._thread = threading.Thread(target=self._run, name=type(self).__name__)
        self._thread.daemon = True

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        with self._lock:
            if self._sock is not None:
                try:
                    self._sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        self._thread.join(3)

    def _state(self, state, text):
        self._shown = (state, text)
        if not self._stop.is_set():
            self.on_state(self.source, state, text)

    def _deliver(self, call, *args):
        """Oddaje ramkę silnikowi. Żaden błąd przy jednej ramce nie może zakończyć odbioru."""
        if self._stop.is_set():
            return
        try:
            call(*args)
        except Exception as e:
            if self._stop.is_set():  # baza mogła się już zamknąć
                return
            text = '{}: {}'.format(type(e).__name__, e)
            if text != self._failed:  # przy pełnym dysku byłoby to samo przy każdej ramce
                traceback.print_exc()
            self._failed = text
            if isinstance(e, sqlite3.Error):
                self.on_state(self.source, 'blad', 'Odebrane ramki przepadają, nie można zapisać w bazie: {}'.format(e))
        else:
            if self._failed:
                self._failed = ''
                self._state(*self._shown)

    def _run(self):
        delay = 2
        where = '{}:{}'.format(self.host, self.port)
        while not self._stop.is_set():
            self._state('laczenie', 'Łączę z ' + where)
            try:
                sock = socket.create_connection((self.host, self.port), 10)
                with self._lock:
                    self._sock = sock
                sock.settimeout(self.timeout)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                self.hello(sock)
                self.ready = True
                self._state('polaczono', 'Połączono z ' + where)
                while not self._stop.is_set():
                    data = sock.recv(8192)
                    if not data:
                        raise LinkError('połączenie zamknięte przez drugą stronę')
                    delay = 2
                    self.feed(data)
            except socket.timeout:
                self._state('blad', where + ': brak odpowiedzi')
            except (OSError, LinkError) as e:
                reason = getattr(e, 'strerror', None) or str(e)
                self._state('blad', '{}: {}'.format(where, reason))
            finally:
                with self._lock:
                    self.ready = False
                    if self._sock is not None:
                        self._sock.close()
                        self._sock = None
            self._stop.wait(delay)
            delay = min(delay * 2, 30)

    def hello(self, sock):
        self.buffer = bytearray()

    def feed(self, data):
        raise NotImplementedError

    def wrap(self, data):
        raise NotImplementedError

    def send(self, frame):
        """Przekazuje ramkę do nadania. False, gdy nie ma połączenia."""
        data = self.wrap(encode_ax25(frame))
        with self._lock:
            if self._sock is None or not self.ready:
                return False
            try:
                self._sock.sendall(data)
                return True
            except OSError:
                return False

    def emit_ax25(self, data):
        try:
            frame = decode_ax25(data)
        except FrameError:
            return
        self._deliver(self.on_frame, self.source, frame)


class KissLink(Link):
    def hello(self, sock):
        self.buffer = bytearray()
        self.escaped = False

    def wrap(self, data):
        return b'\xc0\x00' + data.replace(b'\xdb', b'\xdb\xdd').replace(b'\xc0', b'\xdb\xdc') + b'\xc0'

    def feed(self, data):
        for b in data:
            if b == FEND:
                if len(self.buffer) > 1 and self.buffer[0] & 15 == 0:
                    self.emit_ax25(bytes(self.buffer[1:]))
                self.buffer = bytearray()
                self.escaped = False
            elif self.escaped:
                self.escaped = False
                self.buffer.append({TFEND: FEND, TFESC: FESC}.get(b, b))
            elif b == FESC:
                self.escaped = True
            elif len(self.buffer) < MAX_FRAME:
                self.buffer.append(b)


class AgwLink(Link):
    HEADER = struct.Struct('<B3xcxBx10s10sI4x')

    def hello(self, sock):
        self.buffer = bytearray()
        # 'k' włącza odbiór surowych ramek, 'm' potwierdzenia nadania (Direwolf 1.6 i nowsze)
        for kind in (b'k', b'm'):
            sock.sendall(self.HEADER.pack(0, kind, 0, b'', b'', 0))

    def wrap(self, data):
        return self.HEADER.pack(0, b'K', 0, b'', b'', len(data) + 1) + b'\x00' + data

    def feed(self, data):
        self.buffer += data
        size = self.HEADER.size
        while len(self.buffer) >= size:
            _, kind, _, call, _, length = self.HEADER.unpack(bytes(self.buffer[:size]))
            if length > 65536:
                raise LinkError('to nie jest port AGWPE')
            if len(self.buffer) < size + length:
                return
            body = bytes(self.buffer[size:size + length])
            del self.buffer[:size + length]
            if kind == b'K':
                self.emit_ax25(body[1:])
            elif kind == b'T' and self.on_sent:
                self._deliver(self.on_sent, call.partition(b'\0')[0].decode('latin-1'), body)


class AprsIsLink(Link):
    """APRS-IS. Bez passcode tylko odbiór (-1); z passcode, gdy serwer go przyjmie, także nadawanie.

    `send` nadaje wyłącznie ramki własnego znaku z dowolnym SSID (tyle obejmuje passcode; tak wychodzą beacony).
    Cudze ramki z radia idą tędy tylko przy włączonym iGate (`write`, wiersze z igate.py).
    """

    source = 'aprsis'
    timeout = 90  # serwer odzywa się co ok. 20 s

    def __init__(self, host, port, on_frame, on_state, call, lat, lon, radius, passcode=''):
        super(AprsIsLink, self).__init__(host, port, on_frame, on_state)
        self.call = call
        self.passcode = passcode
        self.verified = False
        self.login = 'user {} pass {} vers eterion {}{}\r\n'.format(
            call, passcode or -1, VERSION, '' if lat is None else ' filter r/{:.3f}/{:.3f}/{}'.format(lat, lon, radius))

    def hello(self, sock):
        self.buffer = bytearray()
        self.verified = False
        sock.sendall(self.login.encode('ascii'))

    def send(self, frame):
        """Nadaje ramkę własnej stacji. Ścieżka radiowa nie ma w internecie sensu, więc idzie TCPIP*."""
        if frame.src.split('-')[0] != self.call.split('-')[0] or b'\r' in frame.info or b'\n' in frame.info:
            return False
        return self.write('{}>{},TCPIP*:'.format(frame.src, frame.dst).encode('ascii') + frame.info + b'\r\n')

    def write(self, line):
        """Gotowy wiersz do serwera; tylko po przyjętym passcode."""
        with self._lock:
            if self._sock is None or not self.ready or not self.verified:
                return False
            try:
                self._sock.sendall(line)
                return True
            except OSError:
                return False

    def _login_answer(self, line):
        """`# logresp ZNAK verified, server X` albo `unverified`."""
        words = line.decode('latin-1').split()
        if words[1:2] != ['logresp'] or len(words) < 4:
            return
        self.verified = bool(self.passcode) and words[3].rstrip(',') == 'verified'
        where = '{}:{}'.format(self.host, self.port)
        if self.verified:
            self._state('polaczono', 'Połączono z {}, można nadawać'.format(where))
        elif self.passcode:
            self._state('blad', where + ': serwer nie przyjął passcode, działa tylko odbiór')

    def feed(self, data):
        self.buffer += data
        lines = self.buffer.split(b'\n')
        self.buffer = lines.pop()
        if len(self.buffer) > MAX_FRAME:
            raise LinkError('to nie jest serwer APRS-IS')
        for line in lines:
            line = bytes(line).rstrip(b'\r')
            if line.startswith(b'#'):
                self._login_answer(line)
                continue
            if not line:
                continue
            try:
                frame = parse_tnc2(line)
            except FrameError:
                continue
            self._deliver(self.on_frame, self.source, frame)


class BeaconLink(AprsIsLink):
    """Osobne logowanie do APRS-IS dla beaconów z innym znakiem niż stacja: passcode obejmuje tylko jeden znak.

    Od serwera dostaje depesze na ten znak i przekazuje je do `on_frame`. Loguje się z końcówką -BN, bo serwer rozłącza starsze połączenie o tym samym znaku, a ta stacja
    może pracować na innym komputerze.
    """

    def __init__(self, host, port, call, passcode, on_frame=lambda *args: None):
        login = call + '-BN' if len(call) <= 6 else call
        super(BeaconLink, self).__init__(host, port, on_frame, lambda *args: None, login, None, None, None, passcode)

    def refused(self):
        """Serwer odpowiedział, że passcode jest zły."""
        return self.ready and not self.verified and 'passcode' in self._shown[1]
