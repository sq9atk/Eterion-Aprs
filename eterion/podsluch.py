"""Podsłuch radia na żywo: serwer nagrywa to, co wchodzi z radia na kartę dźwiękową, a program na komputerze
z interfejsem odbiera to tunelem SSH i gra. Przeglądarka dźwięku nie dotyka (stary WebKit tego nie umie).

Na serwerze nic nie jest grane ani nadawane, a nagrywanie trwa tylko, gdy ktoś słucha.
"""
import array
import collections
import http.client
import json
import os
import select
import shutil
import subprocess
import sys
import threading
import time

from . import tunnel

RATE = 8000  # próbek na sekundę, 16 bitów, jeden kanał: 16 KB/s
CHUNK = 1600  # 0,1 s
BACKLOG = 10  # tyle kawałków czeka najwyżej na zagranie; starsze przepadają, żeby nie rosło opóźnienie
LISTENERS = 3
SILENCE = 10  # po tylu sekundach bez danych uznajemy, że połączenie padło

_active = set()
_lock = threading.Lock()


class AudioError(Exception):
    pass


def recorder():
    """parec dzieli kartę z Direwolfem przez PulseAudio; arecord jest dla komputerów bez PulseAudio."""
    if shutil.which('parec'):
        return ['parec', '--format=s16le', '--rate={}'.format(RATE), '--channels=1', '--latency-msec=100',
                '--client-name=Eterion APRS']
    if shutil.which('arecord'):
        return ['arecord', '-q', '-t', 'raw', '-f', 'S16_LE', '-r', str(RATE), '-c', '1']


def player():
    if shutil.which('pacat'):
        return ['pacat', '--playback', '--format=s16le', '--rate={}'.format(RATE), '--channels=1',
                '--latency-msec=200', '--client-name=Eterion APRS']
    if shutil.which('aplay'):
        return ['aplay', '-q', '-t', 'raw', '-f', 'S16_LE', '-r', str(RATE), '-c', '1']


def _spawn(command, **pipes):
    p = subprocess.Popen(command, bufsize=0, **pipes)
    with _lock:
        _active.add(p)
    return p


def _end(p):
    if p.poll() is None:
        p.kill()
    for f in (p.stdin, p.stdout, p.stderr):
        if f:
            try:
                f.close()
            except OSError:
                pass
    p.wait()
    with _lock:
        _active.discard(p)


def stop_all():
    """Przy zamykaniu programu: żaden proces od dźwięku nie zostaje."""
    with _lock:
        left = list(_active)
    for p in left:
        if p.poll() is None:
            p.kill()


class Recording(object):
    """Nagranie na serwerze. Zgłasza AudioError, gdy nie ma pierwszego kawałka dźwięku."""

    slots = threading.BoundedSemaphore(LISTENERS)

    def __init__(self):
        command = recorder()
        if not command:
            raise AudioError('Na serwerze brakuje programu parec albo arecord')
        if not self.slots.acquire(False):
            raise AudioError('Radia słucha już {} osoby, więcej nie można'.format(LISTENERS))
        self.process = None
        try:
            self.process = _spawn(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.first = self.read()
        except OSError as e:
            self.close()
            raise AudioError('Serwer nie może nagrywać dźwięku: {}'.format(e))
        if not self.first:
            self.close()
            raise AudioError('Karta dźwiękowa na serwerze nie daje dźwięku')

    def read(self):
        """Cały kawałek albo b'' na koniec."""
        out, fd, end = b'', self.process.stdout.fileno(), time.time() + SILENCE / 2
        while len(out) < CHUNK:
            if not select.select([fd], [], [], max(0, end - time.time()))[0]:
                return b''
            data = os.read(fd, CHUNK - len(out))
            if not data:
                return b''
            out += data
        return out

    def close(self):
        if self.process:
            _end(self.process)
        self.slots.release()


def level(data):
    """Najgłośniejsza próbka, 0–100."""
    samples = array.array('h', data[:len(data) // 2 * 2])
    if sys.byteorder == 'big':
        samples.byteswap()
    return min(100, max(max(samples), -min(samples)) * 100 // 32767) if samples else 0


def _connect(there):
    """Połączenie z podsłuchem na serwerze."""
    if there is None:
        raise AudioError('Podsłuch działa w trybie „interfejs”. Tu radio słychać w głośniku radiostacji')
    port = there.port
    if there.state != 'polaczono' or port is None:
        raise AudioError('Brak połączenia z serwerem')
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=SILENCE)
    try:
        c.request('GET', '/api/podsluch', None, {
            'Host': '127.0.0.1:{}'.format(there.ssh['panel_port']), 'Connection': 'close',
            tunnel.MARK: tunnel.own_name()})
        r = c.getresponse()
        if r.status == 200:
            return c, r
        try:
            text = json.loads(r.read().decode('utf-8'))['error']
        except (ValueError, KeyError, TypeError):
            text = 'Serwer nie ma podsłuchu'
        c.close()
    except (OSError, http.client.HTTPException):
        c.close()
        raise AudioError('Brak połączenia z serwerem')
    raise AudioError(text)


def listen(there, tell):
    """Gra dźwięk z serwera, dopóki tell(poziom) nie zgłosi OSError (zamknięta strona). Przerwa to AudioError."""
    command = player()
    if not command:
        raise AudioError('Na tym komputerze brakuje programu pacat albo aplay')
    c, r = _connect(there)
    ready, chunks, ended = threading.Condition(), collections.deque(maxlen=BACKLOG), []

    def receive():
        try:
            while not ended:
                data = r.read(CHUNK)
                if len(data) < CHUNK:
                    break
                with ready:
                    chunks.append(data)
                    ready.notify()
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            pass  # zerwane połączenie albo zamknięte przez nas
        with ready:
            ended.append(True)
            ready.notify()

    p = None
    reader = threading.Thread(target=receive, name='podsluch')
    reader.daemon = True
    try:
        try:
            p = _spawn(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            raise AudioError('Ten komputer nie może zagrać dźwięku: {}'.format(e))
        reader.start()
        loudest, told = 0, 0
        while True:
            with ready:
                while not chunks and not ended:
                    ready.wait(1)
                data = chunks.popleft() if chunks else None
            if data is None:
                raise AudioError('Przerwało się połączenie z serwerem')
            try:
                view = memoryview(data)
                while len(view):
                    view = view[p.stdin.write(view):]
            except OSError:
                raise AudioError('Karta dźwiękowa na tym komputerze nie gra')
            loudest = max(loudest, level(data))
            if time.time() - told >= .4:
                tell(loudest)
                loudest, told = 0, time.time()
    finally:
        ended.append(True)
        if p:
            _end(p)
        if reader.is_alive():
            reader.join(SILENCE + 1)
        r.close()
        c.close()
