<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# confirm

## Cel
Jedno okno potwierdzenia dla każdej zmiany stanu: czasownik na przycisku i „Anuluj”, ryzyko, „Czy da się cofnąć” oraz — gdy są dane — podgląd „było → będzie”. Akcje odwracalne jednym kliknięciem
nie mają okna: `undoableAction` wykonuje je od razu i daje „Cofnij” w toaście. Zastępuje `okno-naprawy` i pięć okien własnych (współistnieją do przebudowy widoków na klocki); okno naprawy z tokenem usługi zostaje tam, gdzie usługa wymaga przygotowania naprawy.

## Kto korzysta
- Widok przykładowy `components/view-examples` (pakiet na żądanie „examples”); klocki `form-actions` (okno „Zastosuj” z podglądem zmian) i `tile-group` (naprawa zaznaczonych).
- Publiczny interfejs (eksporty): `confirmAction(spec)` → obietnica `true`/`false`, `undoableAction(spec)`, `confirmIsOpen()`.
- Hasło Danaco Official: `confirmAction({ …, password: true, onConfirm: async ({ password }) => … })` dodaje pole typu password (`autocomplete="off"`, wymagane, Enter w polu potwierdza); `onConfirm` dostaje `{ password }`, a bez opcji dostaje `{}`. Opcja wymaga `onConfirm`. Wartość żyje tylko w stanie okna: znika po każdym zamknięciu (potwierdzenie, „Anuluj”, Esc) i po nieudanej próbie (fokus wraca do pustego pola); puste pole nie wywołuje `onConfirm`. Pole ma `data-confirm="password-input"`, kontener `data-confirm="password"`.
- Model bez DOM: `common/confirm-model.js` (`normalizeConfirm`, `changeRows`, `describeChange`, `undoToastSpec`); etykiety: `LABELS` w `common/labels.js`.
- Punkty styku: klasy z przedrostkiem `confirm-` należą wyłącznie do tego komponentu; okno ma stały kontener `#okno-potwierdzenia`, stan w `data-confirm-state` (`open`, `busy`, `error`), przyciski w `data-akcja` (`confirm`, `confirm-cancel`, `confirm-close`, `undo`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `confirm.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `confirm.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
