"""Przekazywanie odebranych wiadomości na adres WWW, który robi z nich maile."""
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request

from .chat import parse
from .images import ours

# Odstępy po kolejnych nieudanych próbach, potem co godzinę
RETRY = (30, 120, 600, 1800)
GIVE_UP = 3 * 86400
TIMEOUT = 20
DAYS = ('pon', 'wto', 'śro', 'czw', 'pią', 'sob', 'nie')
MONTHS = ('sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Przekierowany POST zamienia się w GET i gubi treść, więc to błąd, a nie sukces."""

    def redirect_request(self, *args, **kwargs):
        return None


def header(ts):
    """Nagłówek jak w dzienniku wiadomości Xastira. Nazwy na stałe, bo zależą od języka systemu."""
    t = time.localtime(ts)
    return '# {}  {} {} {} {}'.format(int(ts), DAYS[t.tm_wday], MONTHS[t.tm_mon - 1],
                                      time.strftime('%d %H:%M:%S', t), time.strftime('%Z %Y', t))


def post(url, line1, line2):
    data = urllib.parse.urlencode({'line1': line1, 'line2': line2}).encode('ascii')
    request = urllib.request.Request(url, data, {'User-Agent': 'aprs-panel'})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=TIMEOUT) as r:
        r.read(65536)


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
        if not c['mail']['enabled'] or not parsed or parsed[1] != 'tekst' or not parsed[2] or ours(parsed[2]):
            return
        to, _, text, number = parsed
        if to.partition('-')[0] != c['call'].partition('-')[0]:
            return
        if self.store.add_mail(now, sender, to, text, number, header(now), raw, now - (3600 if number else 60)):
            self.wake.set()

    def test(self):
        call, now = self.engine.config['call'], time.time()
        raw = '{}>APZPNL::{:<9}:Wiadomosc probna z aprs-panel'.format(call, call)
        self.store.add_mail(now, call, call, 'proba', None, header(now), raw, now)
        self.wake.set()

    def report(self):
        """Stan pokazywany w nagłówku strony."""
        waiting = self.store.mail_waiting()
        if not self.engine.config['mail']['enabled']:
            state, text = 'wylaczono', 'Wyłączone'
        elif self.error:
            state, text = 'blad', self.error + ('. Czeka: {}'.format(waiting) if waiting else '')
        elif waiting:
            state, text = 'laczenie', 'Wysyłam, czeka: {}'.format(waiting)
        else:
            last = self.store.mail_last()
            state = 'polaczono'
            text = time.strftime('Ostatni wysłano %d.%m o %H:%M', time.localtime(last)) if last else 'Czeka na wiadomości'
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
        c = self.engine.config['mail']
        row = self.store.mail_next() if c['enabled'] else None
        if not row:
            return 3600
        if row['due'] > now:
            return row['due'] - now
        self.report()
        error, final = '', now - row['ts'] > GIVE_UP
        try:
            post(c['url'], row['line1'], row['line2'])
        except urllib.error.HTTPError as e:
            error = 'Serwer odpowiedział błędem {}'.format(e.code)
            if 300 <= e.code < 400:  # nie wiadomo, czy przyjął; powtórki mogłyby dać wiele maili
                error, final = 'Serwer przekierował na inny adres, wiadomość pominięta', True
        except Exception as e:
            error = 'Brak połączenia z serwerem: {}'.format(getattr(e, 'reason', None) or e or type(e).__name__)
        self.error = error
        if not error:
            self.store.update_mail(row['id'], 'wyslano', now)
        elif final:
            self.store.update_mail(row['id'], 'porzucono', now)
        else:
            delay = RETRY[row['tries']] if row['tries'] < len(RETRY) else 3600
            self.store.update_mail(row['id'], 'czeka', now + delay)
        self.report()
        return 1
