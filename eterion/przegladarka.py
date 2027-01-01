"""Okno z Firefoksa albo Chromium, gdy brakuje bibliotek własnego okna (Ubuntu 14.04 nie ma WebKit2 4.0).

Przeglądarka dostaje własny profil i klasę okna, po której je tu znajdujemy, żeby wyciągnąć na wierzch,
zminimalizować albo zamknąć. Robi to wprost libX11, które jest na każdym pulpicie: wmctrl ani libwnck być nie muszą.
"""
import ctypes
import os
import shutil
import subprocess

from . import config, okno

WM_CLASS = 'eterion-okno'
BROWSERS = ('firefox', 'chromium-browser', 'chromium', 'google-chrome')
PREFS = {  # bez powitań, pytań i kart: to ma być okno programu
    'browser.aboutwelcome.enabled': False,
    'browser.shell.checkDefaultBrowser': False,
    'browser.startup.homepage_override.mstone': 'ignore',
    'browser.tabs.warnOnClose': False,
    'datareporting.policy.dataSubmissionPolicyBypassNotification': True,
    'startup.homepage_welcome_url': 'about:blank',
    'toolkit.legacyUserProfileCustomizations.stylesheets': True,  # bez tego nowy Firefox pomija userChrome.css
    'toolkit.telemetry.reportingpolicy.firstRun': False,
}
CHROME_CSS = '#TabsToolbar, #nav-bar, #PersonalToolbar { visibility: collapse !important; }\n'


def _snap(path):
    """Przeglądarka ze snapa nie otworzy profilu z ukrytego katalogu, więc się nie nadaje."""
    if os.path.realpath(path).startswith(('/snap/', '/usr/bin/snap')):
        return True
    try:
        with open(path, 'rb') as f:
            start = f.read(2000)
    except OSError:
        return False
    return start.startswith(b'#!') and b'/snap/bin/' in start


def find():
    """Ścieżka pierwszej przeglądarki, z której da się zrobić okno, albo None."""
    for name in BROWSERS:
        path = shutil.which(name)
        if path and not _snap(path):
            return path
    return None


def command(browser, url, fullscreen):
    """Polecenie i dodatkowe zmienne otoczenia dla okna z adresem url."""
    if os.path.basename(browser).startswith('firefox'):
        # --no-remote: inaczej „Otwórz w przeglądarce” trafiałoby do tego okna, bez paska adresu
        return ([browser, '--no-remote', '--profile', _profile(), '--class', WM_CLASS, url],
                {'MOZ_APP_REMOTINGNAME': WM_CLASS})
    args = [browser, '--app=' + url, '--class=' + WM_CLASS, '--user-data-dir=' + os.path.join(config.DIR, 'chromium'),
            '--no-first-run', '--no-default-browser-check']
    if fullscreen:
        args.append('--start-fullscreen')
    return args, {}


def _profile():
    directory = os.path.join(config.DIR, 'firefox')
    os.makedirs(os.path.join(directory, 'chrome'), exist_ok=True)
    lines = ''.join('user_pref("{}", {});\n'.format(name, str(value).lower() if isinstance(value, bool) else
                                                  '"{}"'.format(value)) for name, value in sorted(PREFS.items()))
    for name, text in (('user.js', lines), (os.path.join('chrome', 'userChrome.css'), CHROME_CSS)):
        with open(os.path.join(directory, name), 'w', encoding='utf-8') as f:
            f.write(text)
    return directory


def run(url, port, fullscreen=False):
    """Otwiera okno albo wyciąga na wierzch to, które już jest. False, gdy trzeba użyć zwykłej przeglądarki.

    Wraca od razu, okno żyje dalej. CLOSE i MINIMIZE zamiast adresu to polecenia dla otwartego okna.
    """
    if not os.environ.get('DISPLAY'):
        return False
    if url in (okno.CLOSE, okno.MINIMIZE):
        _windows(url)
        return True
    # w otwartym oknie nie zmienimy adresu: wybór trybu i obrazek do wysłania idą do zwykłej przeglądarki
    enough = not url.endswith(('/tryb/', okno.PICTURE))
    if _windows('pokaz'):  # także okno otwarte przez skrypt z tą samą klasą
        return enough
    browser = find()
    if browser is None:
        return False
    try:
        # blokadę dziedziczy przeglądarka i trzyma ją, dopóki działa, także zanim pokaże okno
        lock = okno._claim(os.path.join(config.DIR, 'okno-przegladarki-{}.lock'.format(port)))
        if lock is None:  # przeglądarka już startuje, okna jeszcze nie widać
            return enough
        with lock:
            args, extra = command(browser, url, fullscreen)
            subprocess.Popen(args, env=dict(os.environ, **extra), pass_fds=(lock.fileno(),), start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        print('Nie udało się otworzyć okna z przeglądarki: {}'.format(e))
        return False
    return True


# --- okna na pulpicie (X11) ---

class _ClassHint(ctypes.Structure):
    _fields_ = [('name', ctypes.c_void_p), ('kind', ctypes.c_void_p)]


class _Message(ctypes.Structure):
    _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong), ('send_event', ctypes.c_int),
                ('display', ctypes.c_void_p), ('window', ctypes.c_ulong), ('message_type', ctypes.c_ulong),
                ('format', ctypes.c_int), ('data', ctypes.c_long * 5)]


class _Event(ctypes.Union):  # XSendEvent czyta całą unię XEvent, więc wiadomość musi mieć jej wielkość
    _fields_ = [('message', _Message), ('pad', ctypes.c_long * 24)]


_ERROR_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
# okno mogło właśnie zniknąć; domyślna obsługa błędu X11 kończy wtedy cały proces
_ignore_error = _ERROR_HANDLER(lambda display, event: 0)


def _xlib():
    x = ctypes.CDLL('libX11.so.6')
    display, window, atom = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong
    pointer = ctypes.POINTER
    for name, result, arguments in (
            ('XOpenDisplay', display, [ctypes.c_char_p]),
            ('XCloseDisplay', ctypes.c_int, [display]),
            ('XDefaultRootWindow', window, [display]),
            ('XDefaultScreen', ctypes.c_int, [display]),
            ('XInternAtom', atom, [display, ctypes.c_char_p, ctypes.c_int]),
            ('XGetWindowProperty', ctypes.c_int,
             [display, window, atom, ctypes.c_long, ctypes.c_long, ctypes.c_int, atom, pointer(atom),
              pointer(ctypes.c_int), pointer(ctypes.c_ulong), pointer(ctypes.c_ulong), pointer(ctypes.c_void_p)]),
            ('XGetClassHint', ctypes.c_int, [display, window, pointer(_ClassHint)]),
            ('XFree', ctypes.c_int, [ctypes.c_void_p]),
            ('XIconifyWindow', ctypes.c_int, [display, window, ctypes.c_int]),
            ('XSendEvent', ctypes.c_int, [display, window, ctypes.c_int, ctypes.c_long, pointer(_Event)]),
            ('XSync', ctypes.c_int, [display, ctypes.c_int]),
            ('XSetErrorHandler', ctypes.c_void_p, [_ERROR_HANDLER])):
        function = getattr(x, name)
        function.restype, function.argtypes = result, arguments
    return x


def _clients(x, display, root):
    """Okna, którymi zarządza pulpit."""
    kind, size = ctypes.c_ulong(), ctypes.c_int()
    count, left, data = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
    status = x.XGetWindowProperty(display, root, x.XInternAtom(display, b'_NET_CLIENT_LIST', 0), 0, 4096, 0, 0,
                                  ctypes.byref(kind), ctypes.byref(size), ctypes.byref(count), ctypes.byref(left),
                                  ctypes.byref(data))
    if status or not data:
        return []
    try:  # format 32 to w pamięci tablica long, także na 64 bitach
        return ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))[:count.value] if size.value == 32 else []
    finally:
        x.XFree(data)


def _ours(x, display, window):
    hint = _ClassHint()
    if not x.XGetClassHint(display, window, ctypes.byref(hint)):
        return False
    names = []
    for value in (hint.name, hint.kind):
        if value:
            names.append(ctypes.string_at(value))
            x.XFree(value)
    return WM_CLASS.encode() in names


def _windows(action):
    """'pokaz', okno.MINIMIZE albo okno.CLOSE dla okien z naszą klasą. Zwraca, ile ich było."""
    try:
        x = _xlib()
    except (OSError, AttributeError):
        return 0
    display = x.XOpenDisplay(None)
    if not display:
        return 0
    found = 0
    try:
        x.XSetErrorHandler(_ignore_error)
        root = x.XDefaultRootWindow(display)
        for window in _clients(x, display, root):
            if not _ours(x, display, window):
                continue
            found += 1
            if action == okno.MINIMIZE:
                x.XIconifyWindow(display, window, x.XDefaultScreen(display))
                continue
            name = b'_NET_CLOSE_WINDOW' if action == okno.CLOSE else b'_NET_ACTIVE_WINDOW'
            event = _Event()
            event.message.type = 33  # ClientMessage
            event.message.window = window
            event.message.message_type = x.XInternAtom(display, name, 0)
            event.message.format = 32
            # „od paska zadań” (2), żeby pulpit nie uznał tego za kradzież fokusu
            event.message.data[0 if action != okno.CLOSE else 1] = 2
            # SubstructureNotifyMask | SubstructureRedirectMask: tak polecenia trafiają do menedżera okien
            x.XSendEvent(display, root, 0, 1 << 19 | 1 << 20, ctypes.byref(event))
        x.XSync(display, 0)
    finally:
        x.XCloseDisplay(display)
    return found
