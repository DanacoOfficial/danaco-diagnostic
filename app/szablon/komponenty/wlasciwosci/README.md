# wlasciwosci

## Cel
Okno właściwości pliku lub katalogu: informacje, suma kontrolna, historia i karty.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/edytor`, `komponenty/eksplorator`, `komponenty/element-sciezki`, `komponenty/przywracanie-kopii`,
  `komponenty/uprawnienia`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `CZAS_KOPIOWANIA_MS`
  - `CZAS_PAKOWANIA_MS`
  - `wl`
  - `nowyStanOgolnych()`
  - `nowyStanHistorii()`
  - `otworzWlasciwosci(serwer, katalog, nazwy, zakladka, tylkoOdczyt)`
  - `otworzUprawnienia(serwer, katalog, nazwy)`
  - `zamknijWlasciwosci()`
  - `rysujWlasciwosci()`
  - `async kopiujDoSchowka(tekst)`
  - `faktyWl(wiersze)`
  - `poleWl(klucz, etykieta, wartosc, zmiana, zatwierdz, wylaczone)` — Operacje
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `wlasciwosci-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `wlasciwosci.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `wlasciwosci.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
