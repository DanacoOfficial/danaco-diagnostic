# repositories

## Cel
Strona „Repozytoria” (`#/repozytoria`, `#/repozytoria/:id`): repozytoria konta DanacoGroup z GitHuba (gałąź domyślna, ostatni commit, otwarte PR, stan CI) połączone z lokalnymi klonami na obu serwerach (gałąź, rozjazd z origin — ahead/behind, niezatwierdzone zmiany, gałęzie przed originem, operacja w toku). Lista ma szukanie, filtry (zmiany, rozjazd, bez klonu, CI nie przechodzi, otwarte PR, tylko lokalne), sortowanie i stan w adresie (`?q=`, `?filtr=`, `?sort=`). Szczegóły mają karty w adresie (`?karta=przeglad|klony|pr|ci`). Przy każdym klonie są linki do strony Git (`#/git/<repo>?katalog=<ścieżka klonu>`), Edytora (README klonu) i Eksploratora katalogu klonu. Strona tylko czyta; czynności git robi strona Git.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `projects` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`); `wspolne/widoki.js` woła `repositoriesView(t)` i `repositoryView(t)` przez `wspolne/pakiet-na-zadanie.js`. Trasy `repositories` i `repository` są w `wspolne/route-registry.js`.
- Publiczny interfejs (eksporty): `repositoriesView(t)`, `repositoryView(t)`.
- Dane: `GET /api/repositories[?refresh=1]` i `GET /api/repositories/detail?id=` (GitHub przez backend z tokenem z sekretów serwera — token nie trafia do przeglądarki; klony przez odczyt `repozytoria-lokalne`). Błąd GitHuba albo serwera nie przerywa listy: widać komunikat i dane, które się udało odczytać.
- Punkty styku: używa klocków `projects-ui.js` z komponentu `projects` i klas `projects-`; z innych komponentów funkcji `blok`, `tabela`, `plakietka`, `komunikat`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `repositories.js` | moduł ES: widoki listy i szczegółów repozytorium | administrator | tak |
| `repositories-model.js` | dane widoków bez DOM: normalizacja, filtry, sortowanie, stany klonów i CI, linki (testy w `testy/modele_js/repositories-model.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Style są w `komponenty/projects/projects.css`.
