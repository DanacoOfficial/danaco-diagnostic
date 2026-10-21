# repozytorium-konfiguracji

## Cel
Podgląd i edycja repozytorium konfiguracji `/<serwer>/danaco-config` w temacie „Narzędzia” (`#/serwer/<serwer>/konfiguracja[/<ścieżka pliku>]`): stan repozytorium (gałąź, niezatwierdzone zmiany, zgodność z odwołaniem zdalnym), drzewo plików, widok pliku z różnicami gita, historia, edycja z zatwierdzeniem, cofanie zmian, wdrożenie katalogów i testy. Repozytorium każdego serwera ma własny widok.

## Kto korzysta
- Widok jest w pakiecie na żądanie „konfiguracja” (`GET /api/pakiet?nazwa=konfiguracja`; trasa `config-repository` w rejestrze tras) razem z komponentami `konfiguracja-*` oraz modułami `wspolne/konfiguracja-model.js` i `wspolne/konfiguracja-dane.js`; program główny ma tylko wpis rejestru (etap B0: odzyskanie miejsca w budżecie bajtów). `roznice` zostają w programie głównym (używa ich też pakiet „config”).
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
