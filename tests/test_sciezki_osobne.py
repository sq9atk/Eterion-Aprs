import os
import tempfile
import time
import unittest

from eterion import config, core
from eterion.store import Store

BASE = {'call': 'SP3ABC', 'lat': 52.4, 'lon': 16.9, 'transmit': True, 'path': 'WIDE1-1,WIDE2-1'}


class Clock(object):
    now = 1e9

    def time(self):
        return self.now


def old(**beacon):
    """Beacon z ustawień, w których był jeszcze główny (klucz `beacon`)."""
    out = config.validate(dict(BASE, beacon=beacon, beacons=[]))
    assert 'beacon' not in out
    return out['beacons'][0]


class Migration(unittest.TestCase):
    def test_main_beacon_becomes_first_entry(self):
        extra = {'call': 'SP3ABC-7', 'lat': 50, 'lon': 19, 'net': True, 'enabled': True}
        main = {'radio': True, 'net': False, 'minutes': 45, 'symbol': '/>', 'comment': 'dom', 'path': 'WIDE2-2'}
        out = config.validate(dict(BASE, beacon=main, beacons=[extra]))
        self.assertEqual(out['beacons'][0], dict(main, call='SP3ABC', lat=52.4, lon=16.9, enabled=True, passcode=''))
        self.assertEqual([b['call'] for b in out['beacons']], ['SP3ABC', 'SP3ABC-7'])
        self.assertEqual(config.validate(out), out)

    def test_turned_off_stays_off(self):
        for beacon in ({'radio': False, 'net': False}, {'enabled': False}):
            entry = old(**beacon)
            self.assertEqual((entry['radio'], entry['net'], entry['enabled']), (False, False, False))

    def test_main_and_ten_extra_fit(self):
        extra = [{'call': 'SP3ABC-{}'.format(n), 'lat': 50, 'lon': 19} for n in range(1, 11)]
        self.assertEqual(len(config.validate(dict(BASE, beacon={'radio': True}, beacons=extra))['beacons']), 11)

    def test_old_settings_copy_common_path(self):
        self.assertEqual(old(enabled=True)['path'], 'WIDE1-1,WIDE2-1')
        self.assertEqual(old(path='')['path'], '')

    def test_old_switch_turns_on_both_ways(self):
        for beacon, expected in (({'enabled': True}, (True, True, True)), ({'net': True}, (False, True, True))):
            entry = old(**beacon)
            self.assertEqual((entry['radio'], entry['net'], entry['enabled']), expected)

    def test_without_position_waits_for_it(self):
        c = config.validate({'call': 'SP3ABC', 'beacon': {'radio': False, 'net': False, 'symbol': '/>'}, 'beacons': []})
        self.assertEqual(c['beacons'], [])
        engine = core.Engine(Store(':memory:'), c)
        engine.set_config(dict(BASE))
        self.assertEqual([(b['call'], b['symbol'], b['enabled']) for b in engine.config['beacons']], [('SP3ABC', '/>', False)])


class FirstBeacon(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, 'u.json')
        self.engine = core.Engine(Store(':memory:'), config.load(self.path), self.path)

    def calls(self):
        return [b['call'] for b in self.engine.config['beacons']]

    def test_added_once_with_station(self):
        with self.assertRaisesRegex(config.ConfigError, 'Najpierw wpisz znak'):
            self.engine.send_beacon()
        self.engine.set_config({'call': 'SP3ABC'})
        self.assertEqual(self.calls(), [])
        self.engine.config = config.load(self.path)  # po ponownym uruchomieniu dalej czeka
        self.engine.set_config(BASE)
        self.assertEqual(self.calls(), ['SP3ABC'])
        self.assertFalse(self.engine.config['beacons'][0]['enabled'])
        self.assertIsNone(self.engine.beacon()['next'])
        self.engine.set_beacons([])
        self.engine.set_config(BASE)
        self.engine.config = config.load(self.path)
        self.engine.set_config(dict(BASE, call='SP3ABC-1'))
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.engine.beacon()['call'], '')
        with self.assertRaisesRegex(config.ConfigError, 'Nie ma żadnego beacona'):
            self.engine.send_beacon()

    def test_not_added_next_to_own_one(self):
        self.engine.set_beacons([{'call': 'SP3ABC-7', 'lat': 50, 'lon': 19}])
        self.engine.set_config(BASE)
        self.assertEqual(self.calls(), ['SP3ABC-7'])


class SeparatePaths(unittest.TestCase):
    def test_beacon_goes_only_chosen_ways(self):
        for chosen, expected in (({'radio': True}, ['radio']), ({'net': True}, ['aprsis']), ({}, ['radio', 'aprsis']),
                                 ({'radio': True, 'net': True}, ['radio', 'aprsis'])):
            engine = core.Engine(Store(':memory:'), config.validate(dict(BASE, beacon=chosen)))
            sent = []
            engine.ways = lambda: ['radio', 'aprsis']
            engine.transmit = lambda info, path, message_id=None, ways=None, src=None: sent.extend(ways) or ways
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

    def test_beacons_go_in_turn_with_own_calls(self):
        clock = Clock()
        self.addCleanup(setattr, core, 'time', core.time)
        core.time = clock
        engine = core.Engine(Store(':memory:'), config.validate(BASE))
        first = dict(engine.config['beacons'][0], enabled=True)
        entry = {'call': 'SP3ABC-7', 'lat': 52.5, 'lon': 17.0, 'radio': True, 'enabled': True, 'path': 'WIDE1-1', 'minutes': 10}
        engine.set_beacons([first, entry])
        sent = []
        engine.ways = lambda: ['radio']
        engine.transmit = lambda info, path, message_id=None, ways=None, src=None: sent.append((src, path, ways)) or ways

        def run(seconds):
            for _ in range(seconds):
                clock.now += 1
                engine._due_beacon(clock.now)
        run(core.FIRST_BEACON - 1)
        self.assertEqual(sent, [])  # najpierw chwila po zapisaniu
        run(1)
        engine.set_config(BASE)  # zapis stacji nie gubi listy ani rozkładu
        run(core.BEACON_GAP - 1)
        self.assertEqual(sent, [('SP3ABC', 'WIDE1-1,WIDE2-1', ['radio'])])
        run(1)
        self.assertEqual(sent[1:], [('SP3ABC-7', 'WIDE1-1', ['radio'])])
        run(599)
        self.assertEqual(len(sent), 2)
        run(1)
        self.assertEqual([s[0] for s in sent], ['SP3ABC', 'SP3ABC-7', 'SP3ABC-7'])

    def test_failed_beacon_does_not_stop_others(self):
        engine = core.Engine(Store(':memory:'), config.validate(BASE))
        entry = {'lat': 52.5, 'lon': 17.0, 'enabled': True}
        engine.set_beacons([dict(entry, call='SP3ABC', net=True), dict(entry, call='SP3ABC-7', radio=True)])
        sent = []
        engine.ways = lambda: ['radio']
        engine.transmit = lambda info, path, message_id=None, ways=None, src=None: sent.append(src) or ways
        for state in engine.beacon_states.values():
            state['next'] = 1
        engine._due_beacon(time.time())
        self.assertEqual(sent, ['SP3ABC-7'])
        self.assertEqual(engine.beacon()['state'], 'Brak połączenia z APRS-IS')
        self.assertGreater(engine.beacon()['next'], time.time() + 5)

    def test_frames_of_beacon(self):
        engine = core.Engine(Store(':memory:'), config.validate(BASE))
        for info in ('=x', ':SQ9XYZ   :hej'):
            engine.store.add_frame({'ts': 1, 'name': 'SP3ABC', 'sender': 'SP3ABC', 'raw': 'SP3ABC>APZETR:' + info, 'source': 'nadane'})
        self.assertEqual(engine.beacon_frames('sp3abc'), {'packets': [{'raw': 'SP3ABC>APZETR:=x', 'sent': 1}]})
        with self.assertRaisesRegex(config.ConfigError, 'Nie ma takiego'):
            engine.beacon_frames('SP3ABC-7')

    def test_bad_lists(self):
        engine = core.Engine(Store(':memory:'), config.validate(BASE))
        entry = {'call': 'SP3ABC-7', 'lat': 52.5, 'lon': 17.0, 'radio': True, 'enabled': True}
        for bad in ([dict(entry, radio=False)], [dict(entry, lat=None)]):
            with self.assertRaises(config.ConfigError):
                engine.set_beacons(bad)
        with self.assertRaisesRegex(config.ConfigError, 'SP3ABC-7: ten znak jest już na liście'):
            engine.set_beacons([entry, dict(entry, call='sp3abc-7 ')])
        self.assertEqual(len(engine.set_beacons([entry, dict(entry, call='SP3ABC-8')])['beacons']), 2)

    def test_beacon_follows_station(self):
        engine = core.Engine(Store(':memory:'), config.validate(BASE))
        first = dict(engine.config['beacons'][0], enabled=True)
        engine.set_beacons([first, dict(first, call='SP3ABC-7')])

        def beacons():
            return [(b['call'], b['lat']) for b in engine.config['beacons']]
        engine.set_config(dict(BASE, call='sq9xyz', lat=50.1))
        self.assertEqual(beacons(), [('SQ9XYZ', 50.1), ('SP3ABC-7', 52.4)])
        self.assertEqual(engine.beacon()['call'], 'SQ9XYZ')
        with self.assertRaisesRegex(config.ConfigError, 'już na liście'):
            engine.set_config(dict(BASE, call='SP3ABC-7'))
        with self.assertRaisesRegex(config.ConfigError, 'znakiem stacji'):
            engine.set_config(dict(BASE, call='', transmit=False))
        engine.set_beacons([dict(engine.config['beacons'][0], lat=49)])  # postawiony gdzie indziej zostaje
        engine.set_config(dict(BASE, call='SQ9XYZ', lat=51))
        self.assertEqual((beacons(), engine.config['lat']), ([('SQ9XYZ', 49)], 51))

    def test_top_beacon_without_station_call(self):
        engine = core.Engine(Store(':memory:'), config.validate(BASE))
        engine.set_beacons([{'call': 'SP3ABC-7', 'lat': 50, 'lon': 19}, {'call': 'SP3ABC-8', 'lat': 50, 'lon': 19}])
        self.assertEqual(engine.beacon()['call'], 'SP3ABC-7')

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
