# Buduje eterion/static/mapa-tereny (lasy, łąki i zabudowa pod mapą wektorową, „Detale” +3) z teren*.parquet
# w bieżącym katalogu (Overture Maps, pokrycie terenu z ESA WorldCover; pobiera je: mapa_pobierz.py teren).
# Potrzebne: pyarrow, shapely 2, numpy, pillow.
# Obrazki zamiast wielokątów, bo tych są miliony punktów. Piksel to numer rodzaju: 0 pole albo nic, 1 las,
# 2 łąka i zarośla, 3 zabudowa; kolory daje tereny.js. Komórki jak w mapa-prosta.
import glob, json, os, numpy as np, pyarrow.parquet as pq, shapely
from concurrent.futures import ProcessPoolExecutor
from PIL import Image, ImageDraw

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'eterion', 'static')
OUT = os.path.join(STATIC, 'mapa-tereny')
with open(os.path.join(STATIC, 'mapa-prosta', 'spis.json')) as f:
    SPIS = json.load(f)
W, S, DX, DY = (SPIS[k] for k in ('w', 's', 'dx', 'dy'))
E, N = 24.4, 55.0
KIND = {'forest': 1, 'grass': 2, 'shrub': 2, 'wetland': 2, 'moss': 2, 'urban': 3}
PX, PY = 800, 1440  # pikseli na stopień: ok. 80 m


def draw(w, n, wide, high, px, py, kinds, shapes):
    """Obrazek od punktu (w, n) na wschód i południe, rysowany dwa razy większy i zmniejszany do rodzaju, którego jest najwięcej."""
    counts = []
    for kind in (1, 2, 3):
        img = Image.new('L', (wide * 2, high * 2))
        for g in shapes[kinds == kind]:
            for p in getattr(g, 'geoms', [g]):
                if p.geom_type != 'Polygon':
                    continue
                box = p.bounds
                x0, y0 = int((box[0] - w) * px * 2) - 1, int((n - box[3]) * py * 2) - 1
                size = (int((box[2] - box[0]) * px * 2) + 4, int((box[3] - box[1]) * py * 2) + 4)
                part = Image.new('1', size)  # osobno, żeby dziura nie wycięła sąsiada
                pen = ImageDraw.Draw(part)
                for k, r in enumerate([p.exterior] + list(p.interiors)):
                    at = shapely.get_coordinates(r)
                    pen.polygon(list(zip((at[:, 0] - w) * px * 2 - x0, (n - at[:, 1]) * py * 2 - y0)), fill=0 if k else 1)
                img.paste(255, (x0, y0), part)
        a = (np.asarray(img) > 0).astype(np.uint8)
        counts.append(a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2])
    counts = np.stack(counts)
    return np.where(counts.max(0) >= 2, counts.argmax(0) + 1, 0).astype(np.uint8)


def save(name, data):
    img = Image.fromarray(data, 'P')
    img.putpalette([0, 0, 0, 0, 128, 0, 160, 200, 80, 160, 160, 160])
    img.save(os.path.join(OUT, name + '.png'), optimize=True, bits=2)


def load(box):
    kinds, shapes = [], []
    for path in sorted(glob.glob('teren*.parquet')):
        for t in pq.ParquetFile(path).iter_batches(20000):  # po kawałku, całość zajęłaby kilka gigabajtów
            g = shapely.from_wkb(t.column('geometry').to_numpy(zero_copy_only=False))
            b = shapely.bounds(g)
            hit = (b[:, 0] < box[2]) & (b[:, 2] > box[0]) & (b[:, 1] < box[3]) & (b[:, 3] > box[1])
            g = shapely.clip_by_rect(g[hit], *box)
            k = np.array([KIND[s] for s in t.column('subtype').to_pylist()], int)[hit]
            full = ~shapely.is_empty(g)
            kinds.append(k[full])
            shapes.append(g[full])
    return np.concatenate(kinds), np.concatenate(shapes)


def column(i):
    """Cała kolumna komórek naraz; oddaje ją pomniejszoną do obrazka przeglądowego."""
    w, rows = W + i * DX, int(round((N - S) / DY + .49))
    kinds, shapes = load((w - .001, S - .001, w + DX + .001, S + rows * DY + .001))
    b, small = shapely.bounds(shapes), []
    for j in range(rows):
        s = S + j * DY
        hit = (b[:, 1] < s + DY) & (b[:, 3] > s)
        data = draw(w, s + DY, int(round(DX * PX)), int(round(DY * PY)), PX, PY, kinds[hit], shapes[hit])
        if '%d_%d' % (i, j) in SPIS['komorki']:
            save('%d_%d' % (i, j), data)
        # przeglądowy: w oczku 5 na 5 rodzaj, którego jest najwięcej
        a = data.reshape(data.shape[0] // 5, 5, data.shape[1] // 5, 5)
        small.append(np.stack([(a == k).sum((1, 3)) for k in range(4)]).argmax(0).astype(np.uint8))
    return np.vstack(small[::-1])


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        whole = np.hstack(list(pool.map(column, range(int(np.ceil((E - W) / DX - 1e-9))))))
    high, wide = int(round((N - S) * PY / 5)), int(round((E - W) * PX / 5))
    save('ogolna', whole[whole.shape[0] - high:, :wide])
