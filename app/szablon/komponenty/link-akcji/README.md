# link-akcji

## Cel
Odnośnik w postaci tekstu wykonujący działanie na wierszu tabeli.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `link-akcji-*` budują moduły `komponenty/dostep/dostep.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/kopie/kopie.js`, `komponenty/kosz/kosz.js`, `komponenty/poczta/poczta.js`, `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/terminal/terminal.js`, `komponenty/uprawnienia/uprawnienia.js`, `komponenty/wlasciwosci/wlasciwosci.js`.
- Punkty styku: klasy z przedrostkiem `link-akcji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `link-akcji.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
