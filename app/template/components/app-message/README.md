<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# komunikat-aplikacji

## Cel
Komunikaty aplikacji u dołu ekranu: nowa wersja programu i propozycja powiadomień.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `komunikat-aplikacji-*` budują moduły strony (kontener w `index.html`).
- Punkty styku: klasy z przedrostkiem `komunikat-aplikacji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `app-message.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `app-message.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
