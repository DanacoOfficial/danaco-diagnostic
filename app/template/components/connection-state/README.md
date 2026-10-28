# stan-polaczenia

## Cel
Plakietka stanu połączenia w nagłówku.

## Kto korzysta
- Moduły importujące: `components/banner/banner.js`, `common/communication.js`, `common/view-rendering.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `wiekStanuS`, `rysujPolaczenie`.
- Punkty styku: klasy z przedrostkiem `stan-polaczenia-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `connection-state.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `connection-state.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
