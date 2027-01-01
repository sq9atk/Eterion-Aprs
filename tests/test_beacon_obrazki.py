"""Obrazki i długie wiadomości w rozmowach beaconów. Wspólny kanał to atrapa, nic nie nadaje."""
import unittest

from eterion import config
from eterion.ax25 import Frame
from tests import test_images
from tests.test_images import picture
from tests.test_tekst import LONG

STATION, BEACON, PEER = 'SP3ABC-1', 'SP3ABC-5', 'SQ9XYZ'


class Net(object):
    """Logowanie beacona do APRS-IS."""
    verified = ready = True

    def __init__(self):
        self.out = []

    def send(self, frame):
        self.out.append(frame)
        return True

    def stop(self):
        pass


class BeaconPartsTest(unittest.TestCase):
    """`a` ma beacon, `b` to rozmówca z Eterionem."""
    make, run_for, texts = (getattr(test_images.ImageTest, name) for name in ('make', 'run_for', 'texts'))

    def setUp(self):
        test_images.ImageTest.setUp(self)
        self.beacon(self.a, BEACON)

    def beacon(self, engine, call, **extra):
        engine.set_beacons([dict({'call': call, 'lat': 52.4, 'lon': 16.9, 'radio': True, 'net': True, 'enabled': True}, **extra)])

    def last(self, engine, chat_id):
        return engine.store.messages(chat_id)[-1]

    def sources(self):
        return set((who, f.src) for _, who, f in self.log)

    def test_obrazek_na_beacon(self):
        sent = picture(noise=.05)
        self.b.image_send(BEACON, sent)
        self.run_for(200)
        got = self.last(self.a, PEER + '>' + BEACON)
        self.assertEqual((got['dir'], got['state'], got['mine'], got['image']['bits']), ('in', 'odebrano', BEACON, sent['bits']))
        self.assertEqual(self.last(self.b, BEACON)['state'], 'potwierdzono')
        self.assertEqual(self.sources(), {(STATION, BEACON), (PEER, PEER)})
        self.assertEqual([c['id'] for c in self.a.store.chats()], [PEER + '>' + BEACON])
        self.assertEqual(len(self.a.message_packets(got['id'])['packets']), got['image']['count'] + 1)

    def test_obrazek_z_beacona(self):
        sent = picture(noise=.05)
        self.a.image_send(PEER + '>' + BEACON, sent)
        self.run_for(200)
        self.assertEqual(self.last(self.b, BEACON)['image']['bits'], sent['bits'])
        row = self.last(self.a, PEER + '>' + BEACON)
        self.assertEqual((row['state'], row['mine']), ('potwierdzono', BEACON))
        self.assertEqual(self.sources(), {(STATION, BEACON), (PEER, PEER)})
        packets = self.a.message_packets(row['id'])['packets']
        self.assertTrue(all(p['sent'] and p['raw'].startswith(BEACON + '>') for p in packets))
        self.assertEqual(self.a.store.messages(PEER), [])

    def test_dluga_wiadomosc_w_obie_strony(self):
        self.b.chat_send(BEACON, LONG * 2, {'packed': True, 'long': 2})
        self.run_for(200)
        self.a.chat_send(PEER + '>' + BEACON, LONG * 3, {'packed': True, 'long': 2})
        self.run_for(200)
        for engine, chat_id, texts in ((self.a, PEER + '>' + BEACON, [LONG * 2, LONG * 3]), (self.b, BEACON, [LONG * 2, LONG * 3])):
            rows = engine.store.messages(chat_id)
            self.assertEqual([r['text'] for r in rows], texts)
            self.assertEqual(sorted(r['state'] for r in rows), ['odebrano', 'potwierdzono'])

    def test_beacon_z_beaconem(self):
        self.beacon(self.b, 'SQ9XYZ-7')
        sent = picture(noise=.05)
        self.a.image_send('SQ9XYZ-7>' + BEACON, sent)
        self.run_for(200)
        self.assertEqual(self.last(self.b, BEACON + '>SQ9XYZ-7')['image']['bits'], sent['bits'])
        self.assertEqual(self.last(self.a, 'SQ9XYZ-7>' + BEACON)['state'], 'potwierdzono')
        self.assertEqual(self.sources(), {(STATION, BEACON), (PEER, 'SQ9XYZ-7')})

    def test_gubione_ramki_dosylane(self):
        lost = []

        def lose(me, info):
            lost.append(info)
            return len(lost) % 4 == 0
        self.lose = lose
        sent = picture(noise=.05)
        self.a.image_send(PEER + '>' + BEACON, sent)
        self.run_for(1000)
        self.assertEqual(self.last(self.b, BEACON)['image']['bits'], sent['bits'])

    def test_ten_sam_numer_w_dwoch_rozmowach(self):
        """Numer obrazka może się powtórzyć: rozmowy stacji i beacona nie mieszają części."""
        for to, crc in ((STATION, '11111111'), (BEACON, '22222222')):
            self.a.on_frame('radio', Frame(PEER, 'APRS', [], ':{:<9}:Obrazek 64x64 z Eterion #%zz=021b{}'.format(to, crc).encode()))
        self.a.on_frame('radio', Frame(PEER, 'APRS', [], ':{:<9}:#%zz:!abc'.format(BEACON).encode()))
        self.assertEqual((self.last(self.a, PEER)['image']['left'], self.last(self.a, PEER + '>' + BEACON)['image']['left']), (2, 1))

    def test_beacon_nie_odbiera(self):
        self.beacon(self.a, BEACON, messages=False)
        self.b.image_send(BEACON, picture())
        self.run_for(20)
        self.assertEqual(self.a.store.chats(), [])
        with self.assertRaises(config.ConfigError):
            self.a.image_send(PEER + '>' + BEACON, picture())
        self.assertEqual(self.texts(STATION), [])

    def test_odbior_wylaczony_w_trakcie(self):
        self.a.image_send(PEER + '>' + BEACON, picture(noise=.05))
        self.run_for(12)
        self.beacon(self.a, BEACON, messages=False)
        count = len(self.texts(STATION))
        self.a.image_send(PEER, picture())  # rozmowa stacji idzie dalej
        self.run_for(200)
        self.assertEqual(self.last(self.a, PEER)['state'], 'potwierdzono')
        self.assertEqual(set(f.src for _, who, f in self.log[count:] if who == STATION and f.src != BEACON), {STATION})
        row = self.last(self.a, PEER + '>' + BEACON)
        with self.assertRaisesRegex(config.ConfigError, 'zaznacz przy beaconie'):
            self.a.chat_action('push', message_id=row['id'])
        self.run_for(1900)
        self.assertEqual(self.last(self.a, PEER + '>' + BEACON)['state'], 'brak')

    def test_miedzy_wlasnymi_bez_nadawania(self):
        sent = picture(noise=.05)
        for to, back in ((BEACON, STATION + '>' + BEACON), (STATION + '>' + BEACON, BEACON), (BEACON + '>' + BEACON, BEACON + '>' + BEACON)):
            self.a.image_send(to, sent)
            self.a.chat_send(to, LONG * 2, {'packed': True, 'long': 2})
            out = [r for r in self.a.store.messages(to) if r['dir'] == 'out'][-2:]
            got = [r for r in self.a.store.messages(back) if r['dir'] == 'in'][-2:]
            self.assertEqual([r['state'] for r in out], ['bez_nadawania'] * 2)
            self.assertEqual([r['state'] for r in got], ['odebrano'] * 2)
            self.assertEqual((got[0]['image']['bits'], got[1]['text']), (sent['bits'], LONG * 2))
        self.run_for(600)
        self.assertEqual(self.log, [])

    def test_ponowienie_na_znak_ktory_stal_sie_moj(self):
        self.a.set_beacons([])
        self.a.image_send(BEACON, picture())
        self.run_for(1)
        row = self.last(self.a, BEACON)
        self.a.chat_action('cancel', message_id=row['id'])
        self.beacon(self.a, BEACON)
        before = len(self.log)
        self.a.chat_action('retry', message_id=row['id'])
        self.run_for(60)
        self.assertEqual((self.last(self.a, BEACON)['state'], len(self.log)), ('bez_nadawania', before))
        self.assertEqual(self.last(self.a, STATION + '>' + BEACON)['state'], 'odebrano')

    def test_echo_wlasnej_depeszy(self):
        """Depesza z beacona do stacji wróciła przez digi: bez potwierdzania samemu sobie i bez drugiej kopii."""
        self.a.chat_send(STATION + '>' + BEACON, 'hej')
        self.run_for(3)
        frame = self.log[-1][2]
        self.a.on_frame('radio', Frame(frame.src, frame.dst, ['SR3XX*'], frame.info))
        self.run_for(60)
        self.assertEqual(len(self.log), 1)
        self.assertEqual(self.last(self.a, STATION + '>' + BEACON)['state'], 'wrocilo')
        self.assertEqual(len(self.a.store.messages(BEACON)), 1)

    def test_blokady(self):
        self.a.block(PEER)
        with self.assertRaisesRegex(config.ConfigError, 'blokad'):
            self.a.image_send(PEER + '>' + BEACON, picture())
        self.a.block(PEER, False)
        self.a.image_send(PEER + '>' + BEACON, picture())
        self.a.block(PEER)
        self.assertEqual(self.last(self.a, PEER + '>' + BEACON)['state'], 'anulowano')
        self.a.block('SP3*')  # wzór pasujący do własnych znaków nie blokuje rozmowy z nimi
        self.a.image_send(BEACON, picture())
        self.assertEqual(self.last(self.a, BEACON)['state'], 'bez_nadawania')

    def test_mail_tylko_na_znak_stacji(self):
        self.a.config = dict(self.a.config, smtp={'enabled': True})
        self.a.mail.whole(PEER, BEACON, 'a', 1)
        self.a.mail.whole(PEER, 'SR9WX', 'b', 1)
        self.assertEqual(self.a.store.mail_waiting(), 1)

    # --- beacon z innym znakiem: własne logowanie do APRS-IS ---

    def foreign(self):
        self.beacon(self.a, 'SR9WX')
        self.main = self.a.links['aprsis'] = Net()
        self.net = self.a.beacon_links['SR9WX'] = Net()

    def test_inny_znak_przez_wlasne_logowanie(self):
        self.foreign()
        to = PEER + '>SR9WX'
        self.a.chat_action('path', to, ways=['aprsis'])
        self.assertEqual(self.a.image_size(dict(picture(), to=to, ways=['aprsis']))['way'], 'aprsis')
        self.a.image_send(to, picture())
        self.run_for(3)
        self.assertEqual((len(self.net.out), self.main.out, self.log), (1, [], []))
        row = self.last(self.a, to)
        ref = self.net.out[0].info.decode().partition('#%')[2][:2]
        self.a._on_beacon_frame('aprsis', Frame(PEER, 'APRS', ['TCPIP*'], ':SR9WX    :#%{}?1'.format(ref).encode()))
        self.run_for(10)
        self.assertEqual([f.src for f in self.net.out], ['SR9WX'] * 2)
        self.a._on_beacon_frame('aprsis', Frame(PEER, 'APRS', ['TCPIP*'], ':SR9WX    :#%{}+'.format(ref).encode()))
        self.assertEqual(self.last(self.a, to)['state'], 'potwierdzono')
        self.assertTrue(self.a.message_packets(row['id'])['packets'][0]['raw'].startswith('SR9WX>APZETR,TCPIP*::'))
        with self.assertRaisesRegex(config.ConfigError, 'tylko przez radio'):
            self.a.image_send(to, dict(picture(), long=3))

    def test_niedostepne_logowanie_nie_wstrzymuje_stacji(self):
        self.foreign()
        self.a.chat_action('path', PEER + '>SR9WX', ways=['aprsis'])
        self.a.image_send(PEER + '>SR9WX', picture())
        self.net.verified = False
        self.a.image_send(PEER, picture())
        self.run_for(200)
        self.assertEqual(self.last(self.a, PEER)['state'], 'potwierdzono')

    def test_powod_braku_drogi(self):
        self.beacon(self.a, 'SR9WX')
        self.a.config['aprsis']['enabled'] = True
        to = PEER + '>SR9WX'
        size = self.a.image_size(dict(picture(), to=to, ways=['aprsis']))
        self.assertEqual(size['way'], 'brak')
        self.assertIn('passcode', size['why'])  # samo „net”, a beacon nie ma własnego logowania
        self.a.chat_action('path', to, ways=['aprsis'])
        with self.assertRaisesRegex(config.ConfigError, 'passcode'):
            self.a.image_send(to, picture())
        self.assertEqual(self.a.image_size(dict(picture(), to=PEER, ways=['aprsis']))['why'], 'Brak połączenia z APRS-IS')

    def test_rozmiar_na_wlasny_znak_bez_polaczenia(self):
        self.assertEqual(self.a.image_size(dict(picture(), to=BEACON))['way'], 'wlasne')
        self.assertEqual(self.a.image_size(dict(picture(), to=PEER))['way'], 'brak')


if __name__ == '__main__':
    unittest.main()
