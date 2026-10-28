# strony

## Cel
Obszar „Strony i usługi firmy”: sprawdzanie z zewnątrz przez oba serwery.

## Kto korzysta
- Moduły importujące: `components/trash/trash.js`, `components/header/header.js`, `components/pulpit/pulpit.js`, `components/sites/sites.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `WAGA_STANU_STRONY`, `celeStron`, `stanCeluStrony`, `czasOdpowiedziTekst`, `certyfikatTekst`, `znacznikStron`, `kafelekStron`, `widokStrony`, `opisDrogi`, `widokCelStrony`, `pobierzSzczegolyStronGdyPotrzebne`.
- Punkty styku: klasy z przedrostkiem `strony-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pages.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
