<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# data-table

## Cel
Tabela danych dla list: kolumny z priorytetem (p4, p3, p2 znikają na węższych ekranach według szerokości kontenera), poniżej 560 px każdy wiersz jest kartą, sortowanie po nagłówku (`aria-sort`, `?sort=`),
zaznaczanie wierszy (pole w nagłówku + pasek działań zbiorczych dopiero po zaznaczeniu co najmniej jednego wiersza), kolumna „Działania” (od 1600 px przycisk z napisem + menu „⋯”, poniżej jedno menu „⋯” z akcją główną na pierwszym miejscu),
kliknięcie wiersza poza kontrolkami = akcja główna oznaczona `rowClick: true`, nawigacyjna, niezmieniająca stanu i nieniszcząca, stany wiersza (zajęty, błąd, zaznaczony, rozwinięty), **wiersz rozwijany** (`Enter` na przycisku albo `→`, zwijanie `←`, `aria-expanded`, `?row=` w adresie, ładowanie przy pierwszym rozwinięciu),
wartości techniczne (obcięcie z wielokropkiem i pełną wartością w `title`), automatyczne ukrywanie kolumn z samymi „—” i **grupowanie wierszy** funkcją klucza (wiersz grupy: nazwa, liczba, najgorszy stan, rozwijany, zaznaczanie i działania na grupie).
Zastępuje `tabela` i 11 własnych tabel (współistnieją do przebudowy widoków na klocki).

## Kto korzysta
- Widok przykładowy `components/view-examples` (karta „Tabela”: tabela usług i tabela „Instancje usług” z grupowaniem); filtry i licznik „N z M” dodaje klocek `filter-list`.
- Publiczny interfejs (eksporty): `dataTable(options)`. Opcje (zgodne wstecz — nowe są opcjonalne):
  - `key`, `label`, `rows`, `defaultSort`, `rowLabel`, `emptyText`, `rowState`, `expand` (`load`, `render`, `what`, `height`), `bulk` (zaznaczone wiersze → przyciski paska), `select` (pola zaznaczania).
  - `columns`: `{ id, label, priority 1–4, sortable, value, render, main, numeric }` oraz nowe: `technical` (alias `nowrap`) — wartość bez łamania, obcięta wielokropkiem (do 20 znaków), pełna w `title`; `title` (wiersz → tekst podpowiedzi); `keepEmpty: true` — kolumna nie jest ukrywana, gdy wszystkie wiersze mają „—”.
  - `hideEmptyColumns: false` — wyłącza automatyczne ukrywanie kolumn, w których wszystkie widoczne wiersze są puste („—”, brak wartości). Nie ukrywa kolumny głównej, pierwszej, `keepEmpty` ani bieżącego sortowania.
  - `actions` (wiersz → `{ main: { label, icon, onclick | href, attrs, opis }, more: [pozycje menu] }`) i `actionsMode`: `"auto"` (domyślnie: od 1600 px przycisk z napisem + menu „⋯” z `more`, poniżej jedno menu „⋯” z `main` na pierwszym miejscu), `"button"`, `"menu"`. W układzie menu atrybuty `attrs` trafiają na pozycję menu, a `data-panel-opener` na przycisk menu (wraca na niego fokus po zamknięciu panelu). Zmiana szerokości okna przez 1600 px odświeża widok.
  - **Kliknięcie wiersza** (poza kontrolkami, bez zaznaczonego tekstu) wykonuje akcję główną wyłącznie wtedy, gdy spełnione są wszystkie warunki: (1) `main.rowClick: true`; (2) akcja jest nawigacyjna — `main.navigation: true` albo etykieta zaczyna się od: Otwórz, Szczegóły, Pokaż, Edytuj, Właściwości, Podgląd, Przeglądaj (z polskimi znakami i bez); (3) nie jest niszcząca (`danger: true` albo etykieta usuwania: Usuń, Wyloguj, Zatrzymaj, Wyłącz, Zakończ, Odwołaj, Zablokuj, Cofnij…); (4) nie zmienia stanu — etykieta z listy: Przywróć, Opróżnij, Uruchom (też „Uruchom ponownie”), Restartuj, Zastosuj, Zatwierdź, Wykonaj, Wdróż, Nadpisz, Zapisz, Wyślij, Napraw (cały wyraz; etykieta wygrywa z `navigation: true`); (5) nie jest zablokowana. Bez `rowClick` kliknięcie wiersza nic nie robi (domyślnie). Wiersz nie obsługuje klawiatury (Enter na wierszu niczego nie wykonuje); klawiaturą używa się przycisku albo menu „⋯”.
  - **Zablokowana akcja główna** (`main.disabled: true` albo `attrs["aria-disabled"]: "true"`): `main.reason` (tekst powodu) jest widoczny w menu „⋯” i na przycisku od 1600 px — atrybut `title`, ukryty tekst dla czytnika (`aria-describedby`), `aria-disabled="true"` (bez natywnego `disabled`, żeby element dało się sfokusować i przeczytać powód). Kliknięcie pokazuje powód w powiadomieniu (bez powodu: „Ta czynność jest teraz niedostępna.”) i niczego nie wykonuje; zablokowany odnośnik (`href`) jest przyciskiem bez przejścia; kliknięcie wiersza też jest zablokowane.
  - **Menu „⋯”**: pozycje z `danger: true` są w kolorze „niebezpieczny” i stoją na końcu; niszcząca akcja główna (w układzie menu) też trafia na koniec, nie jest pierwszą pozycją, jeśli są inne.
  - `groupBy`: funkcja klucza wiersza (`(wiersz) => klucz`, np. `danaco-praca-N.service` → `danaco-praca-*`) albo `{ key, label (klucz, wiersze → tekst), state (wiersz → stan: critical/warning/info/unknown/ok/neutral albo polskie krytyczne/uwaga/ok), stateLabel (stan, wiersze → tekst), actions (klucz, wiersze → { main, more }; `main.onclick(wiersze, klucz)`), minSize (domyślnie 2; wiersze bez klucza i grupy mniejsze niż minSize zostają zwykłymi wierszami), column (kolumna, po której grupujemy — ukrywana, gdy każdy wiersz jest w grupie), defaultOpen }`. Jeden nagłówek kolumn dla całej tabeli, grupa to wiersz-separator; pole grupy zaznacza jej wiersze (także ukryte w zwiniętej grupie), a pasek zbiorczy działa na wszystkich zaznaczonych.
- Model bez DOM: `common/data-table-model.js` (sortowanie, zaznaczanie, ruch fokusu), `data-table-logic.js` (puste kolumny, grupowanie, najgorszy stan, stan grup w adresie, układ kolumny działań, kliknięcie wiersza), `common/list-state.js` (stan w adresie), `common/resource-model.js` (stany szczegółu); render stanów: `resource-state`; menu: `action-menu` (wariant `compact`).
- Stan w adresie: `?sort=`, `?row=` oraz `?grp=` (klucze grup zakodowane i rozdzielone przecinkami: rozwinięte, a przy `defaultOpen` zwinięte; parametr zapisany w `common/routes.js`, rodzaj `grupy-tabeli`).
- Klawiatura: `↑ ↓ j k Home End` między widocznymi wierszami, `→` rozwiń, `←` zwiń, `x` zaznacz; na przełączniku grupy `→` rozwija, `←` zwija.
- Punkty styku: klasy z przedrostkiem `data-table-` należą wyłącznie do tego komponentu; selektory testów: `data-table`, `data-row`, `data-group`, `data-detail`, `data-akcja` (`table-sort`, `table-toggle`, `table-select`, `table-select-all`, `table-action`, `table-clear-selection`, `table-group-toggle`, `table-group-select`, `table-group-count`, `table-group-state`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `data-table.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `data-table.js` | moduł ES komponentu | administrator | tak |
| `data-table-logic.js` | logika bez DOM (testy `tests/js_models/data-table-logic.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
