# app

## Cel
Kod programu diagnostycznego: usługa zbierająca stan serwera (Python ze standardowej biblioteki, systemowy `/usr/bin/python3`), szablon strony,
szablony plików systemowych, testy i instalator wdrażający program na serwer.

## Kto korzysta
`danaco-diagnostic.service` (uruchamia pakiet `danaco_diagnostic` przez nakładkę `/usr/local/sbin/danaco-diagnostic`) oraz konto właściciela
`danaco-official` (instalacja, wydania, testy).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `danaco-diagnostic-release-job` | opakowanie zadania wydania ze strony: blokada `flock`, stan zadania (etap i procent postępu) w `releases/rollback/zadania/<id>.json` i dziennik; uruchamia je usługa przez `systemd-run --uid=danaco-official` | administrator | tak |
| `danaco-diagnostic-wydanie` | wydania: lint `ruff check app`, walidator interfejsu, testy, wersja przyrostowa, staging z testem od początku do końca (z `--bez-testow` tylko lekka kontrola), produkcja, kontrola produkcji z powrotem do poprzedniej wersji i alarmem przy błędzie, cofnięcie (`wydaj`, `cofnij`, `lista`) | administrator | tak |
| `danaco-diagnostic-zainstaluj` | instalator: wdrożenie programu, ustawienia, klucz serwerów, jednostka, nakładka, reguła zapory, wdrożenie zdalne, sprawdzenie, odinstalowanie; w trybie próbnym `--korzen` układ serwera liczy pod katalogiem próbnym (nie działa pod `sudo`) | administrator | tak |
| `asystent/` | domyślna instrukcja systemowa asystenta AI (konfigurację Code CLI daje miejsce `danaco-official/asystent` w `danaco-config`) — opis w `asystent/README.md` | administrator | tak |
| `danaco_diagnostic/` | pakiet Pythona usługi: podpakiety warstw (`rdzen/`, `ustawienia/`, `wspolne/`, `interfejs/`, `zbieracze/`, `domeny/`, `akcje/`, `http/`, `usluga/`, `polecenia/`) i aliasy zgodności dawnych nazw modułów w korzeniu (opis w `danaco_diagnostic/README.md`, warstwy i zasady: [Architektura](../dokumentacja/architektura.md)) | administrator | tak |
| `szablon/` | interfejs z komponentów: `index.html` jako punkt montowania, `komponenty/`, `wspolne/`, `style/`, zasoby, pliki aplikacji oraz pakiety edytora kodu (`szablon/edytor`) i terminala (`szablon/terminal`) — opis w `szablon/README.md` | administrator | tak |
| `pomiar/` | skrypt `o.js` pomiaru czasu na stronie witryn firmy (serwowany przez Caddy pod `/_o.js`) — opis w `pomiar/README.md` | administrator | tak |
| `systemd/` | szablony jednostek (usługa, agregacja kosztów) i nakładki | administrator | tak |
| `testy/` | testy automatyczne (`cd app && /usr/bin/python3 -m unittest discover -s testy -t .`; układ katalogów w `testy/README.md`) | administrator | tak |
| `../pyproject.toml` | metadane projektu i reguły lintera ruff (korzeń repozytorium, poza `app/`; instalator go nie kopiuje) | administrator | tak |
| `WERSJA` | skrót wersji programu (tylko w katalogu wyjścia, nie w repozytorium) | instalator | nie (powstaje przy wdrożeniu) |

## Dokumentacja
Opis działania programu, kontrakt API, akcje, ustawienia i rejestr decyzji są w [dokumentacji](../dokumentacja/README.md). Przy pracy nad kodem z tego katalogu przydają się: [Architektura](../dokumentacja/architektura.md)
(warstwy, zasady, „jak dodać domenę, trasę, akcję, komponent”), [Kontrakt API](../dokumentacja/kontrakt-api.md), [Instalacja i wydania](../dokumentacja/instalacja-i-wydania.md)
i [Decyzje właściciela](../dokumentacja/decyzje-wlasciciela.md). Instalator kopiuje na serwer `app/` i `README.md`, a katalogu `dokumentacja/` nie.

## Plik ustawień
Żywe ustawienia serwera to `ustawienia.json` w katalogu sekretów `/etc/danaco/secrets/danaco-diagnostic/` (na serwerze bez tego katalogu —
w `/etc/danaco/danaco-diagnostic/`). Instalator tworzy `ustawienia.json`, a starszą nazwę `settings.json` program, instalator i narzędzie wydań
nadal czytają w obu katalogach (pierwszeństwo ma `ustawienia.json`; jedna reguła: `ustawienia.sciezka_ustawien()`). Wartości startowe
poszczególnych serwerów leżą w `diagnostic-config/` (opis w `diagnostic-config/README.md`).

## Zależności opcjonalne
Program działa wyłącznie na bibliotece standardowej Pythona. Dwa pakiety systemowe są opcjonalne i importowane leniwie — usługa wstaje bez
nich, a funkcje, które ich potrzebują, zgłaszają czytelny brak:
- `python3-cryptography` — klucze dostępu (WebAuthn), powiadomienia push, Search Console i Danaco Too;
- `python3-yaml` — kontrola składni plików YAML przed zapisem (bez niego plik zapisuje się bez kontroli).

Instalator sprawdza oba pakiety i przy braku wypisuje ostrzeżenie (nie błąd).

## Sprzątanie
Nic nie jest czyszczone automatycznie. Pamięć podręczna Pythona nie powstaje (`python3 -s`, `PYTHONDONTWRITEBYTECODE=1` w jednostce i nakładce);
stan bieżący usługi leży w `/run/danaco-diagnostic/` i znika przy restarcie serwera.
