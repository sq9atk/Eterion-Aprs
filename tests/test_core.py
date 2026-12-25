import unittest

from aprs_panel import config, core
from aprs_panel.ax25 import Frame
from aprs_panel.store import Store


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.engine = core.Engine(Store(':memory:'), config.validate({}))
        self.time = 1e9
        core.time = self
        self.addCleanup(setattr, core, 'time', __import__('time'))

    def time_(self):
        return self.now

    def send(self, info, at, source='radio', src='SP3ABC', path=()):
        self.now = at
        self.engine.on_frame(source, Frame(src, 'APRS', list(path), info.encode()))
        return self.engine.stations.get(src)

    def test_powtorka_przez_digi_i_internet(self):
        events = self.engine.subscribe()
        self.send('!5224.50N/01655.40E>', 1e9)
        self.send('!5224.50N/01655.40E>', 1e9 + 2, path=['SP3YDE*'])
        s = self.send('!5224.50N/01655.40E>', 1e9 + 3, 'aprsis')
        self.assertEqual((s['count'], s['direct'], sorted(s['heard'])), (1, True, ['aprsis', 'radio']))
        frames = [e[1]['repeated'] for e in list(events.queue) if e[0] == 'frame']
        self.assertEqual(frames, [False, True, True])

    def test_slad_i_skok(self):
        self.send('!5224.50N/01655.40E>', 1e9)
        self.send('!5225.50N/01655.40E>', 1e9 + 60)
        self.assertEqual(self.send('!1225.50N/01655.40E>', 1e9 + 120)['lat'], 52.425)
        self.assertEqual(self.send('!5226.50N/01655.40E>', 1e9 + 180)['lat'], 52.441667)
        self.send('!1225.50N/01655.40E>', 1e9 + 240)
        self.assertEqual(self.send('!1225.60N/01655.40E>', 1e9 + 300)['lat'], 12.426667)
        self.assertEqual(len(self.engine.store.track('SP3ABC', 0)), 4)

    def test_pozycja_nie_kasuje_pogody(self):
        self.send('_10090556c220s004g005t077h50b09900', 1e9)
        s = self.send('!5224.50N/01655.40E>', 1e9 + 60)
        self.assertEqual((s['weather']['temperature'], s['weather_ts']), (25.0, 1e9))

    def test_usuniety_obiekt(self):
        self.send(')ITEM!5224.50N/01655.40E>', 1e9)
        self.assertIn('ITEM', self.engine.stations)
        self.send(')ITEM_5224.50N/01655.40E>', 1e9 + 60)
        self.assertNotIn('ITEM', self.engine.stations)

    def test_odleglosc(self):
        km, bearing = core.distance(52.2297, 21.0122, 50.0647, 19.9450)
        self.assertAlmostEqual(km, 252, delta=1)
        self.assertAlmostEqual(bearing, 197, delta=1)


EngineTest.time = property(lambda self: self.time_, lambda self, v: setattr(self, 'now', v))


class BlockTest(unittest.TestCase):
    def setUp(self):
        self.engine = core.Engine(Store(':memory:'), config.validate({'call': 'SQ9ATK', 'transmit': True}))

    def frame(self, src, info):
        self.engine.on_frame('radio', Frame(src, 'APRS', [], info.encode()))

    def names(self, key):
        return sorted(r['name'] for r in self.engine.snapshot()[key])

    def test_blokada_i_odblokowanie(self):
        self.frame('SP3ABC-7', '!5224.50N/01655.40E>')
        self.frame('SP3XYZ', '!5224.50N/01655.40E>')
        events = self.engine.subscribe()
        self.assertEqual(self.engine.block('sp3abc'), ['SP3ABC'])
        self.frame('SP3ABC-9', '!5224.50N/01655.40E>')
        self.frame('SP3ABC-7', ':SQ9ATK   :hej{1')
        self.frame('SP3ABC', ':BLN1     :tekst')
        self.assertEqual(self.names('stations'), ['SP3XYZ'])
        self.assertEqual(self.names('frames'), ['SP3XYZ'])
        self.assertEqual(self.engine.snapshot()['chats'], [])
        self.assertEqual(self.engine.snapshot()['bulletins'], [])
        self.assertEqual([e[0] for e in list(events.queue) if e[0] in ('station', 'frame', 'message')], [])
        self.assertIsNone(self.engine.station('SP3ABC-7'))
        self.assertRaises(config.ConfigError, self.engine.chat_send, 'SP3ABC-7', 'x')
        self.engine.block('SP3ABC', False)
        self.assertEqual(self.names('stations'), ['SP3ABC', 'SP3ABC-7', 'SP3ABC-9', 'SP3XYZ'])

    def test_ssid_wlasny_i_zapis_ustawien(self):
        self.engine.block('SP3ABC-7')
        self.assertFalse(self.engine.hidden('SP3ABC-9'))
        self.assertRaises(config.ConfigError, self.engine.block, 'SQ9ATK')
        self.engine.set_config({'call': 'SQ9ATK'})
        self.assertEqual(self.engine.config['blocked'], ['SP3ABC-7'])

    def test_czekajaca_wiadomosc(self):
        self.engine.chat_send('SP3ABC', 'hej')
        self.engine.block('SP3ABC')
        self.assertEqual(self.engine.chat_messages('SP3ABC')['messages'][0]['state'], 'anulowano')


class ConfigTest(unittest.TestCase):
    def test_zle(self):
        for bad in ({'call': 'ąę'}, {'lat': 'x', 'lon': 1}, {'lat': 95, 'lon': 1}, {'direwolf': {'port': 0}},
                    {'direwolf': []}, [], {'map': 'x'}, {'aprsis': {'enabled': True}}, {'lat': float('nan'), 'lon': 1},
                    {'aprsis': {'host': 'a b'}}):
            self.assertRaises(config.ConfigError, config.validate, bad)

    def test_dobre(self):
        c = config.validate({'call': ' sp3abc-7', 'lat': '52.4', 'lon': '16.9', 'aprsis': {'enabled': True}})
        self.assertEqual((c['call'], c['lat'], c['aprsis']['port']), ('SP3ABC-7', 52.4, 14580))
