# kafelek

## Cel
Kafelki pulpitu i stron obszaru: serwer, obszar, strony firmy, werdykt i mini mierniki. Karty serwerów i kafelek „Strony i usługi” leżą w jednej siatce o równych kolumnach i równej wysokości wiersza (etap C3c);
mierniki karty układają się w 2×2, gdy karta jest węższa niż 30 rem (zapytanie kontenera).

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
