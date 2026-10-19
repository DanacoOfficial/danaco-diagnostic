# zakladka-config

## Cel
Powłoka ekranu Danaco Config w temacie „Narzędzia”: nagłówek strony, karty (lista `KARTY_CONFIG`), pasek ponownego składania miejsc, stany ładowania i błędu oraz liczby w skrócie. Zakres: nagłówek strony, zakładki (uruchomienia, alarmy, raport, wersje Code CLI, konfiguracja, instrukcje i polityka, historia zmian, hooki — lista `KARTY_CONFIG` w `wspolne/config-model.js`), pasek ponownego składania miejsc, stany ładowania i błędu raportu oraz liczby w skrócie. Treść każdej zakładki buduje osobny komponent.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-edycja`, `komponenty/config-miejsce`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `polaczonyZUsluga()`
  - `naglowekConfig(h1, lead, dalej)`
  - `przyciskiSkladania(lista)` — Przyciski „Złóż ponownie” i „Złóż wszystkie” dla podanych serwerów (serwer zapisu pierwszy); używa ich też strona miejsca i formularz zmiany.
  - `widokZakladkiConfig(t)`
<!-- koniec -->
- Dane: `wspolne/config-dane.js` (odczyty `GET /api/danaco-config/*`), logika bez DOM: `wspolne/config-model.js`.
- Punkty styku: klasy z przedrostkiem `zakladka-config-` (także pasek składania `zakladka-config-skladanie`) należą wyłącznie do tego komponentu; adresy `#/danaco-config[/<zakładka>]` w `wspolne/trasy.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zakladka-config.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `zakladka-config.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
