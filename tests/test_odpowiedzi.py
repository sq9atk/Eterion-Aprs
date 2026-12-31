import time
import unittest

from eterion.ax25 import Frame

from test_zapytania import engine


def beacon(call, **extra):
    return dict({'call': call, 'lat': 52.4, 'lon': 16.9, 'radio': True, 'enabled': True}, **extra)


class Odpowiedzi(unittest.TestCase):
    def ask(self, e, info, source='radio', sender='SP1AAA'):
        e.on_frame(source, Frame(sender, 'APRS', [], info.encode()))
        e.answers.tick(time.time() + 60)
        sent, e.link.frames = e.link.frames, []
        return [(f.src, f.info) for f in sent]

    def test_pozycja_i_beacony_z_zaznaczeniem(self):
        e = engine(lat=52.4, lon=16.9, beacons=[beacon('SP9ME-1'), beacon('SP9ME-2', answer=True)])
        self.assertEqual([s for s, _ in self.ask(e, '?APRS?')], ['SP9ME', 'SP9ME-2'])
        self.assertEqual(self.ask(e, ':SP9ME-1  :?APRSP'), [])
        self.assertTrue(self.ask(e, ':SP9ME-2  :?APRSP')[0][1].startswith(b'=5224'))

    def test_do_mnie(self):
        e = engine()
        self.assertEqual(self.ask(e, ':SP9ME    :?APRSH N0CALL   '), [('SP9ME', b':SP1AAA   :N0CALL not heard')])
        self.assertEqual(self.ask(e, ':SP9ME    :?APRSD'), [('SP9ME', b':SP1AAA   :Directs=SP1AAA')])
        self.assertEqual(self.ask(e, ':SP9ME    :?APRSD '), [])  # za szybko
        self.assertEqual(self.ask(e, ':SP9XX    :?APRSS'), [])

    def test_wylaczone_i_internet(self):
        self.assertEqual(self.ask(engine(answer=False), ':SP9ME    :?APRSS'), [])
        self.assertEqual(self.ask(engine(transmit=False), ':SP9ME    :?APRSS'), [])
        self.assertEqual(self.ask(engine(), ':SP9ME    :?APRSS', source='aprsis'), [])  # bez APRS-IS, radio milczy


if __name__ == '__main__':
    unittest.main()
