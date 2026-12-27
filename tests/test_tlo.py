"""Dźwięki w tle: grają tylko wybrane i tylko wtedy, gdy na tym komputerze nie jest otwarta żadna strona."""
import http.client
import json
import threading
import time
import unittest
from unittest import mock

from eterion import config, core, tlo, web, widok
from eterion.ax25 import Frame
from eterion.store import Store


class Tlo(unittest.TestCase):
    def setUp(self):
        self.engine = core.Engine(Store(':memory:'), config.validate({'call': 'SP9XXX'}))
        self.addCleanup(self.engine.store.close)
        self.server = web.Server(('127.0.0.1', 0), self.engine, '/nie/ma')
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.played = []
        self.saved = {}
        for target, name, new in ((tlo.dzwiek, 'play', lambda kind, speaker=False: self.played.append(kind)),
                                  (widok, 'load', lambda: self.saved)):
            patch = mock.patch.object(target, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def choose(self, *kinds, **more):
        self.saved = dict(more, dzwieki=json.dumps({'tlo': dict((k, True) for k in kinds)}))

    def wait(self, test):
        end = time.time() + 5
        while not test() and time.time() < end:
            time.sleep(0.02)
        self.assertTrue(test())

    def listen(self):
        threading.Thread(target=tlo.Background(self.server).listen, daemon=True).start()
        self.wait(lambda: self.engine.listeners)

    def frame(self, info, source='radio', src='SP1AAA'):
        self.engine.on_frame(source, Frame(src, 'APRS', [], info.encode()))

    def test_wybrane_dzwieki(self):
        self.choose('wiadomosc', 'pakiet', ukryte='aprsis')
        self.listen()
        self.frame(':SP9XXX   :hej{1')
        self.wait(lambda: self.played)
        time.sleep(0.3)
        self.assertEqual(self.played, ['wiadomosc'])  # bez osobnego dźwięku jej ramki
        self.frame(':BLN1     :spotkanie', 'aprsis')  # biuletyn niewybrany, a ramki z internetu ukryte
        time.sleep(0.6)
        self.assertEqual(self.played, ['wiadomosc'])
        self.frame('>status')
        self.wait(lambda: len(self.played) == 2)
        self.assertEqual(self.played[1], 'pakiet')
        self.assertEqual(self.server.remote.windows, 0)

    def test_przy_otwartej_stronie_cisza(self):
        self.choose('wiadomosc')
        self.listen()
        page = http.client.HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=5)
        self.addCleanup(page.close)
        page.request('GET', '/api/events')
        page.getresponse()
        self.wait(lambda: self.server.pages == 1)
        self.frame(':SP9XXX   :hej{1')
        self.wait(lambda: len(self.engine.listeners) == 1)
        self.assertEqual(self.played, [])

    def test_domyslnie_cisza(self):
        for saved in ({}, {'dzwieki': '{"wiadomosc": true}'}, {'dzwieki': '[]'}, {'dzwieki': 'zle'}):
            self.saved = saved
            self.assertEqual(tlo.settings()[0], set())


if __name__ == '__main__':
    unittest.main()
