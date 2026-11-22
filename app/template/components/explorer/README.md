<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# eksplorator

## Cel
Eksplorator plików serwera. W programie głównym zostają żądania do usługi i lista katalogu (`explorer.js`); widok — pasek akcji w szkielecie strony („Wyślij pliki” i „Więcej ▾”),
lista na `data-table` z filtrami (`filter-list`: szukaj, typ, rozmiar, data), Właściwości w `detail-panel` (`?panel=<nazwa>`) i wszystkie czynności w oknach `confirm` — jest w pakiecie na żądanie `files`.

## Kto korzysta
- Moduły importujące `explorer.js`: `components/disks/disks.js`, `components/editor/editor.js`, `components/path-element/path-element.js`, `components/file-editor/file-editor.js`, `komponenty/repair-history/repair-history.js`, `components/backups/backups.js`, `components/trash/trash.js`, `components/vms/vms.js`, `components/mail/mail.js`, `components/processes/processes.js`, `components/backup-point-restore/backup-point-restore.js`, `components/shared-files/shared-files.js`, `komponenty/permissions/permissions.js`, `components/properties/properties.js`, `components/tasks/tasks.js`, `common/view-rendering.js`, `common/views.js`, `common/management.js`.
- Publiczny interfejs `explorer.js` (eksporty): `rodzicSciezki`, `polaczSciezke`, `bladApi`, `zapytaniePlikow`, `pobierzListe`, `odswiezListe`, `pobierzPlik`, `bladKopii`, `widokPliki` (szkielet rendering z pakietu `files`), `przewinDoWskazanegoPliku`, `ROZSZERZENIA_OBRAZOW`, `wczytajPodglad`, `otworzPodgladPdf`, `wczytajEdycje`, `trescEdytora`.
- Pakiet `files` (`explorer-view.js`, `explorer-operations.js`, `../properties/properties-panel.js`) eksportuje `filesView`.
- Punkty styku: klasy z przedrostkiem `eksplorator-` należą wyłącznie do tego komponentu; selektory testów to atrybuty `data-files` (`page`, `path`, `name`, `message`, `upload-progress`, `upload-input`, `drop-zone`, `new-entry`, `go-to`, `operation-form`, `search-results`) i `data-akcja` (`files-upload`, `files-bulk-*`, `files-operation-*`, `files-search-*`, `files-props-*`, `panel-*`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `explorer.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `explorer.js` | moduł ES w programie głównym: żądania `/api/pliki/*`, lista katalogu, podgląd obrazu, wczytanie pliku do edytora, szkielet `widokPliki` | administrator | tak |
| `explorer-view.js` | moduł ES pakietu `files`: widok katalogu (szkielet, `Resource`, `filter-list`, `data-table`, `detail-panel`, formularze wpisów) | administrator | tak |
| `explorer-operations.js` | moduł ES pakietu `files`: czynności na plikach z oknami `confirm` (do kosza, zmiana nazwy, nowy katalog, wysyłanie, pobieranie, kopiowanie, przenoszenie, ZIP) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
