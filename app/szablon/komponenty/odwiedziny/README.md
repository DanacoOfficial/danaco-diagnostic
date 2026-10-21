# odwiedziny

## Cel
Obszar „Odwiedziny” (`#/odwiedziny`, karty Przegląd, Wizyty, Google; tytuł przeglądu „Odwiedziny”) i karta wizyty (`#/odwiedziny/wizyty/<id>`). Metryki u góry to `fact-list`; zestawienia (źródła, kampanie, kraje, urządzenia, błędy, roboty…) są w czterech zwijanych grupach („Źródła ruchu”, „Odwiedzający”, „Błędy”, „Roboty i ruch niepewny”), domyślnie zwiniętych, ze stanem w adresie (`?sekcje=zrodla,bledy`), z jednozdaniowym podsumowaniem w nagłówku i po pięć pozycji w tabeli; zestawienia i hosty to `data-table` (hosty z filtrem `filter-list` w adresie i wierszem rozwijanym), lista wizyt ma panel boczny (`?panel=`), filtry po stronie usługi i stronicowanie; stany prowadzi `Resource`.

## Kto korzysta
- Moduły importujące: `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kosz/kosz.js`, `komponenty/naglowek/naglowek.js`, `komponenty/witryny/witryny.js`, `wspolne/trasy.js`.
- Publiczny interfejs (eksporty): `adresOdwiedzin`, `rozbierzOdwiedziny`, `zapiszPlikCsv`, `przyciskCsv`, `widokWizytyOdwiedzin`, `widokOdwiedziny`; `odwiedziny-zasoby.js` daje `keyedResource` i `metricsFacts` także widokom Stron i Witryn.
- Punkty styku: klasy z przedrostkiem `odwiedziny-` należą do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `odwiedziny.css` | arkusz stylów komponentu (metryki, nazwy, kroki, stronicowanie) | administrator | tak |
| `odwiedziny.js` | widoki Przegląd, Wizyty, Google i karta wizyty (pakiet `narzedzia`) | administrator | tak |
| `odwiedziny-adresy.js` | adresy i filtr z adresu (używa `wspolne/trasy.js`) | administrator | tak |
| `odwiedziny-zasoby.js` | zasoby na klucz (`keyedResource`) i metryki jako fakty (program główny) | administrator | tak |

## Sprzątanie
Nic nie przyrasta; zasoby na klucz mają limit 40 wpisów.
