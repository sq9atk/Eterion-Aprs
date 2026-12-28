"""Ikona przy zegarze: wybór miejsca i kropka przy nieprzeczytanych wiadomościach i biuletynach."""
import os
import shutil
import tempfile
import threading
import time
import unittest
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


class Ustawienie(unittest.TestCase):
    def test_domyslnie_samo(self):
        self.assertEqual(config.validate({})['ikona'], 'samo')

    def test_zapisany_wybor_zostaje(self):
        self.assertEqual(config.validate({'ikona': 'zegar'})['ikona'], 'zegar')

    def test_nieznana_wartosc_odrzucona(self):
        with self.assertRaises(config.ConfigError):
            config.validate({'ikona': 'gora'})


class Kropka(unittest.TestCase):
    def test_co_pokazac(self):
        self.assertEqual(tray.sygnal(0, 0), ('zegar', ''))
        self.assertEqual(tray.sygnal(0, 1), ('biuletyn', 'Nowe biuletyny: 1'))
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
