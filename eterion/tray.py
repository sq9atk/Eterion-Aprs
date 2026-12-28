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

from . import config
from .okno import ICON

KROPKI = {'zegar': None, 'wiadomosc': '#e3001b', 'biuletyn': '#ff8c00'}  # obrazek ikony -> kolor kropki
HINT = 'Eterion APRS działa. Kliknij, żeby otworzyć okno.'


def wybierz(miejsce, desktop):
    """Gdzie pokazać ikonę: 'pasek' (wskaźnik na górnym pasku), 'zegar' (stary obszar powiadomień) albo 'brak'.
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


def run(port, fullscreen=False):
    try:
        import gi
        gi.require_version('Gtk', '3.0')
        from gi.repository import GLib, Gtk
    except (ImportError, ValueError) as e:
        print('Bez ikony przy zegarze: {}'.format(e))
        return
    if not Gtk.init_check(sys.argv[:1])[0]:
        return
    sposob = wybierz(config.load(os.path.join(config.CONFIG_DIR, 'ustawienia.json'))['ikona'],
                     os.environ.get('XDG_CURRENT_DESKTOP', '').upper())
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

    def quit_program(*args):
        # otwarte okno zamykamy razem z programem; osobny proces dokończy, gdy ikona już zniknie
        subprocess.Popen([sys.executable, '-m', 'eterion', '--zamknij-okno', '--port', str(port)])
        request = urllib.request.Request('http://127.0.0.1:{}/api/quit'.format(port), json.dumps({}).encode(),
                                         {'Content-Type': 'application/json'})
        try:
            urllib.request.urlopen(request, timeout=5).close()
        except OSError as e:
            print('Nie udało się zamknąć programu: {}'.format(e))

    menu = Gtk.Menu()
    news = Gtk.MenuItem(label='')  # widać ją tylko, gdy jest coś nowego
    news.connect('activate', open_window)
    menu.append(news)
    for label, action in (('Otwórz okno', open_window), ('Otwórz w przeglądarce', open_browser),
                          ('Zakończ Eterion APRS', quit_program)):
        item = Gtk.MenuItem(label=label)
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
    indicator = _indicator(menu, GLib, pictures['zegar']) if sposob == 'pasek' else None
    icon = None
    if indicator is None:
        if sposob == 'pasek':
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


def _indicator(menu, GLib, picture):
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
        indicator.set_status(library.IndicatorStatus.ACTIVE)
        indicator.set_title('Eterion APRS')
        indicator.set_menu(menu)
        return indicator
    return None
