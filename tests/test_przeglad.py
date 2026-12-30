"""Błędy znalezione w przeglądzie kodu 0.56.2."""
import base64
import collections
import http.client
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest import mock

from eterion import bitmap, chat, config, core, images, links, tunnel, web
from eterion.ax25 import Frame, encode_ax25
from eterion.store import Store
from tests.test_chat import Clock, FakeLink

STATIC = os.path.join(os.path.dirname(web.__file__), 'static')


def full(*args, **kw):
    raise sqlite3.OperationalError('database or disk is full')


class ReceiveTest(unittest.TestCase):
    """Połączenie bez gniazda: feed() dostaje bajty tak, jak z sieci."""

    def setUp(self):
        self.engine = core.Engine(Store(':memory:'), config.validate({'call': 'SP3ABC'}))
        self.addCleanup(self.engine.store.close)
        self.link = links.KissLink('127.0.0.1', 1, self.engine.on_frame, self.engine.on_state)
        self.link.hello(None)
        self.link._state('polaczono', 'Połączono')

    def hear(self, info):
        self.link.feed(self.link.wrap(encode_ax25(Frame('SP1AAA', 'APRS', [], info))))

    def test_gps_z_nieskonczonoscia(self):
        for info in (b'$GPRMC,0,A,5200.00,N,02100.00,E,inf,0', b'$GPGGA,1,5200.0,N,02100.0,E,1,5,1,1e999,M'):
            self.hear(info)
        self.assertEqual(len(self.engine.store.frames(10)), 2)

    @mock.patch('traceback.print_exc')
    def test_wyjatek_przy_jednej_ramce(self, printed):
        with mock.patch.object(core, 'decode', side_effect=RuntimeError('x')):
            self.hear(b'>raz')
        self.hear(b'>dwa')
        self.assertEqual([f['raw'] for f in self.engine.store.frames(10)], ['SP1AAA>APRS:>dwa'])
        self.assertEqual(self.engine.states['radio']['state'], 'polaczono')
        self.assertEqual(printed.call_count, 1)

    @mock.patch('traceback.print_exc')
    def test_pelny_dysk_widac_i_mija(self, printed):
        with mock.patch.object(self.engine.store, 'add_frame', full):
            self.hear(b'>raz')
            self.hear(b'>dwa')
        self.assertEqual(self.engine.states['radio']['state'], 'blad')
        self.assertIn('disk is full', self.engine.states['radio']['text'])
        self.assertEqual(printed.call_count, 1)  # nie przy każdej ramce
        self.hear(b'>trzy')
        self.assertEqual(self.engine.states['radio'], {'state': 'polaczono', 'text': 'Połączono'})


class TransmitTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        for module in (core, chat, images):
            self.addCleanup(setattr, module, 'time', module.time)
            module.time = self.clock
        self.engine = core.Engine(Store(':memory:'), config.validate(
            {'call': 'SP3ABC', 'lat': 52.4, 'lon': 16.9, 'transmit': True}))
        self.addCleanup(self.engine.store.close)
        self.link = self.engine.links['radio'] = FakeLink()

    def hear(self, info, source='radio'):
        self.engine.on_frame(source, Frame('SQ9XYZ', 'APRS', [], (':SP3ABC   :' + info).encode()))

    def run_for(self, seconds):
        for _ in range(seconds):
            self.clock.now += 1
            self.engine.chat.tick(self.clock.now)

    def picture(self):
        bits = bytes(bytearray(i * 37 & 255 if i % 3 == 0 else 0 for i in range(bitmap.size(64, 64))))
        row = self.engine.image_send('SQ9XYZ', {'w': 64, 'h': 64, 'bits': base64.b64encode(bits).decode()})
        return row, self.engine.store.image(row['id'])

    def test_internet_nie_kluczuje_radia(self):
        self.hear('#%zz?ff', 'aprsis')
        self.run_for(20)
        self.assertEqual(self.link.out, [])
        row, image = self.picture()
        self.run_for(20)
        self.link.out = []
        self.hear('#%{}?1'.format(image['ref']), 'aprsis')
        self.run_for(5)
        self.assertEqual(self.link.out, [])
        self.assertEqual(self.engine.store.messages('SQ9XYZ')[1:], [])  # i nie jest zwykłą wiadomością
        self.hear('#%{}?1'.format(image['ref']))
        self.run_for(10)
        self.assertEqual(len(self.link.out), 1)

    def test_prosby_o_czesci_maja_limit(self):
        row, image = self.picture()
        for i in range(60):
            self.hear('#%{}?{}'.format(image['ref'], 1 + i % 2))
            self.run_for(60)
        parts = [f for f in self.link.out if b'#%' + image['ref'].encode() + b':' in f.info]
        self.assertEqual(len(parts), images.ROUNDS)
        self.engine.chat_action('push', message_id=row['id'])  # kliknięcie pozwala od nowa
        self.run_for(120)
        self.assertGreater(len(self.link.out), images.ROUNDS + len(image['parts']))

    def test_stara_wiadomosc_czeka_na_klikniecie(self):
        row = self.engine.chat_send('SQ9XYZ', 'zaraz')[0]
        self.clock.now += chat.LATE + 1
        self.run_for(5)
        self.assertEqual(self.link.out, [])
        self.assertEqual(self.engine.store.message(row['id'])['state'], 'anulowano')
        self.engine.chat_action('retry', message_id=row['id'])
        self.run_for(5)
        self.assertEqual(len(self.link.out), 1)
        self.clock.now += 7 * 86400  # wyłączony w trakcie ponawiania
        self.run_for(5)
        self.assertEqual(len(self.link.out), 1)
        self.assertEqual(self.engine.store.message(row['id'])['state'], 'brak')

    def test_krotka_przerwa_nie_kasuje(self):
        self.engine.chat_send('SQ9XYZ', 'zaraz')
        self.clock.now += 1200
        self.run_for(5)
        self.assertEqual(len(self.link.out), 1)

    def test_bez_zapisu_nic_nie_wychodzi(self):
        self.engine.chat_send('SQ9XYZ', 'hej')
        with mock.patch.object(self.engine.store, 'add_frame', full):
            self.assertRaises(sqlite3.Error, self.engine._step, self.clock.now)
        self.assertEqual(self.link.out, [])

    def test_nieudane_nadanie_nie_zostawia_ramki(self):
        self.link.up = False
        self.assertFalse(self.engine.transmit('>x', ''))
        self.assertEqual(self.engine.store.frames(10), [])

    def test_slowa_na_rej_i_ack(self):
        kinds = [(text, chat.parse(':SP3ABC   :' + text)[1]) for text in
                 ('Rejon', 'rejs', 'REJON', 'Acknow', 'ack12', 'rej3', 'ACK12', 'ackAB', 'ackMM}AA', 'ackMM}')]
        self.assertEqual([t for t, k in kinds if k == 'tekst'], ['Rejon', 'rejs', 'REJON', 'Acknow'])


class MaintainTest(unittest.TestCase):
    @mock.patch('traceback.print_exc')
    def test_blad_bazy_nie_konczy_watku(self, printed):
        with mock.patch.object(core, 'DATABASE_WAIT', 0):
            engine = core.Engine(Store(':memory:'), config.validate({'direwolf': {'enabled': False}}))
            self.addCleanup(engine.stop)
            with mock.patch.object(engine.store, 'commit', full):
                engine.start()
                self.wait(lambda: 'wstrzymane' in engine.beacon()['state'])
            self.wait(lambda: engine.beacon()['state'] == '')
            self.assertTrue(engine._thread.is_alive())

    def wait(self, ready):
        end = time.time() + 10
        while not ready():
            self.assertLess(time.time(), end)
            time.sleep(.05)


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    @mock.patch('builtins.print')
    def test_zla_wartosc_nie_kasuje_reszty(self, printed):
        path = os.path.join(self.dir, 'ustawienia.json')
        good = config.validate({
            'call': 'SP3ABC', 'lat': 52.4, 'lon': 16.9, 'transmit': True, 'theme': 'jasny', 'blocked': ['SP1AAA'],
            'aprsis': {'enabled': True, 'passcode': '123'}, 
            'beacons': [{'call': 'SP3ABC', 'lat': 52.4, 'lon': 16.9, 'net': True, 'enabled': True, 'minutes': 45}],
            'smtp': {'enabled': True, 'host': 'a.pl', 'user': 'b@a.pl', 'password': 'tajne', 'to': 'c@a.pl'}})
        first = good['beacons'][0]
        second = dict(first, call='SP3ABC-7')
        config.save(path, dict(good, theme='z przyszłości', beacons=[dict(first, minutes=1), second, second, 5]))
        self.assertEqual(config.load(path), dict(good, theme='morski', beacons=[dict(first, minutes=30), second]))
        self.assertEqual(os.stat(path + '.zle').st_mode & 0o777, 0o600)
        for text in ('{', '[]', '{"call": 5, "smtp": 3, "blocked": 1}'):
            with open(path, 'w') as f:
                f.write(text)
            self.assertEqual(config.load(path), config.validate({}))
            with open(path + '.zle') as f:
                self.assertEqual(f.read(), text)

    def test_zapisuje_tylko_pokazany_klucz(self):
        t = tunnel.Tunnel({'host': 'h', 'user': 'u', 'port': 22, 'panel_port': 8073}, self.dir)
        lines = ['h ssh-rsa cG9kc3Rhd2lvbnk=', 'h ssh-ed25519 cHJhd2R6aXd5']
        with mock.patch.object(t, '_call', return_value=('\n'.join(lines), '', 0)):
            t._scan()
        t.state = 'nieznany'
        t.trust(t.fingerprint)
        with open(t.known) as f:
            self.assertEqual(f.read(), lines[1] + '\n')


class PageTest(unittest.TestCase):
    def setUp(self):
        self.engine = core.Engine(Store(':memory:'), config.validate({'call': 'SP3ABC'}))
        self.addCleanup(self.engine.store.close)
        self.server = web.Server(('127.0.0.1', 0), self.engine, 'brak')
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.scripts = {}
        for name in ('app', 'mapa', 'depesze', 'wysylka', 'sciezki', 'pomoc'):
            with open(os.path.join(STATIC, name + '.js'), encoding='utf-8') as f:
                self.scripts[name] = f.read()

    def post(self, path, data):
        c = http.client.HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=10)
        self.addCleanup(c.close)
        c.request('POST', path, json.dumps(data), {'Content-Type': 'application/json'})
        r = c.getresponse()
        return r.status, json.loads(r.read().decode())

    def test_czynnosci_rozmowy_ze_strony(self):
        self.engine.store.add_message('SQ9XYZ', 'in', time.time(), 'x', '1', 'odebrano', 'radio')
        self.assertEqual(self.post('/api/chat', {'action': 'clear', 'peer': 'SQ9XYZ'})[0], 200)
        self.assertEqual(self.engine.store.messages('SQ9XYZ'), [])
        actions = set(re.findall(r"'/api/chat', \{ action: '(\w+)'", self.scripts['depesze']))
        self.assertIn('clear', actions)
        for action in actions:
            self.assertEqual(self.post('/api/chat', {'action': action, 'peer': 'SQ9XYZ', 'id': 1, 'sender': self.engine.config['call']})[0], 200, action)

    def test_blad_bazy_ma_opis(self):
        with mock.patch.object(self.engine.store, 'clear_chat', full):
            code, answer = self.post('/api/chat', {'action': 'clear', 'peer': 'SQ9XYZ'})
        self.assertEqual(code, 500)
        self.assertIn('disk is full', answer['error'])

    def test_zmienne_skryptu_sie_nie_powtarzaja(self):
        for script in sorted(self.scripts):
            names = re.findall(r'^  function (\w+)', self.scripts[script], re.M)  # zmienna o nazwie funkcji ją nadpisuje
            for line in re.findall(r'^  var (.*)$', self.scripts[script], re.M):  # wspólny zakres całego pliku
                names += re.findall(r'(?:^|, )(\w+) = (?!=)', re.sub(r'\([^()]*\)|\{[^{}]*\}|\[[^\[\]]*\]', '', line))
            self.assertTrue(names, script)
            self.assertEqual([n for n, count in collections.Counter(names).items() if count > 1], [], script)

    def test_zmiana_wygladu_i_mapy_nie_przeladowuje_strony(self):
        self.assertNotIn('location.reload', self.scripts['mapa'])
        with open(os.path.join(STATIC, 'index.html'), encoding='utf-8') as f:
            head = f.read().split('</head>')[0]
        self.assertIn('<script src="wyglad.js"></script>', head)  # klasy motywu przed pierwszym rysowaniem
        with open(os.path.join(STATIC, 'wyglad.js'), encoding='utf-8') as f:
            look = f.read()
        for theme in ('ciemny', 'aprsdroid', 'wojskowy', 'morski', 'kremowy'):
            self.assertRegex(look, theme + ": '")
        for name in re.findall(r"look\.push\('([\w-]+)'\)", self.scripts['mapa']):
            self.assertIn("'" + name + "'", look)

    def test_zakladki_i_sciezki_w_o_aprs(self):
        with open(os.path.join(STATIC, 'index.html'), encoding='utf-8') as f:
            page = f.read()
        tabs = re.findall(r'data-tab="(\w+)"', page)
        self.assertIn('settings', tabs)
        shown = re.search(r"\[('stations', [^\]]*)\]\.forEach", self.scripts['app']).group(1)
        for tab in tabs:
            self.assertIn('id="tab-' + tab + '"', page)
            self.assertIn("'" + tab + "'", shown)
        paths = re.findall(r'<h4><code>([^<]+)</code>', page)
        self.assertIn('WIDE1-1,WIDE2-1', paths)
        for path in paths:  # opis nie może polecać ścieżki, której program nie przyjmie
            if path != 'bez digi':
                self.assertEqual(config.valid_path(path.replace('ZNAK', 'SR9ABC')), path.replace('ZNAK', 'SR9ABC'))


if __name__ == '__main__':
    unittest.main()
