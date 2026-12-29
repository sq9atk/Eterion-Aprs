"""Dziennik w plikach tekstowych: zostaje na dysku po zamknięciu programu."""
import os
import re
import time


def _clean(text):
    return ''.join(c if c.isprintable() else '.' for c in str(text))


class Journal(object):
    """Osobny plik na każdy dzień: ramki-RRRR-MM-DD.log i stacje-RRRR-MM-DD.log."""

    def __init__(self, path):
        self.path = path
        self.failed = False

    def _write(self, kind, ts, fields):
        when = time.localtime(ts)
        name = '{}-{}.log'.format(kind, time.strftime('%Y-%m-%d', when))
        line = '\t'.join([time.strftime('%Y-%m-%d %H:%M:%S', when)] + [_clean(f) for f in fields])
        try:
            os.makedirs(self.path, exist_ok=True)
            with open(os.path.join(self.path, name), 'a', encoding='utf-8') as f:
                f.write(line + '\n')
            self.failed = False
        except OSError as e:  # pełny dysk nie może zatrzymać odbioru
            if not self.failed:
                print('Nie mogę pisać dziennika: {}'.format(e))
            self.failed = True

    def frame(self, ts, source, raw):
        self._write('ramki', ts, (source, raw))

    def wipe_frames(self):
        """Kasuje pliki z ramkami ze wszystkich dni; stacje zostają. Zwraca, ile bajtów ubyło."""
        freed = 0
        for name in os.listdir(self.path) if os.path.isdir(self.path) else ():
            if re.match(r'ramki-\d{4}-\d\d-\d\d\.log$', name):
                path = os.path.join(self.path, name)
                size = os.path.getsize(path)
                os.remove(path)
                freed += size
        return freed

    def station(self, station):
        """Wołane, gdy stacja pojawia się na liście."""
        position = '{:.5f} {:.5f}'.format(station['lat'], station['lon']) if 'lat' in station else 'bez pozycji'
        self._write('stacje', station['ts'], (
            station['name'], ','.join(sorted(station['heard'])), position,
            station.get('comment') or station.get('status') or ''))
