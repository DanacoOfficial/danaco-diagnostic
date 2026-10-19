# odwiedziny

## Cel
Ekran „Odwiedziny”: statystyki witryn i usług firmy oraz wyniki w Google.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/uruchomienie.js`, `komponenty/historia-napraw`, `komponenty/naglowek`, `komponenty/witryny`.
- Pakiet na żądanie: `narzedzia` (`GET /api/pakiet?nazwa=narzedzia`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `odwiedziny-adresy.js`:
    - `OKRESY_ODWIEDZIN`
    - `GRUPY_ODWIEDZIN`
    - `KTO_ODWIEDZIN`
    - `POLA_FILTRU`
    - `adresOdwiedzin(podwidok, filtr, id)`
    - `rozbierzOdwiedziny(czesci, zapytanie, brak)`
    - `zapiszPlikCsv(nazwa, wiersze)`
    - `przyciskCsv(o)`
  - `odwiedziny.js`:
    - `widokWizytyOdwiedzin(t)` — Karta wizyty
    - `widokOdwiedziny(t)`
<!-- koniec -->
- Rozbiór adresów `#/odwiedziny…` rejestruje w `wspolne/trasy.js` moduł `wspolne/uruchomienie.js` (`rozbierzOdwiedziny`); widok ładuje pakiet na żądanie `narzedzia` przez `wspolne/widoki.js`.
- Punkty styku: klasy z przedrostkiem `odwiedziny-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `odwiedziny.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `odwiedziny.js` | moduł ES komponentu: widoki przeglądu, wizyt, karty wizyty i Google (pakiet na żądanie `narzedzia`) | administrator | tak |
| `odwiedziny-adresy.js` | część w programie głównym: filtry, adresy tras `#/odwiedziny…`, rozbiór trasy, eksport CSV | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
