import os
import shutil
import tempfile
import unittest
from unittest import mock

from aprs_panel import config, migrate


class MigrateTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        names = {'DIR': '.eterion', 'LOG_DIR': '.eterion/dziennik', 'OLD_CONFIG_DIR': '.config/aprs-panel',
                 'OLD_DATA_DIR': '.local/share/aprs-panel', 'OLD_LOG_DIR': 'aprs-panel'}
        patch = mock.patch.multiple(config, **{k: self.path(v) for k, v in names.items()})
        patch.start()
        self.addCleanup(patch.stop)
        quiet = mock.patch('builtins.print')
        quiet.start()
        self.addCleanup(quiet.stop)

    def path(self, name):
        return os.path.join(self.home, name)

    def write(self, name, text):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with open(self.path(name), 'w') as f:
            f.write(text)

    def read(self, name):
        with open(self.path(name)) as f:
            return f.read()

    def test_moves_everything_and_leaves_links(self):
        self.write('.config/aprs-panel/ustawienia.json', 'poczta')
        os.chmod(self.path('.config/aprs-panel/ustawienia.json'), 0o600)
        self.write('.config/aprs-panel/klucze/id', 'klucz')
        self.write('.local/share/aprs-panel/historia.db', 'baza')
        self.write('.local/share/aprs-panel/historia.db-wal', 'wal')
        self.write('aprs-panel/ramki-2026-12-25.log', 'ramka')
        migrate.run()
        migrate.run()  # drugi raz nic nie psuje
        self.assertEqual(self.read('.eterion/ustawienia.json'), 'poczta')
        self.assertEqual(self.read('.eterion/klucze/id'), 'klucz')
        self.assertEqual(self.read('.eterion/historia.db-wal'), 'wal')
        self.assertEqual(self.read('.eterion/dziennik/ramki-2026-12-25.log'), 'ramka')
        self.assertEqual(os.stat(self.path('.eterion/ustawienia.json')).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.path('.eterion')).st_mode & 0o777, 0o700)
        # stary skrypt startowy dalej trafia do tego samego pliku
        self.write('.local/share/aprs-panel/direwolf.log', 'log')
        self.assertEqual(self.read('.eterion/direwolf.log'), 'log')
        self.assertFalse(os.path.exists(self.path('aprs-panel')))

    def test_fresh_install_has_no_links(self):
        migrate.run()
        self.assertFalse(os.path.lexists(self.path('.config/aprs-panel')))
        self.assertFalse(os.path.lexists(self.path('.local/share/aprs-panel')))

    def test_never_overwrites(self):
        self.write('.eterion/historia.db', 'nowa')
        self.write('.eterion/start.log', 'nowy')
        self.write('.local/share/aprs-panel/historia.db', 'stara')
        self.write('.local/share/aprs-panel/historia.db-wal', 'stary wal')
        self.write('.local/share/aprs-panel/start.log', 'stary')
        self.write('.eterion/start.lock', '')
        self.write('.local/share/aprs-panel/start.lock', '')
        self.write('.eterion/dziennik/stacje-2026-12-25.log', 'a\n')
        self.write('aprs-panel/stacje-2026-12-25.log', 'b\n')
        self.write('aprs-panel/inny.txt', 'zostaje')
        migrate.run()
        self.assertEqual(self.read('.eterion/historia.db'), 'nowa')
        self.assertFalse(os.path.exists(self.path('.eterion/historia.db-wal')))
        self.assertEqual(self.read('.local/share/aprs-panel/historia.db'), 'stara')
        self.assertEqual(self.read('.eterion/start.log.stare'), 'stary')
        self.assertFalse(os.path.exists(self.path('.local/share/aprs-panel/start.lock')))
        self.assertEqual(self.read('.eterion/dziennik/stacje-2026-12-25.log'), 'a\nb\n')
        self.assertEqual(self.read('aprs-panel/inny.txt'), 'zostaje')


if __name__ == '__main__':
    unittest.main()
