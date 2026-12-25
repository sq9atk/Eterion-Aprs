#!/bin/sh
# Paczka dla Gentoo z zatwierdzonego stanu repo: sh tools/gentoo/zrob.sh CEL
# Trafia do obcych, więc wycina dane autora; po zmianach w kodzie przeszukaj wynik jeszcze raz.
set -e
umask 022
K=$(cd "$(dirname "$0")/../.." && pwd) C=$1
V=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" "$K/eterion/__init__.py")
T=$(mktemp -d)
S=$T/eterion-$V
mkdir -p "$S" "$C"
git -C "$K" archive HEAD eterion tests tools README.md LICENSE | tar x -C "$S"
rm -r "$S/tools/deb.sh" "$S/tools/instaluj.sh" "$S/tools/gentoo"
python3 - "$S" <<'KONIEC_PY'
import glob, re, sys
p = sys.argv[1] + '/README.md'
s = open(p, encoding='utf-8').read()
s = re.sub(r'(?m)^Do wersji 0\.28 .*\n\n', '', s, count=1)
s = s.replace(' Jedna paczka działa na Ubuntu od 14.04 do 24.04, także 32-bitowych. Na 14.04 nie ma własnego okna, program otwiera się w Firefoksie.', '')
s = s.replace('standardowym pulpicie Ubuntu', 'bibliotekach systemu')
s, n = re.subn(r'(?s)## Instalacja\n.*?\n## Pierwsze', '## Instalacja\n\nNa Gentoo opisuje ją plik README.md, dołączony obok tego archiwum. Bez instalacji: `python3 -m eterion` w tym katalogu.\n\n## Pierwsze', s, count=1)
assert n == 1 and 'apt install' not in s and 'Do wersji 0.28' not in s, 'README się zmieniło'
open(p, 'w', encoding='utf-8').write(s)
p = sys.argv[1] + '/eterion/static/app.js'
s = open(p, encoding='utf-8').read().replace('zapychałoby ekran i wyse', 'zapychałoby ekran i słaby komputer')
open(p, 'w', encoding='utf-8').write(s)
for p in glob.glob(sys.argv[1] + '/tests/*.py'):  # znak, nazwa komputera i adres sieci autora
    s = open(p, encoding='utf-8').read()
    for old, new in (('SQ9ATK', 'SQ9TST'), ('wyse', 'serwer'), ('192.168.27.', '192.168.50.'), ("'lat': 50.3, 'lon': 18.9", "'lat': 50.4, 'lon': 19.1")):
        s = s.replace(old, new)
    open(p, 'w', encoding='utf-8').write(s)
p = sys.argv[1] + '/eterion/okno.py'
s = open(p, encoding='utf-8').read()
assert 'pl.sq9atk.eterion' in s
open(p, 'w', encoding='utf-8').write(s.replace('pl.sq9atk.eterion', 'pl.eterion'))
p = sys.argv[1] + '/eterion/static/vendor/jquery.opTooltip.js'
s = open(p, encoding='utf-8', newline='').read()
s, n = re.subn(r'//author: [^\r\n]*/SQ9ATK(\r?\n)//[^\r\n]*@[^\r\n]*\r?\n', r'//author: SQ9ATK\1', s, count=1)
assert n == 1, 'nagłówek opTooltip się zmienił'
open(p, 'w', encoding='utf-8', newline='').write(s)
KONIEC_PY
sed "s/@WERSJA@/$V/g" "$(dirname "$0")/AGENTS.md" > "$S/AGENTS.md"
cp "$S/AGENTS.md" "$S/CLAUDE.md"
cp "$S/AGENTS.md" "$S/CLAUDE.md" "$C/"
D=$C/eterion-$V.tar.xz
tar -C "$T" --sort=name --owner=0 --group=0 --numeric-owner --mtime="@$(git -C "$K" log -1 --format=%ct)" -cf - "eterion-$V" | xz -T0 -6 > "$D"
rm -r "$T"
P=$C/overlay/media-radio/eterion
mkdir -p "$P" "$C/overlay/metadata" "$C/overlay/profiles" "$C/overlay/licenses"
cp "$(dirname "$0")/ODbL-1.0" "$C/overlay/licenses/"
echo "MISC-FREE ODbL-1.0" > "$C/overlay/profiles/license_groups"
echo eterion > "$C/overlay/profiles/repo_name"
printf 'masters = gentoo\nthin-manifests = true\nsign-manifests = false\n' > "$C/overlay/metadata/layout.conf"
cp "$(dirname "$0")/eterion.ebuild" "$P/eterion-$V.ebuild"
cp "$(dirname "$0")/metadata.xml" "$P/"
printf 'DIST eterion-%s.tar.xz %s BLAKE2B %s SHA512 %s\n' "$V" "$(stat -c %s "$D")" "$(b2sum < "$D" | cut -d' ' -f1)" "$(sha512sum < "$D" | cut -d' ' -f1)" > "$P/Manifest"
for f in instaluj.sh uruchom.sh README.md; do sed "s/@WERSJA@/$V/g" "$(dirname "$0")/$f" > "$C/$f"; done
chmod 755 "$C/instaluj.sh" "$C/uruchom.sh"
# jeden plik do wysłania
N=eterion-$V-gentoo
tar -C "$C" --owner=0 --group=0 --numeric-owner --transform "s,^,$N/," -cf "$C/$N.tar" "eterion-$V.tar.xz" overlay instaluj.sh uruchom.sh README.md AGENTS.md CLAUDE.md
