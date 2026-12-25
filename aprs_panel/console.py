"""Konsola Direwolfa: czyta to, co skrypt aprs-start zapisuje do pliku direwolf.log."""
import os

LIMIT = 65536  # bajtów w jednej odpowiedzi; przy pierwszym czytaniu to koniec pliku


def read(path, position=None, file_id=None):
    """Nowe pełne linie od `position`. Po wymianie lub wyczyszczeniu pliku zaczyna od jego końca."""
    try:
        with open(path, 'rb') as f:
            stat = os.fstat(f.fileno())
            current = str(stat.st_ino)
            reset = position is None or file_id != current or position > stat.st_size
            start = position
            if reset or stat.st_size - position > LIMIT:  # za duża zaległość: tylko koniec
                reset, start = True, max(0, stat.st_size - LIMIT)
            # bajt przed początkiem mówi, czy zaczynamy od pełnej linii
            f.seek(start - 1 if reset and start else start)
            whole = not (reset and start) or f.read(1) == b'\n'
            data = f.read(LIMIT)
    except (IOError, OSError):
        return {'exists': False, 'path': path, 'lines': [], 'pos': 0, 'id': '', 'reset': True, 'time': 0}
    if not whole:
        cut = data.find(b'\n') + 1
        start, data = start + cut, data[cut:]
    end = data.rfind(b'\n') + 1
    if not end and len(data) == LIMIT:
        end = LIMIT  # jedna ogromna linia nie może zatrzymać podglądu
    text = data[:end].decode('utf-8', 'replace')
    lines = text.split('\n')
    if lines[-1] == '':
        lines.pop()
    return {'exists': True, 'path': path, 'lines': [line.rstrip('\r') for line in lines],
            'pos': start + end, 'id': current, 'reset': reset, 'time': int(stat.st_mtime)}
