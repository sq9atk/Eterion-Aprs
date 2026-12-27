"""Ikona przy starcie: wybór miejsca w ustawieniach i to, co z niego wynika."""
import unittest

from eterion import config, tray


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


if __name__ == '__main__':
    unittest.main()
