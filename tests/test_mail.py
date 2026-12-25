import http.server
import threading
import time
import unittest
import urllib.parse

from aprs_panel import config, core, mail
from aprs_panel.ax25 import Frame
from aprs_panel.store import Store


class MailServer(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length'])).decode()
        self.server.got.append(dict(urllib.parse.parse_qsl(body)))
        self.send_response(self.server.code)
        self.send_header('Location', '/inny')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def log_message(self, *args):
        pass


class MailTest(unittest.TestCase):
    def setUp(self):
        self.server = http.server.HTTPServer(('127.0.0.1', 0), MailServer)
        self.server.got, self.server.code = [], 200
        threading.Thread(target=self.server.serve_forever, args=(.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.raw = {'call': 'SQ9ABC', 'mail': {
            'enabled': True, 'url': 'http://127.0.0.1:{}/x'.format(self.server.server_address[1])}}
        self.engine = core.Engine(Store(':memory:'), config.validate(self.raw))
        self.mail = self.engine.mail
        self.now = time.time()

    def hear(self, info, src='SP3XYZ', source='radio'):
        self.engine.on_frame(source, Frame(src, 'APRS', ['WIDE1-1'], info.encode()))

    def texts(self):
        return [g['line2'].rpartition(':')[2] for g in self.server.got]

    def flush(self, now=None):
        for _ in range(10):
            self.mail.step(now or self.now + 5)

    def test_co_wysyla(self):
        self.hear(':SQ9ABC   :Zażółć & 1+1=2{7')
        self.hear(':SQ9ABC   :Zażółć & 1+1=2{7')
        self.hear(':SQ9ABC   :Zażółć & 1+1=2{7', source='aprsis')
        self.hear(':SQ9ABC   :ack3')
        self.hear(':SQ9ABC   :rej3')
        self.hear(':SQ9ABCD  :obcy')
        self.hear(':SP1AAA   :obcy')
        self.hear(':SQ9ABC-7 :na inny SSID')
        self.hear('}SP5QQQ>APRS,TCPIP,SP3XYZ*::SQ9ABC   :przez bramkę{1')
        self.flush()
        self.assertEqual(self.texts(), ['Zażółć & 1+1=2{7', 'na inny SSID', 'przez bramkę{1'])
        first = self.server.got[0]
        self.assertEqual(first['line2'], 'SP3XYZ>APRS,WIDE1-1::SQ9ABC   :Zażółć & 1+1=2{7')
        self.assertRegex(first['line1'], r'^# \d{10}  \w{3} \w{3} \d\d \d\d:\d\d:\d\d \S+ \d{4}$')
        self.assertTrue(self.server.got[2]['line2'].startswith('SP3XYZ>APRS,WIDE1-1:}SP5QQQ>'))
        self.assertEqual(self.engine.states['mail']['state'], 'polaczono')

    def test_ponawia_po_bledzie(self):
        self.server.code = 500
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.assertEqual(len(self.server.got), 1)
        self.assertEqual(self.engine.states['mail'], {
            'state': 'blad', 'text': 'Serwer odpowiedział błędem 500. Czeka: 1'})
        self.server.code = 200
        self.flush(self.now + 60)
        self.flush(self.now + 9999)
        self.assertEqual(self.texts(), ['raz', 'raz'])
        self.assertEqual(self.engine.states['mail']['state'], 'polaczono')

    def test_poddaje_sie_po_trzech_dniach(self):
        self.server.code = 500
        self.hear(':SQ9ABC   :raz')
        for hour in range(100):
            self.flush(self.now + 5 + hour * 3600)
        self.assertLess(len(self.server.got), 80)
        self.assertEqual(self.engine.store.mail_waiting(), 0)

    def test_przekierowanie_bez_powtorek(self):
        self.server.code = 302
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.flush(self.now + 9999)
        self.assertEqual(len(self.server.got), 1)
        self.assertEqual(self.engine.states['mail']['state'], 'blad')

    def test_brak_serwera(self):
        with self.assertRaises(config.ConfigError):
            config.validate({'call': 'SQ9ABC', 'mail': {'enabled': True}})
        with self.assertRaises(config.ConfigError):
            config.validate({'mail': {'url': 'file:///etc/passwd'}})
        self.engine.set_config(dict(self.raw, mail={'enabled': True, 'url': 'http://127.0.0.1:1/'}))
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.assertEqual(self.engine.store.mail_waiting(), 1)
        self.assertIn('Brak połączenia', self.engine.states['mail']['text'])

    def test_wylaczone_nic_nie_wysyla(self):
        self.engine.set_config(dict(self.raw, mail={'enabled': False}))
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.assertEqual((self.server.got, self.engine.store.mail_waiting()), ([], 0))
        with self.assertRaises(config.ConfigError):
            self.engine.mail_test()

    def test_watek(self):
        self.mail.start()
        self.engine.mail_test()
        end = time.time() + 5
        while time.time() < end and self.engine.states['mail']['text'][:8] != 'Ostatni ':
            time.sleep(.01)
        self.mail.stop()
        self.engine.store.close()
        self.assertEqual(self.texts(), ['Wiadomosc probna z aprs-panel'])
        self.assertFalse(self.mail.thread.is_alive())


if __name__ == '__main__':
    unittest.main()
