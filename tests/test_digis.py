import time
import unittest

from eterion import config, core, digis
from eterion.ax25 import Frame
from eterion.digis import skills, used_hops
from eterion.store import Store
from tests.test_chat import FakeLink


class Skills(unittest.TestCase):
    def go(self, path, original=None):
        used, rest = used_hops(path.split(','))
        return [(n, s, p) for n, s, p in skills(used, rest, original and original.split(','))]

    def test_wnioski(self):
        for path, want in (
                ('SR9NSK,WIDE1*,WIDE2-1', [('SR9NSK', 'wide1', 2)]),
                ('SR9A,WIDE1,SR9B,WIDE2*', [('SR9A', 'wide1', 2), ('SR9B', 'widen', 2)]),
                ('SR9A*,WIDE3-2', [('SR9A', 'widen', 2)]),
                ('SR9A*,WIDE2-2', [('SR9A', 'wide1', 2)]),
                ('SR9A*,WIDE2-1', []),  # niejednoznaczne
                ('SR9A,SR9B*', [('SR9B', 'widen', 1)]),
                ('SR9A*', []), ('WIDE1-1,WIDE2-1', []), ('WIDE1*', []),
                ('SR9A,WIDE1*,qAR,SR9X', [('SR9A', 'wide1', 2)])):
            self.assertEqual(self.go(path), want, path)

    def test_znana_sciezka_poczatkowa(self):
        self.assertEqual(self.go('SR9A*,WIDE2-1', 'WIDE2-2'), [('SR9A', 'widen', 2)])
        self.assertEqual(self.go('SR9A*,WIDE2-1', 'WIDE1-1,WIDE2-1'), [('SR9A', 'wide1', 2)])
        self.assertEqual(self.go('SR9A*', 'SR9A'), [])

    def test_znaki(self):
        for good in ('SR9NSK', 'SP9DLM-1', 'HF9SP', 'SQ9ATK', '3Z9AB'):
            self.assertTrue(digis.CALL.match(good), good)
        for bad in ('WIDE1', 'WIDE2-1', 'TRACE7-7', 'SP2-1', 'TCPIP', 'RELAY'):
            self.assertFalse(digis.CALL.match(bad), bad)


class Paths(unittest.TestCase):
    def setUp(self):
        self.store = Store(':memory:')
        self.addCleanup(self.store.close)
        self.config = config.validate({'call': 'SQ9ATK', 'lat': 50.3, 'lon': 18.9, 'path': 'WIDE1-1', 'transmit': True,
                                       'beacons': [{'call': 'SQ9ATK', 'lat': 50.3, 'lon': 18.9, 'path': 'WIDE1-1', 'radio': True, 'net': True}]})
        self.engine = core.Engine(self.store, self.config)
        self.link = self.engine.links['radio'] = FakeLink()

    def hear(self, path, info='>x', src='SP9XYZ', source='radio'):
        self.engine.on_frame(source, Frame(src, 'APRS', path.split(',') if path else [], info.encode()))

    def test_podpowiedzi(self):
        self.engine.send_beacon()
        self.hear('SR9NSK*', self.link.out[0].info.decode(), 'SQ9ATK')
        self.hear('SR9NSK,WIDE1,SR9DUZ,WIDE2*')
        self.hear('SR9DUZ*', '!5020.00N/01900.00E#', 'SR9DUZ')
        self.hear('SR1DAL,WIDE1*,qAR,SR1X', source='aprsis')
        out = self.engine.paths()
        basic = dict((p['path'], p['digis']) for p in out['basic'])
        self.assertEqual(basic['WIDE1-1'], ['SR9NSK'])
        self.assertEqual(basic['WIDE2-1'], [])  # SR9DUZ nas nie potwierdził
        paths = [p['path'] for p in out['heard']]
        self.assertEqual(paths, ['SR9NSK', 'SR9NSK,SR9DUZ', 'SR9NSK,WIDE2-1'])
        self.assertEqual(out['digis']['SR9NSK']['us'], 1)
        for path in paths + list(basic):
            self.assertEqual(config.valid_path(path), path)
        again = digis.Digis(self.store)  # po ponownym uruchomieniu
        self.assertEqual((again.known, again.links), (self.engine.digis.known, self.engine.digis.links))

    def test_droga_do_rozmowcy(self):
        self.hear('SR9DUZ,WIDE1,SR9NSK*,WIDE2-1')
        self.assertEqual(self.engine.paths('SP9XYZ')['peer'], [])  # SR9NSK jeszcze nas nie słyszał
        self.engine.send_beacon()
        self.hear('SR9NSK*', self.link.out[0].info.decode(), 'SQ9ATK')
        self.assertEqual(self.engine.paths('SP9XYZ')['peer'][0]['path'], 'SR9NSK,SR9DUZ')
        self.hear('', '>bezposrednio')
        self.assertEqual(self.engine.paths('SP9XYZ')['peer'][0]['path'], '')
        self.assertEqual(self.engine.paths('SP1NIC')['peer'], [])

    def test_tylko_bezposredni_odbior(self):
        self.engine.send_beacon()
        self.hear('WIDE1*,SR9DUZ*', self.link.out[0].info.decode(), 'SQ9ATK')  # przed SR9DUZ ktoś nieznany
        self.assertEqual(self.engine.paths()['heard'], [])

    def test_nauka_ze_starej_bazy(self):
        self.store.add_frame({'ts': time.time(), 'name': 'SP9XYZ', 'sender': 'SP9XYZ', 'source': 'radio',
                              'raw': 'SP9XYZ>APRS,SR9NSK,WIDE1*:>zażółć'})
        for source, raw in (('nadane', 'SQ9ATK>APZETR,WIDE1-1:>moja'), ('radio', 'SQ9ATK>APZETR,SR9DUZ*:>moja')):
            self.store.add_frame({'ts': time.time(), 'name': 'SQ9ATK', 'sender': 'SQ9ATK', 'source': source, 'raw': raw})
        known = core.Engine(self.store, self.config).digis.known
        self.assertIn('SR9NSK', known)
        self.assertEqual((known['SR9DUZ']['us'], known['SR9DUZ']['wide1']), (1, 2))

    def test_biuletyn(self):
        e = self.engine
        for bad in (('?', 'x'), ('1', ''), ('1', 'x' * 68), ('TOODLUGI', 'x')):
            self.assertRaises(config.ConfigError, e.bulletin_send, *bad)
        self.assertRaises(config.ConfigError, e.bulletin_send, '1', 'x', None, 'zly')
        e.bulletin_send('1', 'Spotkanie w sobotę', 'sr9nsk', '30x4')
        now = time.time() + 1
        for minute in range(200):
            e.bulletins.tick(now + minute * 60)
        self.assertEqual([(f.info, f.path) for f in self.link.out], [(b':BLN1     :Spotkanie w sobote', ['SR9NSK'])] * 4)
        e.bulletin_send('1', 'drugi', '', '30x4')
        e.bulletins.tick(time.time() + 1)
        row = self.store.bulletins()[0]
        self.assertEqual((row['text'], row['left'], len(self.store.bulletins())), ('drugi', 3, 1))
        e.bulletin_stop(row['id'])
        self.link.up = False
        e.bulletin_send('2', 'stary')
        e.bulletins.tick(time.time() + 1)
        self.link.up = True
        e.bulletins.tick(time.time() + 7200)  # za późno, treść mogła się zestarzeć
        self.assertEqual((len(self.link.out), self.store.bulletins_due(1e12)), (5, []))
        e.config = dict(e.config, transmit=False)
        self.assertRaises(config.ConfigError, e.bulletin_send, '1', 'x')

    def test_drogi_biuletynu(self):
        e, net = self.engine, FakeLink()
        self.assertRaises(config.ConfigError, e.bulletin_send, '1', 'x', '', '0x1', [])
        self.assertRaises(config.ConfigError, e.bulletin_send, '1', 'x', '', '0x1', ['aprsis'])  # bez passcode
        net.verified = True
        e.links['aprsis'] = net
        now = time.time() + 1
        for ways, want in ((['radio'], (1, 0)), (['aprsis'], (0, 1)), (['radio', 'aprsis'], (1, 1)), (None, (1, 1))):
            del self.link.out[:], net.out[:]
            e.bulletin_send('1', 'x', '', '30x4', ways)
            e.bulletins.tick(now)
            self.assertEqual((len(self.link.out), len(net.out)), want, ways)
        del self.link.out[:], net.out[:]
        e.bulletin_send('1', 'do netu', '', '30x4', ['aprsis'])
        e.bulletin_send('2', 'w eter', '', '30x4', ['radio'])
        net.verified = False  # net padł: jego biuletyn czeka, a drugi idzie
        for _ in range(2):
            e.bulletins.tick(now)
        self.assertEqual((len(self.link.out), len(net.out)), (1, 0))
        net.verified = True
        e.bulletins.tick(now)
        e.bulletins.tick(now + 1801)  # powtórki tą samą drogą
        e.bulletins.tick(now + 1801)
        self.assertEqual((len(self.link.out), len(net.out)), (2, 2))

    def test_odbior_biuletynu(self):
        self.hear('WIDE1-1', ':BLN3KLUB :Zjazd')
        self.hear('WIDE1-1', ':BLN3KLUB :Zjazd odwołany')
        rows = self.store.bulletins()
        self.assertEqual([(r['sender'], r['slot'], r['text']) for r in rows], [('SP9XYZ', '3KLUB', 'Zjazd odwołany')])
        self.engine.bulletin_stop(rows[0]['id'])  # cudzego nie da się ruszyć
        self.assertEqual(self.store.bulletins(), rows)

    def test_ramki_biuletynu(self):
        self.hear('WIDE1-1', ':BLN3KLUB :Zjazd')
        self.hear('WIDE1-1', ':BLN3     :Zjazd')  # inny numer
        self.hear('WIDE1-1', ':BLN3KLUB :Zjazd odwołany')
        self.hear('SR9A*', ':BLN3KLUB :Zjazd odwołany')
        row = [r for r in self.store.bulletins() if r['slot'] == '3KLUB'][0]
        out = self.engine.bulletin_frames(str(row['id']))
        self.assertEqual([f['raw'].split(',')[1].split(':')[0] for f in out['frames']], ['SR9A*', 'WIDE1-1'])
        self.assertEqual((out['count'], out['first']), (2, out['frames'][-1]['ts']))
        self.engine.bulletin_send('1', 'nasz', '')
        self.engine.bulletins.tick(time.time() + 1)
        mine = [r for r in self.store.bulletins() if r['dir'] == 'out'][0]
        self.assertEqual([f['source'] for f in self.engine.bulletin_frames(mine['id'])['frames']], ['nadane'])
        for bad in ('999', 'x', ''):
            self.assertRaises(config.ConfigError, self.engine.bulletin_frames, bad)

    def test_nieprzeczytany_biuletyn(self):
        def unread():
            return [r['unread'] for r in self.store.bulletins()]
        receive, now = self.engine.bulletins.receive, time.time()
        receive('radio', 'SP1AAA', ':BLN1     :Zebranie', '', now)
        receive('radio', 'SP1AAA', ':BLN1     :Zebranie', '', now + 1)  # powtórka nie gasi licznika
        self.assertEqual(unread(), [1])
        self.engine.bulletins_read()
        self.assertEqual(unread(), [0])
        receive('radio', 'SP1AAA', ':BLN1     :Zebranie', '', now + 2)  # ani nie zapala go znowu
        self.assertEqual(unread(), [0])
        receive('radio', 'SP1AAA', ':BLN1     :Odwołane', '', now + 3)
        self.assertEqual(unread(), [1])


if __name__ == '__main__':
    unittest.main()
