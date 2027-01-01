"""Okno z przeglądarki, gdy brakuje bibliotek własnego okna (Ubuntu 14.04)."""
import os
import tempfile
import unittest
from unittest import mock

from eterion import __main__ as main, okno, przegladarka


class OknoZPrzegladarki(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name
        self.patch(przegladarka.config, 'DIR', self.directory)
        self.patch(przegladarka, 'find', return_value='/usr/bin/firefox')
        self.start = self.patch(przegladarka.subprocess, 'Popen')
        self.windows = self.patch(przegladarka, '_windows', return_value=0)
        environment = mock.patch.dict(os.environ, {'DISPLAY': ':9'})
        environment.start()
        self.addCleanup(environment.stop)

    def patch(self, target, name, *value, **options):
        patcher = mock.patch.object(target, name, *value, **options)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_wlasny_profil_i_klasa_okna(self):
        self.assertTrue(przegladarka.run('http://127.0.0.1:8073/', 8073))
        args = self.start.call_args[0][0]
        self.assertIn('--no-remote', args)
        self.assertEqual(args[args.index('--class') + 1], 'eterion-okno')
        self.assertEqual(self.start.call_args[1]['env']['MOZ_APP_REMOTINGNAME'], 'eterion-okno')
        profile = args[args.index('--profile') + 1]
        with open(os.path.join(profile, 'user.js'), encoding='utf-8') as f:
            self.assertIn('user_pref("browser.shell.checkDefaultBrowser", false);', f.read())
        self.assertTrue(os.path.isfile(os.path.join(profile, 'chrome', 'userChrome.css')))

    def test_chromium_jako_aplikacja(self):
        args = przegladarka.command('/usr/bin/chromium-browser', 'http://127.0.0.1:8073/', True)[0]
        self.assertIn('--app=http://127.0.0.1:8073/', args)
        self.assertIn('--start-fullscreen', args)

    def test_drugie_klikniecie_tylko_wyciaga_okno(self):
        with mock.patch.object(przegladarka.okno, '_claim', return_value=None):
            self.assertTrue(przegladarka.run('http://127.0.0.1:8073/', 8073))
            # adresu otwartego okna nie zmienimy, więc te strony idą do zwykłej przeglądarki
            self.assertFalse(przegladarka.run('http://127.0.0.1:8073/tryb/', 8073))
            self.assertFalse(przegladarka.run('http://127.0.0.1:8073/#wyslij', 8073))
        self.windows.return_value = 1  # okno widać, choć otworzył je ktoś inny, np. skrypt
        self.assertTrue(przegladarka.run('http://127.0.0.1:8073/', 8073))
        self.windows.assert_called_with('pokaz')
        self.assertFalse(self.start.called)

    def test_polecenia_dla_okna(self):
        for command in (okno.MINIMIZE, okno.CLOSE):
            self.assertTrue(przegladarka.run(command, 8073))
            self.windows.assert_called_with(command)
        self.assertFalse(self.start.called)

    def test_bez_pulpitu_albo_przegladarki(self):
        with mock.patch.dict(os.environ, {'DISPLAY': ''}):
            self.assertFalse(przegladarka.run('http://127.0.0.1:8073/', 8073))
        przegladarka.find.return_value = None
        self.assertFalse(przegladarka.run('http://127.0.0.1:8073/', 8073))
        self.assertFalse(self.start.called)

    def test_wlasne_okno_ma_pierwszenstwo(self):
        with mock.patch.object(main.okno, 'run') as own, mock.patch.object(przegladarka, 'run') as other:
            main._window('u', 8073, False)
            self.assertFalse(other.called)
            own.side_effect = okno.NoWindow('brak bibliotek')
            main._window('u', 8073, False)
            other.assert_called_once_with('u', 8073, False)
            other.return_value = False
            self.assertRaises(okno.NoWindow, main._window, 'u', 8073, False)


class Snap(unittest.TestCase):
    def test_skrypt_uruchamiajacy_snapa_odpada(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'firefox')
            for text, snap in (('#!/bin/sh\nexec /snap/bin/firefox "$@"\n', True), ('#!/bin/sh\nexec ./firefox-bin\n', False)):
                with open(path, 'w') as f:
                    f.write(text)
                self.assertEqual(przegladarka._snap(path), snap)


if __name__ == '__main__':
    unittest.main()
