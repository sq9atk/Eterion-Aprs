#!/bin/sh
# Uruchamia program Eterion APRS bez uprawnień roota i bez Portage.
# Za pierwszym razem rozpakowuje go do ~/.local/opt/eterion i dodaje do menu programów.
set -e
W=@WERSJA@
cd "$(dirname "$0")"
[ "$(id -u)" != 0 ] || { echo 'Uruchom to jako zwykły użytkownik, nie root.'; exit 1; }
P=$(command -v python3) || { echo 'Brakuje python3 (emerge dev-lang/python).'; exit 1; }
O=$HOME/.local/opt/eterion
if [ "$(cat "$O/WERSJA" 2>/dev/null)" != "$W" ]; then
    if [ -e "$O" ] && [ ! -e "$O/WERSJA" ]; then
        echo "Katalog $O już istnieje i nie pochodzi z tego skryptu. Zmień mu nazwę i spróbuj ponownie."; exit 1
    fi
    echo "Rozpakowuję Eterion APRS $W do $O"
    rm -rf "$O.nowy"
    mkdir -p "$O.nowy" "$HOME/.local/bin" "$HOME/.local/share/applications" "$HOME/.local/share/icons/hicolor/scalable/apps"
    tar -xJf "eterion-$W.tar.xz" -C "$O.nowy" --strip-components=1
    echo "$W" > "$O.nowy/WERSJA"
    rm -rf "$O"
    mv "$O.nowy" "$O"
    cat > "$HOME/.local/bin/eterion" <<X
#!/bin/sh
PYTHONPATH="$O" exec "$P" -m eterion "\$@"
X
    chmod 755 "$HOME/.local/bin/eterion"
    cp "$O/eterion/static/icon.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/eterion.svg"
    cat > "$HOME/.local/share/applications/eterion.desktop" <<X
[Desktop Entry]
Type=Application
Name=Eterion APRS
GenericName=Klient APRS / APRS-IS
Comment=Klient APRS / APRS-IS
Exec="$HOME/.local/bin/eterion"
Icon=eterion
Terminal=false
StartupWMClass=eterion
Categories=Network;HamRadio;
X
fi

ma() { command -v "$1" >/dev/null 2>&1; }
"$P" - 2>/dev/null <<'X' || echo 'Własne okno: brak bibliotek, program otworzy się w przeglądarce. Pakiety: dev-python/pygobject net-libs/webkit-gtk:4.1 x11-libs/gtk+:3'
import gi
gi.require_version('Gtk', '3.0')
try:
    gi.require_version('WebKit2', '4.1')
except ValueError:
    gi.require_version('WebKit2', '4.0')
from gi.repository import Gtk, WebKit2
X
ma direwolf || echo 'Radio: brak Direwolfa (media-radio/direwolf). Bez niego działa praca przez internet (APRS-IS).'
ma paplay || ma aplay || echo 'Dźwięki: brak paplay i aplay (media-libs/libpulse albo media-sound/alsa-utils).'
ma ssh || echo 'Tryb interfejs: brak ssh (net-misc/openssh).'

exec "$HOME/.local/bin/eterion" "$@"
