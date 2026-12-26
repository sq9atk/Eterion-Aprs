"""Przekazywanie odebranych wiadomości i obrazków mailem, przez serwer SMTP."""
import email.header
import email.mime.image
import email.mime.multipart
import email.mime.text
import email.utils
import os
import smtplib
import ssl
import threading
import time
import traceback

from .chat import parse
from .images import ours
from .programs import TOCALL

# Odstępy po kolejnych nieudanych próbach, potem co godzinę
RETRY = (30, 120, 600, 1800)
GIVE_UP = 3 * 86400
TIMEOUT = 20
DAYS = ('pon', 'wto', 'śro', 'czw', 'pią', 'sob', 'nie')
MONTHS = ('sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru')


class Refused(Exception):
    """Błąd z gotowym opisem dla użytkownika."""


def header(ts):
    """Nagłówek z datą i czasem depeszy. Nazwy na stałe, bo zależą od języka systemu."""
    t = time.localtime(ts)
    return '# {}  {} {} {} {}'.format(int(ts), DAYS[t.tm_wday], MONTHS[t.tm_mon - 1],
                                      time.strftime('%d %H:%M:%S', t), time.strftime('%Z %Y', t))


def compose(c, row):
    sender = ''.join(ch for ch in row['sender'] if ch.isprintable())  # z eteru, a trafia do nagłówka
    body = '{}\n\nNadawca: {}\n\n{}\n{}\n'.format(row['text'], sender, row['line1'], row['line2'])
    picture = None
    if row.get('file'):
        try:
            with open(row['file'], 'rb') as file:
                picture = email.mime.image.MIMEImage(file.read(), 'png')
            picture.add_header('Content-Disposition', 'attachment', filename=os.path.basename(row['file']))
        except OSError:  # skasowany, zanim mail wyszedł
            body += '\nPliku z obrazkiem już nie ma, więc nie ma załącznika.\n'
    message = email.mime.text.MIMEText(body.encode('utf-8', 'replace').decode('utf-8'), 'plain', 'utf-8')
    if picture:
        message, words = email.mime.multipart.MIMEMultipart(), message
        message.attach(words)
        message.attach(picture)
    subject = 'APRS: obrazek od ' if row.get('file') else 'APRS: depesza od '
    message['Subject'] = email.header.Header(subject + sender, 'utf-8')
    message['From'] = c['from']
    message['To'] = c['to']
    message['Date'] = email.utils.formatdate(row['ts'], localtime=True)
    # ten sam przy ponowieniu, więc skrzynka może odrzucić powtórkę
    message['Message-ID'] = '<aprs-{}-{}@{}>'.format(row['id'], int(row['ts']), c['from'].rpartition('@')[2])
    return message.as_string()


def send(c, message):
    context = ssl.create_default_context()  # sprawdza certyfikat i nazwę serwera
    if c['encryption'] == 'ssl':
        server = smtplib.SMTP_SSL(c['host'], c['port'], timeout=TIMEOUT, context=context)
    else:
        server = smtplib.SMTP(c['host'], c['port'], timeout=TIMEOUT)
    try:
        server.ehlo()
        if c['encryption'] == 'starttls':
            if not server.has_extn('starttls'):  # nigdy nie wysyłamy hasła otwartym tekstem po cichu
                raise Refused('Serwer nie obsługuje STARTTLS, zmień port albo szyfrowanie')
            server.starttls(context=context)
            server.ehlo()
        if c['user']:
            if not server.has_extn('auth'):
                raise Refused('Serwer nie przyjmuje logowania przy tym porcie i szyfrowaniu')
            server.login(c['user'], c['password'])
        server.sendmail(c['from'], [c['to']], message)
    finally:
        try:
            server.quit()  # błąd po przyjęciu wiadomości nie może wywołać powtórki
        except Exception:
            server.close()


def describe(e):
    """Opis błędu po polsku. SMTPException dziedziczy po OSError, więc kolejność ma znaczenie."""
    if isinstance(e, Refused):
        return str(e)
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return 'Serwer odrzucił login lub hasło ({})'.format(e.smtp_code)
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return 'Serwer odrzucił adres odbiorcy'
    if isinstance(e, smtplib.SMTPSenderRefused):
        return 'Serwer odrzucił adres nadawcy ({})'.format(e.smtp_code)
    if isinstance(e, smtplib.SMTPResponseException):
        return 'Serwer odpowiedział błędem {}'.format(e.smtp_code)
    if isinstance(e, (ssl.SSLError, ssl.CertificateError)):
        return 'Błąd szyfrowania, sprawdź port, szyfrowanie i nazwę serwera: {}'.format(e)
    return 'Brak połączenia z serwerem: {}'.format(e or type(e).__name__)


class Mail(object):
    """Kolejka jest w bazie, więc przeżywa brak internetu i ponowne uruchomienie."""

    def __init__(self, engine):
        self.engine = engine
        self.store = engine.store
        self.wake = threading.Event()
        self.stopped = False
        self.thread = None
        self.error = ''

    def start(self):
        self.report()
        self.thread = threading.Thread(target=self._run, name='maile')
        self.thread.daemon = True
        self.thread.start()

    def stop(self):
        self.stopped = True
        self.wake.set()
        if self.thread:
            self.thread.join(TIMEOUT + 2)  # przerwana wysyłka powtórzyłaby maila po starcie

    def receive(self, sender, body, raw, now):
        """Przyjmuje wiadomość do naszego znaku, z dowolnym SSID. Potwierdzeń nie przekazuje."""
        c = self.engine.config
        parsed = parse(body)
        if not c['smtp']['enabled'] or not parsed or parsed[1] != 'tekst' or not parsed[2] or ours(parsed[2]):
            return
        to, _, text, number = parsed
        if to.partition('-')[0] != c['call'].partition('-')[0]:
            return
        if self.store.add_mail(now, sender, to, text, number, header(now), raw, now - (3600 if number else 60)):
            self.wake.set()

    def image(self, sender, title, path, now):
        """Odebrany obrazek, z plikiem PNG w załączniku."""
        c = self.engine.config
        if c['smtp']['enabled']:
            # każdy obrazek to osobny mail, stąd `since` w przyszłości: dwa takie same nie są powtórką
            self.store.add_mail(now, sender, c['call'], title, None, header(now), '', now + 1, path)
            self.wake.set()

    def test(self):
        call, now = self.engine.config['call'], time.time()
        raw = '{}>{}::{:<9}:Depesza probna z Eterion APRS'.format(call, TOCALL, call)
        self.store.add_mail(now, call, call, 'Depesza próbna z Eterion APRS', None, header(now), raw, now)
        self.wake.set()

    def report(self):
        """Stan pokazywany w nagłówku strony."""
        waiting = self.store.mail_waiting()
        if not self.engine.config['smtp']['enabled']:
            state, text = 'wylaczono', 'Wyłączone'
        elif self.error:
            state, text = 'blad', self.error + ('. Czeka: {}'.format(waiting) if waiting else '')
        elif waiting:
            state, text = 'laczenie', 'Wysyłam, czeka: {}'.format(waiting)
        else:
            last = self.store.mail_last()
            state = 'polaczono'
            text = time.strftime('Ostatni wysłano %d.%m o %H:%M', time.localtime(last)) if last else 'Czeka na depesze'
        self.engine.on_state('mail', state, text)

    def _run(self):
        while not self.stopped:
            self.wake.clear()
            wait = 60
            try:
                wait = self.step(time.time())
            except Exception:  # błąd bazy nie może na stałe zatrzymać maili
                traceback.print_exc()
            self.wake.wait(wait)

    def step(self, now):
        """Wysyła jedną wiadomość. Zwraca, ile sekund czekać do następnej próby."""
        c = self.engine.config['smtp']
        row = self.store.mail_next() if c['enabled'] else None
        if not row:
            return 3600
        if row['due'] > now:
            return row['due'] - now
        self.report()
        error, final, locked = '', now - row['ts'] > GIVE_UP, False
        try:
            send(c, compose(c, row))
        except Exception as e:
            error, locked = describe(e), isinstance(e, smtplib.SMTPAuthenticationError)
        self.error = error
        delay = RETRY[row['tries']] if row['tries'] < len(RETRY) else 3600
        if not error:
            self.store.update_mail(row['id'], 'wyslano', now)
        elif final:
            self.store.update_mail(row['id'], 'porzucono', now)
        else:
            self.store.update_mail(row['id'], 'czeka', now + delay)
        self.report()
        return delay if locked else 1  # seria złych haseł z kolejki mogłaby zablokować konto
