<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# repositories

## Cel
Strona „Repozytoria” (`#/repozytoria`, `#/repozytoria/:id`): repozytoria konta DanacoGroup z GitHuba (gałąź domyślna, ostatni commit, otwarte PR, stan CI) połączone z lokalnymi klonami na obu serwerach (gałąź, rozjazd z origin — ahead/behind, niezatwierdzone zmiany, gałęzie przed originem, operacja w toku). Lista to `filter-list` z `data-table`: szukanie, filtry (zmiany, rozjazd, bez klonu, CI nie przechodzi, otwarte PR, tylko lokalne, serwer klonu), sortowanie i rozwijany wiersz, stan w adresie (`?q=`, `?f=zmiany.tak`, `?sort=-pr`, `?row=`); stany ładowania i błędu daje `Resource`. Szczegóły mają karty w adresie (`?karta=przeglad|klony|pr|ci`). Przy każdym klonie „Działania” mają przycisk główny „Git” (`#/git/<repo>?katalog=<ścieżka klonu>`) i menu z Edytorem (README klonu) oraz Eksploratorem katalogu klonu; pliki zmienione w klonie i gałęzie przed originem są w wierszu rozwijanym. Strona tylko czyta; czynności git robi strona Git.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `projects` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`); `common/views.js` woła `repositoriesView(t)` i `repositoryView(t)` przez `common/on-demand-package.js`. Trasy `repositories` i `repository` są w `common/route-registry.js`.
- Publiczny interfejs (eksporty): `repositoriesView(t)`, `repositoryView(t)`.
- Dane: `GET /api/repositories[?refresh=1]` i `GET /api/repositories/detail?id=` (GitHub przez backend z tokenem z sekretów serwera — token nie trafia do przeglądarki; klony przez odczyt `repozytoria-lokalne`). Błąd GitHuba albo serwera nie przerywa listy: widać komunikat i dane, które się udało odczytać.
- Punkty styku: używa drobiazgów `projects-ui.js` z komponentu `projects` i klas `projects-`; z innych komponentów klocków `data-table`, `filter-list`, `fact-list`, `section`, `resource-state` oraz `plakietka`, `komunikat`. Selektory testów: `data-table` (`repos-tabela`, `repos-klony`, `repos-pr`, `repos-ci`, `repos-przebiegi`), `data-row`, `data-filter-list` (`repos-lista`), `data-section`, `data-akcja` (`repository-open`, `repo-edytor`, `repo-eksplorator`), `data-link`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `repositories.js` | moduł ES: widoki listy i szczegółów repozytorium | administrator | tak |
| `repositories-model.js` | dane widoków bez DOM: normalizacja, wymiary filtrów, tekst do szukania, stany klonów i CI, linki (testy w `tests/js_models/repositories-model.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Style są w `components/projects/projects.css`.
