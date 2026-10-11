# repozytorium-konfiguracji

## Cel
Podgląd i edycja repozytorium konfiguracji `/<serwer>/danaco-config` w temacie „Narzędzia” (`#/serwer/<serwer>/konfiguracja[/<ścieżka pliku>]`): stan repozytorium (gałąź, niezatwierdzone zmiany, zgodność z odwołaniem zdalnym), drzewo plików, widok pliku z różnicami gita, historia, edycja z zatwierdzeniem, cofanie zmian, wdrożenie katalogów i testy. Repozytorium każdego serwera ma własny widok.

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js` (rozdzielnik widoków), `komponenty/naglowek` (pozycja w tematach nawigacji).
- Publiczny interfejs (eksporty): `widokKonfiguracji(t)`.
- Dane: `POST /api/konfiguracja/*` przez `wspolne/konfiguracja-dane.js`; logika bez DOM: `wspolne/konfiguracja-model.js`.
- Punkty styku: klasy z przedrostkiem `repozytorium-konfiguracji-` należą wyłącznie do tego komponentu; treść rysują `konfiguracja-drzewo`, `konfiguracja-plik`, `konfiguracja-historia`, `konfiguracja-edycja`, `konfiguracja-wdrozenie` i `roznice`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `repozytorium-konfiguracji.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `repozytorium-konfiguracji.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
