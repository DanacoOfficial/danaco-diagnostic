# konfiguracja-historia

## Cel
Historia zmian repozytorium konfiguracji z gita jako `data-table` z `filter-list`: dla jednego pliku (ze śledzeniem zmiany nazwy i wpisami sprzed połączenia katalogów) albo dla całego repozytorium. Wiersz rozwija się w adresie (`?row=`): w historii pliku pokazuje różnice zatwierdzenia w tym pliku, w historii repozytorium pliki zatwierdzenia. Szukanie i filtr rodzaju zmiany są w adresie (`?q=`, `?f=`); „Wczytaj starsze” dociąga kolejne zatwierdzenia z usługi.
Cofnięcie zmiany to nowe zatwierdzenie z menu wiersza: „Cofnij zmianę…” albo „Cofnij i wdróż…” (testy katalogu i wdrożenie) — przez okno `confirm`; ryzyka zgłoszone przez usługę dostają drugie okno „Cofnij mimo ryzyka”. Wynik cofnięcia (testy, wdrożenie) jest pod tabelą.

## Kto korzysta
- Moduły importujące: `komponenty/konfiguracja-plik`, `komponenty/repozytorium-konfiguracji`.
- Publiczny interfejs (eksporty): `historiaPliku(serwer, sciezka)`, `historiaRepozytorium(serwer)`.
- Dane: `POST /api/konfiguracja/historia`, `zmiana`, `roznica` i `cofnij` przez `wspolne/konfiguracja-dane.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-historia-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `konfiguracja-historia.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `konfiguracja-historia.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
