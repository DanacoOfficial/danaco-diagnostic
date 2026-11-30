<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-zasoby

## Cel
Karta „Instrukcje i polityka” zakładki Danaco Config: powłoka z podkartami edytorów konfiguracji spoza katalogu jednego miejsca —
instrukcje i bloki wspólne, narzędzia MCP i programy, polityka serwera, nowe miejsce z szablonu, historia tych zmian i stan wysyłania zmian na drugi serwer. Wybrana podkarta
jest stanem widoku (bez zmiany adresu), a każdy edytor jest osobnym komponentem.

Klocki: podkarty to `queryTabs` w adresie `?karta=`.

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
