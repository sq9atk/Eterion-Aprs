import unittest

from eterion import config, query
from eterion.core import Engine
from eterion.store import Store


class Link(object):
    def __init__(self):
        self.frames = []

    def send(self, frame):
        self.frames.append(frame)
        return True


def engine(**extra):
    raw = {'call': 'SP9ME', 'transmit': True, 'direwolf': {'enabled': True}, 'path': 'WIDE1-1'}
    raw.update(extra)
    e = Engine(Store(':memory:'), config.validate(raw))
    e.links['radio'] = e.link = Link()
    return e


class Zapytania(unittest.TestCase):
    def test_tresc(self):
        e = engine()
        e.query('APRS')
        e.query('APRSP', 'sp3abc-7')
        e.query('APRSH', 'SP3ABC', 'n0call')
        self.assertEqual([f.info for f in e.link.frames],
                         [b'?APRS?', b':SP3ABC-7 :?APRSP', b':SP3ABC   :?APRSH N0CALL   '])
        self.assertEqual([f.path for f in e.link.frames], [[], ['WIDE1-1'], ['WIDE1-1']])

    def test_przez_przekazniki(self):
        e = engine()
        e.query('WX', digi=True)
        self.assertEqual(e.link.frames[0].path, ['WIDE1-1'])

    def test_powtorki(self):
        e = engine()
        e.query('APRS')
        self.assertRaises(config.ConfigError, e.query, 'APRS')
        self.assertRaises(config.ConfigError, e.query, 'IGATE')
        e.query('APRSP', 'SP3ABC')
        self.assertRaises(config.ConfigError, e.query, 'APRSP', 'SP3ABC')
        e.query('APRSS', 'SP3ABC')
        self.assertEqual(len(e.link.frames), 3)
        self.assertEqual(query.wait({('APRS', None): 0}, 'IGATE', None, 61), 0)
        self.assertGreater(query.wait({('APRS', None): 0}, 'APRS', None, 61), 0)

    def test_odmowy(self):
        e = engine(transmit=False)
        self.assertRaises(config.ConfigError, e.query, 'APRS')
        self.assertRaises(config.ConfigError, e.query, 'APRSP', 'SP3ABC')
        e = engine()
        for args in (('APRSP',), ('APRS', 'SP3ABC'), ('APRSP', 'SP9ME'), ('APRSH', 'SP3ABC'), ('X',)):
            self.assertRaises(config.ConfigError, e.query, *args)
        self.assertEqual(e.link.frames, [])


if __name__ == '__main__':
    unittest.main()
