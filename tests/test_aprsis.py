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


class Radio(object):
    def __init__(self):
        self.sent, self.up = [], True

    def send(self, frame):
        if self.up:
            self.sent.append(frame)
        return self.up

    def stop(self):
        pass


def wait(test):
    end = time.time() + 5
    while not test():
        if time.time() > end:
            raise AssertionError('za długo')
        time.sleep(0.02)


class RouteTest(unittest.TestCase):
    def test_droga_depeszy(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store = Store(os.path.join(folder.name, 'h.db'))
        c = config.load(os.path.join(folder.name, 'u.json'))
        c.update(call='SP3ABC-5')
        engine = Engine(store, c, os.path.join(folder.name, 'u.json'))

        def hear(source, number, path=(), info=None):
            info = info or ':SP3ABC-5 :tekst {}{{{}'.format(number, number)
            engine.on_frame(source, Frame('SP1AAA', 'APRS', list(path), info.encode()))

        hear('radio', 1)
        hear('aprsis', 2, ['qAR', 'SR9X'])
        hear('aprsis', 3, ['TCPIP*', 'qAC', 'T2'])
        hear('radio', 3)  # druga droga tej samej depeszy dopisuje się do dymka
        hear('radio', 4, info='}SP1AAA>APRS,TCPIP,SR9X*::SP3ABC-5 :tekst 4{4')
        self.assertEqual([m['route'] for m in store.messages('SP1AAA')],
                         ['eter→eter', 'eter→net', 'net→net,eter→eter', 'net→eter'])


class AprsIsSendTest(unittest.TestCase):
    def engine(self, answer=b'verified', radio=False, passcode='12345'):
        self.server = Server(answer)
        self.addCleanup(self.server.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        c = config.validate({
            'call': 'SP3ABC-5', 'lat': 52.4, 'lon': 16.9, 'transmit': True,
            'beacons': [{'call': 'SP3ABC-5', 'lat': 52.4, 'lon': 16.9, 'path': 'WIDE2-1', 'radio': True, 'net': True}],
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
        self.assertTrue(self.server.line().startswith(b'SP3ABC-5>APZETR,TCPIP*:=5224.00N'))
        engine.chat_send('SP9XYZ', 'cześć')
        with engine.lock:
            engine.chat.tick(time.time())
        self.assertTrue(self.server.line().startswith(b'SP3ABC-5>APZETR,TCPIP*::SP9XYZ   :czesc{'))
        self.assertEqual(engine.store.messages('SP9XYZ')[0]['state'], 'nadano')

    def test_ack_goes_back_over_internet(self):
        engine = self.engine()
        self.ready(engine)
        self.server.conn.sendall(b'SP9XYZ>APRS,TCPIP*,qAC,T2::SP3ABC-5 :hej{7\r\n')
        self.assertEqual(self.server.line(), b'SP3ABC-5>APZETR,TCPIP*::SP9XYZ   :ack7')

    def test_no_gate_of_foreign_frames(self):
        engine = self.engine()
        self.ready(engine)
        self.assertFalse(engine.links['aprsis'].send(Frame('SP9XYZ', 'APRS', [], b'>x')))
        self.assertFalse(engine.links['aprsis'].send(Frame('SP3ABC-5', 'APRS', [], b'>x\r\nSP9XYZ>APRS:>y')))

    def test_own_call_with_other_ssid(self):
        engine = self.engine()  # beacony: ten sam znak, inne SSID, ten sam passcode
        self.ready(engine)
        self.assertTrue(engine.links['aprsis'].send(Frame('SP3ABC-1', 'APRS', [], b'>x')))
        self.assertEqual(self.server.line(), b'SP3ABC-1>APRS,TCPIP*:>x')

    def beacon(self, engine, **kw):
        """Beacon z innym znakiem i osobny serwer, na którym się loguje."""
        self.other = Server(kw.pop('answer', b'verified'))
        self.addCleanup(self.other.close)
        engine.config['aprsis']['port'] = self.other.port  # połączenie główne już stoi
        item = dict({'call': 'SR9WX', 'lat': 50, 'lon': 19, 'net': True, 'enabled': True, 'passcode': '777'}, **kw)
        engine.config['beacons'] = config.validate({'call': 'SP3ABC-5', 'beacons': [item]})['beacons']
        engine._start_beacon_links()

    def test_foreign_beacon_needs_no_own_passcode(self):
        engine = self.engine(passcode='')
        self.beacon(engine)
        self.other.accept()
        wait(lambda: engine.beacon_links['SR9WX'].verified)
        engine._beacon_state('SR9WX')['next'] = 1
        engine._due_beacon(time.time())
        self.assertTrue(self.other.line().startswith(b'SR9WX>APZETR,TCPIP*:'))

    def test_beacon_with_foreign_call(self):
        engine = self.engine()
        self.ready(engine)
        self.beacon(engine)
        self.assertTrue(self.other.accept().startswith(b'user SR9WX-BN pass 777 vers eterion'))
        wait(lambda: engine.beacon_links['SR9WX'].verified)
        engine.send_beacon('SR9WX')
        self.assertTrue(self.other.line().startswith(b'SR9WX>APZETR,TCPIP*:'))
        self.assertEqual(self.server.data, b'')  # głównym logowaniem cudzy znak nie wychodzi
        engine.config['beacons'][0]['enabled'] = False
        engine._start_beacon_links()
        self.assertEqual(list(engine.beacon_links), ['SR9WX'])  # wyłączony dalej odbiera depesze
        engine.config['beacons'][0]['messages'] = False
        engine._start_beacon_links()
        self.assertEqual(engine.beacon_links, {})

    def test_beacon_with_foreign_call_refused(self):
        engine = self.engine()
        self.ready(engine)
        self.beacon(engine, passcode='')
        self.assertEqual(engine.beacon_links, {})
        with self.assertRaisesRegex(config.ConfigError, 'wpisz'):
            engine.send_beacon('SR9WX')
        self.beacon(engine, answer=b'unverified')
        self.other.accept()
        wait(lambda: engine.beacon_links['SR9WX'].refused())
        with self.assertRaisesRegex(config.ConfigError, 'nie przyjął'):
            engine.send_beacon('SR9WX')

    def test_unverified_only_receives(self):
        engine = self.engine(answer=b'unverified')
        wait(lambda: 'passcode' in engine.states['aprsis']['text'])
        self.assertFalse(engine.transmit('>x', ''))

    def both(self, **kw):
        engine = self.engine(radio=True, **kw)
        engine.links['radio'] = self.radio = Radio()
        return engine

    def test_radio_and_internet_together(self):
        engine = self.both()
        self.ready(engine)
        engine.chat_send('SP9XYZ', 'hej')
        with engine.lock:
            engine.chat.tick(time.time())
        self.assertEqual([f.tnc2() for f in self.radio.sent], ['SP3ABC-5>APZETR,WIDE2-1::SP9XYZ   :hej{1'])
        self.assertEqual(self.server.line(), b'SP3ABC-5>APZETR,TCPIP*::SP9XYZ   :hej{1')
        self.assertEqual(engine.store.messages('SP9XYZ')[0]['state'], 'przekazano')
        self.assertEqual(engine.send_beacon()['state'], 'przekazano')
        self.assertTrue(self.server.line().startswith(b'SP3ABC-5>APZETR,TCPIP*:='))
        self.assertEqual(len(self.radio.sent), 2)

    def test_ack_goes_both_ways_once(self):
        engine = self.both()
        self.ready(engine)
        self.server.conn.sendall(b'SP9XYZ>APRS,TCPIP*,qAC,T2::SP3ABC-5 :hej{7\r\n')
        self.assertEqual(self.server.line(), b'SP3ABC-5>APZETR,TCPIP*::SP9XYZ   :ack7')
        # ta sama depesza nadana w eter przez bramkę
        engine.on_frame('radio', Frame('SP9XYZ', 'APRS', ['WIDE1*'], b':SP3ABC-5 :hej{7'))
        self.assertEqual([f.info for f in self.radio.sent], [b':SP9XYZ   :ack7'])
        self.assertEqual(len(engine.store.messages('SP9XYZ')), 1)

    def test_foreign_frames_are_never_passed_on(self):
        engine = self.both()
        self.ready(engine)
        for info in (b'>x', b'=5224.00N/01655.00E-', b':SP9ABC   :hej{1', b':BLN1     :x', b'}SP3ABC-5>APRS,TCPIP*::SP9ABC   :hej{1', b'?APRS?'):
            engine.on_frame('radio', Frame('SP9XYZ', 'APRS', ['WIDE1*'], info))
            engine.on_frame('aprsis', Frame('SP9QQQ', 'APRS', ['TCPIP*', 'qAC', 'T2'], info))
        with engine.lock:
            engine.chat.tick(time.time())
        self.assertEqual(self.radio.sent, [])
        self.assertEqual(engine.transmit('>koniec', ''), ['radio', 'aprsis'])  # pierwsze, co dostał serwer
        self.assertEqual(self.server.line(), b'SP3ABC-5>APZETR,TCPIP*:>koniec')

    def test_one_way_down(self):
        engine = self.both()
        self.ready(engine)
        self.radio.up = False
        self.assertEqual(engine.transmit('>x', 'WIDE1-1'), ['aprsis'])
        self.radio.up, engine.links['aprsis'].verified = True, False
        self.assertEqual(engine.transmit('>y', 'WIDE1-1'), ['radio'])
        self.radio.up = False
        self.assertEqual(engine.transmit('>z', 'WIDE1-1'), [])

    def test_radio_without_accepted_passcode(self):
        engine = self.both(answer=b'unverified')
        wait(lambda: 'passcode' in engine.states['aprsis']['text'])
        engine.on_frame('aprsis', Frame('SP9XYZ', 'APRS', ['TCPIP*'], b':SP3ABC-5 :hej{7'))
        self.assertEqual(self.radio.sent, [])  # internet nie kluczuje radia
        self.assertEqual(engine.transmit('>x', ''), ['radio'])

    def test_general_query_both_ways(self):
        engine = self.both()
        self.ready(engine)
        engine.query('APRS')
        self.assertEqual(len(self.radio.sent), 1)
        self.assertEqual(self.server.line(), b'SP3ABC-5>APZETR,TCPIP*:?APRS?')

    def test_promien_do_20000_km(self):
        self.assertEqual(config.validate({'aprsis': {'radius': '20000'}})['aprsis']['radius'], 20000)
        with self.assertRaises(config.ConfigError):
            config.validate({'aprsis': {'radius': 20001}})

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
