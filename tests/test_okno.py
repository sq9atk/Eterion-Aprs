"""Polecenia między stroną a oknem programu: obie strony muszą znać te same nazwy."""
import os
import re
import tempfile
import unittest
from unittest import mock

from eterion import okno

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'eterion')


def commands(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8') as f:
        return set(re.findall(r"'(okno[A-Z]\w+)'", f.read()))


class Window(unittest.TestCase):
    def test_page_uses_only_known_commands(self):
        self.assertTrue(commands('okno.py'))
        self.assertEqual(commands('static', 'okno.js'), commands('okno.py'))

    def test_edge_takes_only_a_color(self):
        with open(os.path.join(ROOT, 'static', 'okno.js'), encoding='utf-8') as f:
            self.assertIn("'APRS-BRZEG '", f.read())
        self.assertEqual(okno.EDGE_MESSAGE.match('APRS-BRZEG rgb(7, 26, 41)').group(1), 'rgb(7, 26, 41)')
        for other in ('', 'Na pewno?', 'APRS-BRZEG rgba(0, 0, 0, 0)', 'APRS-BRZEG red; } * { color: red'):
            self.assertIsNone(okno.EDGE_MESSAGE.match(other))

    def test_theme_frame_colors_are_long_hex(self):
        with open(os.path.join(ROOT, 'static', 'style.css'), encoding='utf-8') as f:
            colors = re.findall(r'--ramka:\s*([^;}]+)', f.read())
        self.assertTrue(colors)
        for color in colors:  # okno.js czyta po dwie cyfry na składową
            self.assertRegex(color.strip(), r'^#[0-9a-fA-F]{6}$')

    def test_list_grows_away_from_its_field(self):
        self.assertEqual(okno.list_place(100, 150, 174, 90, 0, 1000), (100, 174))   # w dół
        self.assertEqual(okno.list_place(700, 150, 174, 870, 0, 1000), (676, 174))  # nad polem: w górę
        self.assertEqual(okno.list_place(900, 80, 174, 890, 0, 1000), (708, 174))   # na dole za mało miejsca
        self.assertEqual(okno.list_place(340, 152, 466, 320, 0, 480), (0, 312))     # nigdzie się nie mieści
        self.assertEqual(okno.list_place(100, 150, 950, 90, 0, 1000), (100, 900))
        self.assertEqual(okno.list_place(900, 80, 174, 300, 0, 1000), (726, 174))   # otwarta z klawiatury

    def test_place_fits_the_screens(self):
        one, two = (0, 30, 1440, 870), (1440, 0, 1920, 1080)
        self.assertEqual(okno.fit_place(200, 100, 900, 600, [one]), (200, 100, 900, 600))
        self.assertEqual(okno.fit_place(1200, 700, 900, 600, [one]), (1200, 700, 900, 600))  # wystaje, ale da się chwycić
        self.assertEqual(okno.fit_place(1500, 50, 1000, 800, [one, two]), (1500, 50, 1000, 800))
        self.assertEqual(okno.fit_place(1500, 50, 1000, 800, [one]), (220, 65, 1000, 800))   # drugiego ekranu już nie ma
        self.assertEqual(okno.fit_place(200, -300, 900, 600, [one]), (270, 165, 900, 600))   # góra poza ekranem
        self.assertEqual(okno.fit_place(0, 30, 1900, 1000, [one]), (0, 30, 1440, 870))       # mniejsza rozdzielczość

    def test_place_is_remembered(self):
        place = {'x': -5, 'y': 40, 'width': 900, 'height': 600, 'maximized': False, 'full': False, 'frameless': True}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(okno.config, 'DIR', folder):
            self.assertIsNone(okno.load_place())
            okno.save_place(place)
            self.assertEqual(okno.load_place(), place)
            for broken in ('', '[]', '{"x": null}', '{"x": 1, "y": 1, "width": 0, "height": 5}'):
                with open(okno._place_path(), 'w') as f:
                    f.write(broken)
                self.assertIsNone(okno.load_place())

    def test_zoom(self):
        self.assertEqual([okno.next_zoom(1.0, 1), okno.next_zoom(2.0, 1), okno.next_zoom(0.5, -1), okno.next_zoom(1.7, 0)],
                         [1.1, 2.0, 0.5, 1.0])
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(okno.config, 'DIR', folder):
            self.assertEqual(okno.load_zoom(), 1.0)
            okno.save_zoom(1.3)
            self.assertEqual(okno.load_zoom(), 1.3)

    def test_frame_option_is_remembered(self):
        with open(os.path.join(ROOT, 'static', 'tryb', 'widok.js'), encoding='utf-8') as f:
            self.assertIn("'ramka'", f.read())


if __name__ == '__main__':
    unittest.main()


class Edge(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'okno.json')
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
            with mock.patch.object(okno, '_place_path', return_value=path):
                return okno.load_place()

    def test_remembers_last_color_and_drops_bad_ones(self):
        base = '"x": 1, "y": 2, "width": 300, "height": 200'
        self.assertEqual(self.load('{%s, "edge": "rgb(1, 2, 3)"}' % base)['edge'], 'rgb(1, 2, 3)')
        self.assertNotIn('edge', self.load('{%s}' % base))
        self.assertNotIn('edge', self.load('{%s, "edge": "red; } * {"}' % base))
