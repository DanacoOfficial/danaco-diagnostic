# config-zasoby

## Cel
Karta „Instrukcje i polityka” zakładki Danaco Config: powłoka z podkartami edytorów konfiguracji spoza katalogu jednego miejsca (decyzje Danaco Official o podziale katalogu konfiguracji, treści wpisywanej w oknie panelu, zarządzaniu wyborem z list, instrukcjach zakładanych z panelu, oknie tekstowym instrukcji oraz ustawianiu wszystkiego z interfejsu) —
instrukcje i bloki wspólne, narzędzia MCP i programy, polityka serwera, nowe miejsce z szablonu, historia tych zmian i stan wysyłania zmian na drugi serwer. Wybrana podkarta
jest stanem widoku (bez zmiany adresu), a każdy edytor jest osobnym komponentem.

## Kto korzysta
- Moduły importujące: `komponenty/zakladka-config`.
- Publiczny interfejs (eksporty): `trescZasobow(raport)`.
- Dane: raport zakładki (`GET /api/danaco-config/raport`); dane edytorów pobierają same komponenty podkart.
- Punkty styku: klasy z przedrostkiem `config-zasoby-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-zasoby.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-zasoby.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
