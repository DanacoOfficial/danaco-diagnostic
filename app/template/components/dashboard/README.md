<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# dashboard

## Cel
Pulpit: równe karty serwerów i kafelek „Strony i usługi” w jednej siatce, „Co wymaga uwagi” (filtry, grupy krytyczne / ostrzeżenia / informacje, „Pokaż jeszcze N”, zaznaczanie z działaniami zbiorczymi,
panel szczegółów alarmu z `?panel=`), licznik „Do zatwierdzenia” z kolejki napraw (odnośnik do Centrum napraw) i „Ostatnie naprawy” (pięć wpisów, odnośnik do Historii czynności).

## Kto korzysta
- Moduły importujące: `components/trash/trash.js`, `common/views.js`.
- Publiczny interfejs (eksporty): `widokPulpit`, `pulpitSkroc`.
- Klocki: `section`, `filter-list` (szukanie, chipy Poziom i Serwer, stan w adresie), `data-table` (po jednej tabeli na grupę, zaznaczanie, kolumna „Działania”), `detail-panel` (alarm), `confirm` (działania zbiorcze).
- Model bez DOM: `dashboard-model.js` (grupy i porcje, wiersze do wyciszenia i zatwierdzenia, ryzyko, podsumowanie serii; testy w `tests/js_models/dashboard-model.test.mjs`).
- Pakiet na żądanie „szczegoly” (ładowany, gdy na Pulpicie są alarmy): `dashboard-actions.js` — okna „Zatwierdź naprawy” (naprawy z kolejki gotowe do zatwierdzenia, bez wysokiego ryzyka; zwykła droga przygotuj → wykonaj w trybie zbiorczym)
  i „Wycisz 4 godz.” / „Wycisz 24 godz.” (krytyczne alarmy niewyciszone); wszystkie przez jedno okno `confirm`, bez nowych akcji usługi.
- Selektory testów: `data-section` (`uwaga-pulpit`, `uwaga-grupa-<krytyczne|ostrzezenia|informacje>`, `ostatnie-naprawy`), `data-table` (`uwaga-<grupa>`), `data-akcja` (`uwaga-more`, `uwaga-zatwierdz`, `uwaga-wycisz-4h`, `uwaga-wycisz-24h`, `do-zatwierdzenia`), `data-serwer` (karta serwera).
- Punkty styku: klasy z przedrostkiem `dashboard-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dashboard.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dashboard.js` | moduł ES komponentu | administrator | tak |
| `dashboard-model.js` | model „Co wymaga uwagi” bez DOM | administrator | tak |
| `dashboard-actions.js` | działania zbiorcze na alarmach (pakiet na żądanie „szczegoly”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
