<div align="center">

### 🇵🇱 Polski &nbsp;|&nbsp; 🇬🇧 [Read in English](README.en.md)

<img src="eterion/static/icon.svg" width="96" alt="Ikona programu">

# Eterion APRS

**Klient APRS / APRS-IS dla Ubuntu, który przesyła też małe obrazki zwykłymi ramkami APRS.**

Lżejsza i prostsza alternatywa dla Xastira, który zacina się i jest przeładowany funkcjami. Radio przez Direwolfa, sam internet albo jedno i drugie naraz. Mapa działa bez internetu.

[**Pobierz .deb**](https://github.com/sq9atk/Eterion-Aprs/releases/latest) · [Instalacja](#instalacja) · [Obrazki](#obrazki-przez-aprs) · [Możliwości](#możliwości) · [Galeria](#galeria) · [Instrukcja PDF](docs/instrukcja.pdf) · [Manual in English (PDF)](docs/manual.pdf) · [Pełny opis](docs/opis.md) · [Artykuł](https://vhf.com.pl/artykuly/eterion-aprs)

![Mapa OpenStreetMap ze stacjami i lista odebranych stacji, motyw Jasny](docs/zrzuty/glowny.jpg)

</div>

## Obrazki przez APRS

Eterion wysyła i odbiera małe obrazki i zdjęcia zwykłymi ramkami APRS, przez radio albo internet.

| | |
|---|---|
| ![Rozmowa z wysłanym zdjęciem](docs/zrzuty/depesze.jpg) | ![Okienko wysyłania obrazka](docs/zrzuty/wysylanie-obrazka.jpg) |

- Do 256 × 256 punktów i 6 odcieni szarości: własne zdjęcie albo sam tekst.
- Przed wysłaniem widać, ile to ramek. Czarno-biały 64 × 64 to około 8 ramek i 40 sekund.
- Zgubione części odbiorca zamawia sam, bez powtarzania całości.
- Po drugiej stronie też musi być Eterion.

## Możliwości

- **Mapa w paczce.** Wektorowa mapa Polski i okolic z drogami, nazwami, lasami, wodami i rzeźbą terenu działa bez internetu. Do tego siatka lokatorów do pięciu poziomów, zakładki i ślady stacji.
- **Eter i internet naraz.** Stacje z radia i z APRS-IS widać razem, z osobnymi oznaczeniami. Własne ramki idą obiema drogami. Od 1.7.0 można włączyć iGate z eteru do internetu.
- **Depesze.** Rozmowy z potwierdzeniami, ponawianiem i ścieżką dobieraną do digi, które naprawdę Cię słyszą. Mogą też przychodzić na e-mail.
- **Długie teksty.** Do 5000 znaków z kompresją, w dużo mniejszej liczbie ramek. Obie strony potrzebują Eteriona 1.5.0 lub nowszego. Sposób zapisu jest jawny, to nie szyfrowanie.
- **Radio tam, laptop tu.** Komputer przy radiu pracuje jako serwer, a drugi jest jego oknem przez SSH, z podsłuchem radia.
- **Dostęp zdalny.** Mapa, depesze i nadawanie w przeglądarce telefonu albo innego komputera, po haśle: po wifi, a po włączeniu także z internetu (bez szyfrowania). Domyślnie wyłączony.
- **Pogoda, telemetria, biuletyny** i zapytania do stacji.
- **Porządek w eterze.** Ustawienia → Flood pokazują, kto nadaje za często, a „Blokady” go ukrywają.
- **Lekki.** Sam Python i zwykły JavaScript, bez pip i bez npm. Działa na starych komputerach, także 32-bitowych.
- **Dodatkowe beacony** dla urządzeń w domu, każdy z własnym znakiem, ikoną, pozycją i odstępem. Depesze można odbierać i pisać ze znaku beacona („Od”).
- **Droga ramki** po najechaniu na stację i pakiety każdej depeszy w jednym okienku.
- **Siedem motywów wyglądu i sześć motywów mapy**, wybieranych osobno; język angielski (domyślny) albo polski.

## Galeria

| | |
|---|---|
| ![Karta stacji i jej ślad, motyw Morski](docs/zrzuty/morski.jpg) | ![Surowe ramki i siatka lokatorów, motyw Wojskowy](docs/zrzuty/wojskowy.jpg) |
| Karta stacji i ślad, motyw i mapa Morskie | Ramki z eteru i internetu, siatka lokatorów, motyw Wojskowy |
| ![Raporty pogodowe i temperatury na mapie, motyw Ciemny](docs/zrzuty/pogoda.jpg) | ![Telemetria i mapa z lasami i rzeźbą terenu, motyw Eterion](docs/zrzuty/teren.jpg) |
| Stacje pogodowe, motyw Ciemny | Telemetria, lasy i rzeźba terenu bez internetu, motyw Eterion |
| ![Ustawienia dostępu zdalnego](docs/zrzuty/dostep.jpg) | ![Lista stacji w motywie APRSdroid](docs/zrzuty/aprsdroid.jpg) |
| Dostęp zdalny, motyw Jasny z OpenStreetMap | Motyw APRSdroid |
| ![Siatka lokatorów na mapie OpenStreetMap](docs/zrzuty/siatka.jpg) | ![Program w małym oknie](docs/zrzuty/male-okno.jpg) |
| Siatka lokatorów na OpenStreetMap | Małe okno, same ikony |

| W telefonie | Szczegóły stacji | Dziennik Direwolfa | Tryb pracy |
|---|---|---|---|
| ![Eterion w telefonie](docs/zrzuty/telefon.jpg) | ![Szczegóły stacji](docs/zrzuty/stacja.jpg) | ![Zakładka Monitor](docs/zrzuty/monitor.jpg) | ![Wybór trybu pracy](docs/zrzuty/tryb-pracy.jpg) |

Znaki i treści na zrzutach są zmyślone.

## Instalacja

Jedna paczka działa na Ubuntu od 14.04 do 26.04. **[Pobierz najnowszą paczkę .deb](https://github.com/sq9atk/Eterion-Aprs/releases/latest)** (jest też w [artykule na vhf.com.pl](https://vhf.com.pl/artykuly/eterion-aprs)) i zainstaluj:

    sudo apt install ./eterion_*_all.deb

Potem uruchom „Eterion APRS” z menu programów albo wpisz `eterion`. Program otworzy się we własnym oknie; strona jest też pod adresem http://127.0.0.1:8073/. Na komputerze, który ma używać radia, zainstaluj też Direwolfa: `sudo apt install direwolf`.

Na Ubuntu 14.04 zamiast `apt install ./…` użyj `sudo dpkg -i eterion_*.deb`. Bez internetu: `sh instaluj.sh` obok paczki i katalogu `dodatki/` (Direwolf i biblioteka ikony dla 16.04–24.04, 64-bit; skrypt jest w `tools/`). Direwolfa dla 14.04 nie ma w Ubuntu.

### Uruchomienie ze źródeł

Bez instalowania i bez budowania, wystarczy Python 3:

    git clone --depth 1 https://github.com/sq9atk/Eterion-Aprs.git
    cd Eterion-Aprs
    python3 -m eterion

Własne okno i ikona przy zegarze wymagają bibliotek systemu: `sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 gir1.2-ayatanaappindicator3-0.1` (na starszych Ubuntu `gir1.2-webkit2-4.0` i `gir1.2-appindicator3-0.1`). Bez nich program otwiera się w przeglądarce. Zainstalowanego Eteriona najpierw zakończ: obie kopie używają tych samych danych z `~/.eterion` i tego samego portu.

### W przeglądarce zamiast okna

Gdy program działa, to samo co w oknie jest pod adresem http://127.0.0.1:8073/ w przeglądarce na tym komputerze. Otwiera go też „Otwórz w przeglądarce” w menu ikony przy zegarze. `eterion --bez-przegladarki` uruchamia program bez okna.

## Pierwsze kroki

1. W Ustawieniach wpisz znak i wskaż swoją stację na mapie.
2. Masz radio: uruchom Direwolfa, program sam połączy się z portem 8000 (AGWPE). Radio kluczuje Direwolf według linii `PTT` w `direwolf.conf`.
3. Bez radia: w sekcji „APRS-IS” zaznacz „Włącz”. Do nadawania potrzebny jest passcode.
4. Na początku program tylko odbiera. Nadawanie włącza „Pozwól nadawać” w sekcji „Moja stacja”; potrzebne jest do niego pozwolenie radiowe.

Tryby pracy, ścieżki, obrazki, polecenia i pliki opisuje [pełny opis](docs/opis.md), a to samo z obrazkami [instrukcja PDF](docs/instrukcja.pdf).

## Autor

SQ9ATK, https://vhf.com.pl, sq9atk@vhf.com.pl

## Licencje

Program: GPL w wersji 2 lub późniejszej. aprslib: GPL 2. Leaflet: BSD-2. protomaps-leaflet: BSD-3. Spis programów i urządzeń APRS: [aprs-deviceid](https://github.com/aprsorg/aprs-deviceid) (Hessu OH7LZB i inni), CC BY-SA 2.0; plik `vendor/aprs_deviceid/tocalls.json` to jego skrót na tej samej licencji. Litery na obrazkach: X11 misc-fixed (domena publiczna) i DejaVu Sans Mono (licencja Bitstream Vera). Czcionka programu: Barlow, a dla znaków i ramek IBM Plex Mono, obie OFL 1.1 (`static/vendor/LICENSE-barlow`, `LICENSE-ibm-plex`). Ikony APRS: hessu/aprs-symbols, szczegóły w `static/vendor/LICENSE-aprs-symbols.md`. Dane mapy: © OpenStreetMap (ODbL); prosta mapa z wydania Overture Maps 2026-12-16. Lasy, łąki i zabudowa: © ESA WorldCover (CC BY 4.0), zmienione dane Copernicus Sentinel 2020, przez Overture Maps.
