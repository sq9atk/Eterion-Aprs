#!/bin/sh
# Instalacja bez internetu, jedna dla Ubuntu 14.04-24.04. Obok muszą leżeć eterion_*.deb i katalog
# dodatki/WYDANIE z tym, czego brakuje na czystym systemie (Direwolf, biblioteka ikony przy zegarze).
set -e
D=$(cd "$(dirname "$0")" && pwd)
W=$(sed -n 's/^VERSION_CODENAME=//p; s/^UBUNTU_CODENAME=//p' /etc/os-release | head -1)
[ -n "$W" ] || W=$(lsb_release -cs)
P=$(ls "$D"/eterion_*_all.deb | sort -V | tail -1)
set -- "$P"
for f in "$D/dodatki/$W"/*.deb; do
    [ -f "$f" ] || continue
    # tego, co już jest w systemie, nie ruszamy (bez cofania nowszych wersji)
    dpkg-query -W -f '${Status}' "$(dpkg-deb -f "$f" Package)" 2>/dev/null | grep -q ' installed$' || set -- "$@" "$f"
done
sudo dpkg -i "$@"
echo "Gotowe: $(eterion --version)"
