"""Szukanie serwerów Eterion APRS w sieci lokalnej (UDP).

Interfejs wysyła pytanie do wszystkich w sieci, a programy w trybie „serwer” odpowiadają nazwą komputera, portem
SSH i portem panelu. Nic więcej: panel nadal słucha tylko na 127.0.0.1, a wejść można tylko przez SSH. Serwer sam
się nie ogłasza, odpowiada wyłącznie na pytanie i tylko adresom z sieci prywatnych.
"""
import fcntl
import glob
import ipaddress
import json
import re
import select
import socket
import struct
import threading
import time
import uuid

PORT = 8073  # UDP; nie zależy od portu panelu, bo szukający go jeszcze nie zna
QUESTION = b'ETERION-SZUKAM '
NONCE = re.compile(r'^[0-9a-f]{32}$')
NAME = re.compile(r'^[A-Za-z0-9._-]{1,63}$')
SSHD = '/etc/ssh/sshd_config'
SIOCGIFBRDADDR = 0x8919
WAIT = 2.0
LIMIT = 20  # odpowiedzi na sekundę

_mine = set()  # nasze pytania: na nie nie odpowiadamy


def ssh_port(path=SSHD):
    """Port SSH tego komputera z ustawień sshd (pierwszy obowiązujący)."""
    for name in sorted(glob.glob(path + '.d/*.conf')) + [path]:
        try:
            with open(name, encoding='utf-8', errors='replace') as f:
                for line in f:
                    match = re.match(r'^\s*Port[\s=]+(\d{1,5})\s*(#.*)?$', line, re.I)
                    if match and _port(int(match.group(1))):
                        return int(match.group(1))
                    if re.match(r'^\s*Match\s', line, re.I):
                        break
        except OSError:
            pass
    return 22


def _port(value):
    return isinstance(value, int) and not isinstance(value, bool) and 0 < value < 65536


def _private(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.version == 4 and (ip.is_private or ip.is_link_local)


class Answerer(object):
    """Odpowiada na pytania, gdy program pracuje jako serwer."""

    def __init__(self, panel_port, port=PORT, address='0.0.0.0'):
        self.panel_port = panel_port
        self.where = (address, port)
        self.sock = None
        self.thread = None

    def run(self, on):
        if not on or self.sock:
            if not on:
                self.stop()
            return
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.bind(self.where)
        except OSError as e:
            s.close()
            print('Interfejsy nie znajdą tego serwera same, port UDP {} jest zajęty: {}'.format(self.where[1], e))
            return
        self.sock = s
        self.thread = threading.Thread(target=self._answer, args=(s,), name='szukaj')
        self.thread.daemon = True
        self.thread.start()

    def stop(self):
        s, self.sock = self.sock, None
        if s:
            self.thread.join(2)
            s.close()

    def _answer(self, s):
        second, count = 0, 0
        while self.sock is s:
            if not select.select([s], [], [], .5)[0]:
                continue
            try:
                data, sender = s.recvfrom(512)
                nonce = data[len(QUESTION):].decode('ascii')
            except (OSError, ValueError):
                continue
            if not data.startswith(QUESTION) or not NONCE.match(nonce) or nonce in _mine or not _private(sender[0]):
                continue
            now = int(time.time())
            second, count = now, count + 1 if now == second else 1
            if count > LIMIT:
                continue
            answer = {'eterion': nonce, 'name': re.sub(r'[^A-Za-z0-9._-]', '-', socket.gethostname())[:63] or 'serwer',
                      'port': ssh_port(), 'panel_port': self.panel_port}
            try:
                s.sendto(json.dumps(answer).encode('ascii'), sender)
            except OSError:
                pass


def broadcasts():
    """Adresy rozgłoszeniowe wszystkich kart sieciowych."""
    found = ['255.255.255.255']
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for _, name in socket.if_nameindex():
            try:
                data = fcntl.ioctl(s.fileno(), SIOCGIFBRDADDR, struct.pack('256s', name.encode()[:15]))
            except OSError:
                continue  # karta bez adresu
            address = socket.inet_ntoa(data[20:24])
            if address not in found and address != '0.0.0.0':
                found.append(address)
    return found


def _read(data, sender, nonce):
    """Sprawdzona odpowiedź albo None: w sieci może odpowiedzieć każdy i czymkolwiek."""
    try:
        a = json.loads(data.decode('ascii'))
        if a['eterion'] != nonce or not NAME.match(a['name']) or not _port(a['port']) or not _port(a['panel_port']):
            return None
    except (ValueError, KeyError, TypeError):
        return None
    return {'host': sender, 'name': a['name'], 'port': a['port'], 'panel_port': a['panel_port']}


def search(where=None, port=PORT, wait=WAIT):
    """Lista serwerów w sieci. Zgłasza OSError, gdy nie ma żadnej sieci."""
    nonce, found, error = uuid.uuid4().hex, {}, None
    _mine.add(nonce)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            end, ask = time.time() + wait, 0
            while time.time() < end and len(found) < 50:
                if time.time() >= ask:  # powtarzamy, bo pakiet UDP może zginąć
                    ask, sent = time.time() + wait / 3, False
                    for address in where or broadcasts():
                        try:
                            s.sendto(QUESTION + nonce.encode('ascii'), (address, port))
                            sent = True
                        except OSError as e:
                            error = e
                    if not sent:
                        raise error
                if not select.select([s], [], [], max(0, min(ask, end) - time.time()))[0]:
                    continue
                try:
                    data, sender = s.recvfrom(1024)
                except OSError:
                    continue
                answer = _read(data, sender[0], nonce)
                if answer:
                    found[(answer['host'], answer['panel_port'])] = answer
    finally:
        _mine.discard(nonce)
    return sorted(found.values(), key=lambda a: (a['name'].lower(), a['host']))
