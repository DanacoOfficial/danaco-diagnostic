# stopka

## Cel
Stopka programu: logo, teksty o stanie i odnośniki.

## Kto korzysta
- Moduły importujące: `wspolne/komunikacja.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `rysujStopke`.
- Punkty styku: klasy z przedrostkiem `stopka-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `stopka.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `stopka.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |
| `stopka.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
