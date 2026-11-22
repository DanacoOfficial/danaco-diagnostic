<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# stan-polaczenia

## Cel
Plakietka stanu połączenia w nagłówku. Nazwy stanów to te same słowa co świeżość odczytu na stronach (`FRESHNESS_STATES`): „Bieżący odczyt” i „Brak połączenia” (zamiast „Bieżący” i „Bez połączenia”); na telefonie w nagłówku zostaje sam znaczek, a tekst czyta czytnik ekranu.

## Kto korzysta
- Moduły importujące: `components/banner/banner.js`, `common/communication.js`, `common/view-rendering.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `wiekStanuS`, `rysujPolaczenie`.
- Punkty styku: klasy z przedrostkiem `stan-polaczenia-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `connection-state.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `connection-state.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
