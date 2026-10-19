# strony

## Cel
Ekran „Strony i usługi firmy”: sprawdzanie z zewnątrz przez serwery Danaco.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `wspolne/widoki.js`, `komponenty/naglowek`, `komponenty/pulpit`, `komponenty/witryny`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `WAGA_STANU_STRONY`
  - `celeStron()` — Cele ze wszystkich sekcji; wynik „z zewnątrz” (sprawdzenie przez inny serwer Danaco) jest główny, a gdy go nie ma albo jest nieświeży — własne.
  - `stanCeluStrony(e)`
  - `czasOdpowiedziTekst(w)`
  - `certyfikatTekst(w)`
  - `znacznikStron()`
  - `kafelekStron()`
  - `widokStrony()`
  - `opisDrogi(w)`
  - `widokCelStrony(t)`
  - `pobierzSzczegolyStronGdyPotrzebne(t)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `strony-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `strony.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
