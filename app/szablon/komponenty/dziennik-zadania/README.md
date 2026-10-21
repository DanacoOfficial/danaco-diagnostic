# dziennik-zadania

## Cel
Blok z wierszami dziennika (wynik zadania, usługi, kontenera) o stałej wysokości z przewijaniem.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `dziennik-zadania-*` budują moduły `komponenty/aktualizacje/updates-view.js` (etap C3a: dziennik zadania instalacji), `komponenty/kontenery/kontenery.js`, `komponenty/kopie/kopie.js`, `komponenty/uslugi/uslugi.js`, `komponenty/zadania/zadania.js`.
- Punkty styku: klasy z przedrostkiem `dziennik-zadania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dziennik-zadania.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
