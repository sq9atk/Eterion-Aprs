#!/bin/sh
# Buduje paczkę do katalogu dist/. Kompresja xz, bo dpkg z Ubuntu 16.04 nie zna zstd.
set -e
cd "$(dirname "$0")/.."
V=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" aprs_panel/__init__.py)
R=$(mktemp -d)
trap 'rm -r "$R"' EXIT
chmod 755 "$R"
umask 022
mkdir -p "$R/DEBIAN" "$R/usr/bin" "$R/usr/share/aprs-panel" "$R/usr/share/applications" \
  "$R/usr/share/icons/hicolor/scalable/apps" "$R/usr/share/doc/aprs-panel" dist
cp -r aprs_panel "$R/usr/share/aprs-panel/"
find "$R" -name __pycache__ -prune -exec rm -r {} +
cp aprs_panel/static/icon.svg "$R/usr/share/icons/hicolor/scalable/apps/aprs-panel.svg"
cp README.md "$R/usr/share/doc/aprs-panel/"
cp LICENSE "$R/usr/share/doc/aprs-panel/copyright"
cat > "$R/usr/bin/aprs-panel" <<'X'
#!/bin/sh
PYTHONPATH=/usr/share/aprs-panel exec python3 -m aprs_panel "$@"
X
chmod 755 "$R/usr/bin/aprs-panel"
cat > "$R/usr/share/applications/aprs-panel.desktop" <<'X'
[Desktop Entry]
Type=Application
Name=Eterion-ATK
Comment=Mapa stacji APRS z Direwolfa
Exec=aprs-panel
Icon=aprs-panel
Terminal=true
Categories=Network;HamRadio;
X
cat > "$R/usr/share/applications/aprs-panel-tryb.desktop" <<'X'
[Desktop Entry]
Type=Application
Name=Eterion-ATK: tryb pracy
Comment=Normalnie, jako serwer albo jako interfejs do innego komputera
Exec=aprs-panel --wybierz-tryb
Icon=aprs-panel
Terminal=true
Categories=Network;HamRadio;
X
cat > "$R/DEBIAN/control" <<X
Package: aprs-panel
Version: $V
Architecture: all
Maintainer: aprs-panel <aprs-panel@localhost>
Installed-Size: $(du -sk "$R/usr" | cut -f1)
Depends: python3 (>= 3.5), ca-certificates
Recommends: direwolf, openssh-client
Section: hamradio
Priority: optional
Description: Eterion-ATK, APRS w przegladarce, przez Direwolf
 Mapa stacji i podglad ramek z radia lub z APRS-IS.
X
cat > "$R/DEBIAN/postinst" <<'X'
#!/bin/sh
python3 -W ignore -m compileall -q /usr/share/aprs-panel/aprs_panel >/dev/null 2>&1 || true
X
cat > "$R/DEBIAN/prerm" <<'X'
#!/bin/sh
find /usr/share/aprs-panel -name __pycache__ -prune -exec rm -r {} + || true
X
chmod 755 "$R/DEBIAN/postinst" "$R/DEBIAN/prerm"
chmod -R u=rwX,go=rX "$R/usr"
dpkg-deb --root-owner-group -Zxz -b "$R" "dist/aprs-panel_${V}_all.deb"
