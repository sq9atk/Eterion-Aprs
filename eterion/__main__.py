import argparse
import io
import os
import signal
import sys
import threading
import urllib.request
import webbrowser

from . import SERVER_NAMES, VERSION, config, mapget, migrate, modes
from .core import Engine
from .journal import Journal
from .store import Store
from .web import Server


def main():
    # terminal bez polskich liter (LC_ALL=C) nie może zatrzymać programu
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, sys.stdout.encoding, 'replace', line_buffering=True)
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, sys.stderr.encoding, 'replace', line_buffering=True)
    p = argparse.ArgumentParser(prog='eterion', description='APRS w przeglądarce, przez Direwolf.')
    p.add_argument('--port', type=int, default=8073, help='port strony (domyślnie 8073)')
    p.add_argument('--bez-przegladarki', action='store_true', help='nie otwieraj przeglądarki')
    p.add_argument('--tryb', choices=modes.MODES, help='tryb pracy tylko na to uruchomienie: normalny, '
                   'serwer (bez otwierania strony) albo interfejs (panel z innego komputera przez SSH)')
    p.add_argument('--wybierz-tryb', action='store_true', help='otwórz stronę z wyborem trybu pracy')
    p.add_argument('--pobierz-mape', action='store_true', help='pobierz mapę Polski i zakończ')
    p.add_argument('--mapa', default=os.path.join(config.DATA_DIR, 'mapa.pmtiles'), help='plik z mapą offline')
    p.add_argument('--version', action='version', version=VERSION)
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

    config_path = os.path.join(config.CONFIG_DIR, 'ustawienia.json')
    first = url + ('tryb/' if args.wybierz_tryb else '')
    try:
        server = Server(('127.0.0.1', args.port), None, args.mapa)
    except OSError:
        if _running(url):
            print('Program już działa: ' + url)
            if not args.bez_przegladarki:
                webbrowser.open(first)
            return
        raise SystemExit('Port {} jest zajęty. Wybierz inny: eterion --port 8074'.format(args.port))
    _migrate()  # dopiero teraz: wiadomo, że program jeszcze nie działa

    def make_engine():
        store = Store(os.path.join(config.DATA_DIR, 'historia.db'))
        store.clear_heard()  # po otwarciu listy są puste; to, co było, zostało w dzienniku
        return Engine(store, config.load(config_path), config_path, Journal(config.LOG_DIR))

    panel = server.panel = modes.Panel(server, config.CONFIG_DIR, make_engine)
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
            threading.Thread(target=webbrowser.open, args=(first,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    panel.stop()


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
