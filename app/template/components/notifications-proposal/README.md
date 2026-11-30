<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# propozycja-powiadomien

## Cel
Propozycja włączenia powiadomień po instalacji aplikacji. „Włącz” otwiera okno `confirm` (ryzyko niskie, „było → będzie”); zgoda przeglądarki i zapis w usłudze idą dopiero po potwierdzeniu, a błąd zostaje w oknie z powodem.

## Kto korzysta
- Moduły importujące: `components/login/login.js`, `components/phone/phone.js`, `common/communication.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `PROPOZYCJA`, `ustawOdrzuceniePropozycji`, `zaproponujPowiadomienia`, `przygotujPropozycjePowiadomien`.
- Punkty styku: klasy z przedrostkiem `propozycja-powiadomien-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `notifications-proposal.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
