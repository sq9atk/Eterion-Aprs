"""Wybór ikony: każdą ikonę z listy, także z nakładką, muszą przyjąć ustawienia."""
import os
import re
import unittest

from eterion import config, web

IKONY = os.path.join(os.path.dirname(web.__file__), 'static', 'ikony.js')
KEY = re.compile(r"""(?:'(\\?[^'])'|"(')"|\b(\w)): (?:Jezyk\.t\()?'""")


def names(table):
    with open(IKONY, encoding='utf-8') as f:
        block = f.read().split('var {} = {{'.format(table))[1].split('\n  };')[0]
    return [(a or b or c)[-1] for a, b, c in KEY.findall(block)]


class IconsTest(unittest.TestCase):
    def check(self, table, count, tables):
        chars = names(table)
        self.assertEqual((len(chars), len(set(chars))), (count, count))
        for first in tables:
            for ch in chars:
                c = config.validate({'beacons': [{'call': 'SP3ABC', 'lat': 50, 'lon': 19, 'symbol': first + ch}]})
                self.assertEqual(c['beacons'][0]['symbol'], first + ch)

    def test_podstawowe(self):
        self.check('BASIC', 87, '/')

    def test_dodatkowe_z_nakladkami(self):
        self.check('EXTRA', 72, '\\09AZ')


if __name__ == '__main__':
    unittest.main()
