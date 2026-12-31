import struct
import unittest

from eterion.ax25 import Frame, FrameError, decode_ax25, parse_tnc2
from eterion.decode import decode
from eterion.links import AgwLink, AprsIsLink, KissLink, LinkError


def address(call, ssid=0, used=False, last=False):
    return bytes(ord(c) << 1 for c in call.ljust(6)) + bytes([0x60 | ssid << 1 | (0x80 if used else 0) | last])


RAW = (address('APRS') + address('SP3ABC', 9) + address('SP3YDE', 1, used=True) + address('WIDE2', 1, last=True) +
       b'\x03\xf0!5224.50N/01655.40E>\xc0\xdb')


class Ax25(unittest.TestCase):
    def test_ramka(self):
        f = decode_ax25(RAW)
        self.assertEqual((f.src, f.dst, f.path), ('SP3ABC-9', 'APRS', ['SP3YDE-1*', 'WIDE2-1']))
        self.assertEqual(f.info, b'!5224.50N/01655.40E>\xc0\xdb')

    def test_ssid_zero(self):
        frame = parse_tnc2(b'SQ9ATK-0>APZETR,SP9DLM-0*,qAS,SP9JZ-10:>x')
        self.assertEqual(frame.tnc2(), 'SQ9ATK>APZETR,SP9DLM*,qAS,SP9JZ-10:>x')

    def test_smieci(self):
        for data in (b'', b'abc', RAW[:20], RAW[:28], b'\xff' * 60, RAW.replace(b'\x03\xf0', b'\x00\xf0')):
            self.assertRaises(FrameError, decode_ax25, data)
        for line in (b'', b'abc', b'A>B', b'A>B:', b'>B:x', b'A\xff>B:x'):
            self.assertRaises(FrameError, parse_tnc2, line)


class Links(unittest.TestCase):
    def link(self, kind, *args):
        self.got = []
        link = kind('h', 1, lambda s, f: self.got.append((s, f.src)), None, *args)
        link.buffer = bytearray()
        link.escaped = False
        return link

    def test_kiss_po_bajcie(self):
        link = self.link(KissLink)
        body = RAW.replace(b'\xdb', b'\xdb\xdd').replace(b'\xc0', b'\xdb\xdc')
        for b in b'\xc0\xc0\x00' + body + b'\xc0\x10' + body + b'\xc0\x01\x05\xc0':
            link.feed(bytes([b]))
        self.assertEqual(self.got, [('radio', 'SP3ABC-9')] * 2)

    def test_agw_po_bajcie(self):
        link = self.link(AgwLink)
        data = b''.join(struct.pack('<B3xcxBx10s10sI4x', 0, kind, 0, b'', b'', len(body)) + body
                        for kind, body in ((b'R', b'12345678'), (b'K', b'\x00' + RAW), (b'K', b'')))
        for b in data:
            link.feed(bytes([b]))
        self.assertEqual(self.got, [('radio', 'SP3ABC-9')])

    def test_agw_zly_port(self):
        self.assertRaises(LinkError, self.link(AgwLink).feed, b'HTTP/1.1 400 Bad Request\r\nServer: nginx/1.0\r\n')

    def test_aprsis(self):
        link = self.link(AprsIsLink, 'SP3ABC', 52.4, 16.9, 50)
        self.assertEqual(link.login.split(' vers')[0], 'user SP3ABC pass -1')
        self.assertTrue(link.login.endswith(' filter r/52.400/16.900/50\r\n'))
        link.feed(b'# aprsc\r\nSP3XYZ>APRS,TCPIP*,qAC,T2')
        link.feed(b'POLAND:>test\r\nzly wiersz\r\n')
        self.assertEqual(self.got, [('aprsis', 'SP3XYZ')])


class Decode(unittest.TestCase):
    def go(self, info, dst='APRS'):
        return decode(Frame('SP3ABC', dst, [], info if isinstance(info, bytes) else info.encode('utf-8')))

    def test_pozycje(self):
        for info, dst in (('!5224.50N/01655.40E>', 'APRS'), ('@092345z5224.50N/01655.40E>', 'APRS'),
                          (')ITEM!5224.50N/01655.40E>', 'APRS'), (';OBIEKT   *092345z5224.50N/01655.40E>', 'APRS'),
                          ('$GPRMC,063909,A,5224.5000,N,01655.4000,E,43.022,89.3,291099,13.6,E', 'APRS'),
                          ('}SP3DEF>APRS,TCPIP,SP3ABC*:!5224.50N/01655.40E>', 'APRS')):
            d = self.go(info, dst)
            self.assertAlmostEqual(d['lat'], 52.40833, 4, info)
            self.assertAlmostEqual(d['lon'], 16.92333, 4, info)

    def test_mic_e(self):
        d = self.go(b'`c(H\x1c\x1eZ>/"4;}', 'T2SU4U')
        self.assertEqual((d['kind'], round(d['lat'], 3), d['symbol']), ('pozycja', 42.591, '/>'))

    def test_nazwy(self):
        self.assertEqual(self.go('}SP3DEF>APRS,TCPIP,SP3ABC*:>x')['name'], 'SP3DEF')
        self.assertEqual(self.go('}SP3DEF>APRS,TCPIP,SP3ABC*:>x')['gate'], 'SP3ABC')
        self.assertIs(self.go(')ITEM_5224.50N/01655.40E>')['alive'], False)
        self.assertEqual(self.go(';OBIEKT   *092345z5224.50N/01655.40E>')['name'], 'OBIEKT')

    def test_wiadomosc(self):
        d = self.go(':SP3XYZ-7 :Zażółć{12')
        self.assertEqual((d['kind'], d['to'], d['text']), ('wiadomosc', 'SP3XYZ-7', 'Zażółć'))

    def test_pogoda(self):
        d = self.go('@251145z5226.90N/01658.10E_220/004g005t041r000p000P000h85b10130')
        w = d['weather']
        self.assertEqual((w['wind_direction'], w['wind_speed'], w['temperature'], w['pressure']), (220, 1.8, 5, 1013))
        self.assertNotIn('speed', d)

    def test_dziwne_dane_nie_przerywaja(self):
        starts = [b'!', b'@', b'=', b'/', b';', b')', b':', b'>', b'T#', b'$GPRMC,', b'`', b"'", b'}', b'?', b'_', b'<']
        for start in starts:
            for rest in (b'', b'\x00', b'\xff\xfe', b'9' * 40, b'5224.50N/01655.40E>', b'9999.99N/99999.99E>',
                         b'}A>B:}A>B:}', b':' * 30, b'{' * 30, b'\n' * 12):
                self.assertIn('kind', self.go(start + rest))
        self.assertNotIn('lat', self.go('!0000.00N/00000.00E>'))
