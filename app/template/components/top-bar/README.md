<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# pasek-wierzch

## Cel
Pasek rozmowy głosowej w osobnym oknie zawsze na wierzchu (Document Picture-in-Picture).

## Kto korzysta
- Moduły importujące: `components/assistant/assistant.js`, `components/new-version/new-version.js`, `components/assistant-settings/assistant-settings.js`.
- Publiczny interfejs (eksporty): `PASEK_WIERZCH_OPIS`, `PASEK_WIERZCH`, `pasekWierzchDostepny`, `pasekWierzchPrzelacz`, `pasekWierzchOtworz`, `pasekWierzchZamknij`, `pasekWierzchUstawZdanie`, `pasekWierzchKomunikat`, `pasekWierzchOdswiez`, `pasekWierzchUruchom`.
- Punkty styku: klasy z przedrostkiem `pasek-wierzch-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `top-bar.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `top-bar.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
