<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Zmiana nazw, etap E1 (danaco-diagnostic): plik postępu

Gałąź `nazwy-code-cli-config` (od `main` `bbc040f`). Plan: `/danaco-server/danaco-projects/danaco-diagnostic/docs/plan-zmiany-nazw.md`. Następca zaczyna od tego pliku.

## Kroki (commity)

| Krok | Zakres | Stan |
|---|---|---|
| 1 | Zatwierdzenie 100 zmian koordynatora: `konfiguracja-silnika-cli/` -> `danaco-code-cli-config/`, indeks i zmienne konfiguracji, generator katalogu | wykonany |
| 2 | Archiwum paczki C i plik konfiguracji profilu LEX (metafory w nazwach) | wykonany |
| 3 | Luki 1–2 panelu Danaco Config: wpisy terytorium (ścieżki, adresy) i listy wyboru skilli oraz poleceń | wykonany (testy jednostkowe; dowód w przeglądarce w kroku końcowym) |
| 4 | Nazwy i teksty w kodzie, testach, README i danych programu (`app/`, `data/`, `diagnostic-config/`, `README.md`) | wykonany |

## Mapa nazw (stara -> nowa)

### Pliki i katalogi (kroki 1–2)

| Stara | Nowa | Funkcja |
|---|---|---|
| `dokumentacja/konfiguracja-silnika-cli/` | `dokumentacja/danaco-code-cli-config/` | dokumentacja konfiguracji Code CLI |
| `diagnostic-config/wykaz-konfiguracji-silnika-cli.json` | `diagnostic-config/code-cli-config-index.json` | indeks konfiguracji Code CLI |
| `diagnostic-config/zmienne-silnika-cli.json` | `diagnostic-config/code-cli-config-variables.json` | zmienne konfiguracji Code CLI |
| `zrodla/buduj-katalog-silnika.py` | `zrodla/buduj-katalog-code-cli.py` | generator katalogu Code CLI |
| `audyt-2026-10-11/okno-c-archiwum/` | `audyt-2026-10-11/batch-c-archive/` | archiwum zmian jednej paczki audytu (plan E1) |
| `batch-c-archive/k03-lex-silnik-miejsce.conf` | `batch-c-archive/k03-lex-engine-profile.conf` | drop-in profilu silnika wyszukiwania LEX |

### Kod programu (krok 4)

| Stara | Nowa | Funkcja |
|---|---|---|
| `poza_piaskownica.py`, `POLECENIE_POZA_PIASKOWNICA`, `POZA_PIASKOWNICA`, `URUCHOM_POZA_PIASKOWNICA`, `uruchom_poza_piaskownica`, `wykonaj_w_piaskownicy` | `poza_sandbox.py`, `POLECENIE_POZA_SANDBOX`, `POZA_SANDBOX`, `URUCHOM_POZA_SANDBOX`, `uruchom_poza_sandbox`, `wykonaj_poza_sandboxem` | polecenia `systemd-run` poza sandboxem jednostki usługi (`ProtectSystem=full`) |
| `MAKS_WIEK_PROBKI_DLA_STRAZNIKA_S`, `PRZERWA_STRAZNIKA_S`, „strażnik systemd” | `MAKS_WIEK_PROBKI_DLA_WATCHDOGA_S`, `PRZERWA_WATCHDOGA_S`, „watchdog systemd” | `WatchdogSec` usługi (sd_notify) |
| „strażnik aplikacji”, `rada_strazy`, `wynik_strazy` (testy) | „monitor aplikacji”, `rada_monitora`, `wynik_monitora` | proces aplikacji zapisujący wyniki kontroli do `data/kontrole/` |
| `ZAPAS_STRAZNIKA_S` (`maszyny.py`) | `ZAPAS_AUTOMATYCZNEGO_ZAMYKANIA_S` | zapas czasu przed uznaniem, że automatyczne zamykanie sesji VM nie zadziałało |
| `STRAZNIK_INTERFEJSU`, „strażnik interfejsu” (`app/danaco-diagnostic-wydanie`) | `WALIDATOR_INTERFEJSU`, „walidator interfejsu” (program `danaco-interface-validator`, a gdy go brak, dotychczasowy `danaco-straznik-interfejsu`) | sprawdzenie zgodności interfejsu ze standardem przed wydaniem |
| `PRZEDSIONEK`, `przedsionek()`, `uruchom_przedsionek`, „przedsionek” w tekstach i testach | `STAGING`, `staging()`, `uruchom_staging`, „staging” | środowisko kontroli wersji przed produkcją |
| „punkt przywracania” (wydanie) | „rollback” | poprzednia wersja produkcji, powrót jednym poleceniem |
| „punkt przywracania” (Veeam), „Punkty przywracania” (UI) | „restore point”, „Restore points” | standardowy termin Veeam; w zdaniach także „wersja kopii (restore point)” |
| `silnik` w odpowiedzi `POST /api/asystent/rozpoznaj` i w `asystent_mowa` | `engine` | nazwa engine rozpoznawania mowy (`google`, `lokalnie`) |
| „silnik” w komentarzu o przeglądarce | „engine renderowania” | rendering engine |
| „wtyczki” (zgodność, UI), opis `danaco-wtyczki-*` | „pluginy” | pluginy Claude Code |
| „piaskownica” (element zgodności, UI) | „sandbox” | sandbox bwrap / jednostki |
| „straż pakietów”, `WZOR_ODMOWY_STRAZY` | „package-guard”, `WZOR_ODMOWY_PACKAGE_GUARD` | hook apt i dpkg (P-20: guard) |
| „straże” (hooki chronione) | „guardy” | hooki odrzucające polecenia (P-20: guard) |
| `atrapa*`, `Atrapa*`, `zapisz_atrape*`, `kontekst_atrapy` (testy), `atrapa_stalwart.py` | `mock*`, `Mock*`, `zapisz_mock*`, `kontekst_mocka`, `mock_stalwart.py` | podstawiony obiekt w teście |
| `MostDoDrugiegoSerwera` (test), klucz kontroli `most`, „Most analiz” (dane testowe), nazwa kontroli „most analiz” (z dawnym dopiskiem) w `ustawienia-danaco-server.json` | `ProxyDoDrugiegoSerwera`, `proxy`, „Proxy analiz” | przekazywanie wywołań do drugiego serwera; kontrola proxy analizy |
| `test_wydanie_straznik.py` | `test_wydanie_walidator.py` | testy walidatora interfejsu w narzędziu wydań |
| `test_przedsionka` (odpowiedź panelu), `przedsionek` (wersje w raporcie), `wynikTestuPrzedsionka`, `testPrzedsionka` | `test_staging`, `staging`, `wynikTestuStaging`, `testStaging` | wynik testu i wersja staging w zakładce „Wersje Code CLI” |
| etykieta pola `wersja` „przedsionek” | „staging” (wartość zapisana w pliku miejsca: dotychczasowa, patrz wyjątki) | przypięcie wersji Code CLI |

Nowy moduł `app/danaco_diagnostic/etapy_code_cli.py` zbiera zgodność nazw etapów w danych `danaco-code-cli`: czyta nazwy nowe i dotychczasowe (`staging`/`przedsionek`, `production`/`produkcja`, `bin/claude-<etap>`), plik stanu `autoupdate-state.json` albo `stan-automatu.json` i klucz katalogu `cli_version` albo `wersja_silnika`; zapisuje w polu `wersja` miejsca nazwę, którą składanie przyjmuje dziś.

## Rozstrzygnięcia

- Luka 2: pozycja `skille` zniknęła z `POLA_NIEEDYTOWALNE` (dotyczyła tylko dawnego układu miejsca, w którym skille pochodzą z profilu rodzaju); skille i polecenia są listami wyboru w sekcji Code CLI (pozycje `pole_profilu:skille` i `pole_profilu:polecenia` pliku `skille.json`); w dawnym układzie pozostają tylko do odczytu z powodem układu.
- Luka 1: sieć (`terytorium.siec`) to adresy IP, sieci CIDR i nazwy `localhost`, `link-local`, `multicast` (reguły walidatora składania), nie ścieżki; reszta pól (zapis, odczyt, ukryte) wymaga ścieżki bezwzględnej bez `..`, bez `//`, `/./`, końcowego `/` i spacji, bez powtórzeń; zakres `serwer` odrzuca niepuste wpisy.
- „automat” (aktualizacja Code CLI), „orkiestracja”, „nakładka” (moduł `config_nakladka.py`) w tekście ciągłym zostają: nie należą do listy zakazanych określeń właściciela, a zmiana nazw modułów i jednostek leży w etapach E9 (Code CLI) i E3.
- Nazwy mające zmienić etapy późniejsze (jednostki, hooki, skrypty, magazyn Code CLI) program czyta w dotychczasowym brzmieniu; tam, gdzie plan podaje nową nazwę (`staging`, `production`, `autoupdate-state.json`, `cli_version`, `danaco-interface-validator`), czyta też nową.

## Wyjątki (zostają z uzasadnieniem)

| Co | Dlaczego |
|---|---|
| nazwy jednostek, kont i katalogów innych projektów (`danaco-lex-silnik`, `ekancelaria-silnik`, `ekancelaria-most*`, `danaco-nexus-*-przedsionek`, `danaco-wtyczki-synchronizacja`, `claude-przedsionek`) | rzeczywiste nazwy działające na serwerach; przemianowują je późniejsze etapy planu (E2 do E12); po ich wdrożeniu opisy w tym programie wymagają ponownej poprawki |
| nazwa gałęzi `funkcja-silnik-panel` w dokumentach historycznych | nazwa gałęzi git, która istniała |
| klucze danych katalogu `options/code-cli.json`: `ustawia_silnik` (wartość `decyzja`), `domyslna_silnika`, `wersja_silnika` (czytane obok `cli_version`) oraz `rodzaj: silnik` wyjątków w `profile.json` | żywe dane w `danaco-config`; zmienia je etap konfiguracji Code CLI (E9); panel czyta dotychczasowe brzmienie (fikstury testów tak samo) |
| wartość `przedsionek` pola `wersja` miejsca, nazwa programu `bin/claude-przedsionek`, klucze `przedsionek` stanu automatu, podpolecenie `danaco-code-cli testuj przedsionek` | żywe dane i interfejs `danaco-code-cli`; panel czyta obie nazwy (moduł `etapy_code_cli.py`), a zapisuje dotychczasową do czasu zmiany składania (E9) |
| `przedsionek` jako przyrostek nazw jednostek i hostów (`ETAPY_TESTOWE_DOMYSLNE`, `PRZYROSTKI_STAGING`, opisy jednostek `*-przedsionek`, nazwy w fiksturach testów) | rzeczywiste nazwy jednostek `danaco-nexus-*-przedsionek`; zmieniają je etapy jednostek (E11); program rozpoznaje już `*-staging` |
| `danaco-straz-pakietow`, `danaco-straze-hook`, `danaco-straznik-interfejsu`, `hooki-i-straze` (obszar testów konfiguracji), `*straznik*` w `krytyczne.py`, `danaco-poczta-straznik`, `ekancelaria-alarm-*` | nazwy programów, hooków, obszarów testów i jednostek na serwerach; zmieniają je etapy hooków, jednostek i skryptów; po zmianie opisy i wzorce wymagają dopisania nowych nazw |
| adres `/silnik/stan` (monitoring), prefiks `/silnik/` w `odwiedziny_zbieranie.py` | publiczne adresy URL (P-17) |
| `silnik.json` w teście `test_dawny_plik_zapasowy_nie_jest_czytany` | nazwa dawnego pliku, którego nieczytanie sprawdza test |
| `okno` (okno dialogowe interfejsu, okno restartów) | zwykłe użycie dosłowne, nie metafora |

## Testy

- Krok 3: `test_config_katalog_zmiany`, `test_config_code_cli_katalog`, `test_modele_js` (węzeł) — po poprawce dwóch oczekiwań testowych zielone (78 testów modułów konfiguracji, test węzła przeszedł w pierwszym przebiegu).
- Krok 4: pełny przebieg jednostkowy `python3 -m testy.rownolegle jednostkowe`: 3716 testów w 598 grupach; 4 grupy nieudane: trzy z `test_uprawnienia*` (`os.setxattr` zwraca EINVAL w katalogu testowym, ten sam błąd na `main` `bbc040f`, środowiskowe) i `test_config_raport.TestSekcjiStanuIAlarmow` (fikstura z datą 10.10.2026 starzała się względem zegara usługi; poprawiona, moduł zielony).
- Testy przeglądarkowe nie były uruchamiane w tym kroku (tylko na danaco-nexus, patrz „Dowody”).

## Dowody luk 1–2

Katalog `/danaco-server/danaco-projects/danaco-diagnostic/docs/rename-evidence/execution-evidence/`: `config-panel-scenario-results.txt` (22 z 22 sprawdzeń), `config-copy-write-evidence.txt` (zapis tylko do kopii repozytorium konfiguracji w `$TMPDIR`, bez dotknięcia prawdziwego `danaco-config`), 12 zrzutów `screenshots/config-panel-*.png`, skrypty instancji próbnej. Instancja próbna (port 9440–9449, jednostka `danaco-diagnostic-execution-test-*`) i jednostki zostały zatrzymane i usunięte; w `/run/danaco-diagnostic-execution-test` zostały puste katalogi (kasowanie `rmdir` zablokowane przez straż).

## Rozmiar strony

2 255 282 B (budżet 2 300 000 B).

## Dostosowanie do zakresów W-* (stan z `docs/zmiana-nazw/W-*.md` przy zamykaniu E1)

- W-B: czasomierz czyszczenia kosza (`danaco-kosz-czysc.timer`, skrypt `danaco-kosz-czysc`) czytany pod nową nazwą `danaco-trash-cleanup` i dotychczasową (`kosz.py`, `kosz_wpisy.py`; test w `test_kosz.py`, 78 testów zielonych).
- Nie dostosowane, bo zakres jeszcze niewykonany albo nowa nazwa nie jest znana: tag dziennika `danaco-config-zgodnosc` (nowa `danaco-config-drift-check`), tag `danaco-srodowiska-kontrola` (nowy `danaco-vm-check`, W-D), wzorce `danaco-poczta*` i `*-przedsionek` (W-I), klucze kontroli szybkiej e-kancelarii `most`, `most-przepisy`, `silnik` (W-H, kontrakt zmieniany razem z diagnostic), dane próbne `stan_probny.py`. Do E13 (odczyt starych i nowych nazw w jednym kroku po wykonaniu tych zakresów).

## Dokumentacja odświeżona

`dokumentacja/rozbudowa.md` (sekcja „Następny krok”: stan 13.10.2026, produkcja `bbc040f`), `README.md` repozytorium (gałąź `funkcja-silnik-panel` wydana), `/danaco-server/danaco-projects/danaco-diagnostic/README.md` (ścieżka instalacji `/<serwer>/danaco-services/danaco-diagnostic`, staging).

## Pozostałe trafienia (`rg -n -i 'silnik|most[^a-z]|przedsion|piaskown|straz|strażni|punkt[a-z]* przywrac|atrap' --glob '!releases'`)

Po pracy 1119 trafień w 117 plikach (w `app/` 94 w 37 plikach, wszystkie z wyjątków powyżej: klucze danych, jednostki innych projektów, adresy `/silnik/`, `okno`, dosłowne `most` w sensie przyimka lub nazwy wyjątków). Poza `app/` głównie dokumenty:

- `dokumentacja/danaco-code-cli-config/audyt-2026-10-11/**` (384), `przekazanie-sesji-*.md`, `plan-audytu-naprawy-i-zakonczenia.md`, `docs/audyt/e4.md`, `e5.md`: historyczne zapisy audytu z 11.10 i etapów napraw; zawierają cytaty właściciela i opisy zdarzeń z nazwami wtedy obowiązującymi, więc ich przeredagowanie fałszowałoby zapis (cytat „Nie używać … silnik”, nazwy gałęzi, jednostek, plików). Zostają jako dokumenty historyczne.
- `diagnostic-config/code-cli-config-index.json` (klucze `ustawia_silnik`, `wersja_silnika`, `tryby_silnika`, wartość `przedsionek`, nazwa `ekancelaria-silnik`, `piaskownica-i-izolacja`, `wtyczki_aplikacji` oraz cytaty ścieżek `piaskownica.py` innego projektu) i `code-cli-config-variables.json` (73; nie przeredagowany): klucze danych czytane przez program lub nazwy cudzych plików; proza w indeksie poprawiona.
- `dokumentacja/danaco-code-cli-config/zrodla/**` (210): skrypty `buduj-*.py` generujące katalog z kluczami danych (`ustawia_silnik`, `wersja_silnika`), pliki `stan-danaco-*.json` z danych źródłowych oraz tabele `zalecenia` i `paczki`, w których część prozy czeka na poprawę.
- `dokumentacja/rozbudowa.md` (66): datowane wpisy historyczne (nazwy gałęzi, modułów i słowa wtedy używane).

## Czego nie zrobiono

Pozostała proza w `diagnostic-config/code-cli-config-variables.json`, `dokumentacja/danaco-code-cli-config/zrodla/**` (część) i dokumentach niehistorycznych w `dokumentacja/` nie została poprawiona: w trakcie pracy właściciel włączył blokadę pracy masowej (`/agent-edit-off`), która zabrania zamian seryjnych poza Edit plik po pliku, a odmowa jest granicą. Skrypt zamian (`$TMPDIR/nazwy.sed`) jest gotowy dla następnego wykonawcy po zdjęciu blokady. Jeden przebieg testów na commit; testy przeglądarkowe nie zostały powtórzone po poprawkach dokumentacji (zmiany tylko w dokumentach i w `kosz*.py`).

## Proza i testy przeglądarkowe po kroku 4 (13.10, sesja d16dcb7a)

Proza poprawiona plik po pliku (każde trafienie oceniane według funkcji; praca masowa była już dozwolona):

| Plik | Zmiana |
|---|---|
| `diagnostic-config/code-cli-config-variables.json` | opis etapu wersji: „produkcja albo staging; w danych miejsca staging ma dotychczasową wartość „przedsionek”” |
| `diagnostic-config/code-cli-config-index.json`, `zrodla/zalecenia/zmienne-spoza-indeksu.tsv` | „most(u) Remote Control” → „kanał(u) Remote Control” (zmienne `CLAUDE_*BRIDGE*`, 6 opisów); „gniazdo mostu MCP i (dawna nazwa vm-broker)” → „gniazdo serwera MCP i vm-broker” |
| `diagnostic-config/code-cli-config-index.json`, `zrodla/zalecenia/zmienne-narzedzia-agenci-sesje.tsv` | „mosty lex” → „serwery MCP i proxy LEX” |
| `zrodla/buduj-katalog-code-cli.py` | 5 opisów zmiennych Danaco: „straż/straże” → „guard/guardy” (P-20) |
| `zrodla/buduj-wykaz.py` | `PREFIKS_SILNIKA` → `PREFIKS_CODE_CLI`, zmienna `silnika` → `zmienna_code_cli` |
| `zrodla/zasady-zalecen.md`, `schemat-konfiguracji-miejsca.md`, `schemat-drzewa-konfiguracji.md`, `podzial-pracy.md` | „straże” → „guardy”, „wtyczka miejsca” → „plugin miejsca”, „atrapa API” → „mock API” |

Wzorzec kontrolny poprzedniego kroku (`\bmost[^a-z]`) pomijał odmiany („mostu”, „mosty”); dodano je do wyszukiwania: `\bmost(u|em|ów|y|ach|ami|om|ie|a)\b`.

Zostają (wyjątki z tego pliku): klucze danych (`ustawia_silnik`, `wersja_silnika`, `tryby_silnika`, wartość `przedsionek`, kategorie `piaskownica-i-izolacja`, `wtyczki-i-marketplace`, `skille-wtyczki-i-polecenia`, `wtyczki_*`), nazwy katalogów `…/wtyczka` w migawkach stanu i paczkach, nazwy plików `opcje/silnik.json`, `wybor-zmiennych-silnika-cli.html`/`.json` oraz klucz `localStorage` strony wyboru (zmiana skasowałaby zapisane wybory właściciela), angielskie „most” (= większość) w opisach dostawcy, wzorzec `skrypty strażników` w regułach zamian generatora.

Do przegenerowania w etapie E9 (repozytorium `danaco-config`, nie w tym etapie): `danaco-code-cli-config/options/code-cli.json` zawiera stare brzmienie 5 opisów z `buduj-katalog-code-cli.py` („straż serwera…”).

Testy przeglądarkowe (brakujący krok E1): po krokach 1–4 nie były uruchamiane, a wersja `ef6f75d` trafiła na produkcję bez nich; 7 grup / 14 sprawdzeń nie przechodziło. Wszystkie były nieaktualne wobec zamierzonego, zatwierdzonego kodu (dowody: `96f756c` „Do rana”, `a2d9fdc` i `e1fd858` usuwanie działającego kontenera z oknem „Zatrzymać i usunąć…”, `f57bc52` 7. zakładka „Instrukcje i polityka”, `config_katalog.MODELE` 4 modele, brzmienie poziomów „ustawienia miejsca”/„zasada nadrzędna miejsca”, 4. flaga w grupie „Flagi cli”, potwierdzenie usunięcia rozmowy opisujące skutek). Poprawione tylko testy (`app/testy/przegladarka/*.cjs`), bez zmian kodu; sprawdzenia bezpieczeństwa zaostrzone (dokładne listy przycisków; pole wolnego tekstu liczone bez pól „dodaj wpis”; fokus na „Anuluj” i brak usunięcia przed potwierdzeniem zachowane).
