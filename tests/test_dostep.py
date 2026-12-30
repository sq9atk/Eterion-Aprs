"""Dostęp zdalny: bez hasła nic, z hasłem strona, ale nie to, co dotyczy samego komputera."""
import http.client
import json
import os
import socket
import stat
import tempfile
import threading
import time
import unittest
from unittest import mock

from eterion import config, core, dostep, web
from eterion.store import Store

FORM = {'Content-Type': 'application/x-www-form-urlencoded'}
JSON = {'Content-Type': 'application/json'}


class Dostep(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        patch = mock.patch.object(dostep, 'ROUNDS', 10)
        patch.start()
        self.addCleanup(patch.stop)
        engine = core.Engine(Store(':memory:'), config.validate({'call': 'SP9XXX'}))
        self.addCleanup(engine.store.close)
        while True:
            self.main = web.Server(('127.0.0.1', 0), engine, '/nie/ma')
            self.path = os.path.join(directory.name, 'dostep.json')
            self.access = self.main.access = dostep.Access(self.main, self.path)
            self.access.change({'enabled': True, 'password': 'dobre haslo'})
            if self.access.server:
                break
            self.main.server_close()
        threading.Thread(target=self.main.serve_forever, daemon=True).start()
        self.addCleanup(self.main.server_close)
        self.addCleanup(self.main.shutdown)
        self.addCleanup(self.access.stop)

    def ask(self, method, path, body=None, headers=None, port=None, raw=False):
        c = http.client.HTTPConnection('127.0.0.1', port or self.access.port(), timeout=5)
        self.addCleanup(c.close)
        c.request(method, path, body, headers or {})
        r = c.getresponse()
        return r if raw else (r.status, r.read())

    def login(self, password='dobre+haslo'):
        r = self.ask('POST', '/logowanie', 'haslo=' + password, FORM, raw=True)
        return r.status, (r.getheader('Set-Cookie') or '').partition(';')[0]

    def test_ikony_zakladki_bez_hasla(self):
        for path in dostep.ICONS:
            self.assertEqual(self.ask('GET', path, raw=True).status, 200, path)

    def test_bez_hasla_nic(self):
        self.assertIn(b'haslo', self.ask('GET', '/')[1])
        for path in ('/api/state', '/api/events', '/app.js', '/tryb/stan', '/tryb/widok.js', '/dzwieki/wiadomosc.wav', '/index.html/../app.js'):
            self.assertEqual(self.ask('GET', path)[0], 401, path)
        for path in ('/api/message', '/api/beacon', '/api/config', '/api/quit', '/tryb/dostep'):
            self.assertEqual(self.ask('POST', path, '{}', JSON)[0], 401, path)
        self.assertEqual(self.ask('GET', '/api/state', headers={'Cookie': 'eterion=zly'})[0], 401)

    def test_po_zalogowaniu(self):
        status, cookie = self.login()
        self.assertEqual(status, 303)
        me = {'Cookie': cookie}
        self.assertEqual(self.ask('GET', '/api/state', headers=me)[0], 200)
        self.assertIn(b'id="stations"', self.ask('GET', '/', headers=me)[1])
        self.assertEqual(self.ask('GET', '/dzwieki/wiadomosc.wav', headers=me)[1][:4], b'RIFF')
        self.assertEqual(self.ask('GET', '/dzwieki/../ustawienia.wav', headers=me)[0], 404)
        for path in ('/tryb/dostep', '/tryb/aktualizacja', '/tryb/podsluch', '/tryb/dzwiek'):
            self.assertEqual(self.ask('GET', path, headers=me)[0], 403, path)
        for path in list(web.POST_HERE) + ['/api/serwer', '/api/serwer?x', '/tryb/dostep?x']:
            self.assertEqual(self.ask('POST', path, '{}', dict(JSON, **me))[0], 403, path)
        self.assertEqual(self.ask('POST', '/api/clear', '{"what": "frames"}', dict(JSON, **me))[0], 200)

    def test_z_internetu_dopiero_po_wlaczeniu(self):
        verify = lambda: self.access.server.verify_request(None, ('8.8.8.8', 1))
        name = {'Host': 'dom.example.com'}
        self.assertFalse(verify())
        self.access.change({'enabled': True, 'internet': True})
        self.assertTrue(verify())
        self.assertEqual(self.ask('GET', '/', headers=name)[0], 200)
        self.assertTrue(dostep.Access(self.main, self.path).data['internet'])
        self.access.change({'enabled': True, 'internet': False})
        self.assertFalse(verify())
        self.assertEqual(self.ask('GET', '/', headers=name)[0], 403)

    def test_wlasny_port(self):
        default = self.access.port()
        for bad in (80, 70000, '9000', self.main.server_address[1]):
            with self.assertRaises(dostep.ConfigError):
                self.access.change({'enabled': True, 'port': bad})
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            free = s.getsockname()[1]
        self.access.change({'enabled': True, 'port': free})
        self.assertEqual(self.ask('GET', '/', raw=True, port=free).status, 200)
        self.assertEqual(dostep.Access(self.main, self.path).port(), free)
        self.access.change({'enabled': True, 'port': default})
        self.assertEqual((self.access.port(), self.access.data['port']), (default, 0))

    def test_wlasny_komputer_idzie_na_strone_lokalna(self):
        self.assertTrue(dostep.own('192.168.1.5', '192.168.1.5'))
        self.assertFalse(dostep.own('192.168.1.6', '192.168.1.5'))
        self.assertFalse(dostep.own('127.0.0.1', '127.0.0.1'))
        with mock.patch.object(dostep, 'own', return_value=True):
            r = self.ask('GET', '/', raw=True)
        self.assertEqual(r.getheader('Location'), 'http://127.0.0.1:{}/'.format(self.main.server_address[1]))

    def test_obca_strona_nie_wejdzie(self):
        me = {'Cookie': self.login()[1]}
        self.assertEqual(self.ask('GET', '/api/state', headers=dict(me, Host='zla.example.com'))[0], 403)
        self.assertEqual(self.ask('POST', '/api/clear', '{}', dict(JSON, Origin='http://zla.example.com', **me))[0], 403)
        for address, inside in (('192.168.1.5', True), ('10.0.0.1', True), ('8.8.8.8', False), ('::1', False), ('x', False)):
            self.assertEqual(dostep.private(address), inside)

    def test_zgadywanie_hasla(self):
        self.assertEqual([self.login('zle')[0] for _ in range(dostep.TRIES + 1)], [401] * dostep.TRIES + [429])
        self.assertEqual(self.login()[0], 429)

    def test_nowe_haslo_i_wylaczenie_rozlaczaja(self):
        me = {'Cookie': self.login()[1]}
        stream = self.ask('GET', '/api/events', headers=me, raw=True)
        self.assertEqual(stream.status, 200)
        self.assertEqual(self.main.pages, 0)
        self.access.change({'enabled': True, 'password': 'inne haslo'})
        end = time.time() + 5
        while stream.readline() and time.time() < end:
            pass
        self.assertLess(time.time(), end)
        self.assertEqual(self.ask('GET', '/api/state', headers=me)[0], 401)
        self.access.change({'enabled': False})
        with self.assertRaises(OSError):
            self.ask('GET', '/')

    def test_plik_i_domyslne(self):
        self.login()
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        with open(self.path) as f:
            self.assertNotIn('dobre', f.read())
        self.assertTrue(dostep.Access(self.main, self.path).data['devices'])  # po restarcie telefon nie loguje się od nowa
        fresh = dostep.Access(self.main, self.path + '.brak')
        fresh.apply()
        self.assertIsNone(fresh.server)
        for bad in ({'enabled': True}, {'enabled': True, 'password': 'krotkie'}, {'enabled': True, 'password': 5}):
            with self.assertRaises(config.ConfigError):
                fresh.change(bad)
        with open(self.path + '.zly', 'w') as f:
            json.dump({'enabled': 'tak', 'devices': []}, f)
        self.assertFalse(dostep.Access(self.main, self.path + '.zly').data['enabled'])

    def test_glowny_serwer_ustawia(self):
        port = self.main.server_address[1]
        status = json.loads(self.ask('GET', '/tryb/dostep', port=port)[1].decode())
        self.assertTrue(status['enabled'])
        self.assertNotIn('hash', status)


if __name__ == '__main__':
    unittest.main()
