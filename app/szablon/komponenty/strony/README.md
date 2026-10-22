# strony

## Cel
Obszar „Strony i usługi”: sprawdzanie z zewnątrz przez oba serwery. Lista (`#/strony`) to metryki u góry (`fact-list`), filtry stanu, grupy i serwera w adresie (`filter-list`: `?q=`, `?f=`), tabela (`data-table`) z wierszem rozwijanym ze szczegółami i panelem bocznym (`detail-panel`, `?panel=`, `?row=`; panel otwiera nazwa pozycji, a drugorzędne czynności są w jednym menu „…”); nazwy portów poczty skrócone do „host · 25 SMTP”; cel (`#/strony/<id>`) to metryki dostępności, sekcje Stan, Czas odpowiedzi, Sprawdzenia i Przerwy, akcja główna „Sprawdź teraz” i menu „Więcej”. Dane i stany ładowania/błędu prowadzi `Resource`.

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js`, `komponenty/naglowek/naglowek.js`, `komponenty/pulpit/pulpit.js`, `komponenty/witryny/witryny.js`, `wspolne/rysowanie-widoku.js`, `wspolne/widoki.js`.
- Publiczny interfejs (eksporty `strony.js`, zostaje w programie głównym): `WAGA_STANU_STRONY`, `sekcjeStron`, `celeStron`, `stanCeluStrony`, `czasOdpowiedziTekst`, `certyfikatTekst`, `znacznikStron`, `werdyktStron`, `kafelekStron`, `widokStrony`, `widokCelStrony`, `pobierzSzczegolyStronGdyPotrzebne` (pusty, zachowany dla starych importów). `widokStrony` i `widokCelStrony` ładują widok z pakietu na żądanie `platforms` (`strony-view.js`: `stronyListaView`, `stronyCelView`).
- Punkty styku: klasy z przedrostkiem `strony-` i wspólne `platforms-*` (nazwa, stan, metryki) z arkusza pakietu platforms; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `strony.js` | moduł ES w programie głównym: dane celów, stany, werdykt, kafelek pulpitu, wejścia do widoków | administrator | tak |
| `strony-view.js` | widoki listy i celu na klockach (pakiet na żądanie `platforms`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta; pamięć widoku to odpowiedzi API na czas sesji strony (limit wpisów w `odwiedziny-zasoby.js`).
