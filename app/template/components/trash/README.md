# kosz

## Cel
Kosz: podsumowanie obszaru, przeglądanie i przywracanie wpisów oraz opróżnianie jednym działaniem.

## Kto korzysta
- Moduły importujące: `components/details/details.js`, `components/tasks/tasks.js`, `common/areas-registry.js`, `common/view-rendering.js`, `common/views.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruKosz`, `trescKosz`, `widokBrak`.
- Punkty styku: klasy z przedrostkiem `kosz-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `trash.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `trash.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
