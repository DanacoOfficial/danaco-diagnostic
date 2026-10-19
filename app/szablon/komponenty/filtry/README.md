# filtry

## Cel
Filtry list: zwarty pasek z polem szukania i listami rozwijanymi, liczbą pozycji przy opcjach i zapamiętaniem ustawień w przeglądarce. Zakres: jeden zwarty pasek — pole szukania i listy rozwijane (rodzaj/stan i wymiary: projekt, ważność, serwer, konto…) z liczbą pozycji przy każdej opcji, znaczniki aktywnych filtrów z „×”, „Wyczyść” i zapamiętanie ustawień każdej listy w przeglądarce (`localStorage` `danaco-diagnostic-filtry`, do 120 list). Dopasowanie wierszy do filtra.
Typografię etykiet czyta ze zmiennych motywu `--rozmiar-etykiety` i `--odstep-etykiety`.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/alarmy`, `komponenty/config-code-cli`, `komponenty/config-raport`, `komponenty/config-uruchomienia`,
  `komponenty/dyski`, `komponenty/historia-napraw`, `komponenty/kontenery`, `komponenty/poczta`, `komponenty/procesy`, `komponenty/sesje-claude`,
  `komponenty/uslugi`, `komponenty/witryny`, `komponenty/zadania`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `filtrListy(klucz)`
  - `zmienFiltr(klucz, listy, zmiana)`
  - `wartoscWymiaru(f, pole)` — Dodatkowe wymiary filtra (np. projekt, ważność) mają własne pola w stanie filtra i własną listę w pasku.
  - `filtry(o)`
  - `pustyPoFiltrze(klucz, listy, tekst)`
  - `pasujeDoTekstu(tekst, wzorzec)`
<!-- koniec -->
- Czyszczenie filtra robi przycisk „Wyczyść” wewnątrz komponentu; komponent nie eksportuje osobnej funkcji czyszczenia.
- Punkty styku: klasy z przedrostkiem `filtry-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `filtry.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `filtry.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
