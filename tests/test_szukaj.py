"""Szukanie serwerów w sieci: pytania idą tylko na 127.0.0.1."""
import json
import os
import shutil
import socket
import tempfile
import unittest
from unittest import mock

from eterion import modes, szukaj


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class SzukajTest(unittest.TestCase):
    def setUp(self):
        self.port = free_port()
        self.server = szukaj.Answerer(8074, self.port, '127.0.0.1')
        self.addCleanup(self.server.stop)

    def search(self, foreign=True):
        # w jednym procesie program rozpoznałby własne pytanie, a tu udajemy dwa komputery
        with mock.patch.object(szukaj, '_mine', mock.MagicMock(__contains__=lambda *a: not foreign)):
            return szukaj.search(['127.0.0.1'], self.port, .6)

    def test_serwer_odpowiada(self):
        self.assertEqual(self.search(), [])
        self.server.run(True)
        self.server.run(True)
        with mock.patch.object(szukaj, 'ssh_port', return_value=3222), \
                mock.patch.object(szukaj.socket, 'gethostname', return_value='wyse<b>'):
            self.assertEqual(self.search(), [{'host': '127.0.0.1', 'name': 'wyse-b-', 'port': 3222, 'panel_port': 8074}])
        self.assertEqual(self.search(foreign=False), [])
        self.server.run(False)
        self.assertEqual(self.search(), [])

    def test_zle_pytania_bez_odpowiedzi(self):
        self.server.run(True)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(.3)
            for data in (b'', b'\xff' * 50, b'ETERION-SZUKAM x', b'INNY-PROGRAM   ' + b'a' * 32):
                s.sendto(data, ('127.0.0.1', self.port))
            self.assertRaises(socket.timeout, s.recvfrom, 512)
            for i in range(szukaj.LIMIT * 3):
                s.sendto(szukaj.QUESTION + b'a' * 32, ('127.0.0.1', self.port))
            count = 0
            try:
                while True:
                    s.recvfrom(512)
                    count += 1
            except socket.timeout:
                pass
            self.assertTrue(szukaj.LIMIT <= count <= szukaj.LIMIT * 2, count)

    def test_zle_odpowiedzi(self):
        good = {'eterion': 'n', 'name': 'wyse', 'port': 22, 'panel_port': 8073}
        read = lambda a: szukaj._read(json.dumps(a).encode(), '192.168.1.2', 'n')
        self.assertEqual(read(good)['host'], '192.168.1.2')
        for change in ({'eterion': 'x'}, {'name': '<b>'}, {'name': 5}, {'port': '22'}, {'port': 0}, {'panel_port': 70000},
                       {'panel_port': True}):
            self.assertIsNone(read(dict(good, **change)), change)
        self.assertIsNone(read([]))
        self.assertIsNone(szukaj._read(b'\xff', 'x', 'n'))

    def test_tylko_siec_prywatna(self):
        self.assertTrue(szukaj._private('192.168.27.5'))
        self.assertFalse(szukaj._private('8.8.8.8'))
        self.assertIn('255.255.255.255', szukaj.broadcasts())

    def test_port_ssh(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, 'sshd_config')
        self.assertEqual(szukaj.ssh_port(path), 22)
        with open(path, 'w') as f:
            f.write('#Port 22\nPort 3222\nPort 22\n')
        self.assertEqual(szukaj.ssh_port(path), 3222)

    def test_tylko_w_trybie_serwer(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        server = mock.Mock(engine=None, tunnel=None)
        panel = modes.Panel(server, folder, mock.Mock)
        panel.answerer = self.server
        for mode, on in (('normalny', False), ('serwer', True), ('interfejs', False), ('serwer', True)):
            panel.start(mode)
            self.assertEqual(bool(self.server.sock), on, mode)
        panel.stop()
        self.assertIsNone(self.server.sock)


if __name__ == '__main__':
    unittest.main()
