# projects

## Cel
Strona „Projekty” (`#/projekty`, `#/projekty/:id`) i wspólne klocki stron „Projekty” oraz „Repozytoria”. Lista pokazuje wszystkie projekty obu serwerów (`/<serwer>/danaco-projects/*`): wersję produkcji, kandydata z przedsionka, adres produkcji, usługi systemd, ostatnie wydanie, sesje Code CLI i repozytorium GitHub; stan szukania, filtrów i sortowania jest w adresie (`?q=`, `?filtr=stan:z-kandydatem,serwer:danaco-nexus`, `?sort=wydanie`). Szczegóły mają karty w adresie (`?karta=przeglad|wydania|uslugi|sesje|opis`): sekcja „Podgląd” (linki do wbudowanej przeglądarki `#/przegladarka?url=…` dla produkcji i każdego kandydata), kandydaci, adresy, rejestr wydań, katalogi wydań, usługi, sesje i README. Projekt o tej samej nazwie na obu serwerach rozróżnia `?serwer=`.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `projects` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`, razem z `komponenty/repositories`), poza stroną główną; `wspolne/widoki.js` woła `projectsView(t)` i `projectView(t)` przez `wspolne/pakiet-na-zadanie.js`. Trasy są w `wspolne/route-registry.js` (`projects`, `project`, `repositories`, `repository`), parametry adresu `serwer`, `filtr` i `sort` w `wspolne/trasy.js`.
- Publiczny interfejs (eksporty): `projectsView(t)`, `projectView(t)`; `projects-ui.js` udostępnia stronie Repozytoriów odczyty z pamięcią w karcie, pasek filtrów i drobne klocki (`projectsFetch`, `projectsFilterBar`, `projectsBadge`, `projectsFacts`).
- Dane: `GET /api/projects`, `GET /api/projects/detail?server=&id=` (odczyty `projekty-lista` i `projekt-szczegoly` przez `odczyty_zarzadzania`, więc także z drugiego serwera). Strona niczego nie zmienia.
- Punkty styku: klasy z przedrostkiem `projects-` należą wyłącznie do tego komponentu i do strony Repozytoria; z innych komponentów używa funkcji `blok`, `tabela`, `plakietka`, `komunikat` oraz klas filtrów (`filtry-*`, `pole-szukaj`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `projects.css` | arkusz stylów komponentu i strony Repozytoria (klasy `projects-`) | administrator | tak |
| `projects.js` | moduł ES: widoki listy i szczegółów projektu | administrator | tak |
| `projects-model.js` | dane widoków bez DOM: normalizacja, filtry, sortowanie, podgląd, powiązania (testy w `testy/modele_js/projects-model.test.mjs`) | administrator | tak |
| `projects-api.js` | klient API `/api/projects…` i `/api/repositories…` z wymiennym transportem, mapowanie błędów | administrator | tak |
| `projects-ui.js` | wspólne klocki: odczyt z pamięcią w karcie, pasek filtrów ze stanem w adresie, plakietki, czas | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Odczyty żyją w pamięci karty przeglądarki do jej odświeżenia.
