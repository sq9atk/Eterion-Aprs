"""Polecenia między stroną a oknem programu: obie strony muszą znać te same nazwy."""
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'eterion')


def commands(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8') as f:
        return set(re.findall(r"'(okno[A-Z]\w+)'", f.read()))


class Window(unittest.TestCase):
    def test_page_uses_only_known_commands(self):
        self.assertTrue(commands('okno.py'))
        self.assertEqual(commands('static', 'okno.js'), commands('okno.py'))

    def test_frame_option_is_remembered(self):
        with open(os.path.join(ROOT, 'static', 'tryb', 'widok.js'), encoding='utf-8') as f:
            self.assertIn("'ramka'", f.read())


if __name__ == '__main__':
    unittest.main()
