"""Tryby pracy: normalny (program i strona), serwer (bez otwierania strony), interfejs (strona panelu z innego komputera).

Tryb jest osobno od ustawień stacji, w pliku tryb.json, bo dotyczy tego komputera, a nie serwera.
"""
import json
import os
import threading
import uuid

from . import config, tunnel

MODES = ('normalny', 'serwer', 'interfejs')
BOOT = uuid.uuid4().hex  # po nim strona poznaje, że program uruchomił się od nowa


class Panel(object):
    def __init__(self, server, directory, make_engine):
        self.server = server
        self.directory = directory
        self.path = os.path.join(directory, 'tryb.json')
        self.make_engine = make_engine
        self.lock = threading.RLock()
        self.mode, self.ssh = 'normalny', None
        self.ready = False  # False, dopóki użytkownik wybiera tryb
        self.answerer = None  # szukaj.Answerer: odpowiada szukającym w sieci, gdy to serwer
        self.restart = None  # ustawia go __main__: po zmianie trybu program uruchamia się od nowa
        try:
            with open(self.path, encoding='utf-8') as f:
                data = json.load(f)
            if data['mode'] in MODES:
                self.mode = data['mode']
            if data.get('ssh'):
                self.ssh = tunnel.validate(data['ssh'])
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as e:
            print('Pomijam uszkodzony plik {}: {}'.format(self.path, e))

    def theme(self):
        engine = self.server.engine
        return (engine.config if engine else config.load(os.path.join(self.directory, 'ustawienia.json')))['theme']

    def status(self):
        t = self.server.tunnel
        return {'mode': self.mode, 'ready': self.ready, 'ssh': self.ssh, 'tunnel': t and t.status(),
                'engine': self.server.engine is not None, 'theme': self.theme(), 'boot': BOOT}

    def start(self, mode=None, password=None, remember=False):
        """Uruchamia tryb. Przejście między normalnym a serwerem nie przerywa odbioru."""
        with self.lock:
            self.mode = mode or self.mode
            self._stop_tunnel()
            if self.mode == 'interfejs':
                self._stop_engine()
                if self.ssh:
                    self._connect(password, remember)
            elif self.server.engine is None:
                engine = self.make_engine()
                engine.start()
                self.server.engine = engine
            if self.answerer:
                self.answerer.run(self.mode == 'serwer')
            self.ready = True

    def choose(self, data):
        """Wybór ze strony: zapisuje i przełącza. True, gdy program ma się teraz uruchomić od nowa."""
        mode = data.get('mode')
        if mode not in MODES:
            raise config.ConfigError('Wybierz tryb pracy')
        with self.lock:
            ssh = tunnel.validate(data.get('ssh')) if mode == 'interfejs' else self.ssh
            password, remember = _password(data), data.get('remember') is True
            changed = self.ready and (mode != self.mode or ssh != self.ssh)
            config.save(self.path, {'mode': mode, 'ssh': ssh})
            self.ssh = ssh
            if changed and self.restart:
                self.restart(password, remember)
                return True
            self.start(mode, password, remember)
            return False

    def trust(self, data):
        with self.lock:
            t = self.server.tunnel
            if t is None:
                raise config.ConfigError('Najpierw połącz się z serwerem')
            t.trust(data.get('fingerprint'))
            password, remember = _password(data), data.get('remember') is True
            self._stop_tunnel()
            self._connect(password, remember)

    def stop(self):
        with self.lock:
            if self.answerer:
                self.answerer.stop()
            self._stop_tunnel()
            self._stop_engine()

    def _connect(self, password, remember):
        t = tunnel.Tunnel(self.ssh, self.directory)
        t.start(password, remember)
        self.server.tunnel = t

    def _stop_tunnel(self):
        t, self.server.tunnel = self.server.tunnel, None
        if t:
            t.stop()

    def _stop_engine(self):
        engine, self.server.engine = self.server.engine, None
        if engine:
            engine.stop()


def _password(data):
    password = data.get('password') or ''
    if not isinstance(password, str) or len(password) > 500 or any(c in password for c in '\0\r\n'):
        raise config.ConfigError('Hasło: niedozwolone znaki')
    return password
