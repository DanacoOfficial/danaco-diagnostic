# repozytorium-konfiguracji

## Cel
Ekran repozytorium konfiguracji `/<serwer>/danaco-config` w temacie „Narzędzia”: stan, drzewo plików, widok pliku, historia, edycja i wdrożenie. Zakres: stan repozytorium (gałąź, niezatwierdzone zmiany, zgodność z odwołaniem zdalnym), drzewo plików, widok pliku z różnicami gita, historia, edycja z zatwierdzeniem, cofanie zmian, wdrożenie katalogów i testy. Repozytorium każdego serwera ma własny widok.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/widoki.js`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `widokKonfiguracji(t)`
<!-- koniec -->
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
