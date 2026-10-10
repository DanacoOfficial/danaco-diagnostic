# ladowanie

## Cel
Stan ładowania: napis z kręcącym się znacznikiem.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `ladowanie-*` budują moduły `komponenty/aktualizacje/aktualizacje.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/asystent/asystent.js`, `komponenty/dostep/dostep.js`, `komponenty/dyski/dyski.js`, `komponenty/edytor/edytor.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kontenery/kontenery.js`, `komponenty/kopie/kopie.js`.
- Punkty styku: klasy z przedrostkiem `ladowanie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `ladowanie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
