# historia-napraw

## Cel
Historia napraw z dziennika usługi, naprawy całego serwera i ich opisy.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`, `komponenty/alarmy-dzialania`, `komponenty/odwiedziny`,
  `komponenty/pulpit`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `skroconyTekst(tekst, maks)`
  - `wpisyHistoriiNapraw()` — Wpisy pobrane dla bieżącego widoku i filtra; po zmianie widoku albo filtra (zanim przyjdzie odpowiedź) — null, czyli ładowanie.
  - `stanHistoriiNapraw()`
  - `tabelaNapraw(o)`
  - `ocenaObszaruNaprawy(ctx)`
  - `trescNaprawy(ctx)`
  - `pobierzDziennikGdyPotrzebny(t)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `historia-napraw-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `historia-napraw.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `historia-napraw.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
