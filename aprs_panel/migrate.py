"""Przeniesienie danych ze starych katalogów (do wersji 0.22) do ~/.eterion.

Niczego nie nadpisuje. W miejscu starych katalogów ustawień i danych zostają dowiązania do nowego,
żeby działały dotychczasowe skrypty startowe i powrót do starszej wersji.
"""
import os
import re
import shutil

from . import config

JOURNAL = re.compile(r'^(ramki|stacje)-\d{4}-\d\d-\d\d\.log$')
SIDE = ('-journal', '-wal', '-shm')  # pliki SQLite, które muszą iść razem z bazą


def run():
    """Przy błędzie rzuca OSError: lepiej nie startować, niż zacząć z pustymi ustawieniami."""
    os.makedirs(config.DIR, mode=0o700, exist_ok=True)
    os.chmod(config.DIR, 0o700)  # hasło poczty i klucz SSH
    for old in (config.OLD_CONFIG_DIR, config.OLD_DATA_DIR):
        _directory(old, config.DIR)
    _journal(config.OLD_LOG_DIR, config.LOG_DIR)


def _directory(old, new):
    if not os.path.isdir(old) or os.path.realpath(old) == os.path.realpath(new):
        return
    skipped = set()
    for name in sorted(os.listdir(old)):  # baza jest przed swoimi plikami pomocniczymi
        source, target = os.path.join(old, name), os.path.join(new, name)
        base = next((name[:-len(s)] for s in SIDE if name.endswith(s)), None)
        if base in skipped:
            continue
        if os.path.lexists(target):
            # nowy skrypt startowy mógł już założyć swoją blokadę i logi w ~/.eterion
            if name.endswith('.lock'):
                os.remove(source)
                continue
            if '.log' in name and not os.path.lexists(target + '.stare'):
                target += '.stare'
            else:
                skipped.add(name)
                print('Zostawiam {}, bo {} już istnieje'.format(source, target))
                continue
        shutil.move(source, target)
        print('Przeniesiono {} do {}'.format(source, target))
    if not os.path.islink(old) and not os.listdir(old):
        os.rmdir(old)
        os.symlink(new, old)


def _journal(old, new):
    """Tylko pliki dziennika: w ~/aprs-panel może leżeć też coś innego."""
    if not os.path.isdir(old):
        return
    names = [n for n in os.listdir(old) if JOURNAL.match(n)]
    if not names:
        return
    os.makedirs(new, exist_ok=True)
    for name in names:
        source, target = os.path.join(old, name), os.path.join(new, name)
        if os.path.exists(target):  # ten sam dzień po powrocie do starszej wersji
            with open(source, 'rb') as f, open(target, 'ab') as out:
                shutil.copyfileobj(f, out)
            os.remove(source)
        else:
            shutil.move(source, target)
    print('Przeniesiono dziennik z {} do {}'.format(old, new))
    if not os.listdir(old):
        os.rmdir(old)
