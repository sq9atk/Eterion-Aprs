import os
import tempfile
import unittest

from eterion import dzwiek


class DzwiekTest(unittest.TestCase):
    def test_wbudowane_pliki_sa(self):
        for kind in dzwiek.KINDS:
            self.assertTrue(os.path.isfile(dzwiek.sound_file(kind)), kind)

    def test_wlasny_plik_wygrywa(self):
        old = dzwiek.OWN
        with tempfile.TemporaryDirectory() as directory:
            dzwiek.OWN = directory
            try:
                own = os.path.join(directory, 'wiadomosc.wav')
                open(own, 'wb').close()
                self.assertEqual(dzwiek.sound_file('wiadomosc'), own)
                self.assertEqual(dzwiek.status()['own'], ['wiadomosc'])
            finally:
                dzwiek.OWN = old

    def test_nieznany_rodzaj(self):
        self.assertFalse(dzwiek.play('../x'))


if __name__ == '__main__':
    unittest.main()
