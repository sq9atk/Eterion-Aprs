"""Polecenia między stroną a oknem programu: obie strony muszą znać te same nazwy."""
import os
import re
import unittest

from eterion import okno

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'eterion')


def commands(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8') as f:
        return set(re.findall(r"'(okno[A-Z]\w+)'", f.read()))


class Window(unittest.TestCase):
    def test_page_uses_only_known_commands(self):
        self.assertTrue(commands('okno.py'))
        self.assertEqual(commands('static', 'okno.js'), commands('okno.py'))

    def test_list_grows_away_from_its_field(self):
        self.assertEqual(okno.list_place(100, 150, 174, 90, 0, 1000), (100, 174))   # w dół
        self.assertEqual(okno.list_place(700, 150, 174, 870, 0, 1000), (676, 174))  # nad polem: w górę
        self.assertEqual(okno.list_place(900, 80, 174, 890, 0, 1000), (708, 174))   # na dole za mało miejsca
        self.assertEqual(okno.list_place(340, 152, 466, 320, 0, 480), (0, 312))     # nigdzie się nie mieści
        self.assertEqual(okno.list_place(100, 150, 950, 90, 0, 1000), (100, 900))
        self.assertEqual(okno.list_place(900, 80, 174, 300, 0, 1000), (726, 174))   # otwarta z klawiatury

    def test_frame_option_is_remembered(self):
        with open(os.path.join(ROOT, 'static', 'tryb', 'widok.js'), encoding='utf-8') as f:
            self.assertIn("'ramka'", f.read())


if __name__ == '__main__':
    unittest.main()
