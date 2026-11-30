<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# panel-nawigacji

## Cel
Panel ze wszystkimi stronami programu wysuwany pod nagłówkiem (pełna mapa menu z opisami). Dziesięć zakładek i ich strony (opisy do 50 znaków, grupy Serwerów Sprzęt / System / Łączność / Bezpieczeństwo) dostarcza rejestr tras `common/route-registry.js` przez `modelNawigacji` w `components/header`.
Układ (od 1280 px szerokości nagłówka — `@container gora`, więc otwarty panel asystenta przełącza panel na trzy kolumny; odstępy pionowe panelu 16 / 24 px, żeby pełna mapa mieściła się w oknie 1080 px): siatka 5 równych kolumn według `MENU_LAYOUT` (zakładki jedna pod drugą w kolumnie, Serwery na dwie kolumny z wierszem kafelków wyboru serwera i grupami w podkolumnach `SERVER_GROUP_COLUMNS`); poniżej 1280 px trzy kolumny (Serwery na dwie), na telefonie (do 767 px) zakładki jako akordeon z grupami w środku. Każda pozycja ma stałą wysokość 64 px (siatka 8 px): nazwa w jednym wierszu, opis zawinięty do dwóch wierszy, bez wielokropka. Nagłówki zakładek z pozycjami serwera (Utrzymanie, Pliki, Witryny, Agenci, Konfiguracja) pokazują nazwę serwera wybranego w kafelkach.

## Kto korzysta
- Moduły importujące: `components/header/header.js`, `common/browser-history.js`.
- Publiczny interfejs (eksporty): `serwerPanelu`, `terminalDlaPanelu`, `rysujPanel`, `panelOtwarty`, `zamknijPanel`, `przygotujPanelNawigacji`.
- Punkty styku: klasy z przedrostkiem `panel-nawigacji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `navigation-panel.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `navigation-panel.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
