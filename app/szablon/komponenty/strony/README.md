# strony

## Cel
Obszar „Strony i usługi firmy”: sprawdzanie z zewnątrz przez serwery Danaco.

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js`, `komponenty/naglowek/naglowek.js`, `komponenty/pulpit/pulpit.js`, `komponenty/witryny/witryny.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `WAGA_STANU_STRONY`, `celeStron`, `stanCeluStrony`, `czasOdpowiedziTekst`, `certyfikatTekst`, `znacznikStron`, `kafelekStron`, `widokStrony`, `opisDrogi`, `widokCelStrony`, `pobierzSzczegolyStronGdyPotrzebne`.
- Punkty styku: klasy z przedrostkiem `strony-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `strony.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
