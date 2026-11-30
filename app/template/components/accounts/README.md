<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# konta

## Cel
Obszar „Konta”: konta użytkowników serwera, ich grupy, hasła i blokady.

## Kto korzysta
- Widok (`accounts.js`) jest w pakiecie na żądanie „obszary”; w programie głównym zostają odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (`accounts-loading.js`).
- Widok stoi na wspólnych blokach: `data-table` (konta, grupy), `filter-list`, `detail-panel`, `confirm` (blokady i usuwanie przez istniejące akcje), karty `?karta=` (nowe konto, hasło, grupy).
- Moduły importujące: `common/areas-registry.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruKonta`, `trescKonta`.
- Punkty styku: klasy z przedrostkiem `konta-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `accounts.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `accounts.js` | moduł ES widoku (pakiet „obszary”) | administrator | tak |
| `accounts-loading.js` | odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (program główny) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
