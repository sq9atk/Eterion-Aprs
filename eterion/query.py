"""Zapytania APRS (specyfikacja 1.01, rozdział 15): treść ramki i odstępy między powtórkami."""
from .config import ConfigError

# Ogólne budzą wszystkie stacje w zasięgu, więc odstępy są długie.
GENERAL = ('APRS', 'IGATE', 'WX')
DIRECTED = ('APRSP', 'APRSS', 'APRSD', 'APRSH', 'APRSM', 'APRSO', 'APRST')
GENERAL_SAME = 300  # to samo zapytanie ogólne
GENERAL_ANY = 60  # dowolne inne ogólne
DIRECTED_SAME = 30  # to samo do tej samej stacji


def general(code):
    return '?{}?'.format(code)


def directed(code, to, heard=None):
    """Zapytanie do stacji: wiadomość bez numeru. `heard` to znak, o który pyta ?APRSH."""
    return ':{:<9}:?{}{}'.format(to, code, ' {:<9}'.format(heard) if code == 'APRSH' else '')


def wait(sent, code, to, now):
    """Ile sekund trzeba jeszcze poczekać. `sent` to {(kod, adresat albo None): czas nadania}."""
    left = 0
    for (other, peer), when in sent.items():
        if to is None and peer is None:
            left = max(left, when + (GENERAL_SAME if other == code else GENERAL_ANY) - now)
        elif (other, peer) == (code, to):
            left = max(left, when + DIRECTED_SAME - now)
    return int(left) + 1 if left > 0 else 0


def check(code, to):
    if code not in (GENERAL if to is None else DIRECTED):
        raise ConfigError('Nie ma takiego zapytania')
