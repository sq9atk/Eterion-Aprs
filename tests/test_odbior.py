"""Dekodery i poziom audio z logu Direwolfa. Linie mają taki układ, jaki pisze Direwolf 1.2 i 1.6."""
import os
import tempfile
import unittest

from eterion import config, core
from eterion.ax25 import Frame
from eterion.odbior import Reception
from eterion.store import Store

COLOR = '\x1b[0;32m\x1b[48;2;255;255;255m'


def entry(raw, decoders='_|||||:__', level='58(29/18)', heard='Digipeater WIDE2 (probably SP9DLM)', color=COLOR):
    return '{0}\n{1} audio level = {2}   [NONE]   {3}\n{0}[0.3] {4}\n{0}Position, House\n'.format(color, heard, level, decoders, raw)


class LogTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, 'direwolf.log')

    def write(self, text, mode='a'):
        with open(self.path, mode, encoding='utf-8') as f:
            f.write(text)


class ReceptionTest(LogTest):
    def test_frame(self):
        r = Reception(self.path)  # pliku jeszcze nie ma
        self.write(entry('SP1AA>APRS,WIDE2*:>jest <0x0d>'))
        self.assertEqual(r.of('SP1AA>APRS,WIDE2*:>jest \r'), {'audio': '58(29/18)', 'decoders': '_|||||:__'})
        self.assertEqual(r.of('SP1AA>APRS,WIDE2*:>jest \r'), {})  # wpis jest już zużyty

    def test_other_formats(self):
        r = Reception(self.path)
        self.write('SP1AA audio level = 52(13/8)    ___|||:__\n[0.4 12:30:01] SP1AA>APRS:>a\n'
                   'SP1AA audio level = 40(+10/-9)   [NONE]   \n[0] SP1AA>APRS:>b\n')
        self.assertEqual(r.of('SP1AA>APRS:>a'), {'audio': '52(13/8)', 'decoders': '___|||:__'})
        self.assertEqual(r.of('SP1AA>APRS:>b'), {'audio': '40(+10/-9)'})

    def test_warning_before_frame(self):
        r = Reception(self.path)
        self.write('SP1AA audio level = 128(16/18)   [NONE]   __|______\n'
                   'Audio input level is too high.  Reduce so most stations are around 50.\n[0.2] SP1AA>APRS:>a\n')
        self.assertEqual(r.of('SP1AA>APRS:>a'), {'audio': '128(16/18)', 'decoders': '__|______'})

    def test_old_entries_do_not_count(self):
        self.write(entry('SP1AA>APRS:>a'))
        self.assertEqual(Reception(self.path).of('SP1AA>APRS:>a'), {})

    def test_own_frame_and_device_report_do_not_count(self):
        r = Reception(self.path)
        self.write('SP1AA audio level = 52(13/8)   [NONE]   ___||||__\n[0L] SP1AA>APRS:>a\n[0.3] SP1AA>APRS:>a\n'
                   'ADEVICE0: Sample rate approx. 44.1 k, 0 errors, receive audio level CH0 52\n[0.3] SP1AA>APRS:>a\n')
        self.assertEqual(r.of('SP1AA>APRS:>a'), {})

    def test_two_the_same_are_not_guessed(self):
        r = Reception(self.path)
        self.write(entry('SP1AA>APRS:>a', '|||||||||') + entry('SP1AA>APRS:>a', '________|'))
        self.assertEqual(r.of('SP1AA>APRS:>a'), {})

    def test_line_written_in_two_parts(self):
        r = Reception(self.path)
        text = entry('SP1AA>APRS:>a')
        cut = text.index('[0.3]') + 9
        self.write(text[:cut])
        self.assertEqual(r.of('SP2BB>APRS:>x'), {})
        self.write(text[cut:])
        self.assertEqual(r.of('SP1AA>APRS:>a')['decoders'], '_|||||:__')

    def test_log_emptied(self):
        self.write('x\n' * 500)
        r = Reception(self.path)
        self.write(entry('SP1AA>APRS:>a'), 'w')
        self.assertEqual(r.of('SP1AA>APRS:>a')['decoders'], '_|||||:__')


class EngineTest(LogTest):
    def engine(self, host='127.0.0.1'):
        class Direwolf(object):
            log = self.path
        engine = core.Engine(Store(':memory:'), config.validate({'direwolf': {'host': host}}), direwolf=Direwolf())
        self.addCleanup(engine.store.close)
        self.write(entry('SP1AA>APRS:>a'))
        return engine

    def test_only_radio(self):
        engine = self.engine()
        engine.on_frame('aprsis', Frame('SP1AA', 'APRS', [], b'>a'))
        engine.on_frame('radio', Frame('SP1AA', 'APRS', [], b'>a'))
        radio, net = engine.store.frames(2)
        self.assertEqual((radio['audio'], radio['decoders']), ('58(29/18)', '_|||||:__'))
        self.assertNotIn('audio', net)

    def test_direwolf_elsewhere(self):
        engine = self.engine('192.168.1.5')
        engine.on_frame('radio', Frame('SP1AA', 'APRS', [], b'>a'))
        self.assertNotIn('audio', engine.store.frames(1)[0])


if __name__ == '__main__':
    unittest.main()
