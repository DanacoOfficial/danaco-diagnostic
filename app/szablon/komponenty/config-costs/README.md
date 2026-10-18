# config-costs

## Cel
Widok „Koszty i limity” (`#/koszty`, karty `#/koszty/zuzycie` i `#/koszty/limity`): pięć kart kont modelu (okna 5 h i 7 dni, odnowienia, alarm ostatniego konta), zużycie wg sesji, dni, agentów w tle, modeli, kont systemowych i projektów (koszt liczony z zapisów zużycia bez powtórzeń; doby w czasie UTC, kwoty ze stawką szacunkową oznaczone) oraz limity pracy agentów — zużycie wobec limitu z alarmami od 80 % i od 100 %, sprawy o przekroczonym limicie i formularz zbudowany ze schematu `limits.schema.json`, z podglądem różnic „było → będzie” i zapisem przez okno potwierdzenia (rodzaj `limits` w `zapisz-zasob-konfiguracji`). Strona limitów nie egzekwuje: po przekroczeniu program hooków zatrzymuje pracę, zapisuje `limit-raport.md` i zgłasza sprawę `l1`.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną (budżet bajtów); `wspolne/widoki.js` i `wspolne/rysowanie-widoku.js` wołają go przez `wspolne/pakiet-na-zadanie.js`. Arkusz stylów jest w stronie głównej.
- Publiczny interfejs (eksporty): `widokKoszty(t)`, `pobierzKoszty(t)`.
- Dane: `GET /api/costs/accounts`, `/api/costs/usage?group=&from=&to=`, `/api/costs/limits`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `limits`), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-costs-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-costs.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-costs.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
