import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.request

from aprs_panel import config
from aprs_panel.ax25 import Frame
from aprs_panel.core import Engine
from aprs_panel.decode import decode
from aprs_panel.journal import Journal
from aprs_panel.store import Store
from aprs_panel.web import Server

POS = '5224.50N/01655.40E>'


def frame(info, src='SP3ABC', dst='APRS'):
    return Frame(src, dst, [], info.encode())


class Messaging(unittest.TestCase):
    def test_z_ramki(self):
        for info, want in (('=' + POS, True), ('@092345z' + POS, True), ('!' + POS, False), ('/092345z' + POS, False),
                           (':SP3XYZ   :czesc{1', True), ('>status', None)):
            self.assertEqual(decode(frame(info)).get('msg'), want, info)

    def test_mic_e(self):
        body = '`(_fn"Oj/'
        for mark, want in (('>', True), (']', True), ('`', True), ("'", False), ('', None)):
            got = decode(frame(body + mark + 'opis', dst='S32U6T'))
            self.assertEqual((got['kind'], got.get('msg')), ('pozycja', want), mark)

    def test_kto_pisal_ten_przyjmuje(self):
        engine = Engine(Store(':memory:'), config.validate({}))
        engine.on_frame('radio', frame('!' + POS))
        self.assertFalse(engine.stations['SP3ABC']['msg'])
        engine.on_frame('radio', frame(':SP3XYZ   :czesc{1'))
        engine.on_frame('radio', frame('!' + POS + ' dalej'))
        self.assertTrue(engine.stations['SP3ABC']['msg'])


class Wyglad(unittest.TestCase):
    def test_styl_aprsdroid(self):
        self.assertEqual(config.validate({'theme': 'aprsdroid'})['theme'], 'aprsdroid')
        self.assertEqual(config.validate({'theme': 'wojskowy'})['theme'], 'wojskowy')
        self.assertRaises(config.ConfigError, config.validate, {'theme': 'inny'})


class Restart(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def test_listy_czyste_dziennik_zostaje(self):
        db = os.path.join(self.dir, 'h.db')
        log = os.path.join(self.dir, 'aprs-panel')
        engine = Engine(Store(db), config.validate({}), journal=Journal(log))
        engine.on_frame('radio', frame('!' + POS + 'a\nb'))
        engine.on_frame('radio', frame('!' + POS + 'drugi'))
        engine.store.add_message('SP3XYZ', 'in', 1, 'czesc', '1', 'odebrano', 'radio')
        engine.stop()
        store = Store(db)
        store.clear_heard()
        engine = Engine(store, config.validate({}))
        self.assertEqual((engine.snapshot()['frames'], engine.stations, len(store.messages('SP3XYZ'))), ([], {}, 1))
        names = sorted(os.listdir(log))
        self.assertEqual([n.split('-')[0] for n in names], ['ramki', 'stacje'])
        with open(os.path.join(log, names[0]), encoding='utf-8') as f:
            self.assertEqual(len(f.read().splitlines()), 2)
        with open(os.path.join(log, names[1]), encoding='utf-8') as f:
            self.assertEqual(len(f.read().splitlines()), 1)

    def test_zamkniecie(self):
        server = Server(('127.0.0.1', 0), Engine(Store(':memory:'), config.validate({})), 'brak')
        thread = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        url = 'http://127.0.0.1:{}/api/quit'.format(server.server_address[1])
        request = urllib.request.Request(url, b'{}', {'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=5) as r:
            self.assertEqual(json.loads(r.read().decode()), {})
        thread.join(5)
        self.assertFalse(thread.is_alive())
