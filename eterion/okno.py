"""Własne okno programu (GTK i WebKit). F11: pełny ekran, Esc: wyjście z niego, F5: odśwież, Ctrl+Q: zamknij.

Biblioteki GTK są z systemu i mogą ich nie być: wtedy run() zgłasza NoWindow i zostaje przeglądarka.
"""
import http.client
import os
import urllib.request

from . import VERSION, config

# Starsze WebKity znają tylko nazwę z przedrostkiem; bez tego przeciąganie mapy zaznacza napisy
CSS = '.leaflet-container, header, [role=separator] { -webkit-user-select: none !important; }'
ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'icon.svg')


CLOSE = 'zamknij'  # zamiast adresu: zamknij otwarte okno i nie twórz nowego


class NoWindow(Exception):
    """Nie da się otworzyć okna: brak bibliotek albo pulpitu."""


def _libraries():
    try:
        import gi
        gi.require_version('Gdk', '3.0')
        gi.require_version('Gtk', '3.0')
        try:
            gi.require_version('WebKit2', '4.0')
        except ValueError:
            gi.require_version('WebKit2', '4.1')
        from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2
    except (ImportError, ValueError) as e:
        raise NoWindow('brak bibliotek okna ({})'.format(e))
    if Gdk.Display.get_default() is None:
        raise NoWindow('brak pulpitu graficznego')
    return Gdk, Gio, GLib, Gtk, WebKit2


def _data_dir():
    # okno aprs-okno sprzed 0.30 trzymało tu rozmiary i ustawienia widoku: nie gubimy ich
    old = os.path.expanduser('~/.cache/aprs-okno')
    return old if os.path.isdir(old) else os.path.join(config.DIR, 'okno')


def tell_closed(port):
    """Mówi programowi, że użytkownik zamknął okno. Gdy go już nie ma, nie ma komu mówić."""
    request = urllib.request.Request('http://127.0.0.1:{}/tryb/okno-zamkniete'.format(port), b'{}',
                                     {'Content-Type': 'application/json'})
    try:
        urllib.request.urlopen(request, timeout=3).close()
    except (OSError, http.client.HTTPException) as e:
        print('Nie udało się zakończyć programu: {}'.format(e))


def run(url, port, fullscreen=False):
    """Pokazuje okno ze stroną url i wraca po jego zamknięciu.

    Drugie uruchomienie nie tworzy nowego okna, tylko wyciąga na wierzch to, które już jest.
    """
    Gdk, Gio, GLib, Gtk, WebKit2 = _libraries()
    base = 'http://127.0.0.1:{}/'.format(port)

    class Window(Gtk.ApplicationWindow):
        def __init__(self, app, url):
            Gtk.ApplicationWindow.__init__(self, application=app, title='Eterion APRS ' + VERSION)
            self.url = url
            self.full = False
            self.set_default_size(1000, 700)
            try:
                self.set_icon_from_file(ICON)
            except GLib.Error:
                pass  # bez obsługi SVG zostaje ikona domyślna
            directory = _data_dir()
            data = WebKit2.WebsiteDataManager(base_cache_directory=directory,
                                              base_data_directory=os.path.join(directory, 'dane'))
            context = WebKit2.WebContext.new_with_website_data_manager(data)
            self.view = WebKit2.WebView.new_with_context(context)
            content = self.view.get_user_content_manager()
            content.add_style_sheet(WebKit2.UserStyleSheet(
                CSS, WebKit2.UserContentInjectedFrames.TOP_FRAME, WebKit2.UserStyleLevel.USER, None, None))
            # po tym strona poznaje, że przycisk pełnego ekranu ma przełączyć okno
            content.add_script(WebKit2.UserScript(
                'window.aprsOkno = true;', WebKit2.UserContentInjectedFrames.TOP_FRAME,
                WebKit2.UserScriptInjectionTime.START, None, None))
            s = self.view.get_settings()
            s.set_enable_webgl(False)
            s.set_enable_plugins(False)
            s.set_enable_java(False)
            s.set_enable_webaudio(False)
            s.set_enable_page_cache(False)
            s.set_enable_write_console_messages_to_stdout(False)
            # Bez podłączonego monitora (praca przez TeamViewer) akceleracja daje jedną klatkę na sekundę
            s.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
            self.view.connect('decide-policy', self.policy)
            self.view.connect('notify::title', self.titled)
            self.view.connect('load-failed', self.failed)
            self.view.connect('web-process-crashed', self.crashed)
            self.connect('key-press-event', self.key)
            self.connect('window-state-event', self.state)
            self.connect('delete-event', self.closed_by_user)
            self.add(self.view)
            self.view.load_uri(url)
            self.show_all()
            if fullscreen:
                self.fullscreen()
            else:
                self.maximize()

        def titled(self, *args):
            """Strona przez tytuł prosi o zamknięcie okna albo o przełączenie pełnego ekranu."""
            title = self.view.get_title()
            if title == 'APRS-ZAMKNIJ':
                self.close()
            elif title == 'APRS-EKRAN':
                self.toggle()
            elif title and 'Eterion APRS' in title:
                self.set_title(title)  # wersja strony, także zdalnej w trybie „interfejs”

        def toggle(self):
            if self.full:
                self.unfullscreen()
            else:
                self.fullscreen()

        def closed_by_user(self, *args):
            """Krzyżyk okna (i Ctrl+Q). Program sam rozstrzyga, czy ma się z tym zakończyć."""
            tell_closed(port)
            return False

        def state(self, _, event):
            self.full = bool(event.new_window_state & Gdk.WindowState.FULLSCREEN)

        def key(self, _, event):
            name = Gdk.keyval_name(event.keyval)
            if name == 'F11' or (name == 'Escape' and self.full):
                self.toggle()
            elif name == 'F5':
                self.view.reload()
            elif name in ('q', 'Q') and event.state & Gdk.ModifierType.CONTROL_MASK:
                self.close()
            else:
                return False
            return name != 'Escape'

        def policy(self, _, decision, kind):
            """W oknie zostaje tylko panel, inne adresy idą do zwykłej przeglądarki."""
            if kind == WebKit2.PolicyDecisionType.RESPONSE:
                return False
            uri = decision.get_navigation_action().get_request().get_uri()
            if uri.startswith(base) or uri == 'about:blank':
                return False
            decision.ignore()
            if uri.startswith(('http://', 'https://', 'mailto:')):
                Gio.AppInfo.launch_default_for_uri(uri, None)
            return True

        def again(self):
            self.view.load_uri(self.url)
            return False

        def failed(self, *args):
            GLib.timeout_add_seconds(3, self.again)
            return True

        def crashed(self, *args):
            print('Proces strony padł, ładuję ponownie', flush=True)
            GLib.timeout_add_seconds(2, self.again)
            return True

    class App(Gtk.Application):
        def __init__(self):
            Gtk.Application.__init__(self, application_id='pl.sq9atk.eterion.p{}'.format(port),
                                     flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
            self.window = None

        def do_command_line(self, command_line):
            wanted = command_line.get_arguments()[1]
            if wanted == CLOSE:
                if self.window is not None:
                    self.window.destroy()
                return 0
            if self.window is None:
                self.window = Window(self, wanted)
                self.window.connect('destroy', lambda *a: self.quit())
            elif wanted.endswith('/tryb/'):  # „Eterion APRS: tryb pracy” przy otwartym oknie
                self.window.view.load_uri(wanted)
            self.window.present()
            return 0

    GLib.set_prgname('eterion')  # po tej nazwie pasek zadań łączy okno z ikoną programu
    GLib.set_application_name('Eterion APRS')
    Gdk.set_program_class('Eterion')  # podpis w przełączniku Alt-Tab; bez tego „__main__.py”
    App().run(['eterion', url])
