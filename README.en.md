<div align="center">

### 🇬🇧 English &nbsp;|&nbsp; 🇵🇱 [Czytaj po polsku](README.md)

<img src="eterion/static/icon.svg" width="96" alt="Program icon">

# Eterion APRS

**An APRS / APRS-IS client for Ubuntu that also sends small pictures in ordinary APRS frames.**

A lighter and simpler alternative to Xastir, which hangs and is overloaded with features. Radio through Direwolf, internet only, or both at once. The map works without internet.

[**Download .deb**](https://github.com/sq9atk/Eterion-Aprs/releases/latest) · [Installation](#installation) · [Pictures](#pictures-over-aprs) · [Features](#features) · [Gallery](#gallery) · [Manual (PDF)](docs/manual.pdf) · [Full description (in Polish)](docs/opis.md) · [Article (in Polish)](https://vhf.com.pl/artykuly/eterion-aprs)

![Map from OpenStreetMap with stations and the list of heard stations, Light theme](docs/zrzuty/en/glowny.jpg)

</div>

## Pictures over APRS

Eterion sends and receives small pictures and photos in ordinary APRS frames, over radio or the internet.

| | |
|---|---|
| ![Conversation with a sent photo](docs/zrzuty/en/depesze.jpg) | ![Picture sending window](docs/zrzuty/en/wysylanie-obrazka.jpg) |

- Up to 256 × 256 points and 6 shades of grey: your own photo or just text.
- You see the number of frames before sending. A black and white 64 × 64 picture takes about 8 frames and 40 seconds.
- The receiver asks for lost parts by itself, without repeating the whole picture.
- The other side must run Eterion too.

## Features

- **Map in the package.** A vector map of Poland and its surroundings with roads, names, forests, waters and terrain relief works without internet. Outside this area use the online OpenStreetMap map. There is also a locator grid with up to five levels, bookmarks and station tracks.
- **Radio and internet at once.** Stations from radio and from APRS-IS are shown together, with separate marks. Your own frames go both ways. Since 1.7.0 you can turn on an iGate from radio to the internet.
- **Messages.** Conversations with acknowledgements, retries and a path matched to the digipeaters that really hear you. They can also be forwarded to e-mail.
- **Long texts.** Up to 5000 characters with text compression, in far fewer frames. Both sides need Eterion 1.5.0 or newer. The format is public; it is not encryption.
- **Radio there, laptop here.** The computer next to the radio works as a server, and another one is its window over SSH, with live listening to the radio.
- **Remote access.** Map, messages and transmitting in the browser of a phone or another computer, with a password: over wifi and, once enabled, from the internet (without encryption). Off by default.
- **Weather, telemetry, bulletins** and station queries.
- **Order on the air.** Settings → Flood shows who transmits too often, and “Blocked” hides them.
- **Light.** Only Python and plain JavaScript, no pip and no npm. Works on old computers, including 32-bit ones.
- **Extra beacons** for devices at home, each with its own callsign, icon, position and interval. Messages can be received and sent with a beacon callsign (“From”).
- **Frame route** when you point at a station, and the packets of every message in one window.
- **Eight themes and six map themes**, chosen separately; English (default) or Polish.

## Gallery

| | |
|---|---|
| ![Station card and its track, Maritime theme](docs/zrzuty/en/morski.jpg) | ![Raw frames and locator grid, Military theme](docs/zrzuty/en/wojskowy.jpg) |
| Station card and track, Maritime theme and map | Frames from radio and internet, locator grid, Military theme |
| ![Weather reports and temperatures on the map, Dark theme](docs/zrzuty/en/pogoda.jpg) | ![Telemetry and a map with forests and terrain relief, Eterion theme](docs/zrzuty/en/teren.jpg) |
| Weather stations, Dark theme | Telemetry, forests and terrain relief without internet, Eterion theme |
| ![Remote access settings](docs/zrzuty/en/dostep.jpg) | ![Station list in the APRSdroid theme](docs/zrzuty/en/aprsdroid.jpg) |
| Remote access, Light theme with OpenStreetMap | APRSdroid theme |
| ![Locator grid on the OpenStreetMap map](docs/zrzuty/en/siatka.jpg) | ![The program in a small window](docs/zrzuty/en/male-okno.jpg) |
| Locator grid on OpenStreetMap | Small window, icons only |

| On a phone | Station details | Direwolf log | Operating mode |
|---|---|---|---|
| ![Eterion on a phone](docs/zrzuty/en/telefon.jpg) | ![Station details](docs/zrzuty/en/stacja.jpg) | ![Monitor tab](docs/zrzuty/en/monitor.jpg) | ![Choosing the operating mode](docs/zrzuty/en/tryb-pracy.jpg) |

Callsigns and texts in the screenshots are made up.

## Installation

One package works on Ubuntu from 14.04 to 26.04. **[Download the latest .deb package](https://github.com/sq9atk/Eterion-Aprs/releases/latest)** (it is also linked in the [article on vhf.com.pl](https://vhf.com.pl/artykuly/eterion-aprs), in Polish) and install it:

    sudo apt install ./eterion_*_all.deb

Then start “Eterion APRS” from the applications menu or type `eterion`. The program opens in its own window; the same page is also at http://127.0.0.1:8073/. On the computer that will use a radio, install Direwolf too: `sudo apt install direwolf`.

On Ubuntu 14.04 use `sudo dpkg -i eterion_*.deb` instead of `apt install ./…`. Without internet: `sh instaluj.sh` next to the package and the `dodatki/` directory (Direwolf and the icon library for 16.04–24.04, 64-bit; the script is in `tools/`). Direwolf is not available in Ubuntu 14.04.

### Running from source

No installation and no building, Python 3 is enough:

    git clone --depth 1 https://github.com/sq9atk/Eterion-Aprs.git
    cd Eterion-Aprs
    python3 -m eterion

The program's own window and the icon near the clock need system libraries: `sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 gir1.2-ayatanaappindicator3-0.1` (on older Ubuntu `gir1.2-webkit2-4.0` and `gir1.2-appindicator3-0.1`). Without them the program opens in the browser. Quit an installed Eterion first: both copies use the same data in `~/.eterion` and the same port.

### In the browser instead of the window

While the program is running, the same page is at http://127.0.0.1:8073/ in the browser on this computer. “Open in browser” in the menu of the icon near the clock opens it too. `eterion --bez-przegladarki` starts the program without a window.

## First steps

1. In Settings enter your callsign and pick your station on the map.
2. With a radio: start Direwolf, the program connects to port 8000 (AGWPE) by itself. Direwolf keys the radio according to the `PTT` line in `direwolf.conf`.
3. Without a radio: tick “Enable” in the “APRS-IS” section. Transmitting needs a passcode.
4. At first the program only receives. “Allow transmitting” in the “My station” section turns transmitting on; you need an amateur radio licence for that.

Operating modes, paths, pictures, commands and files are described, with screenshots, in the [manual (PDF)](docs/manual.pdf); the [full description](docs/opis.md) is in Polish.

## Author

SQ9ATK, https://vhf.com.pl, sq9atk@vhf.com.pl

## Licences

Program: GPL version 2 or later. aprslib: GPL 2. Leaflet: BSD-2. protomaps-leaflet: BSD-3. APRS software and device list: [aprs-deviceid](https://github.com/aprsorg/aprs-deviceid) (Hessu OH7LZB and others), CC BY-SA 2.0; the file `vendor/aprs_deviceid/tocalls.json` is its shortened version under the same licence. Letters on pictures: X11 misc-fixed (public domain) and DejaVu Sans Mono (Bitstream Vera licence). Program font: Barlow, and IBM Plex Mono for callsigns and frames, both OFL 1.1 (`static/vendor/LICENSE-barlow`, `LICENSE-ibm-plex`). APRS icons: hessu/aprs-symbols, details in `static/vendor/LICENSE-aprs-symbols.md`. Map data: © OpenStreetMap (ODbL); the simple map comes from the Overture Maps release 2026-12-16. Forests, meadows and buildings: © ESA WorldCover (CC BY 4.0), modified Copernicus Sentinel data 2020, via Overture Maps.
