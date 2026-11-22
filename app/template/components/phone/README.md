<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# telefon

## Cel
Instalacja aplikacji na telefonie i powiadomienia z przeglądarki.

## Kto korzysta
- Moduły importujące: `components/new-version/new-version.js`, `components/profile/profile.js`, `components/notifications-proposal/notifications-proposal.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `skryptPowiadomienPrzegladarki`, `powiadomieniaWPrzegladarce`, `uruchomionoJakoAplikacje`, `zarejestrujSkryptPowiadomien`, `przygotujInstalacjeAplikacji`, `pobierzTelefon`, `wlaczPowiadomienia`, `blokTelefon`.
- Punkty styku: klasy z przedrostkiem `telefon-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `phone.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `phone.js` | program główny: skrypt powiadomień, instalacja aplikacji, odnowienie subskrypcji, odczyt urządzeń i czynności (włącz, wyłącz, próba, instalacja) | administrator | tak |
| `phone-view.js` | sekcja „Telefon i powiadomienia” (pakiet „profile”): zasób `Resource`, `data-table` urządzeń, czynności przez `confirm` | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
