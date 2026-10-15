# app

## Cel
Kod programu diagnostycznego: usługa zbierająca stan serwera (Python ze standardowej biblioteki, systemowy
`/usr/bin/python3`), szablon strony, szablony plików systemowych, testy i instalator wdrażający program na serwer.

## Kto korzysta
`danaco-diagnostic.service` (uruchamia pakiet `danaco_diagnostic` przez nakładkę `/usr/local/sbin/danaco-diagnostic`),
konto `admin` (instalacja, testy).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `danaco-diagnostic-release-job` | opakowanie zadania wydania z panelu (F-B4): blokada `flock`, stan zadania w `releases/rollback/zadania/<id>.json` i dziennik; uruchamia je panel przez `systemd-run --uid=admin` | admin | tak |
| `danaco-diagnostic-wydanie` | wydania: wersja przyrostowa, staging z testem od początku do końca (z `--bez-testow` tylko lekka kontrola), produkcja, kontrola produkcji z powrotem do poprzedniej wersji i alarmem przy błędzie, cofnięcie (`wydaj`, `cofnij`, `lista`) | admin | tak |
| `danaco-diagnostic-zainstaluj` | instalator: wdrożenie programu, ustawienia, klucz serwerów, jednostka, nakładka, reguła zapory, wdrożenie zdalne, sprawdzenie, odinstalowanie | admin | tak |
| `asystent/` | domyślna instrukcja systemowa asystenta AI (konfigurację Code CLI daje miejsce `danaco-official/asystent` w `danaco-config`) — opis w `asystent/README.md` | admin | tak |
| `danaco_diagnostic/` | pakiet Pythona usługi (zbieranie stanu, API, akcje, generator strony) | admin | tak |
| `szablon/` | interfejs z komponentów: `index.html` jako punkt montowania, `komponenty/`, `wspolne/`, `style/`, zasoby, pliki aplikacji oraz pakiety edytora kodu (`szablon/edytor`) i terminala (`szablon/terminal`) — opis w `szablon/README.md` | admin | tak |
| `pomiar/` | skrypt `o.js` pomiaru czasu na stronie witryn firmy (serwowany przez Caddy pod `/_o.js`) — opis w `pomiar/README.md` | admin | tak |
| `systemd/` | szablony jednostki i nakładki | admin | tak |
| `testy/` | testy automatyczne (`cd app && /usr/bin/python3 -m unittest discover -s testy -t .`) | admin | tak |
| `WERSJA` | skrót wersji programu (tylko w katalogu wyjścia, nie w repozytorium) | instalator | nie (powstaje przy wdrożeniu) |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Pamięć podręczna Pythona nie powstaje (`python3 -s`, `PYTHONDONTWRITEBYTECODE=1`
w jednostce i nakładce); stan bieżący usługi leży w `/run/danaco-diagnostic/` i znika przy restarcie serwera.
