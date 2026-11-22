<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# app/template/app/icons

## Cel
Ikona aplikacji: znak Danaco Group (niebieskie i żółte szewrony) na białym tle. Znak pochodzi ze strony firmowej
danaco-group.pl (`assets/img/logo/primary-mark.png`, 377 × 365 px) i jest zapisany jako `mark-source.png`.

## Kto korzysta
`manifest.webmanifest` (ikony 192, 512 i maskowalna), `index.html` (`apple-touch-icon`), `service-worker.js` (ikona i znaczek
powiadomienia), `danaco_diagnostic/app.py` (podaje pliki PNG pod `/ikony/`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `mark-source.png` | znak Danaco Group, źródło wszystkich ikon poniżej | danaco-official (kopia ze strony firmowej) | tak |
| `icon-512.png` | ikona aplikacji (Android, komputer): biały kafel z zaokrąglonymi rogami i cienką ramką `#D5DAE5`, znak o wysokości 330 px | danaco-official | tak |
| `icon-192.png` | ta sama ikona w rozmiarze 192 × 192 (`magick icon-512.png -filter Lanczos -resize 192x192`) | danaco-official | tak |
| `icon-maskable-512.png` | ikona maskowalna: biała pełna plansza, znak o wysokości 270 px (w strefie bezpiecznej, system przycina ją sam) | danaco-official | tak |
| `apple-touch-icon.png` | ikona iPhone'a 180 × 180: biała pełna plansza, znak o wysokości 120 px | danaco-official | tak |
| `badge-96.png` | biały znaczek powiadomienia na pasku Androida (adres `/ikony/znaczek-96.png`): sama sylwetka znaku (wysokość 84 px) na przezroczystym tle | danaco-official | tak |

Polecenia (ImageMagick, w tym katalogu):
```
magick -size 512x512 xc:none -fill white -stroke '#D5DAE5' -strokewidth 2 -draw 'roundrectangle 1,1 510,510 112,112' \( mark-source.png -filter Lanczos -resize x330 \) -gravity center -composite icon-512.png
magick -size 512x512 xc:white \( mark-source.png -filter Lanczos -resize x270 \) -gravity center -composite icon-maskable-512.png
magick -size 180x180 xc:white \( mark-source.png -filter Lanczos -resize x120 \) -gravity center -composite apple-touch-icon.png
magick mark-source.png -filter Lanczos -resize x84 -fill white -colorize 100 -background none -gravity center -extent 96x96 badge-96.png
```

## Sprzątanie
Nic nie jest czyszczone automatycznie. Przeglądarka odświeża ikonę zainstalowanej aplikacji sama dopiero po jakimś czasie;
na komputerze najszybciej pomaga odinstalowanie aplikacji i ponowne zainstalowanie ze strony.
