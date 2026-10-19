# pole

## Cel
Pola formularzy: etykieta, pole tekstowe, lista wyboru, wyszukiwanie i podpowiedzi.
Typografię etykiet czyta ze zmiennych motywu `--rozmiar-etykiety` i `--odstep-etykiety`.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `pole-*` budują moduły `komponenty/aktualizacje/aktualizacje.js`, `komponenty/asystent/asystent.js`, `komponenty/dzienniki/dzienniki.js`, `komponenty/edytor/edytor.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/filtry/filtry.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/konta/konta.js`, `komponenty/kosz/kosz.js`, `komponenty/logowanie/logowanie.js`.
- Punkty styku: klasy z przedrostkiem `pole-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pole.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
