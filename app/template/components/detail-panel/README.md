<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# detail-panel

## Cel
Panel szczegółów: szczegół elementu listy obok niej, bez opuszczania strony. 480 px obok treści od 1200 px, nakładka po prawej od 820 do 1199 px, pełny ekran (z pułapką fokusu) poniżej 820 px.
Otwarty panel jest w adresie (`?panel=<id>`), `Esc` i „Zamknij” zamykają go, a fokus wraca na element, który go otworzył. W nagłówku „Otwórz jako stronę” (adres istniejącej trasy szczegółów).
Treść: „Co możesz zrobić” (akcje), „Fakty” (`fact-list`), „Powiązane” (linki). Pozycja, której już nie ma: „Tej pozycji już nie ma.” i „Zamknij”. Zastępuje strony szczegółów i okna Właściwości
(współistnieją do przebudowy widoków na klocki).

## Kto korzysta
- Widok przykładowy `components/view-examples` (karta „Panel szczegółów”: `data-table` + `detail-panel` + `confirm`).
- Publiczny interfejs (eksporty): `detailPanel({ key, items, getId, render })`, `detailLayout(main, panel)`, `openDetailPanel(id)`, `closeDetailPanel()`; `render(element)` → `{ title, kicker, pageHref, actions, facts, related }`.
- Zależności: `fact-list`, `common/routes.js` (`?panel=`), `common/labels.js`.
- Punkty styku: klasy z przedrostkiem `detail-panel-` należą wyłącznie do tego komponentu; selektory testów: `data-detail-panel`, `data-panel-id`, `data-stan-panelu` (`open`, `gone`), `data-panel-opener`, `data-akcja` (`panel-close`, `panel-page`, `panel-close-gone`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `detail-panel.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `detail-panel.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
