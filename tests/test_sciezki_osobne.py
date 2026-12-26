import unittest

from eterion import config, core
from eterion.store import Store

BASE = {'call': 'SP3ABC', 'lat': 52.4, 'lon': 16.9, 'transmit': True, 'path': 'WIDE1-1,WIDE2-1'}


class SeparatePaths(unittest.TestCase):
    def test_old_settings_copy_common_path(self):
        self.assertEqual(config.validate(dict(BASE, beacon={'enabled': True}))['beacon']['path'], 'WIDE1-1,WIDE2-1')

    def test_empty_beacon_path_stays_empty(self):
        out = config.validate(dict(BASE, beacon={'path': ''}))
        self.assertEqual((out['beacon']['path'], out['path']), ('', 'WIDE1-1,WIDE2-1'))

    def test_bad_beacon_path(self):
        with self.assertRaisesRegex(config.ConfigError, 'Ścieżka radiolatarni'):
            config.validate(dict(BASE, beacon={'path': 'WIDE7-7'}))

    def test_beacon_and_message_use_own_path(self):
        engine = core.Engine(Store(':memory:'), config.validate(dict(BASE, beacon={'path': 'WIDE2-2'})))
        sent = []
        engine.transmit = lambda info, path, *rest: sent.append(path) or ['radio']
        engine.send_beacon()
        self.assertEqual(sent, ['WIDE2-2'])
        self.assertEqual(engine.chat.path('SQ9XYZ'), 'WIDE1-1,WIDE2-1')


if __name__ == '__main__':
    unittest.main()
