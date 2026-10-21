# zakladka-config

## Cel
Powłoka zakładki Danaco Config w temacie „Narzędzia”: nagłówek strony, zakładki (uruchomienia, alarmy, raport, wersje Code CLI, konfiguracja, historia zmian), stany ładowania i błędu raportu oraz liczby w skrócie. Treść każdej zakładki buduje osobny komponent.

Klocki (etap C2): karty jako `page-tabs` w szkielecie strony, stan odczytu raportu przez `resource-state`, akcje przez `confirm`.

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js` (rozdzielnik widoków), komponenty zakładek (`naglowekConfig`, `polaczonyZUsluga`).
- Publiczny interfejs (eksporty): `widokZakladkiConfig`, `naglowekConfig`, `okruszkiConfig`, `polaczonyZUsluga`, `statystykiRaportu`.
- Dane: `wspolne/config-dane.js` (odczyty `GET /api/danaco-config/*`), logika bez DOM: `wspolne/config-model.js`.
- Punkty styku: klasy z przedrostkiem `zakladka-config-` należą wyłącznie do tego komponentu; adresy `#/danaco-config[/<zakładka>]` w `wspolne/trasy.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zakladka-config.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `zakladka-config.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
