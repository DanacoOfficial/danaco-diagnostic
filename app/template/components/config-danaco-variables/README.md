<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# config-zmienne-danaco

Podkarta „Zmienne Danaco” karty „Instrukcje i polityka”: zasady wydań (`danaco-code-cli-config/code-cli/release-rules.json`: `DANACO_CODE_CLI_STAGING_GRACE_MINUTES`,
`DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST`, `DANACO_CODE_CLI_ROLLBACK_POINT`, `DANACO_CODE_CLI_VERSION_FREEZE`) i rejestr zmiennych `DANACO_CODE_CLI_*`
i `DANACO_CODE_SESSIONS_*` (`danaco-code-cli-config/code-cli/danaco-code-cli-variables.json`), pogrupowane po polu `tab` rejestru (w odpowiedzi API `zakladka`; np. „Code CLI / Wersje”).

Schemat plików jest angielski (od 27.10.2026): korzeń rejestru `description`, `format`, `variables`; wpis zmiennej `value`, `default`, `type`, `program`, `description`,
`effect`, `execution`, `tab`, `range`, `allowed_values`, `validation`; opisy zasad wydań w `variable_descriptions` pliku `release-rules.json`. Odpowiedź API panelu zachowuje
dotychczasowe pola (`nazwa`, `typ`, `opis`, `skutek`, `domyslna`, `wartosc`, `wykonanie`, `zakladka`, `zakres`, `wartosci`, `sprawdzenie`), więc komponent nie zmienia się:
mapowanie robi usługa (`config_danaco_variables.py`).

- Każda zmienna: nazwa, program, typ, opis, skutek zmiany, wykonanie (pole `execution` rejestru: program czyta wartość przy uruchomieniu, ponowne uruchomienie jednostki
  albo `apply-variables`), wartość domyślna i pole wartości z przełącznikiem „domyślna” (`null` w rejestrze; w zasadach wydań — zapis wartości domyślnej).
- Pole według typu: `przelacznik` — pole wyboru (true/false), `allowed_values` — lista wyboru, `liczba` z `range` — pole liczbowe z min/max, `lista` — pozycje po przecinku.
- Dane: `GET /api/danaco-config/zmienne-danaco` (także `zakladki` i `zastosowanie`: wynik `apply-variables` tego serwera i kroku panelu na serwerach),
  `POST /api/danaco-config/podglad-zasobu` (rodzaj `zmienne-danaco`, pole `zmienne`: nazwa → wartość albo `null`), akcja `zapisz-zasob-konfiguracji`.
- Po zapisie i publikacji krok `zastosuj-zmienne-danaco` rusza sam na obu serwerach (pobranie zmiany i `danaco-code-cli apply-variables`); wynik każdego serwera
  pokazuje okno zapisu, błąd daje alarm, a dla serwera, na którym się nie udało, okno proponuje ponowienie (wysyłane przez serwer zapisu).
- Usługa sprawdza typ względem wartości domyślnej, `range`, `allowed_values` i kalendarz (`systemd-analyze calendar` dla zmiennych z `validation`); nowych zmiennych nie zakłada.
