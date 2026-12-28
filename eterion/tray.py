"""Ikona przy zegarze, widoczna, dopóki program działa. Kliknięcie otwiera okno.

Osobny proces uruchamiany przez program (GTK nie może dzielić wątku z serwerem). Bez bibliotek albo
pulpitu po prostu jej nie ma.
"""
import json
import os
import subprocess
import sys
import urllib.request
import webbrowser

from . import config
from .okno import ICON


def wybierz(miejsce, desktop):
    """Gdzie pokazać ikonę: 'pasek' (wskaźnik na górnym pasku), 'zegar' (stary obszar powiadomień) albo 'brak'.
    'samo' zostawia wybór pulpitowi: GNOME i Unity pokazują wskaźniki, reszta obszar powiadomień."""
    if miejsce != 'samo':
        return miejsce
    return 'pasek' if 'GNOME' in desktop or 'UNITY' in desktop else 'zegar'


def mala_ikona():
    """Ikona programu z marginesem: bez niego glob jest przy zegarze większy od sąsiednich ikon."""
    path = os.path.join(config.CONFIG_DIR, 'ikona-zegar.svg')
    try:
        with open(ICON, encoding='utf-8') as f:
            svg = f.read().replace('viewBox="0 0 64 64"', 'viewBox="-8 -8 80 80"', 1)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(svg)
    except OSError:
        return ICON
    return path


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
    for label, action in (('Otwórz okno', open_window), ('Otwórz w przeglądarce', open_browser),
                          ('Zakończ Eterion APRS', quit_program)):
        item = Gtk.MenuItem(label=label)
        item.connect('activate', action)
        menu.append(item)
    menu.show_all()

    def watch():
        children[:] = [c for c in children if c.poll() is None]
        if os.getppid() != parent:  # program zabity: ikona nie może po nim zostać
            Gtk.main_quit()
        return True

    picture = mala_ikona()
    indicator = _indicator(menu, GLib, picture) if sposob == 'pasek' else None
    if indicator is None:
        if sposob == 'pasek':
            print('Brak wskaźnika na górnym pasku, ikona przy zegarze')
        icon = Gtk.StatusIcon.new_from_file(picture)
        icon.set_title('Eterion APRS')
        icon.set_tooltip_text('Eterion APRS działa. Kliknij, żeby otworzyć okno.')
        icon.connect('activate', open_window)
        icon.connect('popup-menu', lambda i, button, time: menu.popup(None, None, Gtk.StatusIcon.position_menu,
                                                                      i, button, time))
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
