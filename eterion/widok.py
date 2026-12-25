"""Stan kontrolek okna na tym komputerze (plik widok.json obok ustawień)."""
import json
import os

from . import config


def _path():
    return os.path.join(config.DIR, 'widok.json')


def _clean(data):
    if not isinstance(data, dict):
        return {}
    return dict((k, v) for k, v in data.items() if len(k) <= 40 and isinstance(v, str) and len(v) <= 2000)


def load():
    try:
        with open(_path(), encoding='utf-8') as f:
            return _clean(json.load(f))
    except (OSError, ValueError):
        return {}


def save(data):
    os.makedirs(config.DIR, exist_ok=True)
    temporary = _path() + '.tmp'
    with open(temporary, 'w', encoding='utf-8') as f:
        json.dump(_clean(data), f)
    os.replace(temporary, _path())
