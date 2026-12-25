# Buduje eterion/static/mapa-rzezba (cieniowana rzeźba terenu dla mapy prostej i wektorowej) z modelu
# wysokości Copernicus GLO-90 (© DLR e.V. 2010-2014 i © Airbus Defence and Space GmbH 2014-2018, udostępniany
# przez Unię Europejską i ESA). Kafelki pobiera do katalogu dem/ w bieżącym. Potrzebne: numpy, pillow,
# tifffile, imagecodecs.
# Obrazki to sam cień i światło (czerń albo biel z przezroczystością), płasko = przezroczyste, więc pasują
# do każdej palety. Komórki jak w mapa-prosta.
import json, os, urllib.request, urllib.error, numpy as np, tifffile
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, '..', 'eterion', 'static')
OUT = os.path.join(STATIC, 'mapa-rzezba')
with open(os.path.join(STATIC, 'mapa-prosta', 'spis.json')) as f:
    SPIS = json.load(f)
W, S, DX, DY = (SPIS[k] for k in ('w', 's', 'dx', 'dy'))
E, N = 24.4, 55.0
PX, PY = 400, 720  # pikseli na stopień: ok. 160 m


def tile(lat, lon):
    name = 'Copernicus_DSM_COG_30_N%02d_00_E%03d_00_DEM' % (lat, lon)
    path = os.path.join('dem', name + '.tif')
    if not os.path.exists(path):
        try:
            urllib.request.urlretrieve('https://copernicus-dem-90m.s3.amazonaws.com/%s/%s.tif' % (name, name), path + '.part')
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):  # samo morze nie ma kafelka
                return None
            raise
        os.rename(path + '.part', path)
    return tifffile.imread(path)


def mosaic():
    out = np.zeros((int(round((N - S) * PY)), int(round((E - W) * PX))), np.float32)
    lats = N - (np.arange(out.shape[0]) + .5) / PY
    lons = W + (np.arange(out.shape[1]) + .5) / PX
    for lat in range(int(S), int(np.ceil(N))):
        for lon in range(int(W), int(np.ceil(E))):
            data = tile(lat, lon)
            if data is None:
                continue
            rows = np.where((lats >= lat) & (lats < lat + 1))[0]
            cols = np.where((lons >= lon) & (lons < lon + 1))[0]
            if not len(rows) or not len(cols):
                continue
            big = Image.fromarray(data.astype(np.float32))
            part = np.asarray(big.resize((PX, PY), Image.BOX))
            out[np.ix_(rows, cols)] = part[np.ix_(((lat + 1 - lats[rows]) * PY).astype(int).clip(0, PY - 1),
                                                  ((lons[cols] - lon) * PX).astype(int).clip(0, PX - 1))]
    return out


def shade(height, px, py, exaggerate):
    lats = N - (np.arange(height.shape[0]) + .5) / py
    dy, dx = np.gradient(height)
    dx = dx * exaggerate / (111320 * np.cos(np.radians(lats))[:, None] / px)
    dy = dy * exaggerate / (111320 / py)
    # słońce z północnego zachodu, 45 stopni nad horyzontem; wiersze rosną na południe
    sun = (-.5, .5, .7071)  # wschód, północ, góra
    light = (-dx * sun[0] + dy * sun[1] + sun[2]) / np.sqrt(dx * dx + dy * dy + 1)
    return light - sun[2]


def picture(d):
    dark = np.clip(-d * 1.1, 0, .55)
    bright = np.clip(d * 1.6, 0, .4)
    alpha = np.where(d < 0, dark, bright)
    alpha = (np.round(alpha * 255 / 14) * 14).astype(np.uint8)  # mniej poziomów, mniejsze pliki
    tone = np.where((d > 0) & (alpha > 0), 255, 0).astype(np.uint8)
    return Image.fromarray(np.dstack([tone, alpha]), 'LA')


os.makedirs('dem', exist_ok=True)
os.makedirs(OUT, exist_ok=True)
height = mosaic()
full = shade(height, PX, PY, 5)
for name in SPIS['komorki']:
    i, j = map(int, name.split('_'))
    x, y = int(round(i * DX * PX)), int(round((N - S - (j + 1) * DY) * PY))
    w, h = int(round(DX * PX)), int(round(DY * PY))
    part = np.zeros((h, w), np.float32)
    ys, xs = max(0, y), max(0, x)
    cut = full[ys:y + h, xs:x + w]
    part[ys - y:ys - y + cut.shape[0], xs - x:xs - x + cut.shape[1]] = cut
    picture(part).save(os.path.join(OUT, name + '.png'), optimize=True)
small = np.asarray(Image.fromarray(height).resize((height.shape[1] // 4, height.shape[0] // 4), Image.BOX))
picture(shade(small, PX / 4, PY / 4, 9)).save(os.path.join(OUT, 'ogolna.png'), optimize=True)
