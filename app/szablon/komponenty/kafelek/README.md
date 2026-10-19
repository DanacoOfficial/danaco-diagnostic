# kafelek

## Cel
Kafelki pulpitu i stron obszaru: serwer, obszar, strony firmy, werdykt i mini mierniki.
Typografię etykiet czyta ze zmiennych motywu `--rozmiar-etykiety` i `--odstep-etykiety`.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `kafelek-*` budują moduły `komponenty/kosz/kosz.js`, `komponenty/pulpit/pulpit.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/strony/strony.js`.
- Punkty styku: klasy z przedrostkiem `kafelek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `kafelek.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
