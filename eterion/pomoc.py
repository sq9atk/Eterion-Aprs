"""Instrukcje PDF: polska i angielska. Leżą obok źródeł (docs/) albo w katalogu dokumentacji z paczki."""
import os
import subprocess

FILES = {'pl': 'instrukcja.pdf', 'en': 'manual.pdf'}
PLACES = (os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs'), '/usr/share/doc/eterion')


def path(lang):
    """Plik PDF w tym języku albo None, gdy go nie ma."""
    return next((p for p in (os.path.join(place, FILES[lang]) for place in PLACES) if os.path.isfile(p)), None)


def show(lang):
    """Otwiera instrukcję w programie do PDF na tym komputerze. Zwraca proces, żeby było komu na niego poczekać."""
    return subprocess.Popen(['xdg-open', path(lang)])
