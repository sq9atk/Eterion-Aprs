import base64
import os
import shutil
import tempfile
import unittest

from eterion import library

JPG = b'\xff\xd8\xff\xe0miniatura'
PNG = b'\x89PNG\r\n\x1a\noryginal'


def b64(data):
    return base64.b64encode(data).decode()


class Library(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def test_zapis_bez_powtorek_i_usuwanie(self):
        name = library.add(self.dir, 'Zdjęcie łąki/../.png', b64(PNG), b64(JPG))
        self.assertEqual(library.add(self.dir, 'inna.png', b64(PNG), b64(JPG)), name)
        self.assertEqual(library.entries(self.dir), [{'name': name, 'title': library.NAME.match(name).group(2)}])
        self.assertTrue(name.endswith('.png') and 'Zdjecie laki' in name, name)
        self.assertEqual(library.read(self.dir, name), (PNG, 'image/png'))
        self.assertEqual(library.read(self.dir, name, True), (JPG, 'image/jpeg'))
        library.remove(self.dir, name)
        self.assertEqual(library.entries(self.dir), [])
        self.assertFalse(os.listdir(os.path.join(self.dir, 'mini')))

    def test_zle_dane(self):
        for data, thumb in ((b64(b'<html>'), b64(JPG)), (b64(PNG), b64(PNG)), ('!!', b64(JPG)), (None, b64(JPG))):
            self.assertRaises(ValueError, library.add, self.dir, 'x', data, thumb)
        self.assertIsNone(library.read(self.dir, '../u.json'))
