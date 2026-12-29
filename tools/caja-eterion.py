# -*- coding: utf-8 -*-
"""„Wyślij Eterionem” w menu prawego klawisza na obrazku w Caja (MATE). Paczka kładzie to w
/usr/share/caja-python/extensions; działa z pakietem python3-caja albo python-caja (Python 2, starsze Ubuntu)."""
import subprocess

from gi.repository import Caja, GObject

KINDS = ('image/png', 'image/jpeg', 'image/gif', 'image/bmp', 'image/x-ms-bmp', 'image/webp', 'image/svg+xml')
COMMAND = ['eterion', '--wyslij']


class EterionMenu(GObject.GObject, Caja.MenuProvider):
    def get_file_items(self, window, files):
        if len(files) != 1 or files[0].get_mime_type() not in KINDS:
            return []
        path = files[0].get_location().get_path()
        if not path:  # plik z sieci bez lokalnej ścieżki
            return []
        item = Caja.MenuItem(name='Eterion::wyslij', label='Wyślij Eterionem',
                             tip='Wyślij ten obrazek przez APRS programem Eterion', icon='eterion')
        item.connect('activate', lambda *a: subprocess.Popen(COMMAND + [path]))
        return [item]
