# config-wersje

## Cel
Karta „Wersje Code CLI” na ekranie Danaco Config: produkcja, staging, przypięcie i powrót do poprzedniej wersji. Zakres: dla każdego serwera produkcja, staging, wersja dostępna i poprzednia, wynik automatycznego testu staging z pozycjami do uwagi, ocena aktualizacji oraz przyciski „Wróć do poprzedniej” (z drugim potwierdzeniem) i „Przypnij” (ręczne przypięcie przetestowanej wersji). Przycisku „Zainstaluj” nie ma, bo automat przypina przetestowane wersje sam.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/zakladka-config`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescWersji(raport)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `config-wersje-` należą wyłącznie do tego komponentu; akcje `wroc-wersje-code-cli` i `przypnij-wersje-code-cli` przechodzą okno potwierdzenia komponentu `okno-naprawy`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-wersje.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-wersje.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
