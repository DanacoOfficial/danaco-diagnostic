# fakty-wiersze

## Cel
Lista faktów w wierszach (nazwa i wartość) na stronach szczegółów.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `fakty-wiersze-*` budują moduły `components/access/access.js`, `components/visits/visits.js`, `components/details/details.js`.
- Punkty styku: klasy z przedrostkiem `fakty-wiersze-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `facts-rows.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
