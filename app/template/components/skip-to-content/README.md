<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# pomin-do-tresci

## Cel
Odnośnik pomijający nawigację dla czytników ekranu i klawiatury.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `pomin-do-tresci-*` budują moduły strony (kontener w `index.html`).
- Punkty styku: klasy z przedrostkiem `pomin-do-tresci-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `skip-to-content.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `skip-to-content.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
