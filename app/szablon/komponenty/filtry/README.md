# filtry

## Cel
Filtry list: jeden zwarty pasek — pole szukania i listy rozwijane (rodzaj/stan i wymiary: projekt, ważność, serwer, konto…) z liczbą pozycji przy każdej opcji, znaczniki aktywnych filtrów z „×”, „Wyczyść” i zapamiętanie ustawień każdej listy w przeglądarce (`localStorage` `danaco-diagnostic-filtry`, do 120 list). Dopasowanie wierszy do filtra.

## Kto korzysta
- Moduły importujące: `komponenty/alarmy/alarmy.js`, `komponenty/dyski/dyski.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kontenery/kontenery.js`, `komponenty/poczta/poczta.js`, `komponenty/procesy/procesy.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/uslugi/uslugi.js`, `komponenty/witryny/witryny.js`, `komponenty/zadania/zadania.js`.
- Publiczny interfejs (eksporty): `filtrListy`, `zmienFiltr`, `wartoscWymiaru`, `filtry`, `pustyPoFiltrze`, `pasujeDoTekstu` (czyszczenie filtra robi przycisk „Wyczyść” wewnątrz komponentu).
- Punkty styku: klasy z przedrostkiem `filtry-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `filtry.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `filtry.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
