# odwiedziny

## Cel
Obszar „Odwiedziny”: statystyki witryn i usług firmy oraz wyniki w Google.

## Kto korzysta
- Moduły importujące: `komponenty/historia-napraw/historia-napraw.js`, `komponenty/naglowek/naglowek.js`, `komponenty/witryny/witryny.js` (`odwiedziny-adresy.js`), `wspolne/uruchomienie.js`
  (rejestruje `rozbierzOdwiedziny` w `trasy.js`), `wspolne/widoki.js` (widoki przez pakiet na żądanie `narzedzia`).
- Publiczny interfejs (eksporty): `odwiedziny-adresy.js` — `OKRESY_ODWIEDZIN`, `GRUPY_ODWIEDZIN`, `KTO_ODWIEDZIN`, `POLA_FILTRU`, `adresOdwiedzin`, `rozbierzOdwiedziny`, `zapiszPlikCsv`, `przyciskCsv`;
  `odwiedziny.js` — `widokOdwiedziny`, `widokWizytyOdwiedzin` i funkcje pobierania widoku (pakiet `narzedzia`).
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
