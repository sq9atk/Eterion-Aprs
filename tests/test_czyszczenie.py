import shutil
import tempfile
import time
import unittest
from unittest import mock

from eterion import __main__ as main, config, core, okno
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
        return 'incoming' in self.kinds()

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
        with mock.patch.object(config, 'DIR', directory), mock.patch.object(okno.os, 'kill') as kill:
            first = okno._claim(8073, ':0')
            self.assertIsNone(okno._claim(8073, ':0'))
            kill.assert_not_called()  # pierwsze jeszcze się otwiera
            first.write('1234')
            first.flush()
            self.assertIsNone(okno._claim(8073, ':0'))
            kill.assert_called_once_with(1234, okno.signal.SIGUSR1)
            other = okno._claim(8073, ':1')  # inny ekran ma własne okno
            self.assertIsNotNone(other)
            other.close()
            first.close()
            again = okno._claim(8073, ':0')
            self.assertIsNotNone(again)
            again.close()
