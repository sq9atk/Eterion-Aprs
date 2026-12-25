#!/bin/sh
# Buduje paczkę do katalogu dist/. Kompresja xz, bo dpkg z Ubuntu 16.04 nie zna zstd.
set -e
cd "$(dirname "$0")/.."
V=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" eterion/__init__.py)
R=$(mktemp -d)
trap 'rm -r "$R"' EXIT
chmod 755 "$R"
umask 022
mkdir -p "$R/DEBIAN" "$R/usr/bin" "$R/usr/share/eterion" "$R/usr/share/applications" \
  "$R/usr/share/icons/hicolor/scalable/apps" "$R/usr/share/doc/eterion" dist
cp -r eterion "$R/usr/share/eterion/"
find "$R" -name __pycache__ -prune -exec rm -r {} +
cp eterion/static/icon.svg "$R/usr/share/icons/hicolor/scalable/apps/eterion.svg"
cp README.md "$R/usr/share/doc/eterion/"
cp LICENSE "$R/usr/share/doc/eterion/copyright"
cat > "$R/usr/bin/eterion" <<'X'
#!/bin/sh
PYTHONPATH=/usr/share/eterion exec python3 -m eterion "$@"
X
chmod 755 "$R/usr/bin/eterion"
# stara nazwa: dla skryptów startowych i skrótów na pulpicie sprzed 0.29
ln -s eterion "$R/usr/bin/aprs-panel"
ln -s eterion.svg "$R/usr/share/icons/hicolor/scalable/apps/aprs-panel.svg"
cat > "$R/usr/share/applications/eterion.desktop" <<'X'
[Desktop Entry]
Type=Application
Name=Eterion
Comment=Mapa stacji APRS z Direwolfa
Exec=eterion
Icon=eterion
Terminal=true
Categories=Network;HamRadio;
X
cat > "$R/usr/share/applications/eterion-tryb.desktop" <<'X'
[Desktop Entry]
Type=Application
Name=Eterion: tryb pracy
Comment=Normalnie, jako serwer albo jako interfejs do innego komputera
Exec=eterion --wybierz-tryb
Icon=eterion
Terminal=true
Categories=Network;HamRadio;
X
cat > "$R/DEBIAN/control" <<X
Package: eterion
Version: $V
Architecture: all
Maintainer: eterion <eterion@localhost>
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Conflicts: aprs-panel
Replaces: aprs-panel
Depends: python3 (>= 3.5), ca-certificates
Recommends: direwolf, openssh-client
Section: hamradio
Priority: optional
Description: Eterion, APRS w przegladarce, przez Direwolf
 Mapa stacji i podglad ramek z radia lub z APRS-IS.
X
cat > "$R/DEBIAN/postinst" <<'X'
#!/bin/sh
python3 -W ignore -m compileall -q /usr/share/eterion/eterion >/dev/null 2>&1 || true
X
cat > "$R/DEBIAN/prerm" <<'X'
#!/bin/sh
find /usr/share/eterion -name __pycache__ -prune -exec rm -r {} + || true
X
chmod 755 "$R/DEBIAN/postinst" "$R/DEBIAN/prerm"
chmod -R u=rwX,go=rX "$R/usr"
dpkg-deb --root-owner-group -Zxz -b "$R" "dist/eterion_${V}_all.deb"
