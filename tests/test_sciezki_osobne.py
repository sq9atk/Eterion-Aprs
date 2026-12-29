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

    def test_old_switch_turns_on_both_ways(self):
        beacon = config.validate(dict(BASE, beacon={'enabled': True}))['beacon']
        self.assertEqual((beacon['radio'], beacon['net']), (True, True))
        beacon = config.validate(dict(BASE, beacon={'net': True}))['beacon']
        self.assertEqual((beacon['radio'], beacon['net']), (False, True))

    def test_beacon_goes_only_chosen_ways(self):
        for chosen, expected in (({'radio': True}, ['radio']), ({'net': True}, ['aprsis']), ({}, ['radio', 'aprsis']),
                                 ({'radio': True, 'net': True}, ['radio', 'aprsis'])):
            engine = core.Engine(Store(':memory:'), config.validate(dict(BASE, lat=52.4, beacon=chosen)))
            sent = []
            engine.ways = lambda: ['radio', 'aprsis']
            engine.transmit = lambda info, path, message_id=None, ways=None: sent.extend(ways) or ways
            engine.send_beacon()
            self.assertEqual(sent, expected, chosen)

    def test_net_only_without_internet_sends_nothing(self):
        engine = core.Engine(Store(':memory:'), config.validate(dict(BASE, beacon={'net': True})))
        engine.ways = lambda: ['radio']
        engine.transmit = lambda *a, **k: self.fail('nie wolno nadać')
        with self.assertRaisesRegex(config.ConfigError, 'APRS-IS'):
            engine.send_beacon()

    def test_digi_has_level_of_its_last_radio_frame(self):
        engine = core.Engine(Store(':memory:'), config.validate(BASE))
        for raw, audio in (('SQ9AAA>APRS,SR9DIG*,WIDE2-1:x', '40(20/20)'), ('SR9DIG>APRS:y', '50(25/25)'),
                           ('SQ9AAA>APRS,WIDE1*:z', '60(30/30)')):
            engine.store.add_frame({'ts': 1, 'name': 'x', 'sender': raw.split('>')[0], 'raw': raw, 'source': 'radio', 'audio': audio})
        digis = {'SR9DIG': {}, 'SQ9AAA': {}}
        engine._heard_how(digis)
        self.assertEqual(digis, {'SR9DIG': {'audio': '50(25/25)'}, 'SQ9AAA': {}})

    def test_extra_beacon_goes_with_own_call(self):
        engine = core.Engine(Store(':memory:'), config.validate(BASE))
        entry = {'call': 'SP3ABC-7', 'lat': 52.5, 'lon': 17.0, 'radio': True, 'enabled': True, 'path': 'WIDE1-1'}
        engine.set_beacons([entry])
        sent = []
        engine.ways = lambda: ['radio']
        engine.transmit = lambda info, path, message_id=None, ways=None, src=None: sent.append((src, path, ways)) or ways
        engine._extra_beacons(1000)
        self.assertEqual(sent, [])  # najpierw chwila po zapisaniu
        engine._extra_beacons(1000 + core.FIRST_BEACON)
        engine._extra_beacons(1000 + core.FIRST_BEACON + 60)
        self.assertEqual(sent, [('SP3ABC-7', 'WIDE1-1', ['radio'])])
        engine.store.add_frame({'ts': 1, 'name': 'SP3ABC-7', 'sender': 'SP3ABC-7', 'raw': 'SP3ABC-7>APZETR:!x', 'source': 'nadane'})
        self.assertEqual(engine.beacon_frames('sp3abc-7'), {'packets': [{'raw': 'SP3ABC-7>APZETR:!x', 'sent': 1}]})
        engine.set_config(BASE)  # formularz ustawień nie gubi listy
        self.assertEqual(len(engine.config['beacons']), 1)
        for bad in (dict(entry, call='SP3ABC'), dict(entry, radio=False), dict(entry, lat=None)):
            with self.assertRaises(config.ConfigError):
                engine.set_beacons([bad])

    def test_main_beacon_moves_station(self):
        engine = core.Engine(Store(':memory:'), config.validate(BASE))
        item = dict(engine.config['beacon'], comment='nowy')
        before = engine.config['lat'], engine.config['lon']
        engine.set_beacon(item)
        self.assertEqual((engine.config['lat'], engine.config['lon']), before)
        engine.set_beacon(dict(item, lat=50.1, lon=19.9))
        self.assertEqual((engine.config['lat'], engine.config['lon'], engine.config['beacon']['comment']), (50.1, 19.9, 'nowy'))
        self.assertNotIn('lat', engine.config['beacon'])

    def test_bad_beacon_path(self):
        with self.assertRaisesRegex(config.ConfigError, 'Ścieżka beacona'):
            config.validate(dict(BASE, beacon={'path': 'WIDE7-7'}))

    def test_beacon_and_message_use_own_path(self):
        engine = core.Engine(Store(':memory:'), config.validate(dict(BASE, beacon={'path': 'WIDE2-2'})))
        sent = []
        engine.transmit = lambda info, path, *rest, **kwargs: sent.append(path) or ['radio']
        engine.send_beacon()
        self.assertEqual(sent, ['WIDE2-2'])
        self.assertEqual(engine.chat.path('SQ9XYZ'), 'WIDE1-1,WIDE2-1')


if __name__ == '__main__':
    unittest.main()
