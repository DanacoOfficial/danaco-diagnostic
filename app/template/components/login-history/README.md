<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# login-history

## Cel
Obszar serwera „Historia logowań” (`#/serwer/<serwer>/logowania`, temat Serwery, grupa Bezpieczeństwo): kto i skąd łączył się z serwerem. Podsumowanie (udane i nieudane logowania w 24 godziny i 7 dni, nowe adresy), tabela usług, najczęstsze źródła nieudanych prób, nowe adresy i lista zdarzeń z filtrami (usługa, wynik, okres, konto, adres), kolejnością (lista wyboru, liczy ją usługa), stronicowaniem i panelem szczegółów (`detail-panel`, `?panel=`). Tabele to `data-table` w `section`, wczytywanie i błąd — `Resource`; filtry są własnym paskiem, bo filtruje usługa (zgłoszenie wspólnego kontraktu filtra po stronie usługi). Źródła: SSH, konsola (dziennik i pliki `wtmp`/`btmp`), sudo, su i zdarzenia logowania oraz profilu w dzienniku Diagnostic. Strona działa dla każdego serwera z listy (odczyt idzie przez SSH na drugi serwer).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `login-history` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `common/views.js` woła `loginHistoryView(t)` przez `common/on-demand-package.js` na podstawie wpisu trasy `login-history` w `common/route-registry.js`. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną.
- Publiczny interfejs (eksporty): `loginHistoryView(t)`.
- Dane: `POST /api/zarzadzanie/odczyt` z odczytem `logowania` (`danaco_diagnostic/login_history.py`, parametry: `okres`, `usluga`, `wynik`, `konto`, `adres`, `sortuj`, `kierunek`, `strona`, `na_stronie`). Odczyt niczego nie zmienia; polecenia sudo trafiają do odpowiedzi tylko jako nazwa programu.
- Stan w adresie po „?”: `usluga`, `wynik`, `okres`, `konto`, `adres`, `sort`, `strona`, `panel` (nazwy są na liście `PARAMETRY_ADRESU` w `common/routes.js`).
- Jedyna czynność: „Zablokuj adres”. Otwiera okno potwierdzenia istniejącej akcji zapory `zablokuj-adres-w-zaporze` (z ostrzeżeniami o adresie własnym, serwerach Danaco i sieci prywatnej); zbiorczo przez zaznaczanie w tabeli źródeł nieudanych prób (jedno okno `confirm`; adresy własne i już zablokowane są pominięte z powodem). Adresy własne (ustawienie `odwiedziny.adresy_wewnetrzne`, sieci niepubliczne, adresy logowania właściciela) nie mają przycisku.
- Blokady już istniejące: odczyt dopisuje przy źródłach nieudanych prób i nowych adresach oznaczenie `zablokowany` (Fail2ban: `fail2ban-client status`, zapora: `ufw status numbered`, reguły DENY/REJECT bez portu dla źródła obejmującego adres; tylko odczyt, 45 s w pamięci). Taki adres ma plakietkę „Zablokowany” i nie ma przycisku „Zablokuj adres”.
- Nazwy kont z nieudanych prób SSH i konsoli (podaje je łączący się z zewnątrz) przechodzą przez maskowanie sekretów; nazwa niepodobna do konta Linuksa (`^[a-z_][a-z0-9_.-]{0,31}\$?$`) albo zamaskowana jest pokazana jako „(nieprawidłowa nazwa, N znaków)”, a pełna (zamaskowana) tylko w szczegółach po kliknięciu „Pokaż nazwę”.
- Punkty styku: klasy z przedrostkiem `login-history-` należą wyłącznie do tego komponentu; z innych komponentów używa `section`, `data-table`, `detail-panel`, `confirm`, `Resource` (przez `alerts/area-entry.js`), `plakietka`, `komunikat`, `otworzOknoAkcji` i klas filtrów listy (`filtry-*`). Lokalizacja adresów pochodzi z baz DB-IP Lite Odwiedzin (podpis „IP geolocation by DB-IP” pod listą).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `login-history.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `login-history.js` | moduł ES komponentu: pobranie odczytu, bloki, filtry, lista, panel szczegółów, przycisk blokady | administrator | tak |
| `login-history-model.js` | dane widoku bez DOM: filtry z adresu, parametry odczytu, etykiety, kafelki, powody blokady (testy w `tests/js_models/login-history-model.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Odczyty są w pamięci karty przeglądarki (najwyżej 12 zestawów filtrów); na serwerze odczyt trzyma 45 sekund zdarzeń w pamięci procesu.
