# konfiguracja-wdrozenie

## Cel
Wdrożenia i testy katalogów repozytorium konfiguracji z wynikiem narzędzia wdrożenia. Zakres: dla każdego katalogu sprawdzenie zgodności narzędziem wdrożenia (nic nie zmienia), wdrożenie z oknem opisującym skutek i przyciskiem „Wdróż teraz” (bez pola do zaznaczenia i bez blokady) oraz testy z wyborem pojedynczych. Wyjście narzędzi widać w widoku, a niezatwierdzone zmiany objęte wdrożeniem są zgłaszane. Eksportuje też widoki wyników dla edytora pliku. Wdrożenie katalogu `danaco-mcp-config` uruchamia `danaco-mcp-wdroz` bez argumentu, czyli rejestruje serwery MCP na kontach (`wdrozenie_konfiguracji.py`, wpis `danaco-mcp-config`); sprawdzenie zgodności tylko porównuje wpisy.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/konfiguracja-edycja`, `komponenty/konfiguracja-historia`, `komponenty/repozytorium-konfiguracji`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `wynikWdrozenia(w, klucz)`
  - `wynikTestow(t, klucz)` — Wynik testów w dwóch kształtach usługi: pojedynczy katalog (`uruchomienia`) albo kilka katalogów (`katalogi`).
  - `widokWdrozen(serwer, stan)`
<!-- koniec -->
- Dane: `POST /api/konfiguracja/wdroz` i `testy` przez `wspolne/konfiguracja-dane.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-wdrozenie-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `konfiguracja-wdrozenie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `konfiguracja-wdrozenie.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
