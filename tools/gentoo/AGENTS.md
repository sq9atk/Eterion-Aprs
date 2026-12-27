# Eterion APRS @WERSJA@: notatki dla asystenta AI

Pomagasz osobie, która dostała tę paczkę i chce uruchomić program na Gentoo. Pisz do niej po polsku, prosto. Instrukcja dla człowieka to `README.md` z tej paczki.

Eterion APRS to klient APRS / APRS-IS (mapa stacji, depesze, podgląd ramek). Składa się z programu w Pythonie i strony, którą pokazuje we własnym oknie (GTK 3, WebKitGTK) albo w przeglądarce pod adresem http://127.0.0.1:8073/. Dane bierze z Direwolfa (radio) albo z APRS-IS (internet).

## Czego nie robić bez zgody człowieka

- **Nadawanie włącza tylko człowiek**, ze swoim znakiem i uprawnieniami. Nie zaznaczaj „Pozwól nadawać” w sekcji „Moja stacja” ani „Włącz w eter” i „Włącz w net” w sekcji „Beacon”, nie wysyłaj depesz i nie testuj PTT. Nie wymyślaj znaku ani passcode: zapytaj.
- Samo uruchomienie z włączonym beaconem nadaje ramkę. Direwolf ze swoimi wpisami `PBEACON` albo `DIGIPEAT` w `direwolf.conf` też nadaje sam.
- Ustawienia zawierają passcode i hasło poczty: nie wypisuj `~/.eterion/ustawienia.json` w całości.
- Polecenia z `sudo`, `emerge` i zmiany w `/etc/portage` najpierw pokaż i wyjaśnij.

## Co jest w paczce

- `eterion-@WERSJA@.tar.xz`: pełne źródła. Nic nie jest kompilowane ani zminimalizowane poza bibliotekami w `vendor/`.
- `uruchom.sh`: bez roota. Rozpakowuje do `~/.local/opt/eterion`, tworzy `~/.local/bin/eterion` i wpis w menu, wypisuje braki, uruchamia. Własne poprawki w `~/.local/opt/eterion` przepadną, gdy uruchomisz `uruchom.sh` z innej wersji.
- `instaluj.sh`: root. Kopiuje `overlay/` do `/var/db/repos/eterion`, ustawia `repos.conf`, `package.accept_keywords` i `package.use`, kopiuje źródła do DISTDIR i woła `emerge --ask`. Opcje: `--bez-okna`, `--bez-radia`, reszta trafia do `emerge`.
- `overlay/`: ebuild `media-radio/eterion` z flagami `gui`, `direwolf`, `sound`.

## Kolejność, która działa

1. `python3 --version` (wystarczy 3.4, ebuild chce 3.12–3.14), potem `./uruchom.sh`. Skrypt nie kończy się, dopóki działa program, więc uruchom go w tle.
2. Sprawdź: `curl -sI http://127.0.0.1:8073/ | head -1`.
3. Dopiero potem dokładaj radio, dźwięk i okno, po jednym. WebKitGTK kompiluje się bardzo długo: najpierw zapytaj, czy okno jest potrzebne, i sprawdź binhost (`--getbinpkg`).
4. Zależności obejrzyj przez `emerge -pv`, zanim coś zainstalujesz. `webkit-gtk` wymaga flagi `X` albo `wayland`, którą ustawia profil „desktop”.

## Praca nad źródłami

    tar xf eterion-@WERSJA@.tar.xz && cd eterion-@WERSJA@
    python3 -m unittest discover -s tests -q
    HOME=$(mktemp -d) python3 -m eterion --port 8099 --bez-przegladarki --bez-ikony

Ostatni wiersz uruchamia próbną kopię z pustymi ustawieniami, obok prawdziwej. Testy nie używają internetu ani radia.

Własną zmianę w wersji z Portage zrobisz łatką: plik `.patch` w `/etc/portage/patches/media-radio/eterion/` (ścieżki `a/eterion/…`), potem `emerge --oneshot media-radio/eterion`. Po `uruchom.sh` wystarczy poprawić pliki w `~/.local/opt/eterion/eterion/` i uruchomić program od nowa.

## Gdzie co jest

| Pliki | Co robią |
|---|---|
| `eterion/__main__.py` | start, opcje, uruchamianie okna i ikony |
| `eterion/core.py` | logika programu, stacje, zdarzenia; nadawanie idzie tylko przez `Engine.transmit` |
| `eterion/links.py`, `ax25.py`, `decode.py` | połączenia (AGWPE, KISS, APRS-IS), ramki, treść APRS |
| `eterion/direwolf.py`, `console.py` | uruchamianie Direwolfa z `~/direwolf.conf`, jego dziennik |
| `eterion/chat.py`, `beacon.py`, `bulletin.py`, `images.py`, `query.py` | depesze, beacon, biuletyny, obrazki, zapytania |
| `eterion/web.py`, `static/` | serwer strony i sama strona (`app.js`, `style.css`, `wektor.js` mapa) |
| `eterion/okno.py`, `tray.py` | okno i ikona przy zegarze (GTK 3, WebKit2 4.1 lub 4.0) |
| `eterion/dzwiek.py`, `podsluch.py` | dźwięki (`paplay`, `aplay`) i podsłuch radia (`parec`, `pacat`) |
| `eterion/modes.py`, `tunnel.py`, `szukaj.py`, `static/tryb/` | tryby normalny, serwer, interfejs (przez SSH) |
| `eterion/config.py`, `store.py` | ustawienia i historia w `~/.eterion` |
| `static/mapa-*`, `vendor/` | dane map i cudzy kod: nie czytaj w całości i nie zmieniaj |
| `tools/` | skrypty, które przygotowały mapy, dźwięki i obrazki; do działania zbędne |

Zasady w kodzie: Python 3.4 bez dodatkowych pakietów (bez f-stringów), JS bez budowania i bez `?.`/`??`, bez CDN. Dane z eteru są niezaufane: w JS tylko `textContent`. Strona słucha tylko na 127.0.0.1 i tak ma zostać; na UDP 8073 odpowiada jedynie tryb serwer.

## Co sprawdzono na Gentoo, a czego nie

Sprawdzone w kontenerze z obrazu `gentoo/stage3` (amd64, OpenRC, Python 3.14): `uruchom.sh`, testy, instalacja samego ebuilda i odpowiedź strony. Pełne zależności tylko przez `emerge --pretend` w profilu desktop.

Nie sprawdzone na Gentoo: własne okno i ikona przy zegarze, dźwięk, Direwolf i radio, systemd, architektury inne niż amd64. Na Ubuntu te części działają. Błędów szukaj najpierw tutaj, a człowiekowi mów wprost, czego nie udało się sprawdzić.
