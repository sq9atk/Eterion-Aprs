"""Uruchamia od nowa działający program, żeby po instalacji paczki od razu pracował w nowej wersji.

Woła to postinst z tools/deb.sh, jako root. Dotyczy tylko programu uruchomionego z tej instalacji, nie kopii ze źródeł
ani z katalogu domowego. Niepowodzenie nie może zepsuć instalacji.
"""
import json
import os
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OTHERS = ('--ikona', '--samo-okno', '--zamknij-okno', '--zminimalizuj-okno', '--pobierz-mape')  # to nie jest sam program


def ports(proc='/proc', root=ROOT):
    """Porty stron programów uruchomionych z katalogu `root`."""
    found = set()
    for name in os.listdir(proc):
        if not name.isdigit():
            continue
        try:
            with open(os.path.join(proc, name, 'cmdline'), 'rb') as f:
                words = f.read().decode('utf-8', 'replace').split('\0')
            with open(os.path.join(proc, name, 'environ'), 'rb') as f:
                here = ('PYTHONPATH=' + root).encode() in f.read().split(b'\0')
        except OSError:
            continue
        if not here or 'eterion' not in words or words[words.index('eterion') - 1] != '-m' or any(o in words for o in OTHERS):
            continue
        port = '8073'
        for word, following in zip(words, words[1:] + ['']):
            if word == '--port':
                port = following
            elif word.startswith('--port='):
                port = word[7:]
        if port.isdigit():
            found.add(int(port))
    return found


def ask(port, path, data=None):
    request = urllib.request.Request('http://127.0.0.1:{}{}'.format(port, path), data and json.dumps(data).encode(),
                                     {'Content-Type': 'application/json'})
    answer = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=5)
    try:
        return json.loads(answer.read().decode('utf-8'))
    finally:
        answer.close()


def restart(port):
    """True, gdy program przyjął polecenie."""
    if ask(port, '/tryb/aktualizacja').get('busy'):
        return False  # aktualizuje się sam i sam się uruchomi, gdy instalacja się skończy; wcześniej by ją przerwał
    try:
        ask(port, '/tryb/restart', {'what': 'program'})
    except urllib.error.HTTPError as e:
        # wydanie 1.4.1 i starsze zna tylko ten adres, a w trybie interfejs dotyczy on komputera z radiem
        if e.code != 404 or ask(port, '/tryb/stan').get('mode') == 'interfejs':
            raise
        ask(port, '/api/serwer', {'what': 'program'})
    return True


def main():
    for port in sorted(ports()):
        try:
            if restart(port):
                print('Eterion APRS uruchamia się ponownie w nowej wersji.')
        except (OSError, ValueError):
            print('Eterion APRS działa jeszcze w starej wersji. Uruchom go ponownie z menu ikony przy zegarze.')


if __name__ == '__main__':
    main()
