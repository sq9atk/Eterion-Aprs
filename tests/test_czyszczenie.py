import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from eterion import __main__ as main, config, core, okno
from eterion.journal import Journal
from eterion.store import Store


class Czyszczenie(unittest.TestCase):
    def test_ramki_calosc_i_jednej_stacji(self):
        store = Store(':memory:')
        self.addCleanup(store.close)
        for name in ('A', 'B', 'B'):
            store.add_frame({'ts': 1, 'name': name, 'sender': name})
        store.clear_frames('B')
        self.assertEqual([f['name'] for f in store.frames(10)], ['A'])
        store.clear_frames()
        self.assertEqual(store.frames(10), [])

    def test_wiadomosci_bez_usuwania_rozmowy(self):
        store = Store(':memory:')
        self.addCleanup(store.close)
        store.set_chat('SP1AAA', 'WIDE2-1')
        store.add_message('SP1AAA', 'in', 1, 'x', '1', 'odebrano', 'radio')
        store.clear_chat('SP1AAA')
        self.assertEqual(store.messages('SP1AAA'), [])
        self.assertEqual((store.chat('SP1AAA')['path'], store.chat('SP1AAA')['unread']), ('WIDE2-1', 0))


class Dysk(unittest.TestCase):
    def test_ramki_znikaja_a_pliki_maleja(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        logs, settings = os.path.join(folder, 'dziennik'), os.path.join(folder, 'ustawienia.json')
        conf = config.validate({'call': 'SP9XXX'})
        config.save(settings, conf)
        store = Store(os.path.join(folder, 'historia.db'))
        self.addCleanup(store.close)
        engine = core.Engine(store, conf, settings, Journal(logs))
        store.add_message('SP1AAA', 'in', 1, 'zostaje', '1', 'odebrano', 'radio')
        store.save_station({'name': 'SP1AAA', 'ts': time.time()})
        for i in range(3000):
            row = {'ts': i, 'name': 'SP1AAA', 'sender': 'SP1AAA', 'raw': 'x' * 200}
            store.add_frame(row)
            engine.journal.frame(i, 'aprsis', row['raw'])
        store.commit()
        os.makedirs(logs, exist_ok=True)
        for name in ('stacje-2026-12-29.log', 'ramki-moje.txt'):
            with open(os.path.join(logs, name), 'w') as f:
                f.write('zostaje')
        events = engine.subscribe()
        engine.wipe_frames().join(30)
        found = {}
        while not events.empty():
            kind, data = events.get()[:2]
            found[kind] = data
        self.assertEqual(found['frames-wiped']['error'], '')
        self.assertGreater(found['frames-wiped']['freed'], 1000000)
        self.assertIn('frames-cleared', found)
        self.assertEqual(store.frames(10), [])
        self.assertLess(os.path.getsize(store.path), 200000)
        self.assertEqual(sorted(os.listdir(logs)), ['ramki-moje.txt', 'stacje-2026-12-29.log'])
        self.assertEqual((store.messages('SP1AAA')[0]['text'], len(store.stations(0))), ('zostaje', 1))
        with open(settings, encoding='utf-8') as f:
            self.assertIn('SP9XXX', f.read())
        store.add_frame({'ts': 1, 'name': 'A', 'sender': 'A'})  # baza działa dalej
        store.commit()
        self.assertEqual(len(store.frames(10)), 1)


class Kasowanie(unittest.TestCase):
    def setUp(self):
        self.engine = core.Engine(Store(':memory:'), config.validate({'call': 'SP9XXX'}))
        self.addCleanup(self.engine.store.close)
        self.events = self.engine.subscribe()

    def kinds(self):
        out = []
        while not self.events.empty():
            out.append(self.events.get()[0])
        return out

    def receive(self, text, now):
        self.engine.bulletins.receive('radio', 'SP1AAA', text, '', now)
        return 'bulletin' in self.kinds()

    def test_biuletyn_dzwoni_raz_i_skasowany_nie_wraca(self):
        now = time.time()
        self.assertTrue(self.receive(':BLN1     :spotkanie', now))
        self.assertFalse(self.receive(':BLN1     :spotkanie', now + 60))
        self.assertTrue(self.receive(':BLN1     :odwolane', now + 120))
        self.engine.bulletin_delete(self.engine.store.bulletins()[0]['id'])
        self.assertFalse(self.receive(':BLN1     :odwolane', time.time() + 180))
        self.assertEqual(self.engine.store.bulletins(), [])
        self.assertTrue(self.receive(':BLN1     :nowe', now + 240))

    def test_lista_stacji(self):
        self.engine.stations['SP1AAA'] = station = {'name': 'SP1AAA', 'ts': time.time()}
        self.engine.store.save_station(station)
        self.engine.clear_stations()
        self.assertEqual((self.engine.stations, self.engine.store.stations(0)), ({}, []))
        self.assertIn('stations-cleared', self.kinds())


class JednaKopia(unittest.TestCase):
    def test_druga_blokada_sie_nie_udaje(self):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory)
        with mock.patch.object(config, 'DIR', directory):
            first = main._lock()
            self.addCleanup(first.close)
            first.write('8099')
            first.flush()
            self.assertIsNone(main._lock())
            self.assertEqual(main._locked_port(8073), 8099)

    def test_drugie_okno_wola_pierwsze(self):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory)
        path = os.path.join(directory, 'okno.lock')
        first = okno._claim(path)
        os.utime(path, (1, 1))
        self.assertIsNone(okno._claim(path))
        self.assertGreater(os.stat(path).st_mtime, 1)  # po tym otwarte okno poznaje, że ma wyjść na wierzch
        first.close()
        again = okno._claim(path)
        self.assertIsNotNone(again)
        again.close()

    def test_kazdy_ekran_ma_wlasne_okno(self):
        self.assertNotEqual(okno._lock_path(8073, ':0'), okno._lock_path(8073, ':1'))

    def test_okno_nie_rusza_sygnalow_webkita(self):
        with open(okno.__file__, encoding='utf-8') as f:
            self.assertNotRegex(f.read(), r'signal\.SIG|unix_signal_add')
