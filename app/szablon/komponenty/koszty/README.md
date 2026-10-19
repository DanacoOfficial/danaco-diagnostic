# koszty

## Cel
Ekran „Koszty i limity” (`#/koszty`): konta modelu, zużycie sesji i agentów oraz limity pracy agentów z alarmami od 80 % i od 100 %. Zakres: pięć kart kont modelu (okna 5 h i 7 dni, odnowienia, alarm ostatniego konta), zużycie wg sesji, dni, agentów w tle, modeli, kont systemowych i projektów (koszt liczony z zapisów zużycia bez powtórzeń; doby w czasie UTC, kwoty ze stawką szacunkową oznaczone) oraz limity pracy agentów — zużycie wobec limitu z alarmami od 80 % i od 100 %, sprawy o przekroczonym limicie i formularz zbudowany ze schematu `limits.schema.json`, z podglądem różnic „było → będzie” i zapisem przez okno potwierdzenia (rodzaj `limits` w `zapisz-zasob-konfiguracji`). Strona limitów nie egzekwuje: po przekroczeniu program hooków zatrzymuje pracę, zapisuje `limit-raport.md` i zgłasza sprawę `l1`.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: żaden.
- Pakiet na żądanie: `narzedzia` (`GET /api/pakiet?nazwa=narzedzia`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `pobierzKoszty(t)`
  - `widokKoszty(t)`
<!-- koniec -->
- Wywołanie: `wspolne/widoki.js` woła widok przez `wspolne/pakiet-na-zadanie.js` po wejściu na trasę `#/koszty`; arkusz stylów jest w stronie głównej. Wejście: panel nawigacji (pozycja „Koszty”) i wyszukiwarka.
- Dane: `GET /api/costs/accounts`, `/api/costs/usage?group=&from=&to=`, `/api/costs/limits`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `limits`), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `koszty-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `koszty.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `koszty.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
