# formularz-zarzadzania

## Cel
Wspólny układ formularzy działań zarządzających serwerem (konta, zapora, dzienniki, kontenery, dyski).
Typografię etykiet czyta ze zmiennych motywu `--rozmiar-etykiety` i `--odstep-etykiety`.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `formularz-zarzadzania-*` budują moduły `komponenty/aktualizacje/aktualizacje.js`, `komponenty/dostep/dostep.js`, `komponenty/dyski/dyski.js`, `komponenty/dzienniki/dzienniki.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/konta/konta.js`, `komponenty/kontenery/kontenery.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/procesy/procesy.js`, `komponenty/uslugi/uslugi.js`.
- Punkty styku: klasy z przedrostkiem `formularz-zarzadzania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `formularz-zarzadzania.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
