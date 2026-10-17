# config-zmienne-danaco

Podkarta „Zmienne Danaco” karty „Instrukcje i polityka”: zasady wydań (`danaco-code-cli-config/code-cli/zasady-wydan.json`: `DANACO_CODE_CLI_STAGING_GRACE_MINUTES`,
`DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST`, `DANACO_CODE_CLI_ROLLBACK_POINT`, `DANACO_CODE_CLI_VERSION_FREEZE`) i rejestr zmiennych `DANACO_CODE_CLI_*`
i `DANACO_CODE_SESSIONS_*` (`danaco-code-cli-config/code-cli/danaco-code-cli-variables.json`), pogrupowane po polu `zakladka` (np. „Code CLI / Wersje”).

- Każda zmienna: nazwa, program, typ, opis, skutek zmiany, wykonanie (pole `wykonanie`: program czyta wartość przy uruchomieniu, ponowne uruchomienie jednostki
  albo `apply-variables`), wartość domyślna i pole wartości z przełącznikiem „domyślna” (`null` w rejestrze; w zasadach wydań — zapis wartości domyślnej).
- Pole według typu: `przelacznik` — pole wyboru (true/false), `wartosci` — lista wyboru, `liczba` z `zakres` — pole liczbowe z min/max, `lista` — pozycje po przecinku.
- Dane: `GET /api/danaco-config/zmienne-danaco` (także `zakladki` i `zastosowanie`: wynik `apply-variables` tego serwera i kroku panelu na serwerach),
  `POST /api/danaco-config/podglad-zasobu` (rodzaj `zmienne-danaco`, pole `zmienne`: nazwa → wartość albo `null`), akcja `zapisz-zasob-konfiguracji`.
- Po zapisie i publikacji krok `zastosuj-zmienne-danaco` rusza sam na obu serwerach (pobranie zmiany i `danaco-code-cli apply-variables`); wynik każdego serwera
  pokazuje okno zapisu, błąd daje alarm, a dla serwera, na którym się nie udało, okno proponuje ponowienie (wysyłane przez serwer zapisu).
- Usługa sprawdza typ względem wartości domyślnej, `zakres`, `wartosci` i kalendarz (`systemd-analyze calendar` dla zmiennych z `sprawdzenie`); nowych zmiennych nie zakłada.
