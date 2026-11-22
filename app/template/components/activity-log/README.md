<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# activity-log

## Cel
Strona „Historia czynności” (`#/historia-czynnosci`, temat `maintenance`): jeden dziennik wszystkich czynności wykonanych przez Diagnostic i przez ludzi w Diagnostic na obu serwerach — naprawy, pliki z edytora i eksploratora, usunięcia do kosza i przywrócenia, zmiany Danaco Config, akcje drukarki, polecenia podpisane między serwerami (także odmowy), logowania i wydania. Lista na klockach `data-table` (wiersze), `detail-panel` (szczegóły wiersza w `?panel=`), `section` i `Resource` (wczytywanie, błąd, brak danych); filtry (serwer, rodzaj, wynik, osoba, zakres dat, szukany tekst), kolejność (czas, wynik, rodzaj, osoba) i stronicowanie liczy usługa, więc filtry są własnym formularzem (zgłoszenie wspólnego kontraktu filtra po stronie usługi); eksport CSV i odnośnikiem cofnięcia tam, gdzie czynność ma istniejący mechanizm cofania (kosz, historia repozytorium konfiguracji, historia zmian Danaco Config, wydania, drukarka, kopie, obszar serwera z czynnością odwrotną). Filtry, sortowanie, strona i otwarty wiersz są w adresie po „?” (`serwer`, `rodzaj`, `wynik`, `osoba`, `od`, `do`, `q`, `sortuj`, `kierunek`, `strona`, `na_stronie`, `panel`).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `activity-log` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną (budżet bajtów); `common/views.js` woła go przez `common/on-demand-package.js` według rejestru tras (`lazyPackage: "activity-log"`, `loader: "widokHistoriiCzynnosci"`). Arkusz stylów idzie z pakietem.
- Publiczny interfejs (eksporty): `widokHistoriiCzynnosci(t)` oraz stałe i funkcje modelu `activity-log-model.js`.
- Dane: `GET /api/activity-log` (usługa `activity_log.py`: dziennik akcji, audyt wydruków i historia konfiguracji drukarki, historia zmian gita `danaco-config`; drugi serwer przez odczyt `activity-log` polecenia `zarzadzanie-odczyt`). Nazwy czynności: `NAZWY_AKCJI` historii napraw (jedna lista nazw, pilnowana przez `test_nazwy_akcji`) i `CZYNNOSCI_AKCJE_ZDARZEN` modelu.
- Punkty styku: klasy z przedrostkiem `activity-log-` należą wyłącznie do tego komponentu. Strona niczego nie zmienia: cofnięcie to odnośnik do istniejącego mechanizmu, który ma własne okno potwierdzenia.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `activity-log.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `activity-log.js` | moduł ES komponentu: widok, filtry, tabela (`data-table`), panel wpisu (`detail-panel`), stronicowanie, pobranie danych i eksport CSV | administrator | tak |
| `activity-log-model.js` | czysta logika bez DOM (filtry w adresie, zapytanie do usługi, nazwy, odnośniki cofnięcia, wiersze CSV); testy w node | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
