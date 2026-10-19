# Instalacja i aktualizacja
Wydanie na produkcję idzie zawsze przez `app/danaco-diagnostic-wydanie wydaj` (konto danaco-official, dawne admin, czyste repozytorium):
testy → wersja przyrostowa w `/danaco-server/danaco-projects/danaco-diagnostic/releases/<commit>` → staging
(`environments/staging/`: próbna usługa i test od początku do końca, `app/testy/e2e/`; testy i staging idą przez SSH na danaco-nexus, gdzie jest
Chromium) → instalacja na danaco-server
i niewyłączonych serwerach → kontrola produkcji → wpis w `releases/rollback/wydania.json`. Kontrola produkcji sprawdza na każdym serwerze, że usługa odpowiada
na `/api/zdrowie` w nowej wersji i że strona daje 200; gdy instalator albo kontrola zgłosi błąd, produkcja od razu wraca do poprzedniej wersji (punkt
przywracania, poprzednia produkcja zostaje do następnej zmiany), w rejestrze powstaje wpis `test: kontrola produkcji nieudana`, a na stronie diagnostyki
każdego serwera pojawia się alarm krytyczny z e-mailem i powiadomieniem push (plik monitora aplikacji `data/kontrole/wydanie.json`, zdejmowany
przy następnym udanym wydaniu albo cofnięciu). `wydaj --bez-testow` (decyzja właściciela: jeden przebieg testów robi się osobno, przed commitem wydawanym na
produkcję) pomija testy jednostkowe, przeglądarkowe i scenariusze staging; zostają walidator interfejsu, lekka kontrola staging (próbna usługa
z kodu wersji wstaje, `/api/zdrowie` odpowiada, strona daje 200; `testy/e2e/uruchom.sh` z `DANACO_E2E_LEKKI=1`), instalacja, kontrola produkcji i powrót z alarmem.
Powrót do poprzedniej wersji: `app/danaco-diagnostic-wydanie cofnij` (po nim ta sama kontrola produkcji). Bezpośrednie
uruchomienie instalatora (niżej) służy do pierwszej instalacji i napraw.

```
cd /danaco-server/danaco-projects/danaco-diagnostic/repositories/worktrees/main
app/danaco-diagnostic-zainstaluj --zdalnie danaco-server --zdalnie danaco-system --zdalnie danaco-web --zdalnie danaco-data
app/danaco-diagnostic-zainstaluj --sprawdz                    # samokontrola
```
Instalator (uruchamiany jako root; z konta `admin` sam wywołuje `sudo`):
1. kopiuje `app/`, wartości startowe (`diagnostic-config/` → `app/diagnostic-config/`), `data/README.md` i `README.md`
   do katalogu wyjścia (domyślnie `/<serwer>/danaco-services/danaco-diagnostic` pod katalogiem głównym serwera;
   na serwerze bez takiego katalogu `/danaco-services/danaco-diagnostic`; wyjście z ustawień leżące poza katalogiem głównym
   serwera wraca pod niego, a dawne `/<serwer>/danaco-diagnostic` z etapu E5 przechodzi do katalogu usług) oraz `logs/README.md`
   do katalogu dziennika akcji (w układzie danaco-services `/<serwer>/danaco-services/logs/danaco-diagnostic/production`, w każdym
   innym `logs/` obok programu; w ustawieniach pole `katalog_logow`). Działającą instalację z dawnego miejsca (wyjście
   `/<serwer>/danaco-diagnostic`, katalog `dane` zamiast `data`, sekrety w `/etc/danaco/danaco-diagnostic`) najpierw przenosi
   razem z danymi i dziennikiem akcji (usługa stoi na czas przeniesienia i instalacji; przeniesienie nie nadpisuje niczego,
   przerwane kończy się przy kolejnym uruchomieniu, a ta sama opcja `--wyjscie <dawny katalog>` cofa je razem z dziennikiem akcji),
   ustawia właściciela root i prawa 0755/0644,
   a w `app/WERSJA` zapisuje wdrożoną wersję (skrót commita, z dopiskiem `-zmiany` przy niezatwierdzonych zmianach;
   plik powstaje tylko w katalogu wyjścia, nie ma go w repozytorium);
2. tworzy `<sekrety>/ustawienia.json` (0600) z wartości startowych serwera (istniejącego nie nadpisuje, dopisuje tylko
   nowe pola, `wyjscie` i `serwer`);
3. na serwerze naprawczym generuje klucz serwerów `<sekrety>/servers-key` (0600), a przy `--zdalnie`
   wysyła ten sam klucz przez SSH na drugi serwer (nie jest nigdzie wypisywany);
4. instaluje nakładkę `/usr/local/sbin/danaco-diagnostic` i jednostkę `danaco-diagnostic.service` (dawną regułę
   tmpfiles usuwa);
5. dodaje regułę UFW dla portu z ustawień (domyślnie `9180/tcp`) tylko z interfejsu tunelu `danaco-vrack`, a własną regułę dla
   poprzedniego portu usuwa (`--bez-zapory` pomija ten krok); włącza i uruchamia usługę, sprawdza `GET /api/zdrowie`
   i uruchamia samokontrolę.

Serwery bez sieci prywatnej (danaco-system, danaco-web, danaco-data) mają ustawienia startowe bez interfejsów tunelu;
serwer naprawczy czyta ich stan i wysyła naprawy przez SSH (sąsiedzi z pustym `adresy`). Usługa uruchomiona ponownie (wdrożenie)
nie wylogowuje: ważne sesje zapisuje przy zatrzymaniu do `/run/danaco-diagnostic/sesje.json` (0600), a przy starcie
wczytuje i usuwa ten plik.

Pełna lista opcji: `app/danaco-diagnostic-zainstaluj --help`. `--korzen <katalog>` to tryb próbny: pliki systemowe trafiają
pod wskazany katalog, bez systemd i zapory; nie łączy się z `--zdalnie`, bo instalator na drugim serwerze działałby naprawdę.

Zmiana ścieżki wyjścia: `app/danaco-diagnostic-wydanie wydaj --wyjscie <katalog>` (przez staging; dotyczy
danaco-nexus, bo drugi serwer zawsze ustala katalog sam pod własnym katalogiem głównym; instalator ma tę samą opcję).
Instalator wdraża program z repozytorium w nowe miejsce, przenosi tam dotychczasowy katalog wyjścia razem z danami (`data/`)
i dziennikiem akcji (bez nadpisywania, ponawialnie), zmienia w żywych `ustawienia.json` pola `wyjscie` i `katalog_logow`
i odtwarza nakładkę i jednostkę. Jeśli przeniesienie jest niemożliwe (inny system plików), dawny katalog zostaje nietknięty
z komunikatem, a nowy powstaje pusty.

Testy (bez zmian w systemie): `cd app && /usr/bin/python3 -m unittest discover -s testy -t .`; scenariusze strony w Chromium
dodatkowo z `DANACO_TESTY_PRZEGLADARKA=1 … -p test_strona_przegladarka.py` (opis: `app/testy/przegladarka/README.md`).

## Jednostki systemd
<!-- generowane: jednostki-systemd -->

*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/jednostki-systemd.json` poleceniem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*

Szablony z `app/systemd/`, które instalator renderuje na serwerze; polecenie `/usr/local/sbin/danaco-diagnostic` jest nakładką uruchamiającą pakiet z katalogu wyjścia. Liczby bez jednostki to sekundy, `MemoryMax` — limit pamięci.

| Jednostka | Typ | Uruchomienie | Limity i nadzór | Opis |
|---|---|---|---|---|
| `danaco-diagnostic-costs.service` | oneshot | `/usr/local/sbin/danaco-diagnostic koszty` | `TimeoutStartSec=300`<br>`MemoryMax=64M`<br>`TasksMax=16` | danaco-diagnostic: agregacja kosztów sesji i agentów (zużycie, limity, alarmy) |
| `danaco-diagnostic-costs.timer` | timer | `OnBootSec=2min, OnUnitActiveSec=5min` | — | danaco-diagnostic: agregacja kosztów co 5 minut |
| `danaco-diagnostic.service` | notify | `/usr/local/sbin/danaco-diagnostic usluga` | `WatchdogSec=90`<br>`TimeoutStopSec=90`<br>`MemoryMax=768M`<br>`TasksMax=512` | danaco-diagnostic: diagnostyka serwera (stan, strona, naprawy, pliki) |

<!-- koniec -->

## Narzędzia: wydania i instalator
<!-- generowane: narzedzia -->

*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/narzedzia.json` poleceniem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*

#### Narzędzie wydań `danaco-diagnostic-wydanie`

| Podpolecenie | Opcje | Argumenty | Opis |
|---|---|---|---|
| `wydaj` | `--bez-przegladarki`, `--bez-testow`, `--require-main`, `--wyjscie` | — | Pełne wydanie na produkcję: testy, wersja, staging, instalacja na serwerach, kontrola produkcji i powrót z alarmem przy błędzie. |
| `cofnij` | — | `wersja?` | Produkcja wraca do poprzedniej albo wskazanej wersji; potem ta sama kontrola produkcji. |
| `prepare` | `--bez-przegladarki`, `--bez-testow`, `--require-main` | — | Kroki 1–4 wydania (walidator, testy, wersja, przeglądarka i staging); wersja zostaje gotowa, produkcja bez zmian. |
| `install-version` | `--require-main`, `--wyjscie` | `wersja` | Kroki 5–8 dla wersji przygotowanej przez `prepare`, z kontrolą pamięci. |
| `memory-check` | `--json`, `--odstep`, `--pomiary` | — | Pamięć usługi na serwerach produkcji względem `MemoryMax` (kod 1 przy ponad 95 % albo błędzie zdrowia). |
| `preview` | `--json`, `--version` | — | Podgląd wersji: zatwierdzenia, różnice, ryzyko, zrzuty i dziennik staging. |
| `push` | `--require-main` | — | Wysłanie gałęzi main do GitHuba (po wydaniu i potwierdzeniu). |
| `lista` | — | — | Wersje i wersja na produkcji. |
| `opisz` | — | — | Odświeża wykaz w `releases/README.md`. |

#### Instalator `danaco-diagnostic-zainstaluj`

| Opcja | Opis |
|---|---|
| `--wyjscie <katalog>` | Katalog wyjścia (strona, opis, `app/`, `data/`) na tym serwerze; działającą instalację z innego miejsca instalator przenosi razem z danymi. |
| `--serwer <nazwa>` | Nazwa serwera (domyślnie nazwa hosta); wybiera plik wartości startowych `diagnostic-config/ustawienia-<nazwa>.json`. |
| `--zdalnie <alias>` | Po instalacji tutaj wdraża to samo na inny serwer przez SSH (alias z `~/.ssh/config` albo `<nazwa>=<konto>@<adres>`); można podać kilka razy. |
| `--serwer-akcji <nazwa>` | Serwer naprawczy wpisywany do nowych ustawień (tylko przy ich pierwszym utworzeniu). |
| `--tylko-zdalnie` | Pomija instalację tutaj i wdraża tylko na serwery z `--zdalnie` (dodawanie serwera ze strony). |
| `--sprawdz` | Tylko samokontrola instalacji (`danaco-diagnostic sprawdz`). |
| `--odinstaluj` | Zatrzymuje usługę i przenosi do kosza pliki systemowe; katalog wyjścia zostaje. |
| `--z-katalogiem` | Przy `--odinstaluj` przenosi do kosza także katalog wyjścia (usuwanie serwera ze strony). |
| `--bez-zapory` | Nie dodaje reguły zapory (UFW) dla interfejsu WireGuard. |
| `--korzen <katalog>` | Tryb próbny: pliki systemowe trafiają pod ten katalog, bez systemd i zapory; nie działa pod `sudo`. |
| `--wersja <tekst>` | Wersja zapisywana w `app/WERSJA` (domyślnie skrót zatwierdzenia repozytorium). |
| `--klucz-ze-stdin` | Klucz serwerów czytany ze standardowego wejścia (wdrożenie zdalne). |
| `--usun-zrodlo` | Po instalacji przenosi do kosza katalog źródłowy (tylko katalog tymczasowy `*.nowe`). |

#### Zadanie wydania `danaco-diagnostic-release-job`

Użycie: danaco-diagnostic-release-job <id> <akcja> <katalog-zadan> <plik-blokady> -- <polecenie…>. Identyfikator pasuje do wzorca `^[0-9]{8}T[0-9]{6}Z-[a-z]+(?:-[a-z]+){0,3}$`; pola pliku stanu zadania: `id`, `akcja`, `stan`, `start`, `koniec`, `kod`, `etap`, `procent`, `blad`, `polecenie`; kody wyjścia — blokada zajeta: 75, zle uzycie: 2.

<!-- koniec -->
