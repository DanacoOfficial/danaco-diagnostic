# maszyny

## Cel
Obszar „Maszyny wirtualne”: strefy, start w strefie i pobranie wyników przed zatrzymaniem.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `komponenty/aktualizacje`, `komponenty/asystent`, `komponenty/historia-napraw`,
  `komponenty/okno-naprawy`, `komponenty/szczegoly`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `STANY_MASZYN`
  - `strefy(st)`
  - `maszynyStrefy(z)`
  - `ryzykoMaszyny(x)`
  - `przyciskMaszyny(strefa, x, ctx, opcje)`
  - `przyciskUruchomMaszyne(strefa, ctx)`
  - `ocenaObszaruMaszyny(ctx)`
  - `trescMaszyny(ctx)`
  - `kontekstAkcjiSerwera(akcja, serwer)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `maszyny-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `maszyny.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `maszyny.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
