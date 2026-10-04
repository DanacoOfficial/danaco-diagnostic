# app/testy/przegladarka

## Cel
Scenariusze testu strony w przeglądarce (Playwright, Node.js): sprawdzają `index.html` z osadzonym stanem
otwarty z dysku i w trybie na żywo, okna potwierdzenia wszystkich napraw, dymki z opisami, obsługę klawiatury,
audyt dostępności axe-core, szerokości 400, 820 i 1366 px oraz tryb jasny i ciemny. Uruchamia je
`test_strona_przegladarka.py`, pomijany, gdy brak Node.js, modułu Playwright albo przeglądarki Chromium
(scenariusze kończą się wtedy kodem wyjścia 3).

## Kto korzysta
Konto `admin` przy weryfikacji strony; test jest pomijany w środowisku bez przeglądarki.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `scenariusze.cjs` | scenariusze Playwright: stany strony, okno akcji, dymki, klawiatura, szerokości, motywy | admin | tak |
| `stub-api.cjs` | atrapa API usługi (`/api/zdrowie`, `/api/stan`, akcje) dla testu na żywo bez prawdziwej usługi | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; test pisze wyłącznie do katalogów tymczasowych usuwanych po zakończeniu.
