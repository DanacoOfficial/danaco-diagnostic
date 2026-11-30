<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# asystent-plik-wejscie

## Cel
Ukryte pole wyboru plików dla załączników rozmowy z asystentem.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `asystent-plik-wejscie-*` budują moduły `components/assistant-settings/assistant-settings.js`.
- Punkty styku: klasy z przedrostkiem `asystent-plik-wejscie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `assistant-file-input.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
