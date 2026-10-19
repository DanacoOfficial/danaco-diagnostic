# konfiguracja-historia

## Cel
Historia zmian repozytorium konfiguracji z gita: dla jednego pliku (ze śledzeniem zmiany nazwy i wpisami sprzed połączenia katalogów) albo dla całego repozytorium z listą plików każdego zatwierdzenia. Przy wpisie: treść pliku w tej wersji, różnice i cofnięcie zmiany nowym zatwierdzeniem (z opcjonalnymi testami, wdrożeniem; ryzyko pokazuje lista w oknie po pierwszym naciśnięciu, a kolejne naciśnięcie przycisku je potwierdza, bez pola do zaznaczenia).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/konfiguracja-plik`, `komponenty/repozytorium-konfiguracji`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `historiaPliku(serwer, sciezka)`
  - `historiaRepozytorium(serwer)`
<!-- koniec -->
- Dane: `POST /api/konfiguracja/historia`, `zmiana` i `cofnij` przez `wspolne/konfiguracja-dane.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-historia-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `konfiguracja-historia.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `konfiguracja-historia.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
