"""Ikona przy zegarze: wybór miejsca i koperta przy nieprzeczytanych wiadomościach i biuletynach."""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from eterion import config, core, tray, web
from eterion.ax25 import Frame
from eterion.store import Store


class Wybor(unittest.TestCase):
    def test_samo_zalezy_od_pulpitu(self):
        self.assertEqual(tray.wybierz('samo', 'GNOME'), 'pasek')
        self.assertEqual(tray.wybierz('samo', 'UBUNTU:UNITY'), 'pasek')
        self.assertEqual(tray.wybierz('samo', 'MATE'), 'zegar')
        self.assertEqual(tray.wybierz('samo', ''), 'zegar')

    def test_wyrazny_wybor_wygrywa_z_pulpitem(self):
        self.assertEqual(tray.wybierz('zegar', 'GNOME'), 'zegar')
        self.assertEqual(tray.wybierz('pasek', ''), 'pasek')
        self.assertEqual(tray.wybierz('brak', 'UNITY'), 'brak')
        self.assertEqual(tray.wybierz('siec', 'MATE'), 'siec')


class Ustawienie(unittest.TestCase):
    """Wybór działa od razu: stara ikona znika, a nowa rusza (tu zamiast niej „sleep”)."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        patch = mock.patch.object(config, 'CONFIG_DIR', self.folder)
        patch.start()
        self.addCleanup(patch.stop)

    def ikona(self, *args):
        icon = tray.Ikona(['sleep', '60'], *args)
        self.addCleanup(icon.stop)
        icon.start()
        return icon

    def dawne(self, miejsce):
        with open(os.path.join(self.folder, 'ustawienia.json'), 'w') as f:
            json.dump({'ikona': miejsce}, f)

    def test_domyslnie_samo(self):
        self.assertEqual(tray.miejsce_ikony(), 'samo')

    def test_zmiana_i_ukrycie_od_razu(self):
        icon = self.ikona()
        first = icon.process
        icon.change('zegar')
        self.assertIsNotNone(first.poll())
        self.assertIsNone(icon.process.poll())
        second = icon.process
        icon.change('brak')
        self.assertIsNotNone(second.poll())
        self.assertIsNone(icon.process)
        self.assertEqual(tray.miejsce_ikony(), 'brak')
        icon.change('samo')
        self.assertIsNone(icon.process.poll())

    def test_nieznana_wartosc_odrzucona(self):
        icon = self.ikona()
        for wrong in ('gora', None, []):
            with self.assertRaises(config.ConfigError):
                icon.change(wrong)
        self.assertIsNone(icon.process.poll())

    def test_bez_ikony_z_wiersza_polecen(self):
        icon = self.ikona(False)
        icon.change('zegar')
        self.assertIsNone(icon.process)

    def test_dawny_wybor_przeniesiony_raz(self):
        self.dawne('brak')
        self.assertIsNone(self.ikona().process)
        os.remove(os.path.join(self.folder, 'ustawienia.json'))
        self.assertEqual(tray.miejsce_ikony(), 'brak')
        self.dawne('pasek')
        self.ikona()
        self.assertEqual(tray.miejsce_ikony(), 'brak')

    def test_przez_strone_takze_bez_programu_z_radiem(self):
        server = web.Server(('127.0.0.1', 0), None, '/nie/ma')  # jak w trybie „interfejs”
        self.addCleanup(server.server_close)
        server.icon = self.ikona()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        url = 'http://127.0.0.1:{}/tryb/ikona'.format(server.server_address[1])

        def ask(data=None):
            body = data and json.dumps(data).encode()
            with urllib.request.urlopen(urllib.request.Request(url, body, {'Content-Type': 'application/json'})) as r:
                return json.loads(r.read().decode())
        self.assertEqual(ask(), {'miejsce': 'samo'})
        self.assertEqual(ask({'miejsce': 'brak'}), {'miejsce': 'brak'})
        self.assertIsNone(server.icon.process)
        with self.assertRaises(urllib.error.HTTPError) as e:
            ask({'miejsce': 'gora'})
        e.exception.close()
        self.assertEqual((e.exception.code, ask()), (400, {'miejsce': 'brak'}))


class Kropka(unittest.TestCase):
    def test_co_pokazac(self):
        self.assertEqual(tray.sygnal(0, 0), ('zegar', ''))
        self.assertEqual(tray.sygnal(0, 1), ('biuletyn', 'Nowe biuletyny: 1'))
        self.assertEqual(tray.sygnal(2, 1, 'en'), ('wiadomosc', 'New messages: 2, new bulletins: 1'))
        self.assertEqual(tray.sygnal(2, 1), ('wiadomosc', 'Nowe wiadomości: 2, nowe biuletyny: 1'))

    def test_obrazki(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        with mock.patch.object(config, 'CONFIG_DIR', folder):
            paths = tray.obrazki()
        texts = {}
        for name, path in paths.items():
            self.assertEqual(os.path.dirname(path), folder)
            with open(path, encoding='utf-8') as f:
                texts[name] = f.read()
            self.assertIn('viewBox="-12 -12 88 88"', texts[name])
        self.assertEqual(len(set(texts.values())), 3)

    def test_licznik_z_programu(self):
        engine = core.Engine(Store(':memory:'), config.validate({'call': 'SP9XXX'}))
        self.addCleanup(engine.store.close)
        server = web.Server(('127.0.0.1', 0), engine, '/nie/ma')
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        self.assertEqual(tray.nieprzeczytane(port), (0, 0))
        for info in (b':SP9XXX   :hej{1', b':BLN1     :spotkanie'):
            engine.on_frame('radio', Frame('SP1AAA', 'APRS', [], info))
        end = time.time() + 5
        while tray.nieprzeczytane(port) != (1, 1) and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(tray.nieprzeczytane(port), (1, 1))
        engine.bulletins_read()
        self.assertEqual(tray.nieprzeczytane(port), (1, 0))
        engine.chat_action('read', 'SP1AAA')
        self.assertEqual(tray.nieprzeczytane(port), (0, 0))

    def test_bez_programu_zera(self):
        self.assertEqual(tray.nieprzeczytane(1), (0, 0))


if __name__ == '__main__':
    unittest.main()
