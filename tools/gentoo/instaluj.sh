#!/bin/sh
# Instaluje program Eterion APRS przez Portage, z lokalnego repozytorium z katalogu overlay/.
#   ./instaluj.sh              własne okno (WebKitGTK) i Direwolf
#   ./instaluj.sh --bez-okna   bez WebKitGTK, program otwiera się w przeglądarce
#   ./instaluj.sh --bez-radia  bez Direwolfa, tylko APRS przez internet
# Pozostałe opcje dostaje emerge, np. --pretend albo --getbinpkg.
set -e
W=@WERSJA@
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo 'Uruchom jako root, np. sudo ./instaluj.sh'; exit 1; }
command -v emerge >/dev/null || { echo 'Nie ma polecenia emerge. Bez Portage użyj ./uruchom.sh'; exit 1; }
FLAGI= ILE=$#
while [ "$ILE" -gt 0 ]; do
    case $1 in
        --bez-okna) FLAGI="$FLAGI -gui" ;;
        --bez-radia) FLAGI="$FLAGI -direwolf" ;;
        *) set -- "$@" "$1" ;;
    esac
    shift
    ILE=$((ILE - 1))
done
K=${PORTAGE_CONFIGROOT:-/}
K=${K%/}/etc/portage
R=/var/db/repos/eterion

# Wpis do katalogu w /etc/portage albo na koniec pliku, jeśli ktoś używa jednego pliku.
wpisz() {
    if [ -f "$K/$1" ]; then
        grep -qxF "$2" "$K/$1" || printf '\n%s\n' "$2" >> "$K/$1"
    else
        mkdir -p "$K/$1"
        printf '%s\n' "$2" > "$K/$1/eterion"
    fi
}

mkdir -p "$R"
rm -f "$R"/media-radio/eterion/eterion-*.ebuild
cp -r overlay/. "$R/"
chmod -R u=rwX,go=rX "$R"
wpisz repos.conf "[eterion]
location = $R
auto-sync = no"
wpisz package.accept_keywords 'media-radio/direwolf'
if [ -n "$FLAGI" ]; then
    wpisz package.use "media-radio/eterion$FLAGI"
elif [ -d "$K/package.use" ]; then
    rm -f "$K/package.use/eterion"  # wybór z poprzedniego uruchomienia
fi
D=$(portageq distdir)
mkdir -p "$D"
cp "eterion-$W.tar.xz" "$D/"
chmod 644 "$D/eterion-$W.tar.xz"
exec emerge --ask "$@" "=media-radio/eterion-$W"
