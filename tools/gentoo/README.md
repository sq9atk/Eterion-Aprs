# Eterion APRS @WERSJA@ na Gentoo, krok po kroku

Eterion APRS to program APRS: pokazuje mapę stacji, depesze i ramki. Dane bierze z radia (przez Direwolfa) albo z internetu (APRS-IS). Do odbioru z internetu radio nie jest potrzebne.

## 1. Rozpakuj

    tar xf eterion-@WERSJA@-gentoo.tar
    cd eterion-@WERSJA@-gentoo

Pozostałe polecenia wpisuj w tym katalogu.

**Z pomocą AI:** uruchom asystenta (np. Claude Code) w tym katalogu i napisz „pomóż mi to uruchomić”. Potrzebne mu informacje są w plikach `AGENTS.md` i `CLAUDE.md`. Pełne źródła programu z testami są w `eterion-@WERSJA@.tar.xz`.

## 2. Uruchom na próbę, bez instalowania

    ./uruchom.sh

Zrób to jako zwykły użytkownik, bez `sudo`. Wystarczy Python 3, który w Gentoo już jest, i przeglądarka. Skrypt:

- rozpakuje program do `~/.local/opt/eterion` i doda ikonę „Eterion APRS” do menu,
- wypisze, czego brakuje w systemie i do czego to służy,
- uruchomi program. Gdy nie ma bibliotek do własnego okna, otworzy się przeglądarka.

Następnym razem uruchom program ikoną „Eterion APRS” albo poleceniem `~/.local/bin/eterion`. Jeśli to Ci wystarcza, przejdź do punktu 4.

## 3. Doinstaluj resztę

Możesz doinstalować tylko to, czego potrzebujesz:

| Do czego | Polecenie |
|---|---|
| radio | `sudo emerge --ask media-radio/direwolf` |
| dźwięki | `sudo emerge --ask media-libs/libpulse` |
| własne okno i ikona przy zegarze | `sudo emerge --ask dev-python/pygobject net-libs/webkit-gtk:4.1 x11-libs/gtk+:3` |
| ikona przy zegarze w GNOME | `sudo emerge --ask dev-libs/libayatana-appindicator` |

Direwolf jest w Gentoo oznaczony jako testowy. Jeśli `emerge` go odrzuca, najpierw go odblokuj:

    sudo mkdir -p /etc/portage/package.accept_keywords
    echo media-radio/direwolf | sudo tee /etc/portage/package.accept_keywords/direwolf

(Jeśli `package.accept_keywords` jest u Ciebie plikiem, dopisz do niego ten wiersz ręcznie.)

**Uwaga:** WebKitGTK, potrzebny do własnego okna, kompiluje się bardzo długo. W przeglądarce program działa tak samo, więc możesz go pominąć.

### Albo wszystko naraz, jako pakiet

    sudo ./instaluj.sh --pretend     # najpierw zobacz, co się zainstaluje
    sudo ./instaluj.sh --bez-okna    # bez WebKitGTK, program otworzy się w przeglądarce

Bez `--bez-okna` zainstaluje się też własne okno, a z `--bez-radia` pominiesz Direwolfa. Z `--getbinpkg` Portage użyje gotowych pakietów, jeśli masz ustawiony binhost Gentoo. Opcje można łączyć.

Skrypt dodaje lokalne repozytorium `/var/db/repos/eterion` i ustawienia o nazwie `eterion` w `/etc/portage` (robi to także z `--pretend`). Potem uruchamiasz program poleceniem `eterion`.

## 4. Ustaw u siebie

Otwórz w programie Ustawienia.

1. **Moja stacja:** wpisz swój znak i wskaż swoje miejsce na mapie.
2. **Bez radia:** w sekcji „Radio (Direwolf)” odznacz „Używaj radia”, a w „APRS-IS” zaznacz „Włącz”. Tyle wystarczy do odbioru. Żeby nadawać, wpisz passcode do swojego znaku i w sekcji „Moja stacja” zaznacz „Pozwól nadawać”.
3. **Z radiem:** utwórz w katalogu domowym plik `direwolf.conf`, na przykład:

       ADEVICE plughw:1,0
       MYCALL TWÓJZNAK
       PTT /dev/ttyUSB0 RTS

   Numer karty dźwiękowej (tu `1,0`) pokaże `arecord -l` z pakietu `media-sound/alsa-utils`. Wiersz `PTT` dopasuj do swojego interfejsu, a do samego odbioru go pomiń. Potem w sekcji „Direwolf” zaznacz „Włącz”: program sam uruchomi Direwolfa. Najpierw sprawdź odbiór, dopiero później włącz nadawanie.

Ustawienia i historia zapisują się w `~/.eterion`.

## 5. Gdy coś nie działa

Uruchom program z terminala (`eterion` albo `~/.local/bin/eterion`) i przeczytaj, co wypisze.

| Objaw | Co zrobić |
|---|---|
| Okno się nie otwiera | Przy włączonym programie wejdź w przeglądarce na http://127.0.0.1:8073/ |
| „command not found: eterion” | Po `uruchom.sh` wpisuj całą ścieżkę: `~/.local/bin/eterion` |
| Brak połączenia z Direwolfem | Uruchom w terminalu `direwolf -c ~/direwolf.conf` i sprawdź, jaki błąd wypisuje. Program łączy się z nim na porcie 8000 |
| Direwolf nie ma dostępu do karty lub portu PTT | Dodaj się do grup: `sudo gpasswd -a "$USER" audio` i `sudo gpasswd -a "$USER" dialout`, potem wyloguj się i zaloguj. Grupę portu pokaże `ls -l /dev/ttyUSB0` |
| Direwolf działa, ale nic nie odbiera | Sprawdź numer karty w `ADEVICE` i poziom nagrywania w `alsamixer` |
| Brak stacji z internetu | Sprawdź, czy masz wpisany znak i pozycję oraz zaznaczone „Włącz” w sekcji „APRS-IS” |
| `emerge` pisze o flagach USE dla `webkit-gtk` | Wybierz profil „desktop” (`eselect profile list`) albo zainstaluj z `--bez-okna` |
| Brak dźwięków | Zainstaluj `media-libs/libpulse` albo `media-sound/alsa-utils` i sprawdź sekcję „Dźwięki” w Ustawieniach |

Gdy to nie pomoże, wyślij to, co program wypisał w terminalu, osobie, od której masz tę paczkę.

## Co działa bez internetu

Program ma mapy i ikony w środku, więc z radiem działa bez sieci. Internetu wymagają: instalowanie pakietów, APRS-IS, mapa z internetu, pobranie dokładnej mapy i wysyłanie maili.

## Usunięcie

- Po `uruchom.sh`: skasuj `~/.local/opt/eterion`, `~/.local/bin/eterion`, `~/.local/share/applications/eterion.desktop` i `~/.local/share/icons/hicolor/scalable/apps/eterion.svg`.
- Po `instaluj.sh`: `sudo emerge --ask --depclean media-radio/eterion`, potem skasuj `/var/db/repos/eterion` i wpisy `eterion` w `/etc/portage`.
- Ustawienia i historia zostają w `~/.eterion`.
