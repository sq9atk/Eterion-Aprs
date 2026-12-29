#!/bin/sh
# Buduje paczkę do katalogu dist/. Kompresja xz, bo dpkg z Ubuntu 16.04 nie zna zstd.
set -e
cd "$(dirname "$0")/.."
V=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" eterion/__init__.py)
N=$(($(cat eterion/kompilacja.txt) + 1))  # numer kompilacji: o jeden więcej po każdej udanej budowie
R=$(mktemp -d)
trap 'rm -r "$R"' EXIT
chmod 755 "$R"
umask 022
mkdir -p "$R/DEBIAN" "$R/usr/bin" "$R/usr/share/eterion" "$R/usr/share/applications" \
  "$R/usr/share/icons/hicolor/scalable/apps" "$R/usr/share/doc/eterion" dist
cp -r eterion "$R/usr/share/eterion/"
echo "$N" > "$R/usr/share/eterion/eterion/kompilacja.txt"
find "$R" -name __pycache__ -prune -exec rm -r {} +
mkdir -p "$R/usr/share/metainfo" "$R/usr/share/caja-python/extensions"
cp tools/caja-eterion.py "$R/usr/share/caja-python/extensions/eterion.py"  # „Wyślij Eterionem” w menedżerze plików MATE
cp tools/eterion.metainfo.xml "$R/usr/share/metainfo/"
cp docs/instrukcja.svg "$R/usr/share/icons/hicolor/scalable/apps/eterion-instrukcja.svg"
cp docs/instrukcja.pdf docs/manual.pdf "$R/usr/share/doc/eterion/"
cat > "$R/usr/share/applications/eterion-manual.desktop" <<'X'
[Desktop Entry]
Type=Application
Name=Eterion APRS - manual
Name[pl]=Eterion APRS - instrukcja po angielsku
Comment=User manual in English (PDF)
Comment[pl]=Instrukcja obsługi po angielsku (PDF)
Exec=xdg-open /usr/share/doc/eterion/manual.pdf
Icon=eterion-instrukcja
Terminal=false
Categories=Network;HamRadio;
X
cat > "$R/usr/share/applications/eterion-instrukcja.desktop" <<'X'
[Desktop Entry]
Type=Application
Name=Eterion APRS - manual in Polish
Name[pl]=Eterion APRS - instrukcja
Comment=User manual in Polish (PDF)
Comment[pl]=Instrukcja obsługi (PDF)
Exec=xdg-open /usr/share/doc/eterion/instrukcja.pdf
Icon=eterion-instrukcja
Terminal=false
Categories=Network;HamRadio;
X
cp eterion/static/icon.svg "$R/usr/share/icons/hicolor/scalable/apps/eterion.svg"
cp README.md docs/opis.md "$R/usr/share/doc/eterion/"
cp LICENSE "$R/usr/share/doc/eterion/copyright"
cat > "$R/usr/bin/eterion" <<'X'
#!/bin/sh
PYTHONPATH=/usr/share/eterion exec python3 -m eterion "$@"
X
chmod 755 "$R/usr/bin/eterion"
# stara nazwa: dla skryptów startowych i skrótów na pulpicie sprzed 0.29
ln -s eterion "$R/usr/bin/aprs-panel"
ln -s eterion.svg "$R/usr/share/icons/hicolor/scalable/apps/aprs-panel.svg"
cat > "$R/usr/share/applications/eterion.desktop" <<X
[Desktop Entry]
Type=Application
Name=Eterion APRS $V
GenericName=APRS / APRS-IS client
GenericName[pl]=Klient APRS / APRS-IS
Comment=APRS / APRS-IS client, build $N
Comment[pl]=Klient APRS / APRS-IS, kompilacja $N
Exec=eterion
Icon=eterion
Terminal=false
StartupWMClass=eterion
Categories=Network;HamRadio;
Actions=tryb;

[Desktop Action tryb]
Name=Operating mode
Name[pl]=Tryb pracy
Exec=eterion --wybierz-tryb
X
cat > "$R/DEBIAN/control" <<X
Package: eterion
Version: $V-$N
Architecture: all
Maintainer: SQ9ATK <sq9atk@vhf.com.pl>
Homepage: https://vhf.com.pl
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Conflicts: aprs-panel
Replaces: aprs-panel
Depends: python3 (>= 3.4), ca-certificates
Recommends: openssh-client, python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.0 | gir1.2-webkit2-4.1, gir1.2-ayatanaappindicator3-0.1 | gir1.2-appindicator3-0.1
Suggests: direwolf
Section: hamradio
Priority: optional
Description: Eterion APRS, klient APRS / APRS-IS
 Program do pracy w sieci APRS przez radio (z modemem Direwolf) i przez
 internet (APRS-IS). Odbiera i nadaje, a stacje pokazuje na własnej mapie,
 także bez internetu.
 .
  * mapa stacji ze śladami, pogoda, telemetria i podgląd ramek
  * depesze z potwierdzeniami i biuletyny
  * małe obrazki i zdjęcia przesyłane zwykłymi ramkami APRS
  * beacon, zapytania do stacji i podpowiadanie ścieżek
  * praca lokalna, jako serwer albo jako okno do radia na innym komputerze
  * dostęp z telefonu w sieci domowej
 .
 Po instalacji program jest w menu jako „Eterion APRS”, razem z instrukcją PDF.
 Autor: SQ9ATK. Zdjęcia programu: https://github.com/sq9atk/Eterion-Aprs
X
cat > "$R/DEBIAN/postinst" <<'X'
#!/bin/sh
cd /  # python3 -m szuka najpierw w bieżącym katalogu, a instalować można z każdego
python3 -W ignore -m compileall -q /usr/share/eterion/eterion >/dev/null 2>&1 || true
sh /usr/share/eterion/eterion/glosniczek.sh >/dev/null 2>&1 || true
cat /usr/share/eterion/eterion/powitanie.txt || true
PYTHONPATH=/usr/share/eterion timeout 30 python3 -m eterion.po_instalacji 2>/dev/null || true
X
cat > "$R/DEBIAN/prerm" <<'X'
#!/bin/sh
find /usr/share/eterion -name __pycache__ -prune -exec rm -r {} + || true
X
chmod 755 "$R/DEBIAN/postinst" "$R/DEBIAN/prerm"
chmod -R u=rwX,go=rX "$R/usr"
# control.tar w gzip: dpkg z Ubuntu 14.04 nie zna go w xz
dpkg-deb --root-owner-group --no-uniform-compression -Zxz -b "$R" "dist/eterion_${V}-${N}_all.deb"
echo "$N" > eterion/kompilacja.txt
# gotowa paczka także na pulpicie, jeśli jest
P=$(xdg-user-dir DESKTOP 2>/dev/null || true)
if [ -n "$P" ] && [ "$P" != "$HOME" ] && [ -d "$P" ]; then
  cp "dist/eterion_${V}-${N}_all.deb" "$P/"
  echo "Paczka na pulpicie: $P/eterion_${V}-${N}_all.deb"
fi
