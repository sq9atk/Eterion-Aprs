import argparse
import fcntl
import io
import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

from . import SERVER_NAMES, VERSION, config, dostep, mapget, migrate, modes, okno, podsluch, przegladarka, szukaj, tlo, tray
from .core import Engine
from .direwolf import Direwolf
from .journal import Journal
from .store import Store
from .web import Server


def main():
    # terminal bez polskich liter (LC_ALL=C) nie może zatrzymać programu
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, sys.stdout.encoding, 'replace', line_buffering=True)
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, sys.stderr.encoding, 'replace', line_buffering=True)
    p = argparse.ArgumentParser(prog='eterion', description='Eterion APRS, klient APRS / APRS-IS.')
    p.add_argument('--port', type=int, default=8073, help='port strony (domyślnie 8073)')
    p.add_argument('--bez-przegladarki', action='store_true', help='nie otwieraj okna ani przeglądarki')
    p.add_argument('--samo-okno', action='store_true', help='tylko okno do już uruchomionego programu')
    p.add_argument('--pelny-ekran', action='store_true', help='otwórz okno na pełnym ekranie')
    p.add_argument('--bez-ikony', action='store_true', help='nie pokazuj ikony przy zegarze')
    p.add_argument('--ikona', action='store_true', help=argparse.SUPPRESS)  # proces ikony przy zegarze
    p.add_argument('--tryb', choices=modes.MODES, help='tryb pracy tylko na to uruchomienie: normalny (lokalny), '
                   'serwer (bez otwierania strony) albo interfejs (panel z innego komputera przez SSH)')
    p.add_argument('--wybierz-tryb', action='store_true', help='otwórz stronę z wyborem trybu pracy')
    p.add_argument('--pobierz-mape', action='store_true', help='pobierz mapę Polski i zakończ')
    p.add_argument('--mapa', default=os.path.join(config.DATA_DIR, 'mapa.pmtiles'), help='plik z mapą offline')
    p.add_argument('--wyslij', metavar='PLIK', help='otwórz okno z wyborem, do kogo wysłać ten obrazek')
    p.add_argument('--version', action='version', version=VERSION)
    p.add_argument('--zamknij-okno', action='store_const', const=okno.CLOSE, dest='do_okna', help=argparse.SUPPRESS)
    p.add_argument('--zminimalizuj-okno', action='store_const', const=okno.MINIMIZE, dest='do_okna', help=argparse.SUPPRESS)
    args = p.parse_args()

    url = 'http://127.0.0.1:{}/'.format(args.port)
    if args.pobierz_mape:
        if not _running(url):  # działającej starszej wersji nie zabieramy plików
            _migrate()
        def progress(done, total):
            print('\r{:.0f} z {:.0f} MB '.format(done / 1e6, total / 1e6), end='', flush=True)
        try:
            mapget.download(args.mapa, progress=progress)
            print('\nMapa jest gotowa: ' + args.mapa)
        except mapget.MapError as e:
            raise SystemExit('\n' + str(e))
        except KeyboardInterrupt:
            raise SystemExit('\nPrzerwano. To samo polecenie dokończy pobieranie.')
        return

    if args.wyslij:
        _send_picture(os.path.abspath(args.wyslij), args)
        return

    if args.do_okna:
        try:
            okno.run(args.do_okna, args.port)
        except okno.NoWindow:
            przegladarka.run(args.do_okna, args.port)
        return

    if args.ikona:
        tray.run(args.port, args.pelny_ekran)
        return

    first = url + ('tryb/' if args.wybierz_tryb else '')
    if args.samo_okno:
        try:
            _window(first, args.port, args.pelny_ekran)
        except okno.NoWindow as e:
            print('Nie otworzę okna: {}'.format(e))
            raise SystemExit(3)
        return

    lock = _lock()
    if lock is None:  # jedna kopia na użytkownika, także gdy ktoś poda inny port
        port = _locked_port(args.port)
        url = 'http://127.0.0.1:{}/'.format(port)
        print('Program już działa: ' + url)
        if not args.bez_przegladarki:
            _open_here(url + ('tryb/' if args.wybierz_tryb else ''), port, args.pelny_ekran)
        return

    lock.truncate(0)  # od razu, żeby drugie uruchomienie nie trafiło na port z poprzedniego
    lock.write(str(args.port))
    lock.flush()
    _reap()
    config_path = os.path.join(config.CONFIG_DIR, 'ustawienia.json')
    try:
        server = Server(('127.0.0.1', args.port), None, args.mapa)
    except OSError:
        if _running(url):
            print('Program już działa: ' + url)
            if not args.bez_przegladarki:
                _open_here(first, args.port, args.pelny_ekran)
            return
        raise SystemExit('Port {} jest zajęty. Wybierz inny: eterion --port 8074'.format(args.port))
    _migrate()  # dopiero teraz: wiadomo, że program jeszcze nie działa

    def make_engine():
        store = Store(os.path.join(config.DATA_DIR, 'historia.db'))
        settings = config.load(config_path)
        if not settings['remember']:
            store.clear_heard()  # po otwarciu listy są puste; to, co było, zostało w dzienniku
        return Engine(store, settings, config_path, Journal(config.LOG_DIR), Direwolf())

    panel = server.panel = modes.Panel(server, config.CONFIG_DIR, make_engine)
    panel.answerer = szukaj.Answerer(args.port)
    again = threading.Event()
    panel.restart = again.set
    if not args.wybierz_tryb:
        panel.start(args.tryb)
    stop = lambda *a: threading.Thread(target=server.shutdown).start()
    signal.signal(signal.SIGTERM, stop)
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:  # zamknięty terminal: zakończ też tunel SSH
        signal.signal(signal.SIGHUP, stop)
    if panel.ready and panel.mode == 'serwer':
        print('Działa jako serwer, bez otwierania strony, pod adresem {} (koniec: Ctrl+C)'.format(url), flush=True)
    else:
        print('Działa pod adresem {} (koniec: Ctrl+C)'.format(url), flush=True)
        if not args.bez_przegladarki:
            threading.Thread(target=_show, args=(first, args), daemon=True).start()
    server.icon = tray.Ikona(_icon_command(args), not args.bez_ikony)
    server.icon.start()
    tlo.Background(server).start()
    server.access = dostep.Access(server)
    server.access.apply()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.icon.stop()  # także przed restartem: nowe uruchomienie pokaże swoją
    podsluch.stop_all()
    panel.stop()
    if again.is_set():
        server.server_close()
        _restart(args)


def _restart(args):
    """Uruchamia program od nowa w tym samym procesie."""
    print('Uruchamiam się ponownie', flush=True)
    os.environ['ETERION_RESTART'] = '1'
    # okno zostaje otwarte z poprzedniego uruchomienia, więc nie otwieramy drugiego
    command = [sys.executable, '-m', 'eterion', '--port', str(args.port), '--mapa', args.mapa, '--bez-przegladarki']
    for on, flag in ((args.pelny_ekran, '--pelny-ekran'), (args.bez_ikony, '--bez-ikony')):
        if on:
            command.append(flag)
    os.execv(sys.executable, command)


def _reap():
    """Po restarcie w tym samym procesie: dzieci poprzedniego uruchomienia (okno, dźwięk) nie zostają jako zombie."""
    if not os.environ.pop('ETERION_RESTART', None):
        return
    left = []
    for name in os.listdir('/proc'):
        try:
            with open('/proc/{}/stat'.format(int(name)), 'rb') as f:
                if int(f.read().rpartition(b')')[2].split()[1]) == os.getpid():
                    left.append(int(name))
        except (OSError, ValueError, IndexError):
            pass

    def wait():
        while left:
            for pid in list(left):
                try:
                    if os.waitpid(pid, os.WNOHANG)[0]:
                        left.remove(pid)
                except OSError:
                    left.remove(pid)
            time.sleep(2)
    threading.Thread(target=wait, name='sprzatanie', daemon=True).start()


def _lock():
    """Otwarty plik z blokadą, trzymaną do końca procesu, albo None, gdy program już działa."""
    try:
        os.makedirs(config.DIR, mode=0o700, exist_ok=True)
        f = open(os.path.join(config.DIR, 'eterion.lock'), 'a+')
    except OSError as e:
        raise SystemExit('Nie mogę pisać w {}: {}'.format(config.DIR, e))
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def _locked_port(default):
    try:
        with open(os.path.join(config.DIR, 'eterion.lock')) as f:
            return int(f.read())
    except (OSError, ValueError):
        return default


def _window(url, port, fullscreen):
    """Własne okno, a bez jego bibliotek okno z przeglądarki. Gdy nie da się żadnego: NoWindow."""
    try:
        okno.run(url, port, fullscreen)
    except okno.NoWindow:
        if not przegladarka.run(url, port, fullscreen):
            raise


def _open_here(first, port, fullscreen):
    """Okno do działającego programu w tym procesie, a gdy się nie da, przeglądarka."""
    try:
        _window(first, port, fullscreen)
    except okno.NoWindow as e:
        print('Otwieram w przeglądarce, bo {}.'.format(e))
        webbrowser.open(first)


def _send_picture(path, args):
    """Podaje obrazek działającemu programowi (w razie potrzeby go uruchamia) i otwiera okno z wyborem rozmowy."""
    port = _locked_port(args.port)
    url = 'http://127.0.0.1:{}/'.format(port)
    if not _running(url):
        port, url = args.port, 'http://127.0.0.1:{}/'.format(args.port)
        subprocess.Popen([sys.executable, '-m', 'eterion', '--bez-przegladarki', '--port', str(port)],
                         stdin=subprocess.DEVNULL, start_new_session=True)
        for _ in range(60):
            if _running(url):
                break
            time.sleep(1)
    request = urllib.request.Request(url + 'tryb/wyslij', json.dumps({'path': path}).encode(), {'Content-Type': 'application/json'})
    try:
        urllib.request.urlopen(request, timeout=20).close()
    except OSError as e:
        try:
            text = json.loads(e.read().decode('utf-8'))['error']
        except (AttributeError, ValueError, KeyError):
            text = 'Program nie odpowiada'
        print('Nie wyślę obrazka: {}'.format(text))
        try:
            subprocess.call(['notify-send', '-i', okno.ICON, 'Eterion APRS', 'Nie wyślę obrazka: ' + text])
        except OSError:
            pass
        raise SystemExit(1)
    _open_here(url + okno.PICTURE, port, args.pelny_ekran)


def _icon_command(args):
    return [sys.executable, '-m', 'eterion', '--ikona', '--port', str(args.port)] + \
        (['--pelny-ekran'] if args.pelny_ekran else [])


def _show(first, args):
    """Okno w osobnym procesie (GTK nie może dzielić wątku z serwerem), a gdy się nie da, przeglądarka."""
    command = [sys.executable, '-m', 'eterion', '--samo-okno', '--port', str(args.port)]
    if args.wybierz_tryb:
        command.append('--wybierz-tryb')
    if args.pelny_ekran:
        command.append('--pelny-ekran')
    try:
        failed = subprocess.call(command) > 0  # ujemny kod: okno ktoś zabił, nie otwieramy nic w zamian
    except OSError:
        failed = True
    if failed:
        webbrowser.open(first)


def _migrate():
    try:
        migrate.run()
    except OSError as e:
        raise SystemExit('Nie udało się przenieść danych do {}: {}'.format(config.DIR, e))


def _running(url):
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return r.headers.get('Server', '').startswith(SERVER_NAMES)
    except OSError:
        return False


if __name__ == '__main__':
    main()
