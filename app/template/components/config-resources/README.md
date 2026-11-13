# config-zasoby

## Cel
Karta „Instrukcje i polityka” zakładki Danaco Config: powłoka z podkartami edytorów konfiguracji spoza katalogu jednego miejsca (D-15, D-24, D-33, D-37, D-38, D-44, D-45) —
instrukcje i bloki wspólne, narzędzia MCP i programy, polityka serwera, nowe miejsce z szablonu, historia tych zmian i stan wysyłania zmian na drugi serwer. Wybrana podkarta
jest stanem widoku (bez zmiany adresu), a każdy edytor jest osobnym komponentem.

Klocki (etap C2): podkarty to `queryTabs` w adresie `?karta=`.

## Kto korzysta
- Moduły importujące: `components/config-tab`.
- Publiczny interfejs (eksporty): `trescZasobow(raport)`.
- Dane: raport zakładki (`GET /api/danaco-config/raport`); dane edytorów pobierają same komponenty podkart.
- Punkty styku: klasy z przedrostkiem `config-zasoby-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-resources.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-resources.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
