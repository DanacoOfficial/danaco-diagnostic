# wlasciwosci

## Cel
Okno właściwości pliku lub katalogu: informacje, suma kontrolna, historia i zakładki.

## Kto korzysta
- Moduły importujące: `komponenty/edytor/edytor.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/element-sciezki/element-sciezki.js`, `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/uprawnienia/uprawnienia.js`.
- Publiczny interfejs (eksporty): `CZAS_KOPIOWANIA_MS`, `CZAS_PAKOWANIA_MS`, `wl`, `nowyStanOgolnych`, `nowyStanHistorii`, `otworzWlasciwosci`, `otworzUprawnienia`, `zamknijWlasciwosci`, `rysujWlasciwosci`, `kopiujDoSchowka`, `faktyWl`, `poleWl`.
- Punkty styku: klasy z przedrostkiem `wlasciwosci-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `wlasciwosci.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `wlasciwosci.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
