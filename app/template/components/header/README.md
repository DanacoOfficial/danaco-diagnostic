<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# naglowek

## Cel
Nagłówek aplikacji: logo, nawigacja główna, przyciski, stan połączenia i przewijanie.
Pasek zakładek ma dziesięć pozycji po jednym słowie (z rejestru tras): od 1330 px pełny wariant (wersaliki), od 1024 do 1329 px wariant kompaktowy, poniżej ok. 1220 px pasek przewija się poziomo, poniżej 1024 px zostaje przycisk panelu. Tekst stanu połączenia pokazuje się od 1450 px, opis „dane z …” nie jest pokazywany w nagłówku (miejsce zajmują zakładki). `modelNawigacji` buduje model menu (zakładki, grupy, wybór serwera, pozycja „Asystent” jako okno).

## Kto korzysta
- Moduły importujące: `components/navigation-panel/navigation-panel.js`, `common/view-rendering.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `modelNawigacji`, `wezelZnacznika`, `rysujNawigacje`, `przygotujPrzyciskiGorne`.
- Punkty styku: klasy z przedrostkiem `naglowek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `header.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `header.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |
| `header.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
