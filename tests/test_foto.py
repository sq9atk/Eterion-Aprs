import json
import os
import shutil
import subprocess
import unittest

FOTO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'eterion', 'static', 'foto.js')
NODE = shutil.which('node') or shutil.which('nodejs')
W, H = 48, 32
RUN = """
global.window = {};
require(process.argv[1]);
var jobs = JSON.parse(process.argv[2]);
console.log(JSON.stringify(jobs.map(function (j) {
  return window.Foto.dots(j[0], %d, %d, j[1], j[2], j[3], j[4]).map(Number);
})));
""" % (W, H)


@unittest.skipUnless(NODE, 'bez Node nie ma czym uruchomić foto.js')
class FotoTest(unittest.TestCase):
    def dots(self, jobs):
        out = json.loads(subprocess.check_output([NODE, '-e', RUN, FOTO, json.dumps(jobs)]).decode())
        for black in out:
            self.assertEqual(len(black), W * H)
        return out

    def test_jasnosc_zmienia_zdjecie(self):
        ramp = [x * 255 // (W - 1) for _ in range(H) for x in range(W)]
        pure = [255 * (x // 8 % 2) for _ in range(H) for x in range(W)]  # sama czerń i biel
        for photo in (ramp, pure):
            for way in ('zdjecie', 'bayer', 'plamy'):
                count = [sum(b) for b in self.dots([[photo, way, light, 50] for light in (-100, -40, 0, 40, 100)])]
                self.assertEqual(count, sorted(count, reverse=True))
                self.assertGreater(count[0], count[2])
                self.assertGreater(count[2], count[4])

    def test_stopnie_szarosci(self):
        ramp = [x * 255 // (W - 1) for _ in range(H) for x in range(W)]
        for way in ('zdjecie', 'bayer', 'plamy'):
            for levels in (3, 6):
                got = self.dots([[ramp, way, 0, 0, levels]])[0]
                self.assertEqual(sorted(set(got)), list(range(levels)))
                self.assertGreater(sum(got[::W]), sum(got[W - 1::W]))  # 0 biały, więc ciemny brzeg ma więcej

    def test_szczegoly_w_cieniu(self):
        # lewa połowa w cieniu, prawa w słońcu, w obu te same słabe paski
        photo = [(30 if x < W // 2 else 220) + 12 * (y // 4 % 2) for y in range(H) for x in range(W)]
        black = self.dots([[photo, 'plamy', 0, 100]])[0]
        for half in (range(4, W // 2 - 8), range(W // 2 + 8, W - 4)):
            rows = [sum(black[y * W + x] for x in half) for y in range(8, H - 8)]
            self.assertEqual((min(rows), max(rows)), (0, len(half)))

    def test_jednolite_zdjecie(self):
        for level in (0, 255):
            for way in ('zdjecie', 'bayer', 'plamy'):
                black = self.dots([[[level] * (W * H), way, 0, 50]])[0]
                self.assertEqual(set(black), {int(level == 0)})
