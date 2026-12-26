import base64
import email
import email.header
import os
import socketserver
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
import unittest.mock

from eterion import config, core
from eterion.ax25 import Frame
from eterion.store import Store


class MailHandler(socketserver.StreamRequestHandler):
    """Fałszywy serwer SMTP: tyle, ile używa smtplib."""

    def say(self, line):
        self.wfile.write((line + '\r\n').encode())

    def read(self):
        return self.rfile.readline().decode().rstrip('\r\n')

    def secure(self):
        self.connection = self.server.tls.wrap_socket(self.connection, server_side=True)
        self.rfile, self.wfile = self.connection.makefile('rb'), self.connection.makefile('wb', 0)

    def handle(self):
        server, secured = self.server, False
        if server.implicit:
            self.secure()
            secured = True
        self.say('220 proba')
        while True:
            line = self.read()
            command = line[:4].upper()
            if command == 'EHLO':
                offer = ['250-proba']
                if server.starttls and not secured:
                    offer.append('250-STARTTLS')
                self.say('\r\n'.join(offer + ['250 AUTH ' + server.auth]))
            elif command == 'STAR':
                self.say('220 ok')
                self.secure()
                secured = True
            elif command == 'AUTH':
                words = line.split()
                if words[1] == 'PLAIN':
                    _, user, password = base64.b64decode(words[2]).decode().split('\0')
                else:
                    if len(words) < 3:
                        self.say('334 VXNlcm5hbWU6')
                        words.append(self.read())
                    self.say('334 UGFzc3dvcmQ6')
                    user, password = (base64.b64decode(x).decode() for x in (words[2], self.read()))
                server.logins.append((user, password, secured))
                self.say('235 ok' if password == server.password else '535 zle')
            elif command == 'DATA':
                self.say('354 dawaj')
                lines = []
                for part in iter(self.read, '.'):
                    lines.append(part)
                if server.code == 250:
                    server.got.append(email.message_from_string('\n'.join(lines)))
                else:
                    server.failed += 1
                self.say('{} odpowiedz'.format(server.code))
            elif command == 'QUIT' or not line:
                if line:
                    self.say('221 pa')
                return
            else:
                self.say('250 ok')


class FakeSmtp(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True

    def handle_error(self, *args):
        pass  # zerwane przez klienta połączenie to część testów


def text(message):
    return message.get_payload(decode=True).decode('utf-8')


class MailTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeSmtp(('127.0.0.1', 0), MailHandler)
        s = self.server
        s.got, s.logins, s.failed, s.code = [], [], 0, 250
        s.implicit, s.starttls, s.tls, s.auth, s.password = False, False, None, 'PLAIN', 'ta jne@'
        threading.Thread(target=s.serve_forever, args=(.01,), daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.smtp = {'enabled': True, 'host': '127.0.0.1', 'port': s.server_address[1], 'encryption': 'none',
                     'user': 'ja@example.pl', 'password': 'ta jne@', 'to': 'cel@example.pl'}
        self.raw = {'call': 'SQ9ABC', 'smtp': self.smtp}
        self.engine = core.Engine(Store(':memory:'), config.validate(self.raw))
        self.mail = self.engine.mail
        self.now = time.time()

    def set(self, **smtp):
        self.engine.set_config(dict(self.raw, smtp=dict(self.smtp, **smtp)))

    def hear(self, info, src='SP3XYZ', source='radio'):
        self.engine.on_frame(source, Frame(src, 'APRS', ['WIDE1-1'], info.encode()))

    def texts(self):
        return [text(m).split('\n')[0] for m in self.server.got]

    def flush(self, now=None):
        for _ in range(10):
            self.mail.step(now or self.now + 5)

    def state(self):
        return self.engine.states['mail']

    def test_co_wysyla(self):
        self.hear(':SQ9ABC   :Zażółć & 1+1=2{7')
        self.hear(':SQ9ABC   :Zażółć & 1+1=2{7')
        self.hear(':SQ9ABC   :Zażółć & 1+1=2{7', source='aprsis')
        self.hear(':SQ9ABC   :ack3')
        self.hear(':SQ9ABCD  :obcy')
        self.hear(':SP1AAA   :obcy')
        self.hear(':SQ9ABC-7 :na inny SSID')
        self.hear('}SP5QQQ>APRS,TCPIP,SP3XYZ*::SQ9ABC   :przez bramkę{1')
        self.flush()
        self.assertEqual(self.texts(), ['Zażółć & 1+1=2', 'na inny SSID', 'przez bramkę'])
        first = self.server.got[0]
        self.assertEqual((first['From'], first['To']), ('ja@example.pl', 'cel@example.pl'))
        self.assertEqual(str(email.header.make_header(email.header.decode_header(first['Subject']))),
                         'APRS: depesza od SP3XYZ')
        self.assertIn('SP3XYZ>APRS,WIDE1-1::SQ9ABC   :Zażółć & 1+1=2{7', text(first))
        self.assertRegex(text(first), r'\n# \d{10}  \w{3} \w{3} \d\d \d\d:\d\d:\d\d \S+ \d{4}\n')
        self.assertEqual(self.server.logins[0], ('ja@example.pl', 'ta jne@', False))
        self.assertEqual(self.state()['state'], 'polaczono')

    def test_obrazek_w_zalaczniku(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.engine = core.Engine(Store(os.path.join(folder.name, 'historia.db')), config.validate(self.raw))
        self.addCleanup(self.engine.store.close)
        self.mail = self.engine.mail
        for _ in range(2):  # dwa takie same to dwa maile
            self.engine.chat.images.send('SQ9ABC', 32, 32, bytes(bytearray(128)), 'b')
        self.flush(time.time() + 5)
        self.assertEqual(len(self.server.got), 2)
        first = self.server.got[0]
        words, picture = first.get_payload()
        self.assertEqual(str(email.header.make_header(email.header.decode_header(first['Subject']))),
                         'APRS: obrazek od SQ9ABC')
        self.assertIn('Obrazek 32x32', text(words))
        self.assertTrue(picture.get_filename().endswith('_SQ9ABC.png'))
        self.assertTrue(picture.get_payload(decode=True).startswith(b'\x89PNG'))

    def test_logowanie_login(self):
        self.server.auth = 'LOGIN'
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.assertEqual((self.texts(), self.server.logins), (['raz'], [('ja@example.pl', 'ta jne@', False)]))

    def test_bez_logowania(self):
        self.set(user='', password='', **{'from': 'radio@example.pl'})
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.assertEqual((self.texts(), self.server.logins), (['raz'], []))

    def test_zle_haslo(self):
        self.server.password = 'inne'
        self.hear(':SQ9ABC   :raz')
        self.hear(':SQ9ABC   :dwa')
        self.assertEqual(self.mail.step(self.now + 5), 30)
        self.assertEqual(self.state(), {'state': 'blad', 'text': 'Serwer odrzucił login lub hasło (535). Czeka: 2'})

    def test_ponawia_po_bledzie(self):
        self.server.code = 451
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.assertEqual((self.server.failed, self.state()['text']), (1, 'Serwer odpowiedział błędem 451. Czeka: 1'))
        self.server.code = 250
        self.flush(self.now + 60)
        self.flush(self.now + 9999)
        self.assertEqual(self.texts(), ['raz'])
        self.assertEqual(self.state()['state'], 'polaczono')

    def test_poddaje_sie_po_trzech_dniach(self):
        self.server.code = 451
        self.hear(':SQ9ABC   :raz')
        for hour in range(100):
            self.flush(self.now + 5 + hour * 3600)
        self.assertLess(self.server.failed, 80)
        self.assertEqual(self.engine.store.mail_waiting(), 0)

    def test_brak_serwera(self):
        self.set(port=1)
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.assertEqual(self.engine.store.mail_waiting(), 1)
        self.assertIn('Brak połączenia', self.state()['text'])

    def test_bez_starttls_nie_wysyla_hasla(self):
        self.set(encryption='starttls')
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.assertEqual((self.server.got, self.server.logins), ([], []))
        self.assertIn('STARTTLS', self.state()['text'])

    def certificate(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        cert, key = os.path.join(folder.name, 'c.pem'), os.path.join(folder.name, 'k.pem')
        try:
            subprocess.check_call(
                ['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=localhost',
                 '-keyout', key, '-out', cert], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('brak programu openssl')
        tls = ssl.SSLContext(ssl.PROTOCOL_SSLv23)
        tls.load_cert_chain(cert, key)
        self.server.tls = tls
        return cert

    def encrypted(self, encryption):
        cert = self.certificate()
        self.server.implicit, self.server.starttls = encryption == 'ssl', encryption == 'starttls'
        self.set(host='localhost', encryption=encryption)
        self.hear(':SQ9ABC   :raz')
        self.flush()  # obcy certyfikat: odmowa przed podaniem hasła
        self.assertEqual((self.server.got, self.server.logins), ([], []))
        self.assertIn('Błąd szyfrowania', self.state()['text'])
        trusted = ssl.create_default_context(cafile=cert)
        with unittest.mock.patch('ssl.create_default_context', return_value=trusted):
            self.flush(self.now + 9999)
        self.assertEqual((self.texts(), self.server.logins), (['raz'], [('ja@example.pl', 'ta jne@', True)]))

    def test_starttls(self):
        self.encrypted('starttls')

    def test_ssl(self):
        self.encrypted('ssl')

    def test_ustawienia(self):
        for bad in ({'enabled': True}, {'to': 'a@b\r\nBcc: x@y'}, {'from': 'bez małpy'}, {'encryption': 'tls'},
                    {'host': 'zły host'}):
            with self.assertRaises(config.ConfigError, msg=bad):
                config.validate({'call': 'SQ9ABC', 'smtp': bad})
        with self.assertRaises(config.ConfigError):
            config.validate({'call': 'SQ9ABC', 'smtp': dict(self.smtp, password='zażółć')})
        # stare ustawienia z adresem WWW nie mogą wyzerować reszty
        old = config.validate({'call': 'SQ9ABC', 'mail': {'enabled': True, 'url': 'https://x.pl/'}})
        self.assertEqual((old['call'], old['smtp']['enabled']), ('SQ9ABC', False))

    def test_haslo_nie_wraca_na_strone(self):
        out = self.engine.set_config(self.raw)
        self.assertEqual((out['smtp']['password'], out['smtp']['password_set']), ('', True))
        self.assertEqual(self.engine.snapshot()['config']['smtp']['password'], '')
        self.set(password='')  # puste pole: bez zmian
        self.assertEqual(self.engine.config['smtp']['password'], 'ta jne@')
        with self.assertRaises(config.ConfigError):  # inny serwer nie dostanie starego hasła
            self.set(password='', host='zly.example.com')
        self.set(user='', password='', **{'from': 'a@b.pl'})
        self.assertEqual(self.engine.config['smtp']['password'], '')

    def test_plik_tylko_dla_wlasciciela(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'config.json')
            config.save(path, self.engine.config)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual(config.load(path)['smtp']['password'], 'ta jne@')

    def test_dsn(self):
        def read(dsn):
            d = config.parse_dsn(dsn)
            return d['host'], d['port'], d['encryption'], d['user'], d['password']
        self.assertEqual(read('smtp://ja%40x.pl:a%23b%3A@smtp.x.pl:587'),
                         ('smtp.x.pl', 587, 'starttls', 'ja@x.pl', 'a#b:'))
        self.assertEqual(read('smtps://u:p@smtp.x.pl'), ('smtp.x.pl', 465, 'ssl', 'u', 'p'))
        self.assertEqual(read('"smtp://u:p@smtp.x.pl:465"'), ('smtp.x.pl', 465, 'ssl', 'u', 'p'))
        self.assertEqual(read('smtp://smtp.x.pl:587?encryption=tls&username=u&password=p'),
                         ('smtp.x.pl', 587, 'starttls', 'u', 'p'))
        for bad in ('sendmail://default', 'smtp://u:tajne#1@smtp.x.pl', 'smtp://u:tajne@smtp.x.pl:abc', 'smtp://'):
            with self.assertRaises(config.ConfigError) as caught:
                config.parse_dsn(bad)
            self.assertNotIn('tajne', str(caught.exception))
        self.set(dsn='smtp://kto%40x.pl:haslo@smtp.x.pl:587', password='', user='', host='')
        smtp = self.engine.config['smtp']
        self.assertEqual((smtp['host'], smtp['user'], smtp['password'], smtp['from'], 'dsn' in smtp),
                         ('smtp.x.pl', 'kto@x.pl', 'haslo', 'kto@x.pl', False))

    def test_wylaczone_nic_nie_wysyla(self):
        self.set(enabled=False)
        self.hear(':SQ9ABC   :raz')
        self.flush()
        self.assertEqual((self.server.got, self.engine.store.mail_waiting()), ([], 0))
        with self.assertRaises(config.ConfigError):
            self.engine.mail_test()

    def test_watek(self):
        self.mail.start()
        self.engine.mail_test()
        end = time.time() + 5
        while time.time() < end and self.state()['text'][:8] != 'Ostatni ':
            time.sleep(.01)
        self.mail.stop()
        self.engine.store.close()
        self.assertEqual(self.texts(), ['Depesza próbna z Eterion APRS'])
        self.assertFalse(self.mail.thread.is_alive())


if __name__ == '__main__':
    unittest.main()
