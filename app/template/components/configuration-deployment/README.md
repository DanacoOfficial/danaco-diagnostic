# konfiguracja-wdrozenie

## Cel
Wdrożenie i testy katalogów repozytorium konfiguracji: dla każdego katalogu sprawdzenie zgodności narzędziem wdrożenia (nic nie zmienia), wdrożenie z oknem opisującym skutek i przyciskiem „Wdróż teraz” (bez pola do zaznaczenia i bez blokady) oraz testy z wyborem pojedynczych. Wyjście narzędzi widać w widoku, a niezatwierdzone zmiany objęte wdrożeniem są zgłaszane. Eksportuje też widoki wyników dla edytora pliku. Wdrożenie katalogu `danaco-mcp-config` uruchamia `danaco-mcp-wdroz` bez argumentu, czyli rejestruje serwery MCP na kontach (`config_deployment.py`, wpis `danaco-mcp-config`); sprawdzenie zgodności tylko porównuje wpisy.

## Kto korzysta
- Moduły importujące: `components/configuration-repository`, `components/configuration-editing`.
- Publiczny interfejs (eksporty): `widokWdrozen(serwer, stan)`, `wynikWdrozenia(wynik, klucz)`, `wynikTestow(testy, klucz)`.
- Dane: `POST /api/konfiguracja/wdroz` i `testy` przez `common/configuration-data.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-wdrozenie-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-deployment.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-deployment.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
