import re
import unittest

from eterion import beacon, chat, config, core
from eterion.ax25 import Frame, decode_ax25, encode_ax25
from eterion.store import Store


class FakeLink(object):
    def __init__(self):
        self.out = []
        self.up = True

    def send(self, frame):
        if self.up:
            self.out.append(decode_ax25(encode_ax25(frame)))
        return self.up


class Clock(object):
    def __init__(self):
        self.now = 1e9

    def time(self):
        return self.now


class ChatTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        for module in (core, chat):
            self.addCleanup(setattr, module, 'time', module.time)
            module.time = self.clock
        self.engine = core.Engine(Store(':memory:'), config.validate(
            {'call': 'SP3ABC-1', 'lat': 52.4, 'lon': 16.9, 'path': 'WIDE2-1', 'transmit': True,
             'beacons': [{'call': 'SP3ABC-1', 'lat': 52.4, 'lon': 16.9, 'path': 'WIDE2-1', 'radio': True, 'net': True}]}))
        self.addCleanup(self.engine.store.close)
        self.link = self.engine.links['radio'] = FakeLink()

    def hear(self, info, source='radio', src='SQ9XYZ', path=()):
        self.engine.on_frame(source, Frame(src, 'APRS', list(path), info.encode()))

    def run_for(self, seconds):
        for _ in range(seconds):
            self.clock.now += 1
            self.engine.chat.tick(self.clock.now)

    def sent(self):
        out = [f.info.decode() for f in self.link.out]
        self.link.out = []
        return out

    def rows(self, peer='SQ9XYZ'):
        return [(r['dir'], r['text'], r['state']) for r in self.engine.store.messages(peer)]

    def test_wysylka_i_potwierdzenie(self):
        self.engine.chat_send('sq9xyz', 'Cześć {tam}')
        self.run_for(5)
        frame = self.link.out[0]
        self.assertEqual((frame.src, frame.dst, frame.path), ('SP3ABC-1', core.TOCALL, ['WIDE2-1']))
        info = self.sent()[0]
        self.assertEqual(info, ':SQ9XYZ   :Czesc (tam}{1')
        self.engine.on_sent('SP3ABC-1', b' 1:Fm SP3ABC-1 To X <UI>[12:00:00]\r' + info.encode() + b'\r\0')
        self.assertEqual(self.rows()[0][2], 'nadano')
        self.hear(':SP3ABC-1 :ack1')
        self.assertEqual(self.rows()[0][2], 'potwierdzono')
        self.run_for(3000)
        self.assertEqual(self.sent(), [])

    def test_do_siebie(self):
        self.engine.chat_send('SP3ABC-1', 'test')
        self.run_for(3000)
        self.assertEqual(self.sent(), [':SP3ABC-1 :test{1'])  # raz, bez ponawiania i bez ack
        both = [('out', 'test', 'wyslano'), ('in', 'test', 'odebrano')]
        self.assertEqual(self.rows('SP3ABC-1'), both)
        self.hear(':SP3ABC-1 :test{1', src='SP3ABC-1')  # własna bez przekaźnika niczego nie zmienia
        self.assertEqual(self.rows('SP3ABC-1'), both)
        self.hear(':SP3ABC-1 :test{1', src='SP3ABC-1', path=['SR3XX*'])
        self.run_for(60)
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.rows('SP3ABC-1'), [('out', 'test', 'wrocilo'), ('in', 'test', 'odebrano')])

    def test_ponawianie_i_koniec(self):
        self.engine.chat_send('SQ9XYZ', 'raz')
        times = []
        for _ in range(1200):
            self.run_for(1)
            times += [self.clock.now - 1e9] * len(self.sent())
        self.assertEqual([b - a for a, b in zip(times, times[1:])], [30, 60, 120, 240])
        self.assertEqual(self.rows()[0][2], 'brak')
        self.hear(':SP3ABC-1 :ack1')  # spóźnione potwierdzenie też się liczy
        self.assertEqual(self.rows()[0][2], 'potwierdzono')

    def test_bez_polaczenia_czeka(self):
        self.link.up = False
        self.engine.chat_send('SQ9XYZ', 'raz')
        self.run_for(60)
        self.assertEqual(self.rows()[0][2], 'czeka')
        self.link.up = True
        self.run_for(6)
        self.assertEqual(len(self.sent()), 1)

    def test_odbior_potwierdza_kazda_kopie_a_zapisuje_raz(self):
        self.engine.chat_action('path', 'SQ9XYZ', 'wide1-1,wide2-1')
        self.hear(':SP3ABC-1 :Hej{07')
        self.assertEqual(self.link.out[0].path, ['WIDE1-1', 'WIDE2-1'])
        self.clock.now += 5
        self.hear(':SP3ABC-1 :Hej{07')
        self.clock.now += 40
        self.hear(':SP3ABC-1 :Hej{07')
        self.assertEqual(self.sent(), [':SQ9XYZ   :ack07'] * 2)
        self.assertEqual(self.rows(), [('in', 'Hej', 'odebrano')])
        self.assertEqual(self.engine.store.chat('SQ9XYZ')['unread'], 1)
        self.engine.chat_action('read', 'SQ9XYZ')
        self.assertEqual(self.engine.store.chat('SQ9XYZ')['unread'], 0)

    def test_droga_rozmowy_eter_albo_net(self):
        net = self.engine.links['aprsis'] = FakeLink()
        net.verified = True
        self.engine.chat_action('path', 'SQ9XYZ', ways=['aprsis'])
        self.engine.chat_send('SQ9XYZ', 'netem')
        self.run_for(5)
        self.assertEqual((len(self.sent()), len(net.out)), (0, 1))
        self.hear(':SP3ABC-1 :Hej{7')  # potwierdzenie też idzie wybraną drogą
        self.assertEqual((len(self.sent()), len(net.out)), (0, 2))
        self.engine.chat_action('path', 'SQ9XYZ', ways=['radio'])
        self.clock.now += 60
        self.run_for(1)
        self.assertEqual((len(self.sent()), len(net.out)), (1, 2))
        self.engine.chat_action('path', 'SQ9XYZ', ways=['radio', 'aprsis'])
        self.assertIsNone(self.engine.store.chat('SQ9XYZ')['ways'])
        with self.assertRaisesRegex(config.ConfigError, 'eter lub net'):
            self.engine.chat_action('path', 'SQ9XYZ', ways=[])

    def test_niedostepna_droga_nie_wstrzymuje_innych(self):
        self.engine.chat_action('path', 'SQ9NET', ways=['aprsis'])
        with self.assertRaisesRegex(config.ConfigError, 'Brak połączenia z APRS-IS'):
            self.engine.chat_send('SQ9NET', 'raz')
        net = self.engine.links['aprsis'] = FakeLink()
        net.verified = True
        self.engine.chat_send('SQ9NET', 'raz')
        self.engine.chat_send('SQ9XYZ', 'dwa')
        net.verified = False  # internet padł, zanim poszło
        self.run_for(5)
        self.assertEqual(self.sent(), [':SQ9XYZ   :dwa{2'])
        self.assertEqual(net.out, [])

    def test_pakiety_depeszy(self):
        self.engine.chat_send('SQ9XYZ', 'raz')
        self.run_for(1)
        out = self.engine.store.messages('SQ9XYZ')[-1]
        packets = self.engine.message_packets(out['id'])['packets']
        self.assertEqual([p['raw'].split('::', 1)[1] for p in packets], ['SQ9XYZ   :raz{1'])
        self.hear(':SP3ABC-1 :Hej{07')
        got = self.engine.store.messages('SQ9XYZ')[-1]
        self.assertEqual([p['raw'].split('::', 1)[1] for p in self.engine.message_packets(got['id'])['packets']],
                         ['SP3ABC-1 :Hej{07'])

    def test_usuniecie_jednej_depeszy(self):
        self.engine.chat_send('SQ9XYZ', 'raz')
        self.engine.chat_send('SQ9XYZ', 'dwa')
        first = self.engine.store.messages('SQ9XYZ')[0]
        self.engine.chat_action('remove', message_id=first['id'])
        self.run_for(10)
        self.assertEqual(self.sent(), [':SQ9XYZ   :dwa{2'])  # usunięta już nie idzie w eter
        self.assertEqual(self.rows(), [('out', 'dwa', 'przekazano')])

    def test_reply_ack(self):
        self.engine.chat_send('SQ9XYZ', 'raz')
        self.run_for(1)
        self.sent()
        self.hear(':SP3ABC-1 :Hej{AB}1')
        self.assertEqual(self.sent(), [':SQ9XYZ   :ackAB}1'])
        self.assertEqual(self.rows()[0][2], 'potwierdzono')

    def test_nie_odpowiada_na_cudze(self):
        for info in (':SP3ABC   :Hej{1', ':SP3ABC-2 :Hej{1', ':BLN1     :Hej{1', ':SP3ABC-1 :ack99', ':SP3ABC-1 :Hej'):
            self.hear(info)
        self.hear(':SP3ABC-1 :z sieci{5', 'aprsis')
        self.hear(':SP3ABC-1 :petla{5', src='SP3ABC-1')
        self.assertEqual(self.sent(), [])
        self.assertEqual([r[1] for r in self.rows()], ['Hej', 'z sieci'])

    def test_przez_bramke(self):
        self.hear('}SP7QQQ>APRS,TCPIP,SR3X*::SP3ABC-1 :Hej{3', src='SR3X')
        self.assertEqual(self.sent(), [':SP7QQQ   :ack3'])

    def test_podzial(self):
        parts = chat.split('slowo ' * 40)
        self.assertTrue(all(len(p) <= 67 for p in parts))
        self.assertEqual(' '.join(parts), ('slowo ' * 40).strip())
        self.assertEqual([len(p) for p in chat.split('x' * 150)], [67, 67, 16])

    def test_numery_po_usunieciu(self):
        self.engine.chat_send('SQ9XYZ', 'raz')
        self.engine.chat_action('delete', 'SQ9XYZ')
        self.assertEqual(self.engine.chat_send('SQ9XYZ', 'dwa')[0]['number'], '2')

    def test_beacon(self):
        self.engine.send_beacon()
        info = self.sent()[0]
        self.assertEqual(info, '=5224.00N/01654.00E-')
        self.assertRaises(config.ConfigError, self.engine.send_beacon)
        self.hear(info, src='SP3ABC-1', path=['SP3YDE', 'WIDE2*'])
        self.assertEqual(self.engine.beacon()['echo'], ['SP3YDE'])
        self.assertNotIn('SP3ABC-1', self.engine.stations)
        self.clock.now += 31
        self.link.up = False
        self.assertRaises(config.ConfigError, self.engine.send_beacon)

    def test_nadawanie_wylaczone(self):
        self.engine.config = dict(self.engine.config, transmit=False)
        self.assertRaises(config.ConfigError, self.engine.send_beacon)
        self.assertRaises(config.ConfigError, self.engine.chat_send, 'SQ9XYZ', 'raz')
        self.hear(':SP3ABC-1 :Hej{1')
        self.run_for(60)
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.rows(), [('in', 'Hej', 'odebrano')])
        self.assertFalse(config.validate({})['transmit'])

    def test_harmonogram(self):
        self.engine.set_beacons([dict(self.engine.config['beacons'][0], enabled=True, minutes=20)])
        self.assertEqual(self.engine.beacon()['next'], 1e9 + core.FIRST_BEACON)
        self.engine.links['radio'] = self.link
        self.clock.now += 30
        self.engine.send_beacon()
        self.assertEqual(self.engine.beacon()['next'], self.clock.now + 1200)

    def test_beacon_w_ruchu(self):
        phone, e = 'a' * 16, self.engine
        e.set_beacons([dict(e.config['beacons'][0], enabled=True, gps=phone)])
        e.links['radio'] = self.link
        net = e.links['aprsis'] = FakeLink()
        net.verified = True

        def drive(seconds, lat=0.0, lon=0.0):
            """Co 5 sekund odczyt; `lat` i `lon` to ruch w stopniach na odczyt."""
            for _ in range(seconds // 5):
                self.clock.now += 5
                at[0] += lat
                at[1] += lon
                e.locate(phone, at[0], at[1], 10)
                e._due_beacon(self.clock.now)
        at = [52.4, 16.9]
        drive(35)
        self.assertEqual((len(self.link.out), len(net.out)), (1, 1))
        drive(600)  # postój: nic przed czasem
        self.assertEqual((len(self.link.out), len(net.out)), (1, 1))
        del self.link.out[:], net.out[:]
        drive(600, lat=0.0006)  # prosta, ok. 48 km/h
        self.assertLessEqual(len(self.link.out), 6)
        self.assertGreaterEqual(len(self.link.out), 4)
        self.assertGreaterEqual(len(net.out), 15)
        self.assertLess(len(e.tracks()['SP3ABC-1']), 15)
        drive(60)
        before = len(self.link.out)
        drive(65, lon=0.001)  # skręt
        self.assertEqual(len(self.link.out), before + 1)
        self.assertEqual(e.config['beacons'][0]['lat'], round(at[0], 6))
        # cisza z telefonu: najpierw jeszcze podaje, po 30 s już nie, a odczyt to cofa
        last = self.clock.now
        for wait, live in ((20, True), (15, False)):
            self.clock.now += wait
            e._gps_silence(self.clock.now)
            self.assertEqual(e.gps(), {'SP3ABC-1': {'live': live, 'last': last}})
        drive(5)
        self.assertTrue(e.gps()['SP3ABC-1']['live'])
        # obce urządzenie i za mały ruch nic nie zmieniają, a strona ze starą pozycją jej nie cofa
        here = e.config['beacons'][0]
        e.locate('b' * 16, 50, 20, 10)
        e.locate(phone, at[0] + 0.0001, at[1], 10)
        self.assertEqual(e.config['beacons'][0], here)
        self.assertRaises(config.ConfigError, e.locate, phone, 50, 20, 5000)
        e.set_beacons([dict(here, lat=10, lon=10, comment='x')])
        self.assertEqual(e.config['beacons'][0]['lat'], here['lat'])

    def test_stan_kazdego_beacona_osobno(self):
        first = self.engine.config['beacons'][0]
        self.engine.set_beacons([first, dict(first, call='SP3ABC-7')])
        self.engine.links['radio'] = self.link
        self.engine.send_beacon('SP3ABC-7')
        self.assertEqual(self.engine.beacon()['state'], '')
        self.engine.send_beacon()
        info = self.sent()[0]
        self.assertEqual(self.engine.beacon()['state'], 'przekazano')
        self.engine.on_sent('SP3ABC-7', b'x' + info.encode())
        self.assertEqual(self.engine.beacon()['state'], 'przekazano')
        self.engine.on_sent('SP3ABC-1', b'x' + info.encode())
        self.assertEqual(self.engine.beacon()['state'], 'nadano')
        self.assertEqual(self.engine.sending, [])
        self.hear(info, src='SP3ABC-7', path=['SP3YDE*'])
        self.assertEqual(self.engine.beacon()['echo'], [])
        self.assertEqual(self.engine.beacon_states['SP3ABC-7']['echo'], ['SP3YDE'])

    def test_wspolrzedne(self):
        self.assertEqual(beacon.position(-0.99999, 179.99999, '/>', ''), '=0100.00S/18000.00E>')
        self.assertTrue(re.match(r'^=0000\.00N\\00000\.60W-x$', beacon.position(0, -0.01, '\\-', 'x')))

    def test_sciezki(self):
        self.assertEqual(config.valid_path(' wide1-1, wide2-1 '), 'WIDE1-1,WIDE2-1')
        self.assertEqual(config.valid_path(''), '')
        for bad in ('WIDE7-7', 'WIDE1-1,WIDE3-3', 'A B', 'WIDE2-1*', ','.join(['A'] * 9)):
            self.assertRaises(config.ConfigError, config.valid_path, bad)


class BeaconMessageTest(unittest.TestCase):
    """Depesze na znaki beaconów."""

    setUp, hear, run_for, sent = ChatTest.setUp, ChatTest.hear, ChatTest.run_for, ChatTest.sent

    def beacons(self, **extra):
        item = dict({'call': 'SP3ABC-5', 'lat': 52.4, 'lon': 16.9, 'radio': True, 'enabled': True}, **extra)
        self.engine.set_beacons([item])
        self.link = self.engine.links['radio'] = FakeLink()

    def test_received_confirmed_and_answered_with_beacon_call(self):
        self.beacons()
        self.hear(':SP3ABC-5 :cześć{7')
        row, = self.engine.store.messages('SQ9XYZ>SP3ABC-5')
        self.assertEqual((row['text'], row['mine']), ('cześć', 'SP3ABC-5'))
        self.assertEqual([(f.src, f.info.decode()) for f in self.link.out], [('SP3ABC-5', ':SQ9XYZ   :ack7')])
        self.link.out = []
        self.engine.chat_send('SQ9XYZ>SP3ABC-5', 'hej')
        self.run_for(5)
        reply, = self.link.out
        number = reply.info.decode().rpartition('{')[2]
        self.assertEqual(reply.src, 'SP3ABC-5')
        self.hear(':SP3ABC-5 :ack' + number)
        self.assertEqual(self.engine.store.messages('SQ9XYZ>SP3ABC-5')[-1]['state'], 'potwierdzono')

    def test_ignored_when_unticked(self):
        self.beacons(messages=False)
        self.hear(':SP3ABC-5 :cześć{7')
        self.assertEqual(self.engine.store.chats(), [])
        self.assertEqual(self.link.out, [])

    def test_disabled_beacon_still_receives_and_answers(self):
        self.beacons(enabled=False)
        self.hear(':SP3ABC-5 :cześć{7')
        self.assertEqual(self.engine.store.messages('SQ9XYZ>SP3ABC-5')[0]['text'], 'cześć')
        self.engine.chat_send('SQ9XYZ>SP3ABC-5', 'hej')
        self.run_for(600)
        self.assertEqual(self.link.out[0].info.decode(), ':SQ9XYZ   :ack7')
        self.assertTrue(all(f.src == 'SP3ABC-5' and f.info.startswith(b':SQ9XYZ') for f in self.link.out), self.link.out)  # bez pozycji

    def test_between_own_calls(self):
        self.beacons()
        self.engine.chat_send('SP3ABC-5', 'do beacona')
        self.run_for(5)
        got = self.engine.store.messages('SP3ABC-1>SP3ABC-5')[-1]
        self.assertEqual((got['dir'], got['text'], got['mine']), ('in', 'do beacona', 'SP3ABC-5'))
        self.engine.chat_send('SP3ABC-1>SP3ABC-5', 'z powrotem')
        self.run_for(5)
        back = self.engine.store.messages('SP3ABC-5')[-1]
        self.assertEqual((back['dir'], back['text'], back['mine']), ('in', 'z powrotem', None))
        self.assertEqual([f.src for f in self.link.out], ['SP3ABC-1', 'SP3ABC-5'])
        self.assertEqual((got['route'], len(self.engine.message_packets(got['id'])['packets'])), ('eter→eter', 1))
        self.run_for(600)
        self.assertEqual(len(self.link.out), 2)

    def test_separate_chats(self):
        self.beacons()
        self.hear(':SP3ABC-1 :a{1')
        self.hear(':SP3ABC-5 :a{1')  # ta sama treść i numer na beacon: osobna depesza w osobnej rozmowie
        self.assertEqual(sorted(c['id'] for c in self.engine.store.chats()), ['SQ9XYZ', 'SQ9XYZ>SP3ABC-5'])
        self.assertEqual(len(self.engine.store.messages('SQ9XYZ>SP3ABC-5')), 1)
        self.assertEqual(self.engine.store.unread()['wiadomosci'], 2)
        self.engine.chat_action('read', 'SQ9XYZ>SP3ABC-5')
        self.assertEqual(self.engine.store.unread()['wiadomosci'], 1)
        self.engine.chat_send('SQ9XYZ>SP3ABC-5', 'hej')
        self.run_for(5)
        self.assertEqual([f.src for f in self.link.out if f.info.endswith(b'hej{2') or b':hej' in f.info], ['SP3ABC-5'])
        self.engine.chat_action('delete', 'SQ9XYZ>SP3ABC-5')
        self.assertEqual([c['id'] for c in self.engine.store.chats()], ['SQ9XYZ'])
        self.assertEqual(len(self.engine.store.messages('SQ9XYZ')), 1)
        with self.assertRaises(config.ConfigError):
            self.engine.chat_send('SQ9XYZ>SP3ABC-9', 'hej')
