<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# fakty-wiersze

## Cel
Lista faktów w wierszach (nazwa i wartość) na stronach szczegółów.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `fakty-wiersze-*` budują moduły `components/access/access.js`, `components/visits/visits.js`, `components/details/details.js`.
- Punkty styku: klasy z przedrostkiem `fakty-wiersze-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `facts-rows.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
