<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-historia-zasobow

## Cel
Historia zmian spoza katalogu miejsca w zakładce Danaco Config: zatwierdzenia ze stopką `Zakres` (instrukcja, blok wspólny, narzędzia MCP, polityka serwera, nowe miejsce) oraz
zmiany instrukcji i polityki zrobione poza panelem. Przy każdej zmianie: kto, kiedy, jakie pliki, różnice na żądanie i przycisk „Cofnij…” (okno potwierdzenia z jednym przyciskiem).
Zmiany plików miejsc zostają w karcie „Historia zmian”.

Klocki: `data-table` + `filter-list` (rodzaj w `?f=rodzaj.…`), różnice w wierszu rozwijanym, „Cofnij” przez `confirm`.

## Kto korzysta
- Moduły importujące: `components/config-resources`.
- Publiczny interfejs (eksporty): `trescHistoriiZasobow(raport)`.
- Dane: `GET /api/danaco-config/historia-zasobow`, `GET /api/danaco-config/zmiana-zasobu?commit=`, akcja `cofnij-zmiane-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-historia-zasobow-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-resources-history.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-resources-history.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
