# okno

## Cel
Powłoka okna dialogowego: nagłówek, treść, stopka i komunikaty w oknie.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `okno-*` budują moduły `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/asystent/asystent.js`, `komponenty/edytor/edytor.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/kosz/kosz.js`, `komponenty/maszyny/maszyny.js`, `komponenty/naglowek/naglowek.js`, `komponenty/okno-naprawy/okno-naprawy.js`, `komponenty/pasek-wierzch/pasek-wierzch.js`, `komponenty/poczta/poczta.js`.
- Punkty styku: klasy z przedrostkiem `okno-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `okno.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
