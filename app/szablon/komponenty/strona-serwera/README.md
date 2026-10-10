# strona-serwera

## Cel
Widok strony serwera: werdykt, alarmy i kafelki obszarów.

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js`.
- Publiczny interfejs (eksporty): `widokSerwer`.
- Punkty styku: klasy z przedrostkiem `strona-serwera-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `strona-serwera.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
