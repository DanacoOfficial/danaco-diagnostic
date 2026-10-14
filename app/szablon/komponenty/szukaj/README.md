# szukaj

## Cel
Wyszukiwanie po wszystkim (W10): lupa w nagłówku i skrót „/” otwierają okno z polem. Indeks powstaje w przeglądarce z danych już załadowanych (strony stałe, serwery × obszary,
karty Danaco Config, miejsca z raportu Config); wynik to adres trasy. Bez nowej trasy API. Trafia wpis zawierający wszystkie wpisane słowa (bez rozróżniania wielkości liter i polskich znaków).

## Kto korzysta
- Moduły importujące: `komponenty/naglowek/naglowek.js` (`przygotujSzukanie`).
- Publiczny interfejs (eksporty): `przygotujSzukanie`, `otworzSzukanie`, `indeksSzukania`, `szukaj`.
- Punkty styku: kontener `<dialog data-komponent="szukaj" id="okno-szukaj">` w `index.html`, przycisk `#przycisk-szukaj` w `naglowek.html`; klasy z przedrostkiem `szukaj-`; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `szukaj.css` | arkusz stylów komponentu | administrator | tak |
| `szukaj.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
