# stan-polaczenia

## Cel
Plakietka stanu połączenia w nagłówku. Etap C8: nazwy stanów to te same słowa co świeżość odczytu na stronach (`FRESHNESS_STATES`): „Bieżący odczyt” i „Brak połączenia” (zamiast „Bieżący” i „Bez połączenia”); na telefonie w nagłówku zostaje sam znaczek, a tekst czyta czytnik ekranu.

## Kto korzysta
- Moduły importujące: `komponenty/baner/baner.js`, `wspolne/komunikacja.js`, `wspolne/rysowanie-widoku.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `wiekStanuS`, `rysujPolaczenie`.
- Punkty styku: klasy z przedrostkiem `stan-polaczenia-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `stan-polaczenia.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `stan-polaczenia.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
