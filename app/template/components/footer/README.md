<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# stopka

## Cel
Stopka programu: logo, teksty o stanie i odnośniki. Źródło danych w stopce nazywa się jak świeżość odczytu na stronach („Bieżący odczyt z usługi…”, „Brak połączenia: dane zapisane w pliku…”).

## Kto korzysta
- Moduły importujące: `common/communication.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `rysujStopke`.
- Punkty styku: klasy z przedrostkiem `stopka-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `footer.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `footer.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |
| `footer.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
