# procesor

## Cel
Obszar „Procesor”: obciążenie, oczekiwanie i zdania oceny.

## Kto korzysta
- Moduły importujące: `komponenty/pulpit/pulpit.js`, `komponenty/strona-serwera/strona-serwera.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaProcesora`, `ocenaObszaruProcesor`, `trescProcesor`.
- Punkty styku: klasy z przedrostkiem `procesor-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `procesor.js` | moduł ES komponentu | administrator | tak |
| `cpu-view.js` | widok obszaru „Procesor” (pakiet „obszary”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
