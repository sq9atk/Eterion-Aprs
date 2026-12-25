"""Restart komputera, na którym działa program, przez systemd-logind. Hasła nie pyta: pozwala na to
system, gdy użytkownik jest zalogowany na pulpicie. Wyłączania celowo nie ma, bo zdalnie nikt by go już nie włączył."""
import shutil
import subprocess

LOGIND = ['dbus-send', '--system', '--print-reply', '--dest=org.freedesktop.login1', '/org/freedesktop/login1']
MANAGER = 'org.freedesktop.login1.Manager.'


def _call(*arguments):
    """Odpowiedź albo None, gdy system odmówił."""
    if not shutil.which('dbus-send'):
        return None
    try:
        return subprocess.check_output(LOGIND + list(arguments), stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       timeout=10).decode('utf-8', 'replace')
    except (OSError, subprocess.SubprocessError):
        return None


def can_reboot():
    return '"yes"' in (_call(MANAGER + 'CanReboot') or '')


def reboot():
    """False, gdy system odmówił."""
    return can_reboot() and _call(MANAGER + 'Reboot', 'boolean:false') is not None
