# kontenery

## Cel
Obszar „Kontenery”: stan kontenerów, uruchamianie, zatrzymywanie, restart, wstrzymywanie i wznawianie, usuwanie (także działającego, po zatrzymaniu), dziennik oraz woluminy i katalogi.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `wspolne/zarzadzanie.js`, `komponenty/centrum-napraw`, `komponenty/okno-naprawy`,
  `komponenty/samouczek`, `komponenty/szczegoly`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `STANY_KONTENEROW`
  - `ZDROWIE_KONTENEROW`
  - `kontenery(st)`
  - `zlyKodKontenera(c)`
  - `problemKontenera(c)`
  - `plakietkaStanuKontenera(c)`
  - `ocenaObszaruKontenery(ctx)`
  - `trescKontenery(ctx)`
  - `pobierzMontowania(serwer)`
  - `sekcjaMontowanKontenera(ctx, c)`
  - `panelKontenera(c, ctx)`
  - `dziennikKontenera(serwer, nazwa)`
  - `pobierzDziennikKontenera(serwer, nazwa)`
  - `sekcjaDziennikaKontenera(ctx, c)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `kontenery-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `kontenery.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `kontenery.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
