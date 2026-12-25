# aprs-panel

APRS w przeglądarce: mapa stacji i podgląd ramek z Direwolfa albo z internetu (APRS-IS). Działa na Ubuntu 16.04 i nowszych, także 32-bitowych.

Wersja 0.1 tylko odbiera. Beacony, PTT i czat będą w następnych wersjach.

## Instalacja

    sudo apt install ./aprs-panel_0.1.0_all.deb

Potem uruchom „APRS” z menu programów albo wpisz `aprs-panel`. Strona otworzy się sama pod adresem http://127.0.0.1:8073/.

## Pierwsze uruchomienie

1. Uruchom Direwolfa. Program łączy się z portem 8000 (AGWPE).
2. W Ustawieniach wpisz znak i wskaż swoją stację na mapie.
3. Kliknij „Pobierz mapę Polski” (około 1,5 GB). Pobieranie można przerwać i dokończyć później.

Mapę można też skopiować z innego komputera do `~/.local/share/aprs-panel/mapa.pmtiles`.

## Polecenia

- `aprs-panel --bez-przegladarki` nie otwiera przeglądarki
- `aprs-panel --port 8074` zmienia port strony
- `aprs-panel --pobierz-mape` pobiera mapę w terminalu

Ustawienia: `~/.config/aprs-panel/ustawienia.json`. Usunięcie programu: `sudo apt remove aprs-panel`.

## Licencje

Program: GPL w wersji 2 lub późniejszej. aprslib: GPL 2. Leaflet: BSD-2. protomaps-leaflet: BSD-3. Ikony APRS: hessu/aprs-symbols, szczegóły w `static/vendor/LICENSE-aprs-symbols.md`. Dane mapy: © OpenStreetMap (ODbL).
