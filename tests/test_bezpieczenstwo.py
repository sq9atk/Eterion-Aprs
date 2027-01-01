"""Złośliwe dane z eteru i obca strona."""
import http.client
import json
import unittest
from unittest import mock
from eterion import config, dostep, remote, web

from eterion import images
from eterion.ax25 import Frame
from eterion.decode import decode
from eterion.web import to_json
from tests import test_images, test_web


def eqns(value):
    return ':SQ9XYZ   :EQNS.0,{},0,0,1,0'.format(value)


class Liczby(unittest.TestCase):
    def test_nieskonczone_przeliczniki(self):
        report = decode(Frame('SQ9XYZ', 'APRS', [], eqns('9' * 400 + '.0').encode()))
        self.assertEqual(report['tdef']['EQNS'][0], [0, 1, 0])
        json.dumps(report, allow_nan=False)

    def test_zapisane_wczesniej(self):
        self.assertEqual(json.loads(to_json({'a': float('inf'), 'b': [float('nan'), 1]})), {'b': [None, 1]})


class Odpowiedzi(unittest.TestCase):
    def test_limit(self):
        replies = images.Replies()
        for peer in ('A', 'B', 'C'):
            for _ in range(images.PEER_REPLIES):
                if replies.allows(peer, 100):
                    replies.add(peer, 100)
        self.assertEqual(len(replies.sent), images.ALL_REPLIES)
        self.assertFalse(replies.allows('D', 159))
        self.assertTrue(replies.allows('A', 160))


class Obrazki(unittest.TestCase):
    setUp, make = test_images.ImageTest.setUp, test_images.ImageTest.make

    def test_nieznany_obrazek(self):
        for i, ref in enumerate(('aa', 'bb', 'cc')):
            self.b.chat.images.receive('radio', 'SP3ABC-1', '#%{}?1'.format(ref), self.clock.now + i)
        self.assertEqual(len(self.b.chat.images.answers), 1)

    def test_za_duzo_czesci_i_zla_suma(self):
        def hear(text):
            self.b.chat.images.receive('radio', 'SP3ABC-1', text, self.clock.now)

        hear('Obrazek 8x8 z Eterion #%zz=900ddeadbeef')
        self.assertEqual(self.b.store.messages('SP3ABC-1'), [])
        hear('Obrazek 8x8 z Eterion #%zz=010ddeadbeef')
        for _ in range(images.MAX_BROKEN + 2):
            hear('#%zz:!!!!')
        row, image = self.b.store.find_image('SP3ABC-1', 'in', 'zz')
        self.assertEqual((row['state'], image['broken'], image['parts']), ('niepelny', images.MAX_BROKEN, [None]))


class Naglowki(unittest.TestCase):
    setUp = test_web.Web.setUp

    def test_bez_ramek(self):
        for path in ('/', '/api/state', '/nie-ma'):
            c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
            self.addCleanup(c.close)
            c.request('GET', path)
            r = c.getresponse()
            r.read()
            self.assertEqual(r.getheader('X-Frame-Options'), 'DENY')
            self.assertIn("frame-ancestors 'none'", r.getheader('Content-Security-Policy'))


class Interfejsy(unittest.TestCase):
    def test_najwyzej_piec(self):
        r = remote.Remote(lambda kind, data: None)
        for i in range(remote.LIMIT):
            self.assertFalse(r.full('a{}@b'.format(i)))
            r.opened('a{}@b'.format(i))
        self.assertTrue(r.full('szosty@b'))
        self.assertFalse(r.full('a0@b'))
        r.closed('a0@b')
        self.assertFalse(r.full('szosty@b'))


class TylkoSerwer(unittest.TestCase):
    def test_odmowa_poza_trybem_serwer(self):
        handler = web.Handler.__new__(web.Handler)
        handler.server = mock.Mock()
        handler._client = lambda: 'a@b'
        handler.server.remote.full.return_value = False
        for mode, code in (('normalny', 409), ('interfejs', 409)):
            handler.server.panel.mode = mode
            self.assertEqual(handler._refused()[0], code)
        handler.server.panel.mode = 'serwer'
        self.assertIsNone(handler._refused())
        handler._client = lambda: None
        handler.server.panel.mode = 'normalny'
        self.assertIsNone(handler._refused())


class Dostep(unittest.TestCase):
    def test_limit_polaczen(self):
        server = dostep.LanServer.__new__(dostep.LanServer)
        server.open = {}
        server.access = mock.Mock(**{'split.return_value': False})
        self.assertTrue(server.verify_request(None, ('192.168.1.5', 1)))
        server.open = dict((object(), '192.168.1.5') for _ in range(dostep.PER_ADDRESS))
        self.assertFalse(server.verify_request(None, ('192.168.1.5', 1)))
        self.assertTrue(server.verify_request(None, ('192.168.1.6', 1)))

    def test_haslo_poczty_po_zmianie_szyfrowania(self):
        old = config.validate({'smtp': {'host': 'a.pl', 'user': 'u', 'password': 'tajne', 'encryption': 'starttls'}})
        with self.assertRaises(config.ConfigError):
            config.validate({'smtp': {'host': 'a.pl', 'user': 'u', 'password': '', 'encryption': 'none'}}, old)
        kept = config.validate({'smtp': {'host': 'a.pl', 'user': 'u', 'password': '', 'encryption': 'starttls'}}, old)
        self.assertEqual(kept['smtp']['password'], 'tajne')


if __name__ == '__main__':
    unittest.main()
