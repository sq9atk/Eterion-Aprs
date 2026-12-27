"""„Uruchamiaj Eteriona przy starcie systemu”: wpis w ~/.config/autostart.

Komputer z radiem ma już własny (aprs-start, uruchamia też Direwolfa), więc włączamy i wyłączamy ten,
który jest, zamiast dokładać drugi. Niczego nie kasujemy: wyłączony wpis dostaje Hidden=true.
"""
import io
import os
import re
import shutil

from . import config

OURS = re.compile(r'^Exec=.*(aprs-start|aprs-panel|\beterion\b)', re.M)
OFF = re.compile(r'^(Hidden=true|X-(MATE|GNOME)-Autostart-enabled=false)[ \t]*$', re.M | re.I)
OFF_LINE = re.compile(r'^(Hidden|X-(MATE|GNOME)-Autostart-enabled)=.*\n?', re.M)


def _directory():
    base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(config.HOME, '.config')
    return os.path.join(base, 'autostart')


def _entries():
    """(ścieżka, treść) naszych wpisów, najpierw te, które uruchamiają skrypt aprs-start."""
    found = []
    try:
        names = sorted(os.listdir(_directory()))
    except OSError:
        return found
    for name in names:
        if not name.endswith('.desktop'):
            continue
        path = os.path.join(_directory(), name)
        try:
            with io.open(path, encoding='utf-8', errors='replace') as f:
                text = f.read()
        except OSError:
            continue
        if OURS.search(text):
            found.append((path, text))
    return sorted(found, key=lambda e: 'aprs-start' not in e[1])


def enabled():
    return any(not OFF.search(text) for _, text in _entries())


def _command():
    """Na komputerze ze skryptem startowym on, bo uruchamia też Direwolfa."""
    for name in ('aprs-start', 'aprs-start-acer'):
        path = os.path.join(config.HOME, '.local', 'bin', name)
        if os.access(path, os.X_OK):
            return path
    own = os.path.join(config.HOME, '.local', 'bin', 'eterion')
    return own if os.access(own, os.X_OK) else shutil.which('eterion') or 'eterion'


def _write(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def set_enabled(on):
    entries = _entries()
    if on and enabled():
        return
    if on and entries:
        path, text = entries[0]
        _write(path, OFF_LINE.sub('', text))
    elif on:
        os.makedirs(_directory(), exist_ok=True)
        _write(os.path.join(_directory(), 'eterion.desktop'),
               '[Desktop Entry]\nType=Application\nName=Eterion APRS\nComment=Klient APRS / APRS-IS\nExec={}\nTerminal=false\n'.format(_command()))
    else:
        for path, text in entries:
            if not OFF.search(text):
                text = OFF_LINE.sub('', text).rstrip('\n') + '\n'
                # klucz musi trafić do sekcji głównej, a nie za ewentualne sekcje akcji
                _write(path, text.replace('[Desktop Entry]\n', '[Desktop Entry]\nHidden=true\n', 1))
