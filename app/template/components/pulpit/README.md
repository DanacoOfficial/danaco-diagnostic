# pulpit

## Cel
Pulpit: kafelki serwerów i stron, alarmy i ostatnie naprawy.

## Kto korzysta
- Moduły importujące: `components/trash/trash.js`.
- Publiczny interfejs (eksporty): `widokPulpit`.
- Punkty styku: klasy z przedrostkiem `pulpit-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pulpit.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
