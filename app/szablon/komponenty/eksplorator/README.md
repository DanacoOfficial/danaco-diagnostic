# eksplorator

## Cel
Eksplorator plików serwera: lista katalogu, ścieżka, wysyłanie, operacje na plikach i zbiorcze.

## Kto korzysta
- Moduły importujące: `komponenty/dyski/dyski.js`, `komponenty/edytor/edytor.js`, `komponenty/element-sciezki/element-sciezki.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kopie/kopie.js`, `komponenty/kosz/kosz.js`, `komponenty/maszyny/maszyny.js`, `komponenty/poczta/poczta.js`, `komponenty/procesy/procesy.js`, `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/uprawnienia/uprawnienia.js`, `komponenty/wlasciwosci/wlasciwosci.js`, `komponenty/zadania/zadania.js`, `wspolne/rysowanie-widoku.js`, `wspolne/zarzadzanie.js`.
- Publiczny interfejs (eksporty): `rodzicSciezki`, `polaczSciezke`, `zapytaniePlikow`, `odswiezListe`, `pobierzPlik`, `bladKopii`, `LIMIT_EDYCJI_B`, `widokPliki`, `przewinDoWskazanegoPliku`, `ROZSZERZENIA_OBRAZOW`, `wczytajPodglad`, `otworzPodgladPdf`, `wczytajEdycje`, `trescEdytora`.
- Punkty styku: klasy z przedrostkiem `eksplorator-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `eksplorator.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `eksplorator.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
