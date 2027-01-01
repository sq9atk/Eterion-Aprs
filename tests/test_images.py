import base64
import random
import unittest

from eterion import bitmap, chat, config, core, images
from eterion.ax25 import Frame, decode_ax25, encode_ax25
from eterion.store import Store
from tests.test_chat import Clock


def picture(width=64, height=64, noise=0.0, seed=1):
    r, bits = random.Random(seed), bytearray(bitmap.size(width, height))
    for i in range(width * height):
        x, y = i % width, i // width
        if (abs((x - 32) ** 2 + (y - 32) ** 2 - 600) < 70) != (r.random() < noise):
            bits[i >> 3] |= 128 >> (i & 7)
    return {'w': width, 'h': height, 'bits': base64.b64encode(bytes(bits)).decode()}


def shades(width, height, levels, noise, r):
    return bytes(r.randrange(levels) if r.random() < noise else (x * x + y * y) // 300 % levels
                 for y in range(height) for x in range(width))


class Air(object):
    """Wspólny kanał: ramka jednej stacji trafia do drugiej, chyba że `lose` ją zgubi."""

    def __init__(self, test, me):
        self.test, self.me = test, me

    def send(self, frame):
        frame = decode_ax25(encode_ax25(frame))
        self.test.log.append((self.test.clock.now, self.me, frame))
        if not self.test.lose(self.me, frame.info.decode()):
            for _ in range(self.test.copies):
                self.test.queue.append((self.me, frame))
        return True


class ImageTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        for module in (core, chat, images):
            self.addCleanup(setattr, module, 'time', module.time)
            module.time = self.clock
        self.log, self.queue, self.copies = [], [], 1
        self.lose = lambda me, info: False
        self.a, self.b = self.make('SP3ABC-1'), self.make('SQ9XYZ')

    def make(self, call):
        engine = core.Engine(Store(':memory:'), config.validate({'call': call, 'path': 'WIDE2-1', 'transmit': True}))
        self.addCleanup(engine.store.close)
        engine.links['radio'] = Air(self, call)
        return engine

    def run_for(self, seconds):
        for _ in range(seconds):
            self.clock.now += 1
            for engine in (self.a, self.b):
                engine.chat.tick(self.clock.now)
            queue, self.queue = self.queue, []
            for me, frame in queue:
                (self.b if me == 'SP3ABC-1' else self.a).on_frame('radio', frame)

    def texts(self, me=None):
        return [f.info.decode()[11:] for _, who, f in self.log if me in (None, who)]

    def row(self, engine):
        peer = 'SQ9XYZ' if engine is self.a else 'SP3ABC-1'
        return engine.store.messages(peer)[-1]

    def check_arrived(self, sent):
        got = self.row(self.b)
        self.assertEqual((got['state'], got['image']['bits']), ('odebrano', sent['bits']))
        self.assertEqual(self.row(self.a)['state'], 'potwierdzono')

    def test_do_siebie(self):
        sent = picture(16, 16)
        self.a.image_send('SP3ABC-1', sent)
        self.run_for(600)
        self.assertEqual(self.log, [])
        self.assertEqual([(r['dir'], r['state'], r['image']['bits']) for r in self.a.store.messages('SP3ABC-1')],
                         [('out', 'bez_nadawania', sent['bits']), ('in', 'odebrano', sent['bits'])])

    def test_zapis(self):
        r = random.Random(5)
        for _ in range(60):
            w, h, share = r.randint(8, 40), r.randint(8, 40), r.random()
            bits = bytearray(bitmap.size(w, h))
            for i in range(w * h):
                bits[i >> 3] |= (r.random() < share) << (7 - (i & 7))
            codec, text = bitmap.encode(w, h, bytes(bits))
            self.assertEqual(bitmap.decode(w, h, codec, text), bytes(bits))
            self.assertFalse(set(text) & set('{|~ '))
            for codec in bitmap.CONTEXTS:
                self.assertEqual(bitmap._unpack(w, h, bitmap._pack(w, h, bits, codec), codec), bytes(bits))

    def test_mocniejszy_zapis(self):
        r = random.Random(6)
        for w, h in ((8, 8), (9, 31), (8, 192), (192, 8), (61, 47), (192, 192)):
            for share in (0, .02, .5, 1):
                bits = bytearray(bitmap.size(w, h))
                for i in range(w * h):
                    bits[i >> 3] |= (r.random() < share) << (7 - (i & 7))
                bits = bytes(bits)
                data = bitmap._mixed(w, h, bits)
                if data is not None:
                    self.assertEqual(bitmap._mixed(w, h, None, data), bits)
                codec, text = bitmap.encode(w, h, bits, strong=True)
                self.assertEqual(bitmap.decode(w, h, codec, text), bits)
                self.assertLessEqual(len(text), len(bitmap.encode(w, h, bits)[1]))
        for data in (b'', b'\xff' * 9, b'abc' * 500):  # śmieci z eteru dają zły obrazek, nie błąd
            self.assertEqual(len(bitmap._mixed(40, 40, None, data)), 200)

    def test_mocniejszy_zapis_jest_staly(self):
        """Inny wynik znaczy, że nowa wersja nie odczyta obrazków ze starej."""
        sent = base64.b64decode(picture(noise=.03)['bits'])
        text = bitmap.to_text(bitmap._mixed(64, 64, sent))
        self.assertEqual(text, (
            'fkX(4g:@i>X6:QA(zwckO0z8HW7s-Tj2b6>xPaa+ogoGf;]AEJt2eFn0I"VPq)*;=(86>.@vwO]T8IvCfG:Cl<Py!}Sc^%]y@&VP'
            "I&neTiH!Iq&h'[uzAWEwEBR+)Lh7/M8OJLNZn0*t\\-9r52p.ALR*=9dh/sv-Vk<#^gsza%)#rkg[^U_*i}53AdZ4'!Maz+u]@3mc"
            '8uvZ`k)*.ZeIc4'))
        self.assertEqual(bitmap.decode(64, 64, '4', text), sent)

    def test_mocniejszy_zapis_szarosci(self):
        r = random.Random(7)
        for levels in range(3, bitmap.MAX_LEVELS + 1):
            for w, h in ((8, 8), (9, 31), (8, 192), (192, 8), (61, 47)):
                for noise in (0, .1, 1):
                    pixels = shades(w, h, levels, noise, r)
                    data = bitmap._mixed_gray(w, h, levels, pixels)
                    if data is not None:
                        self.assertEqual(bitmap._mixed_gray(w, h, levels, None, data), pixels)
                    codec, text = bitmap.encode(w, h, pixels, levels, strong=True)
                    self.assertEqual(bitmap.decode(w, h, codec, text, levels), pixels)
                    self.assertLessEqual(len(text), len(bitmap.encode(w, h, pixels, levels)[1]))
            for value in (0, levels - 1):
                pixels = bytes([value]) * (192 * 192)
                data = bitmap._mixed_gray(192, 192, levels, pixels)
                if data is not None:
                    self.assertEqual(bitmap._mixed_gray(192, 192, levels, None, data), pixels)
            for data in (b'', b'\xff' * 9, b'abc' * 500):  # śmieci z eteru dają zły obrazek, nie błąd
                got = bitmap._mixed_gray(40, 40, levels, None, data)
                self.assertEqual((len(got), max(got) < levels), (1600, True))

    def test_mocniejszy_zapis_szarosci_jest_staly(self):
        """Inny wynik znaczy, że nowa wersja nie odczyta obrazków ze starej."""
        for levels, vector in (
                (3, '%Am&$m9,9[Yu@M%[ZGG!7\'3`\\"oW4XL^Gt)o9*t\\I/jCX3+4AAR,E?x/`@aQEDl]EZ@r=Kt*ykAmKXd3Z`@_n@dg4%'
                    "<#Lr>_*%8.'(=#4D)c0zN,-F<QCN7ViWB>5%)0'xus)UyubSZXRm}O.=FH@c_T+Nvn^`wpe7$"),
                (6, '"\'(}n6>/3@Qb:z8L.buO/-(%HR/(wqtkmWs7<.crqcFq"o\'r8hNg$<qrz["I<Qaz+Nw;=8v6A%N^/Ps.zG=LYK`EwW'
                    'E/TLc^Zub0(tN@uI\\tXc=e7Rb:\\*E:iyC+&]#b=5Sibh&]"dAmvXK.]9*G(3O]`S;BEbvVeg=!tQ3')):
            sent = bytes((x * x + y * y * 2 + x * y % 7 * 90) // 700 % levels for y in range(32) for x in range(40))
            text = bitmap.to_text(bitmap._mixed_gray(40, 32, levels, sent))
            self.assertEqual(text, vector)
            self.assertEqual(bitmap.decode(40, 32, '4', text, levels), sent)

    def test_mocniejszy_zapis_szarosci_dochodzi(self):
        pixels = shades(64, 64, 6, .05, random.Random(8))
        sent = {'w': 64, 'h': 64, 'levels': 6, 'bits': base64.b64encode(pixels).decode(), 'strong': True}
        self.a.image_send('SQ9XYZ', sent)
        self.run_for(600)
        self.check_arrived(sent)
        self.assertEqual((self.row(self.a)['image']['codec'], self.row(self.b)['image']['codec']), ('4', '4'))

    def test_mocniejszy_zapis_dochodzi(self):
        plain = picture(96, 96)
        sent = dict(plain, strong=True)
        self.a.image_send('SQ9XYZ', sent)
        self.run_for(300)
        self.check_arrived(sent)
        self.assertRegex(self.texts('SP3ABC-1')[0], r'=\d\d4b')
        self.assertEqual((self.row(self.a)['image']['codec'], self.row(self.b)['image']['codec']), ('4', '4'))
        self.a.image_send('SQ9XYZ', plain)
        self.assertNotEqual(self.row(self.a)['image']['codec'], '4')

    def test_bez_strat(self):
        sent = picture(noise=0.02)
        self.a.image_send('sq9xyz', sent)
        self.run_for(120)
        self.check_arrived(sent)
        parts = self.a.image_size(sent)['parts']
        self.assertGreater(parts, 2)
        self.assertEqual(len(self.log), parts + 3)  # zapowiedź, prośba, części, potwierdzenie
        for _, _, frame in self.log:
            self.assertEqual(frame.path, [])
            self.assertLessEqual(len(frame.info), 11 + 67)
            self.assertFalse(set(frame.info.decode()[11:]) & set('{|~'))
        self.run_for(600)
        self.assertEqual(len(self.log), parts + 3)
        self.assertEqual(self.b.store.chat('SP3ABC-1')['unread'], 1)

    def test_najwiekszy_szum(self):
        sent = picture(96, 96, 0.5)
        self.assertEqual(self.a.image_size(sent)['parts'], 24)
        self.a.image_send('SQ9XYZ', sent)
        self.run_for(300)
        self.check_arrived(sent)

    def test_dosyla_tylko_brakujace(self):
        lost = []

        def lose(me, info):
            if ':' + bitmap.ALPHABET[1] in info[14:17] or ':' + bitmap.ALPHABET[3] in info[14:17]:
                lost.append(info)
                return lost.count(info) == 1
        self.lose = lose
        sent = picture(noise=0.05)
        self.a.image_send('SQ9XYZ', sent)
        self.run_for(200)
        self.check_arrived(sent)
        self.assertEqual(len(lost), 4)
        data = [t for t in self.texts('SP3ABC-1') if t[4] == ':' and t.startswith('#%')]
        self.assertEqual(len(data), self.a.image_size(sent)['parts'] + 2)
        self.assertIn('?a', self.texts('SQ9XYZ')[1])

    def test_losowe_straty(self):
        for seed in range(25):
            r = random.Random(seed)
            self.lose = lambda me, info: r.random() < 0.3
            sent = picture(noise=0.03, seed=seed)
            self.a.image_send('SQ9XYZ', sent)
            for _ in range(6):  # po poddaniu się człowiek klika „Wyślij ponownie”, reszta idzie dalej
                self.run_for(1500)
                if self.row(self.a)['state'] == 'potwierdzono':
                    break
                self.a.chat_action('retry', message_id=self.row(self.a)['id'])
            self.check_arrived(sent)

    def test_przez_przekazniki(self):
        self.copies = 3
        sent = dict(picture(noise=0.02), digi=True)
        self.a.image_send('SQ9XYZ', sent)
        self.run_for(200)
        self.check_arrived(sent)
        self.assertEqual(len(self.log), self.a.image_size(sent)['parts'] + 3)
        self.assertTrue(all(f.path == ['WIDE2-1'] for _, _, f in self.log))

    def test_ta_sama_czesc_nie_czesciej_niz_co_30_s(self):
        r = random.Random(3)
        self.lose = lambda me, info: r.random() < 0.4
        self.a.image_send('SQ9XYZ', picture(noise=0.05))
        self.run_for(1500)
        last = {}
        for ts, who, frame in self.log:
            if frame.info[11:13] == b'#%' and frame.info[15:16] == b':':
                self.assertGreaterEqual(ts - last.get(frame.info, 0), images.SAME_GAP)
                last[frame.info] = ts

    def test_rozmowca_bez_programu(self):
        self.lose = lambda me, info: True
        self.a.image_send('SQ9XYZ', picture())
        self.run_for(1000)
        self.assertEqual(len(self.log), len(images.OFFER))
        self.assertEqual(self.row(self.a)['state'], 'brak')

    def test_wznowienie_po_ciszy(self):
        self.lose = lambda me, info: len(self.log) > 5
        sent = picture(noise=0.05)
        self.a.image_send('SQ9XYZ', sent)
        self.run_for(2500)
        self.assertEqual((self.row(self.a)['state'], self.row(self.b)['state']), ('brak', 'niepelny'))
        self.lose = lambda me, info: False
        self.log = []
        self.b.chat_action('retry', message_id=self.row(self.b)['id'])
        self.run_for(150)
        self.check_arrived(sent)
        self.assertLess(len(self.log), self.a.image_size(sent)['parts'] + 2)

    def test_przerwanie(self):
        for engine, states in ((self.a, ('anulowano', 'niepelny')), (self.b, ('odrzucono', 'anulowano'))):
            self.a.image_send('SQ9XYZ', picture(noise=0.05))
            self.run_for(15)
            engine.chat_action('cancel', message_id=self.row(engine)['id'])
            self.run_for(20)
            self.assertEqual((self.row(self.a)['state'], self.row(self.b)['state']), states)
            count = len(self.log)
            self.run_for(1000)
            self.assertEqual(len(self.log), count)

    def test_wiadomosc_ma_pierwszenstwo(self):
        self.a.image_send('SQ9XYZ', picture(noise=0.05))
        self.run_for(12)
        self.a.chat_send('SQ9XYZ', 'pilne')
        before = len(self.texts('SP3ABC-1'))
        self.run_for(6)
        self.assertTrue(self.texts('SP3ABC-1')[before].startswith('pilne'))

    def test_smieci_z_eteru(self):
        def hear(text, source='radio', src='SQ9XYZ'):
            self.a.on_frame(source, Frame(src, 'APRS', [], (':SP3ABC-1 :' + text).encode()))
        for text in ('#%zz?f', '#%zz+', '#%zz!', '#%zz-', '#%zz:!abc', 'Obrazek 699x99 z Eterion #%zz=051b00000000',
                     'Obrazek 64x64 z Eterion #%zz=001b00000000', 'Obrazek 64x64 z Eterion #%zz=991b00000000'):
            hear(text)
        hear('Obrazek 64x64 z Eterion #%zz=051b00000000', 'aprsis')
        self.assertEqual(self.a.store.messages('SQ9XYZ'), [])
        self.run_for(30)
        self.assertEqual(self.texts('SP3ABC-1'), ['#%zz-'])
        for i in range(8):  # nikt nie zajmie stacji wieloma obrazkami naraz
            hear('Obrazek 64x64 z Eterion #%z{}=011b00000000'.format(i))
        self.assertEqual(len(self.a.store.messages('SQ9XYZ')), images.MAX_INCOMING)
        hear('#%z0:!zzzzzz')  # zła suma: prosi od nowa, ale nie bez końca
        self.assertEqual(self.a.store.messages('SQ9XYZ')[0]['state'], 'odbieranie')
        hear('#%z0:!zzzzzz')
        hear('#%z0:!zzzzzz')
        self.assertEqual(self.a.store.messages('SQ9XYZ')[0]['state'], 'niepelny')

    def test_podglad_pakietow(self):
        self.a.image_send('SQ9XYZ', picture())
        row = self.row(self.a)
        packets = self.a.message_packets(row['id'])['packets']
        self.assertEqual(len(packets), row['image']['count'] + 1)
        self.assertEqual([p['sent'] for p in packets], [None] * len(packets))
        self.run_for(300)
        sent = self.a.message_packets(row['id'])['packets']
        self.assertTrue(all(p['sent'] for p in sent))
        self.assertEqual([p['raw'].split(':', 3)[3] for p in sent], [p['raw'].split(':', 3)[3] for p in packets])
        self.assertEqual([p['raw'].split('::', 1)[1].split(':', 1)[1] for p in sent],
                         [t for t in self.texts('SP3ABC-1') if t.startswith(('Obrazek', '#%'))][:len(sent)])
        with self.assertRaises(config.ConfigError):
            self.a.message_packets('0')

    def test_podglad_odebranego(self):
        self.a.image_send('SQ9XYZ', picture())
        self.run_for(300)
        got = self.row(self.b)
        self.assertEqual((got['state'], got['route']), ('odebrano', 'eter→eter'))
        packets = self.b.message_packets(got['id'])['packets']
        self.assertEqual([p['raw'].split('::', 1)[1].split(':', 1)[1] for p in packets],
                         [t for t in self.texts('SP3ABC-1') if t.startswith(('Obrazek', '#%'))])
        self.assertTrue(all(p['sent'] for p in packets))

    def test_bez_nadawania(self):
        self.b.config = dict(self.b.config, transmit=False)
        self.assertRaises(config.ConfigError, self.b.image_send, 'SP3ABC-1', picture())
        self.a.image_send('SQ9XYZ', picture())
        self.run_for(4000)
        self.assertEqual(self.texts('SQ9XYZ'), [])
        self.assertEqual(self.row(self.b)['state'], 'niepelny')

    def test_bez_czekania_na_odpowiedz(self):
        self.b.config = dict(self.b.config, transmit=False)
        lost = []

        def lose(me, info):  # druga część ginie za pierwszym razem
            lost.append(info[15:17] == ':' + bitmap.ALPHABET[1])
            return lost[-1] and sum(lost) == 1
        self.lose = lose
        sent = picture(noise=0.05)
        self.a.image_send('SQ9XYZ', sent)
        self.run_for(10)
        self.a.chat_action('push', message_id=self.row(self.a)['id'])
        self.run_for(1000)
        parts = self.a.image_size(sent)['parts']
        self.assertEqual(len(self.log), 1 + 1 + parts)
        self.assertEqual(self.row(self.a)['state'], 'bez_odpowiedzi')
        self.assertEqual((self.row(self.b)['state'], self.row(self.b)['image']['left']), ('odbieranie', 1))
        self.a.chat_action('push', message_id=self.row(self.a)['id'])
        self.run_for(200)
        got = self.row(self.b)
        self.assertEqual((got['state'], got['image']['bits']), ('odebrano', sent['bits']))
        self.assertEqual(len(self.log), 2 * (1 + parts) + 1)
        self.assertEqual(len(self.b.store.messages('SP3ABC-1')), 1)
        self.assertEqual(self.texts('SQ9XYZ'), [])

    def test_bez_czekania_gdy_rozmowca_jednak_odpowiada(self):
        sent = picture(noise=0.05)
        self.lose = lambda me, info: me == 'SQ9XYZ' and len(self.log) < 8
        self.a.image_send('SQ9XYZ', sent)
        self.run_for(3)
        self.a.chat_action('push', message_id=self.row(self.a)['id'])
        self.run_for(300)
        self.check_arrived(sent)

    def test_bez_czekania_mozna_przerwac(self):
        self.b.config = dict(self.b.config, transmit=False)
        self.a.image_send('SQ9XYZ', picture(noise=0.05))
        self.run_for(3)
        self.a.chat_action('push', message_id=self.row(self.a)['id'])
        self.run_for(12)
        self.a.chat_action('cancel', message_id=self.row(self.a)['id'])
        self.run_for(20)
        count = len(self.log)
        self.run_for(600)
        self.assertEqual((len(self.log), self.row(self.a)['state']), (count, 'anulowano'))

    def test_zle_dane_ze_strony(self):
        good = picture()
        for bad in ({}, dict(good, w=200), dict(good, bits='x'), dict(good, bits=None), dict(good, h=8)):
            self.assertRaises(config.ConfigError, self.a.image_size, bad)

    def test_usuniecie_rozmowy(self):
        self.a.image_send('SQ9XYZ', picture())
        self.a.chat_action('delete', 'SQ9XYZ')
        self.assertEqual(self.a.store.active_images(images.OUT), [])
        self.run_for(60)
        self.assertEqual(self.log, [])

    def test_mail_pomija_ramki_obrazka(self):
        self.a.config = dict(self.a.config, smtp={'enabled': True, 'host': '127.0.0.1', 'port': 1, 'encryption': 'none', 'from': 'a@b.pl', 'to': 'c@d.pl'})
        for text in ('#%zz:!abc', 'Obrazek 64x64 z Eterion #%zz=051b00000000'):
            self.a.on_frame('radio', Frame('SQ9XYZ', 'APRS', [], (':SP3ABC-1 :' + text).encode()))
        self.assertEqual(self.a.store.mail_waiting(), 0)


def gray(width, height, levels, seed=1, noise=False):
    r = random.Random(seed)
    pixels = bytes(r.randrange(levels) if noise else (x + y) * levels // (width + height)
                   for y in range(height) for x in range(width))
    return {'w': width, 'h': height, 'levels': levels, 'bits': base64.b64encode(pixels).decode()}


class GrayTest(unittest.TestCase):
    setUp, make, run_for = ImageTest.setUp, ImageTest.make, ImageTest.run_for

    def send_and_get(self, data):
        self.a.image_send('SQ9XYZ', data)
        self.run_for(900)
        return self.b.store.messages('SP3ABC-1')[-1]

    def test_zapis(self):
        for levels in (3, 4, 5, 6):
            for noise in (False, True):
                pixels = base64.b64decode(gray(40, 24, levels, noise=noise)['bits'])
                codec, text = bitmap.encode(40, 24, pixels, levels)
                self.assertEqual(bitmap.decode(40, 24, codec, text, levels), pixels)

    def test_szary_dochodzi(self):
        data = gray(128, 128, 6)
        row = self.send_and_get(data)
        self.assertEqual((row['state'], row['text']), ('odebrano', 'Obrazek 128x128, odcieni: 6'))
        self.assertEqual((row['image']['levels'], row['image']['bits']), (6, data['bits']))

    def test_duzo_czesci(self):
        data = picture(128, 128, noise=.2)
        self.assertGreater(self.a.image_size(data)['parts'], 24)
        row = self.send_and_get(data)
        self.assertEqual((row['state'], row['image']['bits']), ('odebrano', data['bits']))

    def test_za_duzy(self):
        data = gray(128, 128, 6, noise=True)
        size = self.a.image_size(data)
        self.assertGreater(size['parts'], size['max'])
        with self.assertRaises(config.ConfigError):
            self.a.image_send('SQ9XYZ', data)


class LongTest(unittest.TestCase):
    setUp, make, run_for = ImageTest.setUp, ImageTest.make, ImageTest.run_for

    def test_dlugie_ramki(self):
        data = dict(picture(noise=.05), long=1)
        parts = self.a.image_size(data)['parts']
        self.assertLess(parts, self.a.image_size(dict(data, long=0))['parts'])
        self.a.image_send('SQ9XYZ', data)
        self.run_for(300)
        row = self.b.store.messages('SP3ABC-1')[-1]
        self.assertEqual((row['state'], row['image']['bits'], row['image']['count']), ('odebrano', data['bits'], parts))
        sent = [f.info.decode() for _, me, f in self.log if me == 'SP3ABC-1']
        self.assertEqual(max(map(len, sent)), 11 + 6 + images.PARTS[1])
        self.assertIn('Obrazek 64x64+ z Eterion', sent[0])

    def test_ramki_256_i_512(self):
        for long, info in ((2, 256), (3, 512), (4, 1024)):
            del self.log[:]
            data = dict(picture(128, 128, noise=.2), long=long)
            self.a.image_send('SQ9XYZ', data)
            self.run_for(300)
            row = self.b.store.messages('SP3ABC-1')[-1]
            self.assertEqual((row['state'], row['image']['bits']), ('odebrano', data['bits']))
            sent = [f.info for _, me, f in self.log if me == 'SP3ABC-1']
            self.assertEqual(max(map(len, sent)), info)
            self.assertIn('128x128' + '+' * long + ' z Eterion', sent[0].decode())

    def test_ramka_w_bajtach(self):
        for frame, plus in ((32, ''), (64, ''), (128, '+'), (256, '++')):
            del self.log[:]
            data = dict(picture(32, 32, noise=.3), frame=frame)  # szum: treść prawie jak bez kompresji
            parts = self.a.image_size(data)['parts']
            self.a.image_send('SQ9XYZ', data)
            self.run_for(600)
            row = self.b.store.messages('SP3ABC-1')[-1]
            self.assertEqual((row['state'], row['image']['bits'], row['image']['count']), ('odebrano', data['bits'], parts))
            sent = [f.info for _, me, f in self.log if me == 'SP3ABC-1']
            self.assertIn('32x32' + plus + ' z Eterion', sent[0].decode())
            self.assertLessEqual(max(map(len, sent[1:])), frame)
            if parts > 1:
                self.assertEqual(max(map(len, sent[1:])), frame)
        for bad in (78, 0, '64', None):
            self.assertRaises(config.ConfigError, self.a.image_size, dict(picture(), frame=bad))

    def test_najwiekszy_obrazek_dochodzi(self):
        for levels in (2, 6):
            data = bytes(bytearray((x // 32 + y // 32) % levels for y in range(256) for x in range(256))) if levels > 2 else \
                bytes(bytearray(256 * 256 // 8))
            data = {'w': 256, 'h': 256, 'levels': levels, 'long': 2, 'bits': base64.b64encode(data).decode()}
            self.a.image_send('SQ9XYZ', data)
            self.run_for(900)
            row = self.b.store.messages('SP3ABC-1')[-1]
            self.assertEqual((row['state'], row['image']['bits']), ('odebrano', data['bits']))

    def test_resztki_po_nieudanym_wyslaniu_znikaja(self):
        store = self.a.store
        store.set_chat('SQ9XYZ', None)
        store.add_message('SQ9XYZ', 'out', 1, 'Obrazek 8x8', None, 'zapowiedz', 'radio')
        self.assertEqual(len(store.chats()[0]['sending']), 1)
        store.drop_empty_images()
        self.assertEqual((store.chats()[0]['sending'], store.messages('SQ9XYZ')), ([], []))

    def test_dosyla_zgubione_dlugie_ramki(self):
        lost = []

        def lose(me, info):
            if ':' + bitmap.ALPHABET[1] in info[14:17]:
                lost.append(info)
                return len(lost) == 1
        self.lose = lose
        data = dict(picture(noise=.1), long=1)
        self.a.image_send('SQ9XYZ', data)
        self.run_for(400)
        row = self.b.store.messages('SP3ABC-1')[-1]
        self.assertEqual((row['state'], row['image']['bits']), ('odebrano', data['bits']))
        self.assertEqual(len(lost), 2)  # zgubiona i dosłana
