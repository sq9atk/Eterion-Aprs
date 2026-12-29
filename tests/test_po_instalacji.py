import io
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

from eterion import po_instalacji as p


class PoInstalacji(unittest.TestCase):
    def test_tylko_program_z_paczki(self):
        with tempfile.TemporaryDirectory() as proc:
            def add(pid, words, root='/usr/share/eterion'):
                os.mkdir(os.path.join(proc, pid))
                for name, parts in (('cmdline', words), ('environ', ['LANG=pl', 'PYTHONPATH=' + root])):
                    with open(os.path.join(proc, pid, name), 'w') as f:
                        f.write('\0'.join(parts) + '\0')
            add('1', ['python3', '-m', 'eterion'])
            add('2', ['python3', '-m', 'eterion', '--port', '8080', '--bez-przegladarki'])
            add('3', ['python3', '-m', 'eterion', '--ikona', '--port', '8081'])
            add('4', ['python3', '-m', 'eterion', '--port', '8082'], '/home/x/eterion-sources')
            add('5', ['nano', 'eterion'])
            os.mkdir(os.path.join(proc, 'self'))
            self.assertEqual(p.ports(proc, '/usr/share/eterion'), {8073, 8080})

    def calls(self, busy=False, mode='normalny', old=False):
        asked = []

        def ask(port, path, data=None):
            asked.append(path)
            if path == '/tryb/restart' and old:
                raise urllib.error.HTTPError(path, 404, '', {}, io.BytesIO())
            return {'/tryb/aktualizacja': {'busy': busy}, '/tryb/stan': {'mode': mode}}.get(path, {})
        with mock.patch.object(p, 'ask', ask):
            try:
                return p.restart(8073), asked[1:]
            except urllib.error.HTTPError:
                return None, asked[1:]

    def test_restart(self):
        self.assertEqual(self.calls(), (True, ['/tryb/restart']))
        self.assertEqual(self.calls(busy=True), (False, []))
        self.assertEqual(self.calls(old=True), (True, ['/tryb/restart', '/tryb/stan', '/api/serwer']))
        self.assertEqual(self.calls(old=True, mode='interfejs'), (None, ['/tryb/restart', '/tryb/stan']))


if __name__ == '__main__':
    unittest.main()
