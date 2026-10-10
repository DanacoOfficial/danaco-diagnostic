# fakty-wiersze

## Cel
Lista faktów w wierszach (nazwa i wartość) na stronach szczegółów.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `fakty-wiersze-*` budują moduły `komponenty/dostep/dostep.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/szczegoly/szczegoly.js`.
- Punkty styku: klasy z przedrostkiem `fakty-wiersze-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `fakty-wiersze.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
