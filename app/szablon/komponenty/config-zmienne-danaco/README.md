# config-zmienne-danaco

Podkarta „Zmienne Danaco” karty „Instrukcje i polityka”: rejestr zmiennych `DANACO_CODE_CLI_*` i `DANACO_CODE_SESSIONS_*`
(`danaco-code-cli-config/code-cli/danaco-code-cli-variables.json`) oraz zamrożenie wersji `DANACO_CODE_CLI_VERSION_FREEZE` (`zasady-wydan.json`).

- Każda zmienna: nazwa, program, typ, opis, skutek zmiany, wartość domyślna i pole wartości z przełącznikiem „domyślna” (`null` w rejestrze).
- Dane: `GET /api/danaco-config/zmienne-danaco`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `zmienne-danaco`, pole `zmienne`: nazwa → wartość albo `null`),
  akcje `zapisz-zasob-konfiguracji` i `zastosuj-zmienne-danaco` (na każdym serwerze: pobranie zmiany i ponowne uruchomienie pośrednika kont modelu, gdy rejestr jest nowszy niż jego proces).
- Usługa sprawdza typ względem wartości domyślnej (`liczba`, `tekst`, `lista`, numer wersji) i nie zakłada nowych zmiennych.
