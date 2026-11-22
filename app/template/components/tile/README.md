<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# kafelek

## Cel
Kafelki pulpitu i stron obszaru: serwer, obszar, strony firmy, werdykt i mini mierniki. Karty serwerów i kafelek „Strony i usługi” leżą w jednej siatce o równych kolumnach i równej wysokości wiersza;
mierniki karty układają się w 2×2, gdy karta jest węższa niż 30 rem (zapytanie kontenera).

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `kafelek-*` budują moduły `components/trash/trash.js`, `components/dashboard/dashboard.js`, `components/server-page/server-page.js`, `components/pages/pages.js`.
- Punkty styku: klasy z przedrostkiem `kafelek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tile.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
