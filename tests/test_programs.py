import unittest

from aprs_panel.ax25 import parse_tnc2
from aprs_panel.decode import decode
from aprs_panel.programs import program


def app(line):
    return decode(parse_tnc2(line)).get('app')


class Programs(unittest.TestCase):
    def test_tocall(self):
        self.assertEqual(program('APDR16', '=...'), 'APRSdroid (aplikacja mobilna)')
        self.assertIn('DireWolf', program('APDW17', '!'))

    def test_exact_entry_wins_over_wildcard(self):
        self.assertNotEqual(program('APDW17', '!'), program('APD123', '!'))

    def test_unknown(self):
        for dst in ('APZ999', 'APRS', 'BEACON', 'ID'):
            self.assertIsNone(program(dst, '!'), dst)

    def test_own(self):
        self.assertEqual(program('APZPNL', '!'), 'Eterion-ATK')

    def test_mice_new(self):
        self.assertEqual(app(b'SP9ABC>UQ0U5P:`1]Sl \x1c>/`"48}_ '), 'Yaesu VX-8 (radio ręczne)')
        self.assertEqual(app(b'SP9ABC>UQ0U5P:`1]Sl \x1c>/`"48}_%\r'), 'Yaesu FTM-400DR (radio przewoźne)')

    def test_mice_kenwood(self):
        self.assertIn('TH-D74', app(b'SP9ABC>UQ0U5P:`1]Sl \x1c>/>test^'))
        self.assertIn('TH-D7 ', app(b'SP9ABC>UQ0U5P:`1]Sl \x1c>/>test'))
        self.assertIn('TM-D710', app(b'SP9ABC>UQ0U5P:`1]Sl \x1c>/]test='))

    def test_mice_without_mark(self):
        self.assertIsNone(app(b'SP9ABC>APDR16:`1]Sl \x1c>/'))

    def test_third_party_uses_inner_address(self):
        self.assertIn('APRSdroid', app(b'SR9X>APDW17:}SP9ABC>APDR16,TCPIP,SR9X*:=5000.00N/01900.00E>'))


if __name__ == '__main__':
    unittest.main()
