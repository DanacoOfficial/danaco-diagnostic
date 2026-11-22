<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# dymek

## Cel
Dymki z opisami przy najechaniu i przy fokusie z klawiatury oraz opisy elementów z katalogu opisów.

## Kto korzysta
- Moduły importujące: `components/assistant/assistant.js`, `components/editor/editor.js`, `components/trash/trash.js`, `components/vms/vms.js`, `components/visits/visits.js`, `components/repair-window/repair-window.js`, `components/table/table.js`, `components/ribbon/ribbon.js`, `components/chart/chart.js`, `common/browser-history.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `dymek`, `opisZRejestru`, `pokazDymek`, `ukryjDymek`, `odswiezDymek`, `przywrocDymek`.
- Dymek wskazany w otwartym oknie leży w tym oknie; gdy repair zamyka się albo przerysowuje treść (`replaceChildren`), `przywrocDymek` (wołana z zamknięcia okna, `odswiezDymek`, `ustawDymek` i zdarzenia `close`) wraca z elementem `#dymek` do `document.body` (zgłoszenie #33).
- Punkty styku: klasy z przedrostkiem `dymek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tooltip.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `tooltip.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
