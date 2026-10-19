# config-zmienne-danaco

## Cel
Podkarta „Zmienne Danaco” karty „Instrukcje i polityka”: zasady wydań Code CLI i rejestr zmiennych Danaco. Zakres: zasady wydań (`danaco-code-cli-config/code-cli/zasady-wydan.json`: `DANACO_CODE_CLI_STAGING_GRACE_MINUTES`, `DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST`, `DANACO_CODE_CLI_ROLLBACK_POINT`, `DANACO_CODE_CLI_VERSION_FREEZE`) i rejestr zmiennych `DANACO_CODE_CLI_*` i `DANACO_CODE_SESSIONS_*` (`danaco-code-cli-config/code-cli/danaco-code-cli-variables.json`), pogrupowane po polu `zakladka` (np. „Code CLI / Wersje”). - Każda zmienna: nazwa, program, typ, opis, skutek zmiany, wykonanie (pole `wykonanie`: program czyta wartość przy uruchomieniu, ponowne uruchomienie usługi albo `apply-variables`), wartość domyślna i pole wartości z przełącznikiem „domyślna” (`null` w rejestrze; w zasadach wydań — zapis wartości domyślnej). - Pole według typu: `przelacznik` — pole wyboru (true/false), `wartosci` — lista wyboru, `liczba` z `zakres` — pole liczbowe z min/max, `lista` — pozycje po przecinku. - Po zapisie i publikacji krok `zastosuj-zmienne-danaco` rusza sam na serwerach Danaco (pobranie zmiany i `danaco-code-cli apply-variables`); wynik każdego serwera pokazuje okno zapisu, błąd daje alarm, a dla serwera, na którym się nie udało, okno proponuje ponowienie (wysyłane przez serwer zapisu). - Usługa sprawdza typ względem wartości domyślnej, `zakres`, `wartosci` i kalendarz (`systemd-analyze calendar` dla zmiennych z `sprawdzenie`); nowych zmiennych nie zakłada.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-zasoby`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescZmiennychDanaco(raport)`
<!-- koniec -->
- Dane: `GET /api/danaco-config/zmienne-danaco` (także `zakladki` i `zastosowanie`: wynik `apply-variables` tego serwera i kroku panelu na serwerach),
  `POST /api/danaco-config/podglad-zasobu` (rodzaj `zmienne-danaco`, pole `zmienne`: nazwa → wartość albo `null`), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-zmienne-danaco-` należą wyłącznie do tego komponentu (lista „Ostatnie zastosowanie” ma własną klasę `config-zmienne-danaco-lista`);
  podgląd i zapis — `config-podglad-zasobu`, okno potwierdzenia — `okno-naprawy`, zapleczem jest `zasoby/zmienne_danaco.py` domeny `konfiguracja_code_cli`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-zmienne-danaco.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-zmienne-danaco.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
