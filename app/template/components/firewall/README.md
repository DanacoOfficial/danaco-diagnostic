<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# zapora

## Cel
Obszar „Zapora”: reguły zapory UFW i blokady Fail2ban.

## Kto korzysta
- Widok (`firewall.js`) jest w pakiecie na żądanie „obszary”; w programie głównym zostają odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (`firewall-loading.js`).
- Widok stoi na wspólnych blokach: `data-table` (reguły UFW, blokady Fail2ban, porty Dockera), `filter-list`, `detail-panel`, `confirm` (blokada adresu, usuwanie reguły przez istniejące akcje), karty `?karta=` (nowa reguła).
- Moduły importujące: `common/areas-registry.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruZapora`, `trescZapora`.
- Punkty styku: klasy z przedrostkiem `zapora-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `firewall.js` | moduł ES widoku (pakiet „obszary”) | administrator | tak |
| `firewall-loading.js` | odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (program główny) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
