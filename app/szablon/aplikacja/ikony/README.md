# app/szablon/aplikacja/ikony

## Cel
Ikona aplikacji: ciemnoniebieskie tło (kolory ze strony danaco-group.pl) i żółta linia pulsu. Rysunek jest własny, bez
cudzych znaków.

## Kto korzysta
`manifest.webmanifest` (ikony 192, 512 i maskowalna), `index.html` (`apple-touch-icon`), `service-worker.js` (ikona i znaczek
powiadomienia), `danaco_diagnostic/aplikacja.py` (podaje pliki PNG pod `/ikony/`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `ikona.svg` | źródło ikony z zaokrąglonymi rogami (Android i komputer) | admin | tak |
| `ikona-pelna.svg` | źródło ikony bez zaokrągleń (ikona maskowalna i ikona iPhone'a, które system przycina sam) | admin | tak |
| `znaczek.svg` | źródło białego znaczka powiadomienia na pasku Androida | admin | tak |
| `ikona-192.png`, `ikona-512.png` | ikona aplikacji (`resvg -w <rozmiar> ikona.svg`) | admin | tak |
| `ikona-maskowalna-512.png` | ikona maskowalna (`resvg -w 512 ikona-pelna.svg`) | admin | tak |
| `apple-touch-ikona.png` | ikona iPhone'a 180 × 180 (`resvg -w 180 ikona-pelna.svg`) | admin | tak |
| `znaczek-96.png` | znaczek powiadomienia (`resvg -w 96 znaczek.svg`) | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
