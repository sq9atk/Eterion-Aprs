import os
import shutil
import tempfile
import unittest
from unittest import mock

from eterion import autostart, config

OLD = '[Desktop Entry]\nType=Application\nName=APRS\nExec=/home/x/.local/bin/aprs-start\n'


class Autostart(unittest.TestCase):
    def setUp(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        self.dir = os.path.join(home, '.config', 'autostart')
        for patch in (mock.patch.object(config, 'HOME', home), mock.patch.dict(os.environ)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop('XDG_CONFIG_HOME', None)

    def read(self, name):
        with open(os.path.join(self.dir, name)) as f:
            return f.read()

    def test_bez_wpisu_tworzy_wlasny_i_wylacza_bez_kasowania(self):
        self.assertFalse(autostart.enabled())
        autostart.set_enabled(True)
        self.assertTrue(autostart.enabled())
        autostart.set_enabled(False)
        self.assertFalse(autostart.enabled())
        self.assertIn('Hidden=true', self.read('eterion.desktop'))

    def test_istniejacy_aprs_start_nie_jest_dublowany(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, 'aprs-start.desktop'), 'w') as f:
            f.write(OLD)
        self.assertTrue(autostart.enabled())
        for on in (True, False, True):
            autostart.set_enabled(on)
            self.assertEqual(autostart.enabled(), on)
        self.assertEqual(os.listdir(self.dir), ['aprs-start.desktop'])
        self.assertEqual(self.read('aprs-start.desktop'), OLD)
