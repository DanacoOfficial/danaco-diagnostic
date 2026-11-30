<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# git

## Cel
Strona „Git” (`#/git` — lista klonów obu serwerów, `#/git/<serwer>.<klon>` — szczegóły): lokalne klony git (repozytoria projektów w `<serwer>/danaco-projects/*/repository` i klony robocze agentów w `<serwer>/danaco-cache/accounts/*/tmp/*-repo/r`, plus ścieżki z ustawień). Karty klonu (`?karta=`): Do zatwierdzenia (kolejka „Oczekuje na zatwierdzenie”), Zmiany (status, różnice plików obok siebie i scalone, commit zaznaczonych plików), Historia (z wykresem gałęzi), Gałęzie, Porównanie, Czynności (historia czynności z cofaniem). Adres `#/git/<nazwa>?katalog=<ścieżka klonu>` (z innych stron) jest zamieniany na adres kanoniczny po ścieżce klonu.

Widoki składają klocki: lista klonów to `filter-list` (szukanie, cechy „Ze zmianami”, „Oczekują na zatwierdzenie”, „Z błędem odczytu”, serwer; `?q=`, `?f=zmiany.tak`) z `data-table` (sortowanie, zaznaczanie, „Działania”), tabele Zmiany, Gałęzie i Czynności to `data-table`, sekcje to `section`, fakty to `fact-list`, a stany ładowania i błędu odczytów daje `Resource` (`resource-state`). Zmiany plików do commitu zaznacza się w tabeli, a wiadomość i przycisk „Zatwierdź zaznaczone…” są w pasku działań zbiorczych tabeli. Wykres historii i widok różnic plików są własne (SVG oraz dwie kolumny albo strumień wierszy).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `git` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`); `common/views.js` woła `gitListView` i `gitRepoView` przez `on-demand-package.js`.
- Dane: `POST /api/zarzadzanie/odczyt` (odczyty `git-*`), zmiany wyłącznie przez okno potwierdzenia `confirm` (adapter `potwierdzAkcje`: `/api/akcje/przygotuj` → `/api/akcje/wykonaj`, akcje `git-commit`, `git-merge`, `git-push`, `git-revert`, `git-reset`, `git-reject`, `git-unreject`, `git-fetch`); pobranie zmian do kilku klonów ma jedno okno z listą „Obejmie”. Push do `main` wymaga hasła, więc adapter przekazuje go do dawnego okna akcji z polem hasła, i jest możliwy tylko z panelu serwera akcji. Wynik weryfikacji skutku (np. zgodność `rev-parse`) pokazuje powiadomienie po zamknięciu okna; cofnięcie commitu, scalenia lub cofnięcia jest w karcie „Czynności”.
- Selektory testów: `data-table` (`git-klony`, `git-zmiany`, `git-galezie`, `git-czynnosci`), `data-row`, `data-filter-list` (`git-lista`), `data-section` (`git-oczekuje`, `git-q-<id pozycji>`, `git-zmiany`, `git-commit`, …), `data-git` (`diff`, `roznica`, `commit`, `wykres`, `odnosnik`, `porownanie`, `komunikat`), `data-wiersz`, `data-strona`, `data-akcja` (`commit`, `queue-merge`, `queue-push`, `queue-reject`, `reject-next`, `bulk-fetch`, `diff-obok`, `diff-scalony`).
- Ustawienia: opcjonalna sekcja `git_repositories` w `settings.json` (`ustawienia.git_repositories`).

## Odrzucenie i komentarz dla agenta
„Odrzuć” oznacza gałąź jako odrzuconą wraz z komentarzem (zapis w `data/git/rejections.json` usługi, przypięty do skrótu końca gałęzi — nowy commit agenta zdejmuje odrzucenie). Dodatkowo usługa zapisuje wszystkie odrzucenia klonu w pliku `<katalog .git>/danaco-review.json` jako właściciel klonu: plik leży poza drzewem roboczym i nie trafia do commitów, a agent pracujący w klonie może go przeczytać (`.git/danaco-review.json`, pole `odrzucone_galezie`: `galaz`, `rewizja`, `komentarz`, `czas`, `kto`). „Cofnij odrzucenie” aktualizuje plik. Błąd zapisu pliku nie cofa odrzucenia (okno pokazuje wynik w polu „plik dla agenta”).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `git.css` | arkusz stylów (klasy z przedrostkiem `git-`) | administrator | tak |
| `git.js` | widoki `gitListView`, `gitRepoView`, zasoby odczytów, stan i okna potwierdzenia | administrator | tak |
| `git-api.js` | klient odczytów `git-*` i nazwy akcji | administrator | tak |
| `git-model.js` | dane widoków bez DOM: klucz klonu, wiadomość z wymaganym wierszem, filtry, różnice, podświetlenie, wykres, wymiary filtrów listy klonów (testy `tests/js_models/git-model.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta po stronie przeglądarki. Historia czynności (do 500 wpisów) i odrzucenia leżą w `<dane usługi>/git/`.
