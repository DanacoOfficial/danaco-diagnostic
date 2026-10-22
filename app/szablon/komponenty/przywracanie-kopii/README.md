# przywracanie-kopii

## Cel
Okno przywracania plików z punktu kopii: zamontowana kopia, różnice i przywrócenie.

## Kto korzysta
- Moduły importujące: `komponenty/edytor/edytor.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kopie/kopie.js`, `komponenty/wlasciwosci/wlasciwosci.js`.
- Publiczny interfejs (eksporty): `dataKopii`, `etykietaKopii`, `blokPunktowKopii` (lista restore points w `data-table`, bez sortowania w adresie), `infoKopia`, `otworzPrzywracanie`.
- Punkty styku: klasy z przedrostkiem `przywracanie-kopii-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `przywracanie-kopii.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `przywracanie-kopii.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
