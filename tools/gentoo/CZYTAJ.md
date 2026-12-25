# Eterion @WERSJA@ na Gentoo

Program APRS: mapa stacji, wiadomości i podgląd ramek z Direwolfa albo z internetu (APRS-IS). Jest napisany w Pythonie i niczego nie kompiluje.

Rozpakuj całość i wejdź do katalogu:

    tar xf eterion-@WERSJA@-gentoo.tar
    cd eterion-@WERSJA@-gentoo

## Najszybciej: bez instalacji

    ./uruchom.sh

Wystarczy Python 3 i przeglądarka. Skrypt rozpakowuje program do `~/.local/opt/eterion`, dodaje go do menu, wypisuje, czego brakuje w systemie, i uruchamia. Następnym razem wystarczy ikona „Eterion” w menu albo `~/.local/bin/eterion`.

## Instalacja przez Portage

    sudo ./instaluj.sh --pretend    # tylko pokaże, co byłoby zainstalowane
    sudo ./instaluj.sh

Skrypt dodaje lokalne repozytorium `/var/db/repos/eterion`, odblokowuje testową wersję Direwolfa w `package.accept_keywords` i uruchamia `emerge --ask`. Także z `--pretend` zapisuje te ustawienia.

Własne okno wymaga WebKitGTK, które ze źródeł kompiluje się bardzo długo. Są dwa wyjścia:

    sudo ./instaluj.sh --bez-okna     # program otworzy się w przeglądarce, działa tak samo
    sudo ./instaluj.sh --getbinpkg    # gotowe pakiety, jeśli masz ustawiony binhost Gentoo

Bez radia, tylko przez internet: `sudo ./instaluj.sh --bez-radia`. Opcje można łączyć.

## Czego używa

| Pakiet | Do czego |
|---|---|
| `dev-lang/python` 3.12 lub nowszy (`uruchom.sh`: od 3.4) | program |
| `dev-python/pygobject`, `net-libs/webkit-gtk:4.1`, `x11-libs/gtk+:3` | własne okno i ikona przy zegarze |
| `media-radio/direwolf` | radio |
| `media-libs/libpulse` albo `media-sound/alsa-utils` | dźwięki |
| `net-misc/openssh` | sterowanie programem na innym komputerze |
| `dev-libs/libayatana-appindicator` | ikona przy zegarze w GNOME |

Internet jest potrzebny do zainstalowania tych pakietów. Sam program ma mapy i ikony w środku i działa bez sieci. Sieci wymagają tylko APRS-IS, mapa z internetu, pobranie dokładnej mapy i wysyłanie maili.

## Pierwsze uruchomienie

1. Program otwiera się w oknie albo pod adresem http://127.0.0.1:8073/ i jest dostępny tylko z tego komputera.
2. W Ustawieniach wpisz swój znak i wskaż stację na mapie. Bez znaku program nic nie nadaje.
3. Z radiem: przygotuj `~/direwolf.conf` (karta dźwiękowa `ADEVICE`, kluczowanie `PTT`). Program łączy się z Direwolfem na porcie 8000. Jeśli Direwolf nie ma dostępu do karty albo portu szeregowego, sprawdź, czy użytkownik jest w grupach `audio` i `dialout`, a po dodaniu zaloguj się ponownie.
4. Bez radia: w Ustawieniach wyłącz „Używaj radia” i włącz APRS-IS. Do nadawania wpisz jeszcze passcode do swojego znaku i włącz „Pozwól programowi nadawać”.

Ustawienia i historia są w `~/.eterion`. Pełny opis programu jest w pliku README.md w archiwum.

## Gdy coś nie działa

Uruchom z terminala i przeczytaj komunikat: `eterion` (po `uruchom.sh`: `~/.local/bin/eterion`). Gdy samo okno się nie otwiera, wejdź w przeglądarce na http://127.0.0.1:8073/ przy włączonym programie.

## Usunięcie

- Po `uruchom.sh`: skasuj `~/.local/opt/eterion`, `~/.local/bin/eterion`, `~/.local/share/applications/eterion.desktop` i `~/.local/share/icons/hicolor/scalable/apps/eterion.svg`.
- Po `instaluj.sh`: `sudo emerge --ask --depclean media-radio/eterion`, potem skasuj `/var/db/repos/eterion` i wpisy `eterion` w `/etc/portage`.
- Dane użytkownika zostają w `~/.eterion`.
