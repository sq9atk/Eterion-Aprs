#!/bin/sh
# Udostępnia Eterionowi APRS głośniczek komputera (PC speaker). Uruchom raz: sudo sh glosniczek.sh
# Ubuntu domyślnie nie ładuje modułu pcspkr, a do urządzenia ma dostęp tylko root.
# Cofnięcie: sudo rm /etc/udev/rules.d/70-eterion-glosniczek.rules i restart komputera.
set -e
cat > /etc/udev/rules.d/70-eterion-glosniczek.rules <<'X'
ACTION=="add", SUBSYSTEM=="platform", KERNEL=="pcspkr", RUN+="/sbin/modprobe pcspkr"
ACTION!="remove", SUBSYSTEM=="input", ATTRS{name}=="PC Speaker", ENV{DEVNAME}!="", MODE="0666"
X
modprobe pcspkr
udevadm control --reload-rules 2>/dev/null || udevadm control --reload
udevadm trigger --subsystem-match=input --action=change
udevadm settle
echo "Gotowe."
