# git

## Cel
Strona „Git” (`#/git` — lista klonów obu serwerów, `#/git/<serwer>.<klon>` — szczegóły): lokalne klony git (repozytoria projektów w `<serwer>/danaco-projects/*/repository` i klony robocze agentów w `<serwer>/danaco-cache/accounts/*/tmp/*-repo/r`, plus ścieżki z ustawień). Karty klonu (`?karta=`): Do zatwierdzenia (kolejka „Oczekuje na zatwierdzenie”), Zmiany (status, różnice plików obok siebie i scalone, commit zaznaczonych plików), Historia (z wykresem gałęzi), Gałęzie, Porównanie, Czynności (historia czynności z cofaniem). Adres `#/git/<nazwa>?katalog=<ścieżka klonu>` (z innych stron) jest zamieniany na adres kanoniczny po ścieżce klonu.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `git` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`); `wspolne/widoki.js` woła `gitListView` i `gitRepoView` przez `pakiet-na-zadanie.js`.
- Dane: `POST /api/zarzadzanie/odczyt` (odczyty `git-*`), zmiany wyłącznie przez okno potwierdzenia (`/api/akcje/przygotuj` → `/api/akcje/wykonaj`, akcje `git-commit`, `git-merge`, `git-push`, `git-revert`, `git-reset`, `git-reject`, `git-unreject`, `git-fetch`). Push do `main` wymaga hasła i jest możliwy tylko z panelu serwera akcji.
- Ustawienia: opcjonalna sekcja `git_repositories` w `settings.json` (`ustawienia.git_repositories`).

## Odrzucenie i komentarz dla agenta
„Odrzuć” oznacza gałąź jako odrzuconą wraz z komentarzem (zapis w `data/git/rejections.json` usługi, przypięty do skrótu końca gałęzi — nowy commit agenta zdejmuje odrzucenie). Dodatkowo usługa zapisuje wszystkie odrzucenia klonu w pliku `<katalog .git>/danaco-review.json` jako właściciel klonu: plik leży poza drzewem roboczym i nie trafia do commitów, a agent pracujący w klonie może go przeczytać (`.git/danaco-review.json`, pole `odrzucone_galezie`: `galaz`, `rewizja`, `komentarz`, `czas`, `kto`). „Cofnij odrzucenie” aktualizuje plik. Błąd zapisu pliku nie cofa odrzucenia (okno pokazuje wynik w polu „plik dla agenta”).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `git.css` | arkusz stylów (klasy z przedrostkiem `git-`) | administrator | tak |
| `git.js` | widoki `gitListView`, `gitRepoView`, stan i okna potwierdzenia | administrator | tak |
| `git-api.js` | klient odczytów `git-*` i nazwy akcji | administrator | tak |
| `git-model.js` | dane widoków bez DOM: klucz klonu, wiadomość z wymaganym wierszem, filtry, różnice, podświetlenie, wykres (testy `testy/modele_js/git-model.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta po stronie przeglądarki. Historia czynności (do 500 wpisów) i odrzucenia leżą w `<dane usługi>/git/`.
