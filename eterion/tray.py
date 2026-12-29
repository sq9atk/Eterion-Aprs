"""Ikona przy zegarze, widoczna, dopóki program działa. Kliknięcie otwiera okno.

Osobny proces uruchamiany przez program (GTK nie może dzielić wątku z serwerem). Bez bibliotek albo
pulpitu po prostu jej nie ma.
"""
import http.client
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

from . import BUILD, VERSION, config
from .okno import ICON

MIEJSCA = ('samo', 'pasek', 'siec', 'zegar', 'brak')
PRZY_SIECI = 2  # kolejność wskaźników: nm-applet ma na stałe 1 (ordering-override.keyfile), większe stają dalej
KROPKI = {'zegar': None, 'wiadomosc': '#e3001b', 'biuletyn': '#ff8c00'}  # obrazek ikony -> kolor kropki
INSTRUKCJE = (os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'instrukcja.pdf'),
              '/usr/share/doc/eterion/instrukcja.pdf')  # obok źródeł, z paczki
HINT = 'Eterion APRS działa. Kliknij, żeby otworzyć okno.'


def _plik():
    return os.path.join(config.CONFIG_DIR, 'ikona.json')


def _odczyt(path, key):
    try:
        with open(path, encoding='utf-8') as f:
            miejsce = json.load(f)[key]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return miejsce if miejsce in MIEJSCA else None


def miejsce_ikony():
    """Wybór dla tego komputera. Osobno od ustawień stacji, bo te w trybie „interfejs” należą do serwera."""
    return _odczyt(_plik(), 'miejsce') or 'samo'


class Ikona(object):
    """Proces ikony. Zmiana miejsca uruchamia go od nowa, więc działa od razu, bez restartu programu."""

    def __init__(self, command, wlaczona=True):
        self.command = command
        self.wlaczona = wlaczona  # False: program uruchomiony z --bez-ikony
        self.process = None
        self.lock = threading.Lock()
        # do 1.0.9 wybór był w ustawieniach stacji; przenosimy go, zanim zapis ustawień go zgubi
        dawny = _odczyt(os.path.join(config.CONFIG_DIR, 'ustawienia.json'), 'ikona')
        if dawny and not os.path.exists(_plik()):
            try:
                config.save(_plik(), {'miejsce': dawny})
            except OSError as e:
                print('Nie udało się przenieść wyboru ikony: {}'.format(e))

    def start(self):
        with self.lock:
            self._start()

    def stop(self):
        with self.lock:
            self._stop()

    def change(self, miejsce):
        if miejsce not in MIEJSCA:
            raise config.ConfigError('Ikona w obszarze powiadomień: zła wartość')
        with self.lock:
            config.save(_plik(), {'miejsce': miejsce})
            self._stop()
            self._start()

    def _start(self):
        if not self.wlaczona or miejsce_ikony() == 'brak':
            return
        try:
            self.process = subprocess.Popen(self.command)
        except OSError as e:
            print('Bez ikony przy zegarze: {}'.format(e))

    def _stop(self):
        process, self.process = self.process, None
        if process:
            process.terminate()
            process.wait()


def wybierz(miejsce, desktop):
    """Gdzie pokazać ikonę: 'pasek' (wskaźnik na górnym pasku), 'siec' (wskaźnik tuż przy ikonie sieci), 'zegar' (stary obszar powiadomień) albo 'brak'.
    'samo' zostawia wybór pulpitowi: GNOME i Unity pokazują wskaźniki, reszta obszar powiadomień."""
    if miejsce != 'samo':
        return miejsce
    return 'pasek' if 'GNOME' in desktop or 'UNITY' in desktop else 'zegar'


def obrazki():
    """Pliki ikony: zwykła i z kropką. Margines, bo bez niego glob jest przy zegarze większy od sąsiednich ikon."""
    out = {}
    try:
        with open(ICON, encoding='utf-8') as f:
            svg = f.read().replace('viewBox="0 0 64 64"', 'viewBox="-12 -12 88 88"', 1)
        for name, color in KROPKI.items():
            dot = '<circle cx="56" cy="8" r="17" fill="{}" stroke="#fff" stroke-width="5"/>'.format(color) if color else ''
            path = os.path.join(config.CONFIG_DIR, 'ikona-{}.svg'.format(name))
            with open(path, 'w', encoding='utf-8') as f:
                f.write(svg.replace('</svg>', dot + '</svg>'))
            out[name] = path
    except OSError:
        return dict.fromkeys(KROPKI, ICON)
    return out


def sygnal(wiadomosci, biuletyny):
    """Który obrazek pokazać i co napisać; '' gdy wszystko przeczytane. Wiadomość jest ważniejsza od biuletynu."""
    parts = []
    if wiadomosci:
        parts.append('nowe wiadomości: {}'.format(wiadomosci))
    if biuletyny:
        parts.append('nowe biuletyny: {}'.format(biuletyny))
    text = ', '.join(parts)
    return 'wiadomosc' if wiadomosci else 'biuletyn' if biuletyny else 'zegar', text[:1].upper() + text[1:]


def nieprzeczytane(port):
    """(wiadomości, biuletyny) z programu; zera, gdy nie wiadomo, np. bez połączenia z serwerem."""
    try:
        r = urllib.request.urlopen('http://127.0.0.1:{}/api/nieprzeczytane'.format(port), timeout=10)
        try:
            data = json.loads(r.read().decode('utf-8'))
        finally:
            r.close()
        return int(data['wiadomosci']), int(data['biuletyny'])
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        return 0, 0


def instrukcja():
    """Plik PDF z instrukcją albo None, gdy go nie ma."""
    return next((path for path in INSTRUKCJE if os.path.isfile(path)), None)


def run(port, fullscreen=False):
    try:
        import gi
        gi.require_version('Gtk', '3.0')
        from gi.repository import GLib, Gtk, GdkPixbuf  # po Gtk, które wybiera jego wersję
    except (ImportError, ValueError) as e:
        print('Bez ikony przy zegarze: {}'.format(e))
        return
    if not Gtk.init_check(sys.argv[:1])[0]:
        return
    sposob = wybierz(miejsce_ikony(), os.environ.get('XDG_CURRENT_DESKTOP', '').upper())
    if sposob == 'brak':
        return
    parent = os.getppid()
    children = []

    def open_window(*args):
        command = [sys.executable, '-m', 'eterion', '--samo-okno', '--port', str(port)]
        # komputer z radiem ma własny skrypt okna (pełny ekran), woła go też aprs-start
        script = os.path.join(config.HOME, '.local', 'bin', 'aprs-okno')
        if os.access(script, os.X_OK):
            command = [script]
        elif fullscreen:
            command.append('--pelny-ekran')
        children.append(subprocess.Popen(command))

    def open_browser(*args):
        webbrowser.open('http://127.0.0.1:{}/'.format(port))

    def open_manual(*args):
        try:
            children.append(subprocess.Popen(['xdg-open', instrukcja() or INSTRUKCJE[-1]]))
        except OSError as e:
            print('Nie udało się otworzyć instrukcji: {}'.format(e))

    def post(path, failed):
        request = urllib.request.Request('http://127.0.0.1:{}{}'.format(port, path), json.dumps({}).encode(),
                                         {'Content-Type': 'application/json'})
        try:
            urllib.request.urlopen(request, timeout=5).close()
        except OSError as e:
            print('{}: {}'.format(failed, e))

    def restart_program(*args):
        post('/tryb/restart', 'Nie udało się zrestartować programu')

    def to_window(flag):
        children.append(subprocess.Popen([sys.executable, '-m', 'eterion', flag, '--port', str(port)]))

    def minimize_window(*args):
        to_window('--zminimalizuj-okno')

    def quit_program(*args):
        # otwarte okno zamykamy razem z programem; osobny proces dokończy, gdy ikona już zniknie
        to_window('--zamknij-okno')
        post('/api/quit', 'Nie udało się zamknąć programu')

    menu = Gtk.Menu()
    # ImageMenuItem, bo tylko jego obrazek pokazuje też wskaźnik na górnym pasku; wyłączona pozycja miałaby ikonkę szarą
    about = Gtk.ImageMenuItem(label='Eterion APRS {}, kompilacja {}'.format(VERSION, BUILD))
    try:
        about.set_image(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(ICON, 24, 24)))
        about.set_always_show_image(True)
    except GLib.Error as e:
        print('Menu bez ikonki programu: {}'.format(e))
    about.connect('activate', open_window)
    menu.append(about)
    news = Gtk.MenuItem(label='')  # widać ją tylko, gdy jest coś nowego
    news.connect('activate', open_window)
    menu.append(news)
    groups = [[('Otwórz okno', open_window), ('Zminimalizuj', minimize_window), ('Otwórz w przeglądarce', open_browser)],
              [('Instrukcja PDF', open_manual)] if instrukcja() else [],
              [('Zrestartuj', restart_program), ('Zamknij', quit_program)]]  # okno, pomoc, program
    signs = {open_manual: 'application-pdf', restart_program: 'view-refresh', quit_program: 'window-close'}  # ikonki z motywu pulpitu
    for group in filter(None, groups):
        menu.append(Gtk.SeparatorMenuItem())
        for label, action in group:
            item = Gtk.ImageMenuItem(label=label)
            if action in signs:
                item.set_image(Gtk.Image.new_from_icon_name(signs[action], Gtk.IconSize.MENU))
                item.set_always_show_image(True)
            item.connect('activate', action)
            menu.append(item)
    menu.show_all()
    news.hide()

    def watch():
        children[:] = [c for c in children if c.poll() is None]
        if os.getppid() != parent:  # program zabity: ikona nie może po nim zostać
            Gtk.main_quit()
        return True

    pictures = obrazki()
    indicator = _indicator(menu, GLib, pictures['zegar'], sposob == 'siec') if sposob in ('pasek', 'siec') else None
    icon = None
    if indicator is None:
        if sposob != 'zegar':
            print('Brak wskaźnika na górnym pasku, ikona przy zegarze')
        icon = Gtk.StatusIcon.new_from_file(pictures['zegar'])
        icon.set_title('Eterion APRS')
        icon.set_tooltip_text(HINT)
        icon.connect('activate', open_window)
        icon.connect('popup-menu', lambda i, button, time: menu.popup(None, None, Gtk.StatusIcon.position_menu,
                                                                      i, button, time))

    def show(counts):
        name, text = sygnal(*counts)
        news.set_label(text)
        news.set_visible(bool(text))
        if icon:
            icon.set_from_file(pictures[name])
            icon.set_tooltip_text(text + '. Kliknij, żeby otworzyć okno.' if text else HINT)
        else:
            indicator.set_icon_full(pictures[name], text or 'Eterion APRS')
        return False

    def ask():  # osobny wątek: odpowiedź serwera zza tunelu nie może wstrzymać menu
        shown = (0, 0)
        while True:
            counts = nieprzeczytane(port)
            if counts != shown:
                shown = counts
                GLib.idle_add(show, counts)
            time.sleep(3)

    threading.Thread(target=ask, name='nieprzeczytane', daemon=True).start()
    GLib.timeout_add_seconds(2, watch)
    Gtk.main()


def _indicator(menu, GLib, picture, przy_sieci):
    """Wskaźnik na górnym pasku (AppIndicator); kliknięcie otwiera tam menu. Bez biblioteki: None."""
    import gi
    for name in ('AyatanaAppIndicator3', 'AppIndicator3'):
        try:
            gi.require_version(name, '0.1')
            module = __import__('gi.repository', fromlist=[name])
            library = getattr(module, name)
        except (ImportError, ValueError, AttributeError):
            continue
        try:
            indicator = library.Indicator.new('eterion', picture, library.IndicatorCategory.APPLICATION_STATUS)
        except GLib.Error:  # jest opis biblioteki (gir), a nie ma jej samej
            continue
        if przy_sieci:  # przed włączeniem: potem pasek już jej nie przestawi
            indicator.set_ordering_index(PRZY_SIECI)
        indicator.set_status(library.IndicatorStatus.ACTIVE)
        indicator.set_title('Eterion APRS')
        indicator.set_menu(menu)
        return indicator
    return None
