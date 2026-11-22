<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# obszary

## Cel
Panel obszarów serwera: wybór serwera (równe kafelki z nazwą w jednym wierszu i znacznikiem alarmów jak w menu) i spis obszarów w pięciu grupach zgodnych z menu bocznym obszarów (Sprzęt, System, Łączność, Bezpieczeństwo, Utrzymanie),
z nazwami pozycji jak w menu i znacznikami liczby uwag. Strony scalone w menu (Naprawy w Centrum napraw) nie mają własnej pozycji, a ich stan podnosi pozycję.

## Kto korzysta
- Moduły importujące: `components/area-page/area-page.js`.
- Publiczny interfejs (eksporty): `panelObszarow`.
- Model bez DOM: `areas-model.js` (grupy obszarów z rejestru tras, nazwy z menu, strony scalone, kafelki dla `tile-group` strony serwera; testy w `tests/js_models/areas-model.test.mjs`). Obszary spoza zakładek Serwery i Utrzymanie mają stałe miejsce: Kosz — Utrzymanie, Sesje i Agenci — System, Witryny Caddy — Łączność.
- Punkty styku: klasy z przedrostkiem `obszary-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach; selektory testów `data-grupa`, `data-obszar`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `areas.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `areas.js` | moduł ES komponentu | administrator | tak |
| `areas-model.js` | grupy, nazwy i kafelki obszarów bez DOM | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
