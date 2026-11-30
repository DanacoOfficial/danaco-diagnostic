<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# projects

## Cel
Strona „Projekty” (`#/projekty`, `#/projekty/:id`) i wspólne klocki stron „Projekty” oraz „Repozytoria”. Lista pokazuje wszystkie projekty obu serwerów (`/<serwer>/danaco-projects/*`): wersję produkcji, kandydata ze stagingu, adres produkcji, usługi systemd, ostatnie wydanie, sesje Code CLI i repozytorium GitHub; szukanie i filtry (kandydat, usługi, wydania, sesje, serwer) daje klocek `filter-list` (`?q=`, `?f=kandydat.tak,serwer.danaco-nexus`), a sortowanie i rozwijany wiersz klocek `data-table` (`?sort=-wydanie`, `?row=`); stany ładowania i błędu daje `Resource`. Szczegóły mają karty w adresie (`?karta=przeglad|wydania|uslugi|sesje|opis`): sekcja „Podgląd” (tabela z linkami do wbudowanej przeglądarki `#/przegladarka?url=…` dla produkcji i każdego kandydata), kandydaci, adresy, rejestr wydań, katalogi wydań, usługi, sesje (`data-table`) i README; podsumowanie to `fact-list` w `section`. Projekt o tej samej nazwie na obu serwerach rozróżnia `?serwer=`.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `projects` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`, razem z `components/repositories`), poza stroną główną; `common/views.js` woła `projectsView(t)` i `projectView(t)` przez `common/on-demand-package.js`. Trasy są w `common/route-registry.js` (`projects`, `project`, `repositories`, `repository`), parametry adresu `serwer`, `f`, `q`, `sort` i `row` w `common/routes.js`.
- Publiczny interfejs (eksporty): `projectsView(t)`, `projectView(t)`; `projects-ui.js` udostępnia stronie Repozytoriów odczyty jako `Resource` z pamięcią w karcie i drobne klocki (`projectsFetch`, `projectsBadge`, `projectsFactItems`, `projectsExternalLink`).
- Dane: `GET /api/projects`, `GET /api/projects/detail?server=&id=` (odczyty `projekty-lista` i `projekt-szczegoly` przez `odczyty_zarzadzania`, więc także z drugiego serwera). Strona niczego nie zmienia.
- Punkty styku: klasy z przedrostkiem `projects-` należą wyłącznie do tego komponentu i do strony Repozytoria; z innych komponentów używa klocków `data-table`, `filter-list`, `fact-list`, `section`, `resource-state` oraz `plakietka`, `komunikat`, `link-strzalka`. Selektory testów: `data-table` (`projects-tabela`, `projects-podglad`, `projects-kandydaci`, `projects-adresy`, `projects-rejestr`, `projects-wydania`, `projects-uslugi`, `projects-sesje`), `data-row` (`<serwer>:<projekt>`), `data-filter-list` (`projects-lista`), `data-section`, `data-akcja` (`project-open`, `repository-open`), `data-link`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `projects.css` | arkusz stylów komponentu i strony Repozytoria (klasy `projects-`) | administrator | tak |
| `projects.js` | moduł ES: widoki listy i szczegółów projektu | administrator | tak |
| `projects-model.js` | dane widoków bez DOM: normalizacja, wymiary filtrów, tekst do szukania, podgląd, powiązania (testy w `tests/js_models/projects-model.test.mjs`) | administrator | tak |
| `projects-api.js` | klient API `/api/projects…` i `/api/repositories…` z wymiennym transportem, mapowanie błędów | administrator | tak |
| `projects-ui.js` | wspólne drobiazgi: odczyt jako `Resource` z pamięcią w karcie, plakietki, czas, odnośniki, pozycje faktów | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Odczyty żyją w pamięci karty przeglądarki do jej odświeżenia.
