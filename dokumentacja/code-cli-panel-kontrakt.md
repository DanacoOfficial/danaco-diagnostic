# Code CLI w zakładce Danaco Config — kontrakt między modułami

## Cel
Decyzja D-120: **każda** pozycja konfiguracji Code CLI (1178 pozycji: zmienne, klucze ustawień,
flagi, narzędzia, hooki, pola miejsca) jest ustawialna z zakładki Danaco Config dla każdego miejsca (projekt + konto).
Wartości startowe są w katalogu opcji. Nic poza katalogiem nie jest wpisane na stałe. Opis działania zakładki: [Danaco Config](danaco-config.md); dokument opisuje umowę między jej modułami (gałąź budowy nosiła nazwę `funkcja-silnik-panel`).
Nazewnictwo (decyzja D-123): w tekstach widocznych, kodzie i dokumentacji tej funkcji stoi „Code CLI” zamiast jednego z trzech słów zakazanych
(identyfikatory: `code-cli`, `code_cli`). Zostają wyłącznie nazwy cudze: pola pozycji katalogu (`domyslna_silnika`, `wersja_silnika`, wartość `decyzja`
`ustawia_silnik`), nazwa gałęzi i ścieżka dokumentu schematu w repozytorium głównym.

## Źródła (czytać przed pracą)
- Docelowy układ konfiguracji miejsca (8 plików i dziewiąty, opcjonalny `polityka.json`):
  `/danaco-server/danaco-projects/danaco-diagnostic/repositories/danaco-diagnostic/dokumentacja/danaco-code-cli-config/schemat-konfiguracji-miejsca.md`
  — `danaco-code-cli-config/danaco-<projekt>-config/<miejsce>/{miejsce,zmienne,ustawienia,flagi,narzedzia,hooki,skille,instrukcja}.json`.
  Składanie (`danaco-code-cli`) i przeniesienie miejsc do nowego układu należą do repozytorium konfiguracji; ten program nie zmienia
  `danaco-code-cli`, `profiles.py`, `profil_prosty.py` ani plików w `/…/danaco-config` poza zapisem miejsc przez własną drogę zapisu.
- Katalog Code CLI: `/danaco-server/danaco-config/danaco-code-cli-config/opcje/code-cli.json` (format 1; dawny zapas `opcje/silnik.json` nie jest już czytany). Pole najwyższego poziomu `grupy` (`{identyfikator grupy: polski tytuł}`) daje tytuły grup.
  Pozycja: `id` (`<rodzaj>:<nazwa>`), `rodzaj`, `nazwa`, `plik` (jeden z 8 plików albo `-`), `sciezka` (ścieżka z kropkami w tym pliku), `plik_polityki` i `sciezka_polityki` (ta sama pozycja w
  `polityka.json`: klucz ustawienia albo `env.<NAZWA>`; tylko ustawienia i zmienne),
  `wyliczana` (pole wyliczane przez składanie z innego pola — nie edytować tu, panel pokazuje je przy polu źródłowym),
  `zabronione` + `powod` (blokada), `zakazane_wartosci` (np. `{"wzorzec_json_klucz": "system"}` dla `CLAUDE_CODE_EXTRA_BODY`,
  `{"rowna": "0"}`), `edytowalna`, `grupa`, `decyzja`, `co_robi` / `polecam` / `dlaczego` (prosty język dla właściciela),
  `typ` (`logiczny|wybor|liczba|tekst|json`), `wartosci` (dla `wybor`), `min`/`max` (dla `liczba`), `domyslna_silnika`,
  `start` `{wlasciciel, aplikacje}` (wartość startowa; `null` = nie ustawiać), `zrodlo_startu`.
  Nazw pól katalogu nie zmieniamy (czyta je też walidator składania).
- Istniejące zaplecze i interfejs: README repozytorium, rozdział „Danaco Config (zaplecze zakładki)”; moduły `app/danaco_diagnostic/config_*.py`;
  komponenty `app/szablon/komponenty/{config-miejsce,config-edycja,zakladka-config,…}`; testy `app/testy/` (`dane_config.py`).

## Kontrakt między modułami
1. **Obraz miejsca w pamięci** (`domeny/konfiguracja_code_cli/miejsca/rejestr.py`): obok dotychczasowego `pola` (= `profile.json`) miejsce ma `pliki`:
   `{"profile.json": {...}, "zmienne.json": {...}, ..., "instrukcja.json": {...}}` — brak pliku = `{}`; `uklad`:
   `"nowy"` (katalog `danaco-<projekt>-config/<miejsce>/`) albo `"dawny"` (`danaco-<projekt>/<miejsce>/profile.json` + `tresc/`).
   Miejsca w układzie dawnym pokazują pozycje Code CLI tylko do odczytu z powodem „miejsce czeka na przeniesienie do nowego układu”.
2. **Adres pola Code CLI** w API i interfejsie: `code-cli:<id>` (np. `code-cli:zmienna:DISABLE_TELEMETRY`, `code-cli:narzedzie:TaskCreate`).
   Opis pola (z `domeny/konfiguracja_code_cli/miejsca/katalog.py`, klucz `code_cli` odpowiedzi katalogu opcji) niesie `plik`, `sciezka`, `typ`, `opcje`, `edytowalne`, `powod`, prosty opis,
   `start` dla rodzaju miejsca (`wlasciciel` dla projektu `wlasciciel`, inaczej `aplikacje`) i `wartosc` bieżącą odczytaną z `pliki`; grupy
   (`code_cli.grupy`) niosą `grupa`, `tytul`, `liczba`, `edytowalne`.
3. **Zapis wartości** (`config_zmiany.zastosuj_code_cli`): zmiany `{ "code-cli:<id>": wartosc }`; `null` = usuń klucz. Zasady plików:
   - `zmienne.json`: `ustaw.<NAZWA>` — wartość zawsze tekstem (`liczba`/`logiczny` zamieniane na tekst); `usun` bez zmian.
   - `ustawienia.json`: ścieżka z kropkami (np. `permissions.defaultMode`); `json` parsowany i sprawdzany (do 32 poziomów zagnieżdżenia).
   - `flagi.json`: `ustaw.<--flaga>` → `true` albo tekst.
   - `narzedzia.json` + `rodzaj: narzedzie`: `true` = nazwa na liście `wbudowane` (kolejność alfabetyczna), `false` = usunięta z listy.
   - `hooki.json`: `dodatkowe.<Zdarzenie>` = lista `{matcher, polecenie, limit_s}`; polecenie z `/usr/local/sbin/` albo z katalogu `danaco-server-config` repozytorium konfiguracji serwera.
   - Pozycje `zabronione`, `wyliczana` i z `edytowalna: false` są odrzucane (`cel-niedozwolony`) z powodem z katalogu, także przy próbie wpisania ich
     wartości przez pozycję obejmującą cały obiekt albo plik; `zakazane_wartosci` odrzucane z opisem. Każdy plik po zmianie zapisywany w układzie
     `json.dumps(…, ensure_ascii=False, indent=2)` + `\n`.
   - Różnica zmiany niesie `pole`, `etykieta`, `plik`, `sciezka`, `bylo` (wartość z plików miejsca przed zmianą) i `jest`; dla pozycji z poziomem
     polityki także `poziom_bylo`, `poziom_jest` (`miejsce`, `polityka`, `oba`) i `plik_bylo` (`plik` to plik po zmianie).
   - Poziom polityki: pozycja jest w pliku podstawowym (`miejsce`) albo w `polityka.json` (`polityka`), nigdy w obu. Wartość bieżąca to wartość z pliku
     podstawowego, a gdy jej tam nie ma — z polityki. Zmiana zostaje w pliku, w którym pozycja jest (domyślnie w podstawowym); `poziomy`
     (`{"code-cli:<id>": "miejsce" | "polityka"}`, osobne pole żądania podglądu) przenosi pozycję w jednej zmianie (bez nowej wartości — z bieżącą).
     Zablokowane pozycje i wartości zakazane są sprawdzane w obu plikach; pozycja bez odpowiednika w polityce na poziomie `polityka` to `cel-niedozwolony`.
4. **Zapis na dysk** (`domeny/konfiguracja_code_cli/miejsca/nakladka.py`, `domeny/konfiguracja_code_cli/miejsca/zapis.py`): istniejąca droga (podgląd → akcja z oknem → blokada → kandydat → `danaco-code-cli render <miejsce>`
   z próbą → zatwierdzenie git → publikacja) obejmuje wszystkie zmienione pliki katalogu miejsca w układzie nowym. Bez nowych dróg zapisu.
   Ryzyko podglądu jest średnie dla zmian w `ustawienia.json`, `hooki.json`, `narzedzia.json`, `flagi.json` i w polach bezpieczeństwa `profile.json`.
5. **Interfejs**: w ekranie miejsca sekcja „Code CLI”: grupy (`grupa`, tytuł z `tytul`), wyszukiwarka, filtr „zmienione / wszystkie”, przy pozycji trzy linie
   prostego opisu, kontrolka wg `typ`, wartość bieżąca, przycisk „Wartość startowa”, blokada z powodem dla zabronionych; pozycje
   `decyzja` `nie_dotyczy` i `ustawia_silnik` domyślnie ukryte (filtr je pokazuje). Zapis tą samą drogą co pozostałe pola (podgląd, okno).
   Standard interfejsu: własny komponent (`config-code-cli`), klasy z przedrostkiem komponentu, kolory i odstępy tylko ze zmiennych motywu, bez `!important`.

## Moduły i testy
| Zakres | Pliki | Testy |
|---|---|---|
| katalog i zmiany | `domeny/konfiguracja_code_cli/miejsca/katalog.py`, `domeny/konfiguracja_code_cli/miejsca/zmiany.py` | `app/testy/test_config_code_cli_katalog.py` |
| rejestr i zapis | `domeny/konfiguracja_code_cli/miejsca/rejestr.py`, `domeny/konfiguracja_code_cli/miejsca/nakladka.py`, `domeny/konfiguracja_code_cli/miejsca/zapis.py` (+ minimalnie trasy w `serwer.py`, jeśli trzeba) | `app/testy/test_config_code_cli_zapis.py`, dane w nowym układzie w `app/testy/dane_config.py` (tylko dopisanie funkcji) |
| interfejs | nowy komponent `app/szablon/komponenty/config-code-cli/` (+ jeden wpis montujący w `config-miejsce`) | scenariusz przeglądarkowy `app/testy/przegladarka/config-code-cli.cjs` |

Testy całego programu: `cd app && /usr/bin/python3 -m unittest discover -s testy -t .` (cały zestaw musi przejść).
