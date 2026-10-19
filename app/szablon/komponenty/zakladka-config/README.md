# zakladka-config

## Cel
Powłoka zakładki Danaco Config w temacie „Narzędzia”: nagłówek strony, zakładki (uruchomienia, alarmy, raport, wersje Code CLI, konfiguracja, instrukcje i polityka, historia zmian, hooki — lista `KARTY_CONFIG` w `wspolne/config-model.js`), pasek ponownego składania miejsc, stany ładowania i błędu raportu oraz liczby w skrócie. Treść każdej zakładki buduje osobny komponent.

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js` (rozdzielnik widoków), komponenty zakładek (`naglowekConfig`, `polaczonyZUsluga`).
- Publiczny interfejs (eksporty): `widokZakladkiConfig`, `naglowekConfig`, `polaczonyZUsluga`, `przyciskiSkladania`.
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
