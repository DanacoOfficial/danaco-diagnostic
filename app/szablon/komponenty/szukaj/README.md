# szukaj

## Cel
Wyszukiwanie i paleta poleceń: lupa w nagłówku, skrót „/” i Ctrl+K (Cmd+K) otwierają okno z polem. Indeks powstaje w przeglądarce z danych już załadowanych (strony stałe, serwery × obszary,
karty Danaco Config, miejsca z raportu Config) oraz poleceń: odświeżenie stanu, test połączeń, naprawa połączeń, synchronizacja konfiguracji, test tokenów GitHub (dla każdego serwera)
i okno skrótów. Wynik to adres trasy albo polecenie; polecenia zmieniające serwer otwierają zwykłe okno skutków akcji (przygotuj → potwierdź → wykonaj). Trafia wpis zawierający
wszystkie wpisane słowa (bez rozróżniania wielkości liter i polskich znaków). Skróty: „?” — okno skrótów (`#okno-skrotow`), „g” i litera — przejście (p Pulpit, d Danaco Config,
w Wydania, k Koszty, m Konta modelu, h Pomoc; obszary bieżącego serwera: n Centrum napraw, c Połączenia, a Automatyzacje, u Uwierzytelnienia, s Sesje Claude, r Naprawy).
Zaznaczony wynik i wynik pod wskaźnikiem mają tło `--powierzchnia-3`; promienie ze zmiennej `--promien-pola`.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/naglowek`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `indeksSzukania()` — Eksport publiczny dla testów składania strony: `test_pakiety_na_zadanie` szuka tej funkcji w złożonej stronie; poza tym modułem nikt jej nie importuje.
  - `szukaj(zapytanie, indeks)` — Eksport publiczny dla testów składania strony: `test_pakiety_na_zadanie` szuka tej funkcji w złożonej stronie; poza tym modułem nikt jej nie importuje.
  - `przygotujSzukanie()` — Lupa w nagłówku i skrót „/” (poza polami tekstowymi).
<!-- koniec -->
- `indeksSzukania` i `szukaj` są eksportowane tylko dla testów składania strony; w kodzie strony używa ich ten moduł.
- Punkty styku: kontenery `<dialog data-komponent="szukaj" id="okno-szukaj">` i `<dialog id="okno-skrotow">` w `index.html`, przycisk `#przycisk-szukaj` w `naglowek.html`; klasy z przedrostkiem `szukaj-`; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `szukaj.css` | arkusz stylów komponentu | administrator | tak |
| `szukaj.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
