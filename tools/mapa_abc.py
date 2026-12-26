#!/usr/bin/env python3
"""Świat do kolorów mapy „ABC krótkofalowca”: lądy, strefy CQ i prefiksy.

    python3 tools/mapa_abc.py countries-50m.json cqzones.geojson eterion/static/mapa-abc.json

Lądy i granice: npm world-atlas 2.0.2 (Natural Earth, domena publiczna).
Strefy CQ: github.com/HB9HIL/hamradio-zones-geojson (MIT).
"""
import json
import sys

PREFIKSY = """
64 -152 KL7 ALASKA;60 -110 VE KANADA;72 -40 OX GRENLANDIA;65 -18 TF ISLANDIA;39 -98 K W USA;23 -103 XE MEKSYK
22 -79 CO KUBA;19 -70 HI DOMINIKANA;15 -90 TG GWATEMALA;10 -84 TI KOSTARYKA;7 -66 YV WENEZUELA;4 -73 HK KOLUMBIA
-1 -78 HC EKWADOR;-10 -75 OA PERU;-17 -65 CP BOLIWIA;-10 -52 PY BRAZYLIA;-23 -59 ZP PARAGWAJ;-33 -56 CX URUGWAJ
-35 -65 LU ARGENTYNA;-30 -71 CE CHILE;4 -53 FY GUJANA FR.
52 19 SP POLSKA;51 10 DL NIEMCY;47 2 F FRANCJA;54 -2 G ANGLIA;53 -8 EI IRLANDIA;40 -4 EA HISZPANIA
39.5 -8 CT PORTUGALIA;43 12 I WŁOCHY;52 5.5 PA HOLANDIA;50.6 4.6 ON BELGIA;47 8 HB SZWAJCARIA;47.5 14 OE AUSTRIA
49.8 15.5 OK CZECHY;48.7 19.5 OM SŁOWACJA;47 19.5 HA WĘGRY;46 25 YO RUMUNIA;42.7 25 LZ BUŁGARIA;39 22 SV GRECJA
44 21 YU SERBIA;45.3 16 9A CHORWACJA;56 9.5 OZ DANIA;62 9 LA NORWEGIA;62 15.5 SM SZWECJA;63 26 OH FINLANDIA
58.8 26 ES ESTONIA;57 25 YL ŁOTWA;55.3 24 LY LITWA;53.5 28 EW BIAŁORUŚ;49 32 UR UKRAINA;57 38 UA ROSJA
61 75 UA9 ROSJA AZ.;63 130 UA0 SYBERIA;39 35 TA TURCJA;42 43.5 4L GRUZJA;35 33 5B CYPR
48 68 UN KAZACHSTAN;41.5 64 UK UZBEKISTAN;46 104 JT MONGOLIA;35 103 BY CHINY;36 128 HL KOREA;36 138 JA JAPONIA
23.7 121 BV TAJWAN;22 79 VU INDIE;30 69 AP PAKISTAN;34 66 YA AFGANISTAN;32 54 EP IRAN;33 44 YI IRAK
31.5 35 4X IZRAEL;24 45 HZ ARABIA S.;15.5 48 7O JEMEN;21 57 A4 OMAN;7.8 80.7 4S SRI LANKA;21 96 XZ BIRMA
15 101 HS TAJLANDIA;16 107 3W WIETNAM;4 102 9M MALEZJA;-2 114 YB INDONEZJA;13 122 DU FILIPINY;-6 145 P2 PAPUA
32 -6 CN MAROKO;28 2 7X ALGIERIA;34 9 3V TUNEZJA;27 17 5A LIBIA;27 30 SU EGIPT;15 30 ST SUDAN
9 39 ET ETIOPIA;5 46 T5 SOMALIA;0.5 38 5Z KENIA;-6 35 5H TANZANIA;-3 23 9Q KONGO;9 8 5N NIGERIA
17 9 5U NIGER;17 -4 TZ MALI;20 -11 5T MAURETANIA;14.5 -14 6W SENEGAL;8 -1 9G GHANA;-12 17 D2 ANGOLA
-14 27 9J ZAMBIA;-18 35 C9 MOZAMBIK;-22 17 V5 NAMIBIA;-22 24 A2 BOTSWANA;-30 25 ZS RPA;-19 47 5R MADAGASKAR
-25 134 VK AUSTRALIA;-43 172 ZL N. ZELANDIA;21 -157 KH6 HAWAJE;-18 178 3D2 FIDŻI;-75 60 KC4 ANTARKTYDA
"""


def upros(p, eps):
    if len(p) < 3:
        return p
    (ax, ay), (bx, by) = p[0], p[-1]
    dx, dy = bx - ax, by - ay
    n = (dx * dx + dy * dy) ** 0.5
    best, at = 0, 0
    for i in range(1, len(p) - 1):
        x, y = p[i]
        d = abs(dy * (x - ax) - dx * (y - ay)) / n if n else ((x - ax) ** 2 + (y - ay) ** 2) ** 0.5
        if d > best:
            best, at = d, i
    if best <= eps:
        return [p[0], p[-1]]
    return upros(p[:at + 1], eps)[:-1] + upros(p[at:], eps)


def pakuj(ring):
    # setne części stopnia, płaska lista [lon, lat, ...]
    return [int(round(v * 100)) for point in ring for v in point]


def main(world, zones, out):
    topo = json.load(open(world, encoding='utf-8'))
    (sx, sy), (tx, ty) = topo['transform']['scale'], topo['transform']['translate']
    arcs = []
    for arc in topo['arcs']:
        x = y = 0
        points = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            points.append((x * sx + tx, y * sy + ty))
        arcs.append(upros(points, 0.06))
    lands = []
    for g in topo['objects']['countries']['geometries']:
        polys = g['arcs'] if g['type'] == 'MultiPolygon' else [g['arcs']]
        for poly in polys:
            for ids in poly:
                ring = []
                for i in ids:
                    part = arcs[i] if i >= 0 else arcs[~i][::-1]
                    ring += part[1:] if ring else part
                xs, ys = [p[0] for p in ring], [p[1] for p in ring]
                # drobne wysepki pomijane
                if max(xs) - min(xs) + max(ys) - min(ys) > 0.6:
                    lands.append(pakuj(ring))
    strefy = []
    for f in json.load(open(zones, encoding='utf-8'))['features']:
        g, p = f['geometry'], f['properties']
        polys = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
        lat, lon = p['cq_zone_name_loc']
        strefy.append([p['cq_zone_number'], lat, lon, [pakuj(upros(poly[0], 0.1)) for poly in polys]])
    prefiksy = []
    for item in PREFIKSY.replace('\n', ';').split(';'):
        if item.strip():
            lat, lon, rest = item.split(' ', 2)
            words = rest.split(' ')
            cut = 2 if words[:2] == ['K', 'W'] else 1
            prefiksy.append([float(lat), float(lon), ' '.join(words[:cut]), ' '.join(words[cut:])])
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({'l': lands, 's': strefy, 'p': prefiksy}, f, ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main(*sys.argv[1:4])
