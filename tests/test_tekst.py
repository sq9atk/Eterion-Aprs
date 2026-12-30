import random
import unittest
import zlib

from eterion import bitmap, chat, config, images, tekst
from tests.test_images import ImageTest

LONG = ('Cześć! Wczoraj wieczorem słyszałem Cię na przemienniku, sygnał 59 z szumem.\n'
        'Jutro po południu będę w terenie na 144.800, spróbujemy zrobić łączność przez digi. '
        'Jeśli masz czas, napisz o której godzinie możesz, bo nie wiem, czy zdążę przed deszczem.\n\nPozdrawiam, 73!')


class Zapis(unittest.TestCase):
    def test_tam_i_z_powrotem(self):
        r = random.Random(4)
        for text in (LONG, 'a', 'zażółć gęślą jaźń', 'emoji 📻 i ελληνικά', LONG * 9,
                     ''.join(chr(r.randrange(33, 1000)) for _ in range(700))):
            text = tekst.tidy(text)
            letter, body = tekst.pack(text)
            self.assertEqual(tekst.unpack(letter, body), text)
            self.assertFalse(set(body) - set(bitmap.ALPHABET))
        self.assertLess(len(tekst.pack(LONG)[1]), len(LONG) * .8)

    def test_slownik_sie_nie_zmienia(self):
        # inny słownik to inny protokół: starsze programy nie odczytałyby wiadomości
        self.assertEqual(zlib.crc32(tekst.WORDS.encode('utf-8')) & 0xffffffff, 0x59d6172c)

    def test_zle_dane(self):
        letter, body = tekst.pack(LONG)
        for bad in (body[:-5], '!' * 40, '', body[5:]):
            try:
                self.assertNotEqual(tekst.checksum(tekst.unpack(letter, bad)), tekst.checksum(LONG))
            except (ValueError, OverflowError):
                pass
        bomb = zlib.compressobj(9, zlib.DEFLATED, -15, 9, zlib.Z_DEFAULT_STRATEGY, tekst.DICTIONARY['Z'])
        self.assertRaises(ValueError, tekst.unpack, 'Z', bitmap.to_text(bomb.compress(b'a' * 9000000) + bomb.flush()))


class Przesylanie(ImageTest):
    def say(self, text, **data):
        return self.a.chat_send('SQ9XYZ', text, dict({'packed': True, 'long': 2}, **data))

    def check(self, text):
        got, sent = self.row(self.b), self.row(self.a)
        self.assertEqual((got['state'], got['text']), ('odebrano', text))
        self.assertEqual((sent['state'], sent['text']), ('potwierdzono', text))
        self.assertNotIn('image', got)
        self.assertEqual(got['packed']['left'], 0)

    def test_dluga_wiadomosc(self):
        for long in range(5):
            self.say(LONG * 3, long=long)
            self.run_for(900)
            self.check(LONG * 3)

    def test_zgubione_ramki(self):
        r = random.Random(7)
        self.lose = lambda me, info: r.random() < .3
        self.say(LONG * 4, long=0)
        self.run_for(3000)
        self.check(LONG * 4)

    def test_powtorki_z_digi(self):
        self.copies = 3
        self.say(LONG)
        self.run_for(600)
        self.check(LONG)
        self.assertEqual(len(self.b.store.messages('SP3ABC-1')), 1)

    def test_krotka_idzie_zwyczajnie(self):
        self.say('Czesc, co slychac?')
        self.run_for(60)
        got = self.row(self.b)
        self.assertEqual((got['text'], got['state'], 'packed' in got), ('Czesc, co slychac?', 'odebrano', False))
        self.assertTrue(got['number'])

    def test_bez_ptaszka_jak_dotad(self):
        rows = self.say(LONG, packed=False)
        self.assertEqual(len(rows), len(chat.split(self.a.clean(' '.join(LONG.split())))))
        self.assertFalse(any('packed' in r for r in rows))

    def test_licznik_zgadza_sie_z_ramkami(self):
        text = LONG * 3
        for long in range(3):
            size = self.a.message_size(text, {'long': long, 'packed': True})
            before = len(self.log)
            self.say(text, long=long)
            self.run_for(900)
            mine = [t for t in self.texts('SP3ABC-1')[-(len(self.log) - before):] if t.startswith(('Tekst', '#%'))]
            self.assertEqual(size['packed'], len([f for _, who, f in self.log[before:] if who == 'SP3ABC-1']), mine)
        self.assertEqual(self.a.message_size('', {}), {'plain': 0, 'packed': None})
        self.assertIsNone(self.a.message_size('x' * 501, {})['plain'])

    def test_za_dluga(self):
        self.assertRaises(config.ConfigError, self.say, LONG * 3, packed=False)
        self.assertRaises(config.ConfigError, self.say, 'x' * (tekst.MAX_CHARS + 1))

    def test_do_siebie(self):
        self.a.chat_send('SP3ABC-1', LONG * 2, {'packed': True, 'long': 2})
        self.run_for(60)
        self.assertEqual([(r['dir'], r['state'], r['text']) for r in self.a.store.messages('SP3ABC-1')],
                         [('out', 'bez_nadawania', LONG * 2), ('in', 'odebrano', LONG * 2)])

    def test_podglad_i_ponowny_start(self):
        self.say(LONG * 2)
        self.run_for(300)
        got = self.row(self.b)
        self.assertEqual(len(self.b.message_packets(got['id'])['packets']), got['packed']['count'] + 1)
        images.Images(self.b)  # start programu nie bierze tekstu za obrazek do zapisania
        self.assertEqual(self.row(self.b)['text'], LONG * 2)

    def test_podglad_kilku_depesz(self):
        rows = self.say(LONG, packed=False)
        self.run_for(200)
        found = self.a.message_packets(','.join(str(r['id']) for r in rows))['packets']
        self.assertGreaterEqual(len(found), len(rows))


# testy obrazków są już w test_images
for name in dir(ImageTest):
    if name.startswith('test_') and name not in Przesylanie.__dict__:
        setattr(Przesylanie, name, None)
del ImageTest


if __name__ == '__main__':
    unittest.main()
