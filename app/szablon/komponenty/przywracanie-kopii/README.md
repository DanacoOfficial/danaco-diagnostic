# przywracanie-kopii

## Cel
Okno przywracania plików z punktu kopii: zamontowana kopia, różnice i przywrócenie.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/edytor`, `komponenty/eksplorator`, `komponenty/historia-napraw`, `komponenty/kopie`, `komponenty/wlasciwosci`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `dataKopii(iso)`
  - `etykietaKopii(p)`
  - `blokPunktowKopii(ctx)`
  - `infoKopia(serwer, kopia)`
  - `otworzPrzywracanie(serwer, sciezka, kopia, opcje)` — Przywracanie jednego wpisu z zamontowanej kopii
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `przywracanie-kopii-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `przywracanie-kopii.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `przywracanie-kopii.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
