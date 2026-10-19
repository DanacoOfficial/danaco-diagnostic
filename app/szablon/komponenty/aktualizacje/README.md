# aktualizacje

## Cel
Obszar „Aktualizacje”: dostępne aktualizacje systemu, ich instalacja, wstrzymanie pakietów i historia instalacji.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `komponenty/asystent`, `komponenty/centrum-napraw`, `komponenty/maszyny`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `AKCJE_AKTUALIZACJI`
  - `aktualizacjeSerwera(st)`
  - `liczbyAktualizacji(a)`
  - `ocenaObszaruAktualizacje(ctx)`
  - `trescAktualizacje(ctx)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `aktualizacje-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `aktualizacje.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `aktualizacje.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
