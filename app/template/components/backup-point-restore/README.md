# przywracanie-kopii

## Cel
Okno przywracania plików z punktu kopii: zamontowana kopia, różnice i przywrócenie.

## Kto korzysta
- Moduły importujące: `components/editor/editor.js`, `components/explorer/explorer.js`, `components/repair-history/repair-history.js`, `components/backups/backups.js`, `components/properties/properties.js`.
- Publiczny interfejs (eksporty): `dataKopii`, `etykietaKopii`, `blokPunktowKopii` (lista restore points w `data-table`, bez sortowania w adresie), `infoKopia`, `otworzPrzywracanie`.
- Punkty styku: klasy z przedrostkiem `przywracanie-kopii-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `backup-point-restore.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `backup-point-restore.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
