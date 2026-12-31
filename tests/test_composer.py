import time
import unittest

from eterion import composer, config
from eterion.ax25 import Frame
from eterion.config import ConfigError
from eterion.core import Engine
from eterion.decode import decode
from eterion.store import Store

PLACE = {'lat': '52.5', 'lon': '21.25', 'symbol': '/-'}
NOW = 1767225600  # 01.01.2026 00:00 UTC


class Sent(object):
    verified = True

    def __init__(self):
        self.frames = []

    def send(self, frame):
        self.frames.append(frame)
        return True


class Compose(unittest.TestCase):
    def setUp(self):
        settings = config.validate(dict(config.DEFAULTS, call='SQ9ATK', lat=50.0, lon=20.0, transmit=True,
                                        aprsis=dict(config.DEFAULTS['aprsis'], enabled=True, passcode='1')))
        self.engine = Engine(Store(':memory:'), settings)
        self.composer = self.engine.composer
        self.link = Sent()
        self.engine.links['radio'] = self.link

    def seen(self, **data):
        src, info, path = self.composer.build(data, NOW)
        return info, decode(Frame(src, 'APZETR', [], info.encode('utf-8')))

    def test_position(self):
        info, seen = self.seen(kind='position', course='90', speed='18,52', altitude='100', comment='żółw|~', **PLACE)
        self.assertEqual(info, '!5230.00N/02115.00E-090/010zolw/-/A=000328')
        self.assertEqual((seen['kind'], seen['lat'], seen['lon']), ('pozycja', 52.5, 21.25))
        self.assertTrue(self.seen(kind='position', stamp=True, messaging=True, **PLACE)[0].startswith('@010000z5230'))

    def test_object_and_item(self):
        info, seen = self.seen(kind='object', name='ZLOT', **PLACE)
        self.assertEqual(info, ';ZLOT     *010000z5230.00N/02115.00E-')
        self.assertEqual((seen['kind'], seen['name'], seen['alive']), ('obiekt', 'ZLOT', True))
        info, seen = self.seen(kind='item', name='AED', alive=False, **PLACE)
        self.assertEqual((info[:5], seen['name'], seen['alive']), (')AED_', 'AED', False))

    def test_status_weather_telemetry(self):
        self.assertEqual(self.seen(kind='status', text='QRV')[1]['comment'], 'QRV')
        info, seen = self.seen(kind='weather', temperature='20', wind_direction='180', wind_speed='5', humidity='100',
                               pressure='1013.2', **PLACE)
        self.assertIn('_180/011g...t068h00b10132', info)
        self.assertEqual(seen['weather']['temperature'], 20.0)
        self.assertEqual(seen['weather']['pressure'], 1013.2)
        info, seen = self.seen(kind='telemetry', sequence='7', a1='1', a5='255', bits='10000000')
        self.assertEqual(info, 'T#007,001,000,000,000,255,10000000')
        self.assertEqual(seen['kind'], 'telemetria')
        info, seen = self.seen(kind='definition', definition='PARM', text='Napiecie,Temp')
        self.assertEqual((info, seen['to']), (':SQ9ATK   :PARM.Napiecie,Temp', 'SQ9ATK'))

    def test_capabilities_and_query(self):
        self.assertEqual(self.seen(kind='capabilities', text='IGATE, MSG_CNT=0')[0], '<IGATE,MSG_CNT=0')
        self.assertEqual(self.seen(kind='query', code='APRS')[0], '?APRS?')
        self.assertEqual(self.seen(kind='query', code='APRSP', to='sp3abc')[0], ':SP3ABC   :?APRSP')

    def test_rare_types_received(self):
        seen = decode(Frame('SP1AA', 'APZETR', [], b'[JO90AA]test'))
        self.assertEqual((seen['kind'], seen['lat'], seen['lon'], seen['comment']), ('pozycja', 50.020833, 18.041667, 'test'))
        self.assertEqual(decode(Frame('SP1AA', 'APZETR', [], b'<IGATE'))['comment'], 'IGATE')

    def test_bad_fields(self):
        for data in (dict(kind='position'), dict(PLACE, kind='position', lat='91'), dict(PLACE, kind='position', course='1'),
                     dict(PLACE, kind='position', comment='x' * 44), dict(PLACE, kind='item', name='AB'),
                     dict(PLACE, kind='weather'), dict(kind='status', text=''), dict(kind='query', code='APRSP'),
                     dict(kind='status', text='x', src='SP1XXX'), dict(kind='status', text='x', path='A B'),
                     dict(kind='telemetry', sequence='nan'), dict(kind='message')):
            self.assertRaises(ConfigError, self.composer.build, data, NOW)

    def test_send_and_history(self):
        data = {'kind': 'status', 'text': 'QRV', 'radio': True, 'path': 'WIDE1-1'}
        out = self.composer.action(dict(data, action='send'))
        self.assertEqual((self.link.frames[0].info, self.link.frames[0].path), (b'>QRV', ['WIDE1-1']))
        self.assertEqual(len(out['rows']), 1)
        self.assertRaises(ConfigError, self.composer.send, data)  # powtórka za wcześnie
        out = self.composer.action(dict(data, action='save', id=out['id'], text='QRT'))
        self.assertEqual((len(out['rows']), out['rows'][0]['fields']['text']), (1, 'QRT'))
        self.assertTrue(out['rows'][0]['sent'])
        self.assertEqual(self.composer.action({'action': 'delete', 'id': out['id']})['rows'], [])

    def test_own_weather(self):
        data = dict(PLACE, kind='weather', temperature='10', radio=True)
        self.composer.send(data)
        self.assertEqual(self.engine.stations['SQ9ATK']['weather']['temperature'], 10.0)
        self.assertNotIn('direct', self.engine.stations['SQ9ATK'])
        self.assertIn('weather', self.engine.store.frames(1, 'SQ9ATK')[0])

    def test_no_way(self):
        data = {'kind': 'status', 'text': 'QRV'}
        self.assertRaises(ConfigError, self.composer.send, data)
        self.assertRaises(ConfigError, self.composer.send, dict(data, net=True))
        self.engine.config['transmit'] = False
        self.assertRaises(ConfigError, self.composer.send, dict(data, radio=True))
        self.assertEqual(self.link.frames, [])


if __name__ == '__main__':
    unittest.main()
