"""Dźwięki na komputerze, przy którym siedzi użytkownik: przez kartę dźwiękową (paplay, aplay)
albo przez głośniczek komputera (PC speaker)."""
import os
import shutil
import struct
import subprocess
import threading
import time

from . import config

KINDS = ('wiadomosc', 'pakiet', 'nadawanie')
HERE = os.path.dirname(os.path.abspath(__file__))
OWN = os.path.join(config.DIR, 'dzwieki')  # tu użytkownik może podłożyć własne pliki
SPEAKER = '/dev/input/by-path/platform-pcspkr-event-spkr'
SPEAKER_DEVICE = '/sys/bus/platform/devices/pcspkr'
SCRIPT = os.path.join(HERE, 'glosniczek.sh')
EV_SND, SND_TONE = 0x12, 0x02
HZ, SECONDS = 1000, 0.06

_playing = {}
_play_lock = threading.Lock()
_speaker_lock = threading.Lock()


def _player():
    return shutil.which('paplay') or shutil.which('aplay')


def speaker_state():
    """'brak': komputer nie ma głośniczka, 'wymaga': trzeba go udostępnić skryptem, 'gotowy'."""
    if os.access(SPEAKER, os.W_OK):
        return 'gotowy'
    return 'wymaga' if os.path.exists(SPEAKER) or os.path.exists(SPEAKER_DEVICE) else 'brak'


def status():
    return {'player': bool(_player()), 'speaker': speaker_state(), 'command': 'sudo sh ' + SCRIPT,
            'own': [k for k in KINDS if os.path.isfile(os.path.join(OWN, k + '.wav'))]}


def sound_file(kind, theme):
    own = os.path.join(OWN, kind + '.wav')
    if os.path.isfile(own):
        return own
    return os.path.join(HERE, 'wav', 'wojskowy' if theme == 'wojskowy' else 'zwykly', kind + '.wav')


def _write(f, hz):
    f.write(struct.pack('llHHi', 0, 0, EV_SND, SND_TONE, hz))  # struct input_event


def beep(wait):
    """wait: czy poczekać, gdy poprzednie piknięcie jeszcze trwa (pakiety można zgubić)."""
    if not _speaker_lock.acquire(wait):
        return
    try:
        with open(SPEAKER, 'wb', buffering=0) as f:
            _write(f, HZ)
            try:
                time.sleep(SECONDS)
            finally:
                _write(f, 0)
        time.sleep(SECONDS)  # przerwa, żeby dwa piknięcia się nie zlały
    except OSError:
        pass  # brak uprawnień: stan widać w Ustawieniach
    finally:
        _speaker_lock.release()


def play(kind, theme=None, speaker=False):
    """Nie czeka na koniec dźwięku. Zwraca False, gdy nie ma czym zagrać."""
    if kind not in KINDS:
        return False
    if speaker:
        if speaker_state() != 'gotowy':
            return False
        thread = threading.Thread(target=beep, args=(kind != 'pakiet',), name='pisk')
        thread.daemon = True
        thread.start()
        return True
    player = _player()
    if not player:
        return False
    with _play_lock:
        old = _playing.get(kind)
        if old and old.poll() is None:
            return True  # ten sam dźwięk jeszcze gra: nie mnożymy procesów
        args = [player, sound_file(kind, theme)]
        if os.path.basename(player) == 'aplay':
            args.insert(1, '-q')
        try:
            _playing[kind] = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL)
        except OSError:
            return False
    return True
