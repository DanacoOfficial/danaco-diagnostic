<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# odwiedziny

## Cel
Obszar „Odwiedziny” (`#/odwiedziny`, karty Przegląd, Wizyty, Google; tytuł przeglądu „Odwiedziny”) i karta wizyty (`#/odwiedziny/wizyty/<id>`). Metryki u góry to `fact-list`; zestawienia (źródła, kampanie, kraje, urządzenia, błędy, roboty…) są w czterech zwijanych grupach („Źródła ruchu”, „Odwiedzający”, „Błędy”, „Roboty i ruch niepewny”), domyślnie zwiniętych, ze stanem w adresie (`?sekcje=zrodla,bledy`), z jednozdaniowym podsumowaniem w nagłówku i po pięć pozycji w tabeli; zestawienia i hosty to `data-table` (hosty z filtrem `filter-list` w adresie i wierszem rozwijanym), lista wizyt ma panel boczny (`?panel=`), filtry po stronie usługi i stronicowanie; stany prowadzi `Resource`.

## Kto korzysta
- Moduły importujące: `components/repair-history/repair-history.js`, `components/trash/trash.js`, `components/header/header.js`, `components/sites/sites.js`, `common/routes.js`.
- Publiczny interfejs (eksporty): `adresOdwiedzin`, `zapiszPlikCsv`, `przyciskCsv`, `widokWizytyOdwiedzin`, `widokOdwiedziny`; `visits-resources.js` daje `keyedResource` i `metricsFacts` także widokom Stron i Witryn.
- Punkty styku: klasy z przedrostkiem `odwiedziny-` należą do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `visits.css` | arkusz stylów komponentu (metryki, nazwy, kroki, stronicowanie) | administrator | tak |
| `visits.js` | widoki Przegląd, Wizyty, Google i karta wizyty (pakiet `narzedzia`) | administrator | tak |
| `visits-addresses.js` | adresy i filtr z adresu (używa `common/routes.js`) | administrator | tak |
| `visits-resources.js` | zasoby na klucz (`keyedResource`) i metryki jako fakty (program główny) | administrator | tak |

## Sprzątanie
Nic nie przyrasta; zasoby na klucz mają limit 40 wpisów.
