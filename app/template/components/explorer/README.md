# eksplorator

## Cel
Eksplorator plików serwera: lista katalogu, ścieżka, wysyłanie, operacje na plikach i zbiorcze.

## Kto korzysta
- Moduły importujące: `components/disks/disks.js`, `components/editor/editor.js`, `components/path-element/path-element.js`, `components/repair-history/repair-history.js`, `components/backups/backups.js`, `components/trash/trash.js`, `components/vms/vms.js`, `components/mail/mail.js`, `components/processes/processes.js`, `components/backup-point-restore/backup-point-restore.js`, `components/permissions/permissions.js`, `components/properties/properties.js`, `components/tasks/tasks.js`, `common/view-rendering.js`, `common/management.js`.
- Publiczny interfejs (eksporty): `rodzicSciezki`, `polaczSciezke`, `zapytaniePlikow`, `odswiezListe`, `pobierzPlik`, `bladKopii`, `LIMIT_EDYCJI_B`, `widokPliki`, `przewinDoWskazanegoPliku`, `ROZSZERZENIA_OBRAZOW`, `wczytajPodglad`, `otworzPodgladPdf`, `wczytajEdycje`, `trescEdytora`.
- Punkty styku: klasy z przedrostkiem `eksplorator-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `explorer.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `explorer.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
