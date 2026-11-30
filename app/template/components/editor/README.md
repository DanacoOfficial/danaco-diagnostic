<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# edytor

## Cel
Edytor plików w programie głównym: edytor kodu ładowany przy otwarciu pliku, szkic niezapisanych zmian (także karty edytora), pytanie przy opuszczaniu edytora i skrót `Ctrl+S`, który zleca zapis pakietowi `file-editor`. Widok edycji (karty, podgląd różnic, zapis z potwierdzeniem) jest w pakiecie na żądanie `components/file-editor`.

## Kto korzysta
- Moduły importujące: `components/explorer/explorer.js`, `components/trash/trash.js`, `components/new-version/new-version.js`, `common/browser-history.js`, `common/view-rendering.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `szkicDoPrzywrocenia`, `przywrocSzkic`, `odrzucSzkic`, `edycjaNiezapisana`, `kartaEdytora`, `zaladujPakietEdytora`, `zamontujEdytor`, `zapytajOWyjscieZEdytora`, `widokEdycji` (pakiet `file-editor`).
- Punkty styku: klasy z przedrostkiem `edytor-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `editor.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `editor.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
