# kosz

## Cel
Kosz: podsumowanie obszaru, przeglądanie i przywracanie wpisów oraz opróżnianie jednym działaniem.

## Kto korzysta
- Moduły importujące: `komponenty/szczegoly/szczegoly.js`, `komponenty/zadania/zadania.js`, `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`, `wspolne/widoki.js`.
- Widok (`trash-view.js`) jest w pakiecie na żądanie „obszary” i stoi na blokach `data-table` (zaznaczanie, działania zbiorcze), `filter-list`, `detail-panel` i `confirm` (przywracanie, usuwanie na stałe i opróżnianie przez istniejące akcje); w programie głównym zostają ocena kafla i ładowanie widoku.
- Lista idzie porcjami (`trash-model.js`, funkcje `trashPortion*`): pierwsza porcja ma 100 wpisów, „Pokaż więcej” dociąga kolejną od liczby wpisów na ekranie z tym samym `before` (nowe usunięcia nie przesuwają porcji); uwaga nad tabelą („100 najnowszych z 183”) bierze `total` z usługi, a przycisk jest tylko przy `has_more`. Usługa sięga najwyżej 5000 wpisów (starsze znajdziesz przyciskiem „Szukaj w całym koszu”). Gdy pomocnik na serwerze jest starszy i nie zna porcji, odpowiedź nie ma `has_more`, więc lista jest cała i przycisku nie ma. Odświeżenie po przywróceniu lub usunięciu czyta od początku tyle wpisów, ile było na ekranie (najwyżej 500). Tabela pokazuje wszystkie wczytane wpisy (bez własnego „Pokaż kolejne” filtra). Nazwy i katalogi źródłowe w tabeli są w jednej linii z obcięciem, pełna wartość w `title`.
- Publiczny interfejs (eksporty): `ocenaObszaruKosz`, `trescKosz`, `widokBrak`.
- Punkty styku: klasy z przedrostkiem `kosz-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `kosz.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `kosz.js` | moduł ES komponentu: ocena kafla i ładowanie widoku (program główny) | administrator | tak |
| `trash-model.js` | porcje listy bez DOM: treść żądania, scalanie, `has_more`, opis „N najnowszych z M” (testy: `testy/modele_js/trash-model.test.mjs`; przedrostek `trashPortion`, bo pakiet „obszary” skleja moduły) | administrator | tak |
| `trash-view.js` | widok obszaru na blokach wspólnych (pakiet „obszary”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
