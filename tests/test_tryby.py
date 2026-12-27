import http.client
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from eterion import config, modes, remote, tunnel
from eterion.core import Engine
from eterion.store import Store
from eterion.web import Server

SSH = {'host': '192.168.1.10', 'user': 'radio', 'port': 3222, 'panel_port': 8073}


class FakeTunnel(object):
    """Gotowy tunel: port innego panelu na tym samym komputerze."""

    def __init__(self, port):
        self.ssh, self.port, self.state, self.text = dict(SSH, panel_port=port), port, 'polaczono', ''

    def failed(self):
        self.state = 'blad'

    def status(self):
        return {'state': self.state}

    def stop(self):
        pass


class Tryby(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def server(self, engine=True):
        s = Server(('127.0.0.1', 0), None, os.path.join(self.dir, 'mapa.pmtiles'))
        s.panel = modes.Panel(s, self.dir, lambda: Engine(Store(':memory:'), config.validate(
            {'direwolf': {'enabled': False}}), os.path.join(self.dir, 'u.json')))
        if engine:
            s.panel.start('normalny')
        threading.Thread(target=s.serve_forever, args=(.01,), daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.addCleanup(s.panel.stop)
        return s

    def ask(self, server, method, path, body=None, **headers):
        c = http.client.HTTPConnection('127.0.0.1', server.server_address[1], timeout=5)
        self.addCleanup(c.close)
        if body is not None:
            headers.setdefault('Content_Type', 'application/json')
            body = json.dumps(body)
        c.request(method, path, body, dict((k.replace('_', '-'), v) for k, v in headers.items()))
        r = c.getresponse()
        return r.status, r.read(), r

    def test_normalny_i_serwer_bez_przerywania(self):
        s = self.server()
        engine = s.engine
        self.assertEqual(self.ask(s, 'POST', '/tryb/ustaw', {'mode': 'serwer'})[0], 200)
        self.assertIs(s.engine, engine)
        self.assertEqual(self.ask(s, 'GET', '/')[0], 200)
        again = modes.Panel(s, self.dir, None)
        self.assertEqual(again.mode, 'serwer')
        self.assertEqual(self.ask(s, 'POST', '/tryb/ustaw', {'mode': 'inny'})[0], 400)
        self.assertEqual(self.ask(s, 'POST', '/tryb/ustaw', {'mode': 'normalny'}, Origin='http://zla.example')[0], 403)

    def test_zmiana_trybu_bez_restartu(self):
        s = self.server()
        s.panel.restart = self.fail
        first = s.engine
        with mock.patch.object(tunnel.Tunnel, 'start'):
            status, body, _ = self.ask(s, 'POST', '/tryb/ustaw', {'mode': 'interfejs', 'ssh': SSH, 'password': 'x'})
            state = json.loads(body.decode())
            self.assertEqual((status, state['mode'], state['engine'], state['tunnel']['state']), (200, 'interfejs', False, 'laczenie'))
            self.assertEqual(self.ask(s, 'POST', '/tryb/ustaw', {'mode': 'interfejs', 'ssh': {}})[0], 400)
        for mode in ('serwer', 'normalny'):
            state = json.loads(self.ask(s, 'POST', '/tryb/ustaw', {'mode': mode})[1].decode())
            self.assertEqual((state['mode'], state['engine'], state['tunnel'], state['ssh']), (mode, True, None, SSH))
        self.assertIsNot(s.engine, first)
        self.assertEqual(self.ask(s, 'GET', '/api/state')[0], 200)

    def test_wybor_przed_startem(self):
        s = self.server(engine=False)
        status, _, r = self.ask(s, 'GET', '/')
        self.assertEqual((status, r.getheader('Location')), (302, '/tryb/?czekam'))
        self.assertEqual(self.ask(s, 'GET', '/api/state')[0], 503)
        self.assertEqual(self.ask(s, 'GET', '/tryb/')[0], 200)
        config.save(os.path.join(self.dir, 'ustawienia.json'), config.validate({'theme': 'wojskowy'}))
        state = json.loads(self.ask(s, 'GET', '/tryb/stan')[1].decode())
        self.assertFalse(state['ready'])
        self.assertEqual(state['theme'], 'wojskowy')
        self.ask(s, 'POST', '/tryb/ustaw', {'mode': 'normalny'})
        self.assertEqual(self.ask(s, 'GET', '/api/state')[0], 200)

    def test_przekazywanie(self):
        far, near = self.server(), self.server(engine=False)
        near.tunnel = FakeTunnel(far.server_address[1])
        near.panel.mode = 'interfejs'
        page = self.ask(near, 'GET', '/')
        self.assertIn(b'/tryb/wstawka.js', page[1])
        self.assertIn(b'/tryb/pasek-tryb.js', page[1])
        self.assertEqual(len(page[1]), int(page[2].getheader('Content-Length')))
        self.assertIn("default-src 'self'", page[2].getheader('Content-Security-Policy'))
        self.assertEqual(self.ask(near, 'GET', '/style.css')[1], self.ask(far, 'GET', '/style.css')[1])
        self.assertEqual(self.ask(near, 'GET', '/api/state', Host='zla.example')[0], 403)
        self.assertEqual(self.ask(near, 'POST', '/api/block', {'call': 'SP9ABC'}, Origin='http://127.0.0.1:{}'.format(
            near.server_address[1]))[0], 200)
        self.assertEqual(far.engine.config['blocked'], ['SP9ABC'])
        self.assertEqual(self.ask(near, 'POST', '/api/block', {'call': ''})[0], 400)
        with open(far.map.path, 'wb') as f:
            f.write(b'0123456789')
        part = self.ask(near, 'GET', '/map.pmtiles', Range='bytes=2-5')
        self.assertEqual((part[0], part[1]), (206, b'2345'))

    def test_zdarzenia_na_biezaco(self):
        far, near = self.server(), self.server(engine=False)
        near.tunnel = FakeTunnel(far.server_address[1])
        c = http.client.HTTPConnection('127.0.0.1', near.server_address[1], timeout=5)
        self.addCleanup(c.close)
        c.request('GET', '/api/events')
        r = c.getresponse()
        self.assertEqual(r.readline(), b'retry: 2000\n')
        r.readline()
        far.engine._publish('gone', 'SP9ABC')
        line = r.readline()
        while line != b'event: gone\n':  # wcześniej idzie wiadomość o podłączonym interfejsie
            self.assertIn(line.split(b':')[0], (b'event', b'data', b'\n'))
            line = r.readline()
        status = json.loads(self.ask(far, 'GET', '/tryb/stan')[1].decode('utf-8'))
        self.assertEqual((status['remote'], status['port']), (1, far.server_address[1]))

    def test_podglad_zdalnego_sterowania(self):
        far, near = self.server(), self.server(engine=False)
        near.tunnel = FakeTunnel(far.server_address[1])

        def state(server):
            return json.loads(self.ask(server, 'GET', '/api/state')[1].decode())
        self.ask(near, 'POST', '/api/remote', {'tab': 'chats'})  # bez otwartej strony nie ma kogo pokazywać
        self.assertEqual(state(far)['remote'], {'me': None, 'clients': [], 'log': []})
        self.assertEqual(state(near)['remote']['me'], tunnel.own_name())
        c = http.client.HTTPConnection('127.0.0.1', near.server_address[1], timeout=5)
        c.request('GET', '/api/events')
        r = c.getresponse()
        r.readline()
        self.ask(near, 'POST', '/api/remote', {'tab': 'station', 'name': 'SP9ABC', 'map': [50.1, 18.9, 11]})
        self.ask(near, 'POST', '/api/block', {'call': 'sp9zzz'})
        self.ask(near, 'POST', '/api/block', {'call': ''})  # odrzucone, więc bez wpisu
        self.ask(far, 'POST', '/api/block', {'call': 'SP9YYY'})  # miejscowe
        seen = state(far)['remote']
        self.assertEqual([(x['name'], x['view']) for x in seen['clients']],
                         [(tunnel.own_name(), {'tab': 'station', 'name': 'SP9ABC', 'map': [50.1, 18.9, 11]})])
        self.assertEqual([x['text'] for x in seen['log']], ['Blokuje SP9ZZZ', 'Połączono'])
        r.close()
        c.close()
        end = time.time() + 5
        while state(far)['remote']['clients'] and time.time() < end:
            far.engine._publish('gone', 'X')  # serwer zauważa zerwanie przy zapisie
            time.sleep(.05)
        self.assertEqual(state(far)['remote']['log'][0]['text'], 'Rozłączono')

    def test_opis_i_widok(self):
        self.assertEqual(remote.client('1'), 'inny komputer')
        self.assertEqual(remote.client('<b>x'), 'inny komputer')
        self.assertIsNone(remote.client(None))
        self.assertEqual(remote.describe('/api/message', {'to': 'sp9abc', 'text': 'a\nb'}), 'Wysyła depeszę do SP9ABC: a b')
        self.assertIsNone(remote.describe('/api/chat', {'action': 'read', 'peer': 'X'}))
        self.assertEqual(remote.describe('/api/chat', {'action': 'delete', 'peer': 'X'}), 'Usuwa rozmowę z X')
        self.assertEqual(remote.describe('/api/config', {'smtp': {'password': 'tajne'}}), 'Zapisuje ustawienia')
        self.assertIsNone(remote.view({'tab': '<x>'}))
        for bad in ([float('nan'), 0, 1], [1, 2], 'x', [91, 0, 5], [1, 2, float('inf')]):
            self.assertIsNone(remote.view({'tab': 'chat', 'map': bad})['map'])

    def test_serwer_znika(self):
        near = self.server(engine=False)
        near.tunnel = FakeTunnel(1)
        self.assertEqual(self.ask(near, 'GET', '/api/state')[0], 502)
        self.assertEqual(near.tunnel.state, 'blad')
        self.assertEqual(self.ask(near, 'GET', '/')[0], 302)

    def test_zamkniecie_dotyczy_tylko_interfejsu(self):
        far, near = self.server(), self.server(engine=False)
        near.tunnel = FakeTunnel(far.server_address[1])
        with mock.patch.object(near, 'shutdown') as here, mock.patch.object(far, 'shutdown') as there:
            self.assertEqual(self.ask(near, 'POST', '/api/quit', {})[0], 200)
            time.sleep(.1)
            self.assertTrue(here.called)
            self.assertFalse(there.called)

    def test_krzyzyk_okna_konczy_program_poza_serwerem(self):
        server = self.server()
        for mode, ends in (('normalny', True), ('interfejs', True), ('serwer', False)):
            server.panel = mock.Mock(mode=mode, ready=True)
            with mock.patch.object(server, 'shutdown') as shutdown:
                self.assertEqual(self.ask(server, 'POST', '/tryb/okno-zamkniete', {})[0], 200)
                time.sleep(.1)
                self.assertEqual(shutdown.called, ends, mode)
        server.panel = None

    def test_polaczony_sam_ze_soba(self):
        near = self.server(engine=False)
        near.tunnel = FakeTunnel(near.server_address[1])
        self.assertEqual(self.ask(near, 'GET', '/api/state')[0], 503)


class Tunel(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def ssh(self, script):
        """Udawane ssh: skrypt sh na początku PATH."""
        path = os.path.join(self.dir, 'bin', 'ssh')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            f.write('#!/bin/sh\n' + script)
        os.chmod(path, 0o755)
        patch = mock.patch.dict(os.environ, PATH=os.path.dirname(path) + os.pathsep + os.environ['PATH'])
        patch.start()
        self.addCleanup(patch.stop)

    def run_tunnel(self, *args):
        t = tunnel.Tunnel(SSH, os.path.join(self.dir, 'ustawienia'))
        self.addCleanup(t.stop)
        t.start(*args)
        end = time.time() + 5
        while t.state == 'laczenie' and time.time() < end:
            time.sleep(.02)
        return t

    def test_dane(self):
        self.assertEqual(tunnel.validate({'host': 'wyse', 'user': 'radio', 'port': '', 'panel_port': None}),
                         {'host': 'wyse', 'user': 'radio', 'port': 22, 'panel_port': 8073})
        for bad in (None, {}, dict(SSH, host='-oProxyCommand=x'), dict(SSH, user='-x'), dict(SSH, user='a b'),
                    dict(SSH, port=0), dict(SSH, panel_port='x'), dict(SSH, host='a;b')):
            self.assertRaises(config.ConfigError, tunnel.validate, bad)

    def test_haslo_nie_wychodzi_poza_pamiec(self):
        out = os.path.join(self.dir, 'wynik')
        self.ssh('echo "$@" > {0}.args; "$SSH_ASKPASS" > {0}.haslo\necho "Permission denied (password)." >&2\nexit 255\n'.format(out))
        t = self.run_tunnel('taj ne%$', False)
        self.assertEqual(t.state, 'haslo')
        self.assertIn('nie przyjął', t.text)
        with open(out + '.haslo') as f:
            self.assertEqual(f.read(), 'taj ne%$\n')
        with open(out + '.args') as f:
            args = f.read()
        self.assertNotIn('taj', args)
        self.assertIn('StrictHostKeyChecking=yes', args)
        self.assertIsNone(t._password)
        self.assertFalse(os.path.exists(t.directory))

    def test_zmieniony_klucz_serwera(self):
        self.ssh('echo "WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!\nHost key verification failed." >&2; exit 255\n')
        t = self.run_tunnel()
        self.assertEqual(t.state, 'zmieniony')
        self.assertRaises(config.ConfigError, t.trust, t.fingerprint)

    def test_awaria_sieci_jest_ponawiana(self):
        self.ssh('echo "ssh: connect to host x port 22: No route to host" >&2; exit 255\n')
        t = self.run_tunnel()
        self.assertEqual(t.state, 'blad')
        self.assertIn('No route to host', t.text)
        self.assertTrue(t._thread.is_alive())

    def test_brak_ssh(self):
        with mock.patch.dict(os.environ, PATH=self.dir):
            t = self.run_tunnel()
        self.assertIn('openssh-client', t.text)


if __name__ == '__main__':
    unittest.main()
