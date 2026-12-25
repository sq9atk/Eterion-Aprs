import shutil
import tempfile
import unittest
from unittest import mock

from eterion import __main__ as main, config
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
