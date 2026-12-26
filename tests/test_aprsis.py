"""Praca bez radia: nadawanie przez udawany serwer APRS-IS. Nic nie wychodzi poza 127.0.0.1."""
import os
import socket
import tempfile
import time
import unittest

from eterion import config
from eterion.ax25 import Frame
from eterion.core import Engine
from eterion.links import AprsIsLink
from eterion.store import Store


class Server(object):
    def __init__(self, answer):
        self.sock = socket.socket()
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.answer = answer
        self.data = b''

    def accept(self):
        self.sock.settimeout(5)
        self.conn = self.sock.accept()[0]
        self.conn.settimeout(5)
        login = self.line()
        self.conn.sendall(b'# aprsc\r\n# logresp SP3ABC-5 ' + self.answer + b', server TEST\r\n')
        return login

    def line(self):
        while b'\r\n' not in self.data:
            self.data += self.conn.recv(1000)
        line, self.data = self.data.split(b'\r\n', 1)
        return line

    def close(self):
        self.sock.close()
        if hasattr(self, 'conn'):
            self.conn.close()


def wait(test):
    end = time.time() + 5
    while not test():
        if time.time() > end:
            raise AssertionError('za długo')
        time.sleep(0.02)


class AprsIsSendTest(unittest.TestCase):
    def engine(self, answer=b'verified', radio=False, passcode='12345'):
        self.server = Server(answer)
        self.addCleanup(self.server.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        c = config.validate({
            'call': 'SP3ABC-5', 'lat': 52.4, 'lon': 16.9, 'transmit': True,
            'direwolf': {'enabled': radio, 'port': 1},
            'aprsis': {'enabled': True, 'host': '127.0.0.1', 'port': self.server.port, 'passcode': passcode}})
        engine = Engine(Store(os.path.join(folder.name, 'h.db')), c)
        self.addCleanup(engine.stop)
        engine._start_link('aprsis')
        self.login = self.server.accept()
        return engine

    def ready(self, engine):
        wait(lambda: engine.links['aprsis'].verified)

    def test_beacon_and_message(self):
        engine = self.engine()
        self.assertIn(b'user SP3ABC-5 pass 12345 vers', self.login)
        self.ready(engine)
        self.assertEqual(engine.send_beacon()['state'], 'nadano')
        self.assertTrue(self.server.line().startswith(b'SP3ABC-5>APZPNL,TCPIP*:=5224.00N'))
        engine.chat_send('SP9XYZ', 'cześć')
        with engine.lock:
            engine.chat.tick(time.time())
        self.assertTrue(self.server.line().startswith(b'SP3ABC-5>APZPNL,TCPIP*::SP9XYZ   :czesc{'))
        self.assertEqual(engine.store.messages('SP9XYZ')[0]['state'], 'nadano')

    def test_ack_goes_back_over_internet(self):
        engine = self.engine()
        self.ready(engine)
        self.server.conn.sendall(b'SP9XYZ>APRS,TCPIP*,qAC,T2::SP3ABC-5 :hej{7\r\n')
        self.assertEqual(self.server.line(), b'SP3ABC-5>APZPNL,TCPIP*::SP9XYZ   :ack7')

    def test_no_gate_of_foreign_frames(self):
        engine = self.engine()
        self.ready(engine)
        self.assertFalse(engine.links['aprsis'].send(Frame('SP9XYZ', 'APRS', [], b'>x')))
        self.assertFalse(engine.links['aprsis'].send(Frame('SP3ABC-5', 'APRS', [], b'>x\r\nSP9XYZ>APRS:>y')))

    def test_unverified_only_receives(self):
        engine = self.engine(answer=b'unverified')
        wait(lambda: 'passcode' in engine.states['aprsis']['text'])
        self.assertFalse(engine.transmit('>x', ''))

    def test_radio_enabled_never_sends_to_internet(self):
        engine = self.engine(radio=True, answer=b'unverified')
        wait(lambda: engine.states['aprsis']['state'] == 'polaczono')
        self.assertFalse(engine.transmit('>x', 'WIDE1-1'))  # Direwolfa nie ma, internet nie zastępuje

    def test_passcode_only_without_radio(self):
        # serwer odrzuca ramki znaku zalogowanego z passcode, które przyszły od bramek
        engine = self.engine(radio=True, answer=b'unverified')
        self.assertIn(b' pass -1 ', self.login)
        self.assertEqual(engine.config['aprsis']['passcode'], '12345')
        self.server.answer = b'verified'
        engine.set_config(dict(engine.config, direwolf=dict(engine.config['direwolf'], enabled=False)))
        self.assertIn(b' pass 12345 ', self.server.accept())
        self.ready(engine)

    def test_without_passcode(self):
        engine = self.engine(passcode='')
        self.assertIn(b' pass -1 ', self.login)
        with self.assertRaises(config.ConfigError):
            engine.chat_send('SP9XYZ', 'hej')
        for bad in ('abc', '-5', '40000'):
            with self.assertRaises(config.ConfigError):
                config.validate({'aprsis': {'passcode': bad}})


if __name__ == '__main__':
    unittest.main()
