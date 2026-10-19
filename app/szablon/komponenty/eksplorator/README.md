# eksplorator

## Cel
Eksplorator plików serwera: lista katalogu, ścieżka, wysyłanie, operacje na plikach i zbiorcze.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `wspolne/widoki.js`, `wspolne/zarzadzanie.js`, `komponenty/dyski`, `komponenty/edytor`,
  `komponenty/element-sciezki`, `komponenty/historia-napraw`, `komponenty/kopie`, `komponenty/kosz`, `komponenty/maszyny`, `komponenty/poczta`,
  `komponenty/procesy`, `komponenty/przywracanie-kopii`, `komponenty/uprawnienia`, `komponenty/wlasciwosci`, `komponenty/zadania`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `rodzicSciezki(s)`
  - `polaczSciezke(katalog, nazwa)`
  - `async zapytaniePlikow(sciezkaApi, cialo, limit)`
  - `odswiezListe()`
  - `async pobierzPlik(serwer, sciezka)`
  - `bladKopii(tekst)`
  - `LIMIT_EDYCJI_B`
  - `widokPliki(t)`
  - `przewinDoWskazanegoPliku(t)`
  - `ROZSZERZENIA_OBRAZOW`
  - `async wczytajPodglad(t)`
  - `async otworzPodgladPdf(t)`
  - `async wczytajEdycje(t)`
  - `trescEdytora()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `eksplorator-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `eksplorator.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `eksplorator.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
