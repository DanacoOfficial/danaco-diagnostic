# Instalacja i wydania
Wydanie na produkcję idzie zawsze przez `app/danaco-diagnostic-wydanie wydaj` (konto danaco-official, czyste repozytorium):
testy → wersja przyrostowa w `/danaco-server/danaco-projects/danaco-diagnostic/releases/<skrót-wersji>` → staging
(`environments/staging/`: próbna usługa i test od początku do końca, `app/testy/e2e/`; testy i staging idą przez SSH na danaco-nexus, gdzie jest
Chromium) → instalacja na danaco-server
i niewyłączonych serwerach → kontrola produkcji → wpis w `releases/rollback/wydania.json`. Kontrola produkcji sprawdza na każdym serwerze, że usługa odpowiada
na `/api/zdrowie` w nowej wersji i że strona daje 200; gdy instalator albo kontrola zgłosi błąd, produkcja od razu wraca do poprzedniej wersji (punkt
przywracania, poprzednia produkcja zostaje do następnej zmiany), w rejestrze powstaje wpis `test: kontrola produkcji nieudana`, a na stronie diagnostyki
każdego serwera pojawia się alarm krytyczny z e-mailem i powiadomieniem push (plik monitora aplikacji `data/kontrole/wydanie.json`, zdejmowany
przy następnym udanym wydaniu albo cofnięciu). `wydaj --bez-testow` (decyzja D-126: jeden przebieg testów robi się osobno, przed zatwierdzeniem wydawanym na
produkcję) pomija testy jednostkowe, przeglądarkowe i scenariusze staging; zostają walidator interfejsu, lekka kontrola staging (próbna usługa
z kodu wersji wstaje, `/api/zdrowie` odpowiada, strona daje 200; `testy/e2e/uruchom.sh` z `DANACO_E2E_LEKKI=1`), instalacja, kontrola produkcji i powrót z alarmem.
Powrót do poprzedniej wersji: `app/danaco-diagnostic-wydanie cofnij` (po nim ta sama kontrola produkcji). Bezpośrednie
uruchomienie instalatora (niżej) służy do pierwszej instalacji i napraw.

```
cd /danaco-server/danaco-projects/danaco-diagnostic/repositories/worktrees/main
app/danaco-diagnostic-zainstaluj --zdalnie danaco-server --zdalnie danaco-system --zdalnie danaco-web --zdalnie danaco-data
app/danaco-diagnostic-zainstaluj --sprawdz                    # samokontrola
```
Instalator (uruchamiany jako root; z konta `danaco-official` sam wywołuje `sudo`):
1. kopiuje `app/`, wartości startowe (`diagnostic-config/` → `app/diagnostic-config/`), `data/README.md`, `README.md` i dokumenty tematyczne
   (`dokumentacja/*.md` do `dokumentacja/`; podkatalogów z materiałem historycznym i danymi Code CLI nie kopiuje, a dokument usunięty z repozytorium znika też z serwera)
   do katalogu wyjścia (domyślnie `/<serwer>/danaco-services/danaco-diagnostic` pod katalogiem głównym serwera;
   na serwerze bez takiego katalogu `/danaco-services/danaco-diagnostic`; wyjście z ustawień leżące poza katalogiem głównym
   serwera wraca pod niego, a katalog wyjścia `/<serwer>/danaco-diagnostic` przechodzi do katalogu usług) oraz `logs/README.md`
   do katalogu dziennika akcji (w układzie danaco-services `/<serwer>/danaco-services/logs/danaco-diagnostic/production`, w każdym
   innym `logs/` obok programu; w ustawieniach pole `katalog_logow`). Działającą instalację z dawnego miejsca (wyjście
   `/<serwer>/danaco-diagnostic`, katalog `dane` zamiast `data`, sekrety w `/etc/danaco/danaco-diagnostic`) najpierw przenosi
   razem z danymi i dziennikiem akcji (usługa stoi na czas przeniesienia i instalacji; przeniesienie nie nadpisuje niczego,
   przerwane kończy się przy kolejnym uruchomieniu, a ta sama opcja `--wyjscie <dawny katalog>` cofa je razem z dziennikiem akcji),
   ustawia właściciela root i prawa 0755/0644,
   a w `app/WERSJA` zapisuje wdrożoną wersję (skrót zatwierdzenia, z dopiskiem `-zmiany` przy niezatwierdzonych zmianach;
   plik powstaje tylko w katalogu wyjścia, nie ma go w repozytorium);
2. tworzy `<sekrety>/ustawienia.json` (0600) z wartości startowych serwera (istniejącego nie nadpisuje, dopisuje tylko
   nowe pola, `wyjscie` i `serwer`);
3. na serwerze naprawczym generuje klucz serwerów `<sekrety>/servers-key` (0600), a przy `--zdalnie`
   wysyła ten sam klucz przez SSH na inny serwer Danaco (nie jest nigdzie wypisywany);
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
pod wskazany katalog, bez systemd i zapory; nie łączy się z `--zdalnie`, bo instalator na innym serwerze Danaco działałby naprawdę.

Zmiana ścieżki wyjścia: `app/danaco-diagnostic-wydanie wydaj --wyjscie <katalog>` (przez staging; dotyczy
danaco-nexus, bo inny serwer Danaco zawsze ustala katalog sam pod własnym katalogiem głównym; instalator ma tę samą opcję).
Instalator wdraża program z repozytorium w nowe miejsce, przenosi tam dotychczasowy katalog wyjścia razem z danymi (`data/`)
i dziennikiem akcji (bez nadpisywania, ponawialnie), zmienia w żywych `ustawienia.json` pola `wyjscie` i `katalog_logow`
i odtwarza nakładkę i jednostkę. Jeśli przeniesienie jest niemożliwe (inny system plików), dawny katalog zostaje nietknięty
z komunikatem, a nowy powstaje pusty.

Testy (bez zmian w systemie): `cd app && /usr/bin/python3 -m unittest discover -s testy -t .`; scenariusze strony w Chromium
dodatkowo z `DANACO_TESTY_PRZEGLADARKA=1 … -p test_strona_przegladarka.py` (moduły Node: `cd app/testy && npm ci`; opis testów, wymagań środowiska i
uruchamiania równoległego: `app/testy/README.md`, scenariuszy przeglądarkowych: `app/testy/przegladarka/README.md`).

## Samokontrola instalacji
`danaco-diagnostic sprawdz` (także `danaco-diagnostic-zainstaluj --sprawdz`) daje wiersz `OK`, `UWAGA` albo `BŁĄD` dla każdej kontroli; kod wyjścia zależy tylko od błędów.
Kontrole: ustawienia i ich pola, katalogi i prawa, klucz serwerów, skrót hasła, **katalog stanu** (`katalog_stanu` istnieje i ma `stan.json`, bo inne serwery czytają go przez SSH),
**gniazdo Caddy** (`gniazdo_caddy` jest gniazdem uniksowym z prawami 0660 i grupą `grupa_caddy`; bez niego Caddy nie poda strony), **biblioteki `cryptography` i PyYAML** (ostrzeżenie `UWAGA`, nigdy błąd:
sprawdzenie naprawdę importuje moduły, które ładuje program, a brak PyYAML daje ten sam tekst co ostrzeżenie instalatora — pliki YAML zapisują się bez kontroli składni), **konto usługi** (ostrzeżenie, gdy jednostka nie ma `User=` i usługa działa jako root; decyzja D-16),
nasłuch oraz asystent (konto, miejsce Code CLI, katalog roboczy, programy mowy, `ffmpeg`, także na innym serwerze Danaco, gdy ustawiono `ffmpeg_serwer` albo `mowa_serwer`).

## Zależności opcjonalne
Program działa na bibliotece standardowej `/usr/bin/python3`. Jedyne dopuszczone zależności spoza niej to pakiety systemowe importowane leniwie (decyzja D-12): usługa startuje bez nich,
a funkcje, które ich potrzebują, zgłaszają czytelny brak.

| Pakiet systemowy | Do czego służy | Bez pakietu |
|---|---|---|
| `python3-cryptography` | klucze dostępu (WebAuthn), powiadomienia push, odczyt Google Search Console (podpis JWT), Danaco Too | logowanie kluczem dostępu, powiadomienia push, Search Console i Danaco Too nie działają; instalator i `sprawdz` ostrzegają |
| `python3-yaml` | kontrola składni plików YAML przed zapisem w repozytorium konfiguracji | kontrola składni YAML nie działa i zapis takiego pliku jest wstrzymany z komunikatem; instalator ostrzega |

`pyproject.toml` ma `dependencies = []` z komentarzem o tych pakietach. Wymaganie twarde (instalator kończy się błędem bez pakietu) jest wariantem do rozważenia, gdy serwery bez pakietu przestaną występować.

## Jednostki systemd
Szablony w `app/systemd/` renderuje instalator na serwerach, które nie mają jednostki z `danaco-config`: na serwerze dodanym ze strony („Dodaj serwer”) i w trybie próbnym. Na serwerze z klonem
`danaco-config` źródłem prawdy jest jednostka z jego wykazu `deploy/manifest.tsv`, a instalator szablonu tam nie nadpisuje, więc zmiana szablonu dociera na taki serwer dopiero wtedy, gdy trafi
także do `danaco-config` (decyzja D-16). Szablon nie ma `User=` ani zawężonych uprawnień: usługa z szablonu działa jako root, a jednostka produkcyjna ma konto usługi `danaco-diagnostic-service`
z uprawnieniami z `AmbientCapabilities`; `sprawdz` ostrzega, gdy usługa działa jako root. Uzgodnienie szablonu z jednostką produkcyjną i test porównawczy czekają na decyzję właściciela.

<!-- generowane: jednostki-systemd -->

*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/jednostki-systemd.json` poleceniem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*

Szablony z `app/systemd/`, które instalator renderuje na serwerze; polecenie `/usr/local/sbin/danaco-diagnostic` jest nakładką uruchamiającą pakiet z katalogu wyjścia. Liczby bez jednostki to sekundy, `MemoryMax` — limit pamięci.

| Jednostka | Typ | Uruchomienie | Limity i nadzór | Opis |
|---|---|---|---|---|
| `danaco-diagnostic-costs.service` | oneshot | `/usr/local/sbin/danaco-diagnostic koszty` | `TimeoutStartSec=300`<br>`MemoryMax=64M`<br>`TasksMax=16` | danaco-diagnostic: agregacja kosztów sesji i agentów (zużycie, limity, alarmy) |
| `danaco-diagnostic-costs.timer` | timer | `OnBootSec=2min, OnUnitActiveSec=5min` | — | danaco-diagnostic: agregacja kosztów co 5 minut |
| `danaco-diagnostic.service` | notify | `/usr/local/sbin/danaco-diagnostic usluga` | `WatchdogSec=90`<br>`TimeoutStopSec=90`<br>`MemoryMax=768M`<br>`TasksMax=512` | danaco-diagnostic: diagnostyka serwera (stan, strona, naprawy, pliki) |

<!-- koniec -->

### Pętle okresowe usługi
Usługa (`usluga/`) uruchamia pięć pętli wątków z jednego szablonu (`Petla`): `zbieranie` (próbka stanu co `co_ile_s.probka`), `sasiedzi` (odpytywanie innych serwerów co `co_ile_s.sasiedzi`),
`strona` (zapis strony co `co_ile_s.strona`), `zlecenia-nadzor` (co 5 s) i `sprzatanie-prob` (co godzinę usuwa pliki prób reguł hooków na zapisach rozmów starsze niż doba); do tego dochodzi
pętla `punkty-kopii` (co 60 s, odmontowanie nieużywanego punktu). Okresy `probka`, `sasiedzi` i `strona` są czytane przy każdym obrocie, więc zmiana ustawień ze strony działa bez ponownego
uruchomienia. Błąd w pętli trafia do dziennika usługi pod nazwą źródła i nie kończy wątku. Polecenie `danaco-diagnostic strona --do <plik>` zapisuje plik atomowo (prawa 0644).

### Nadzór watchdog
| Element | Wartość | Skutek |
|---|---|---|
| zgłoszenie do watchdoga | co 10 s (`PRZERWA_WATCHDOGA_S`), dopóki zbieranie stanu robi postęp (gotowa próbka albo zakończone polecenie) | systemd widzi działającą usługę |
| brak postępu | 120 s (`MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S`) | usługa przestaje się zgłaszać |
| `WatchdogSec` | 90 s | po ostatnim zgłoszeniu systemd uruchamia usługę ponownie |
| od zawieszenia do ponownego uruchomienia | do 120 s + 90 s, czyli około 3,5 minuty | — |
| `TimeoutStopSec` | 90 s | zatrzymanie odmontowuje punkt kopii (do 30 s) po zakończeniu wątków (do 5 s); krótszy limit zabijałby usługę w trakcie odmontowania |

## Narzędzia: wydania i instalator
<!-- generowane: narzedzia -->

*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/narzedzia.json` poleceniem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*

### Narzędzie wydań `danaco-diagnostic-wydanie`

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

### Instalator `danaco-diagnostic-zainstaluj`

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

### Zadanie wydania `danaco-diagnostic-release-job`

Użycie: danaco-diagnostic-release-job <id> <akcja> <katalog-zadan> <plik-blokady> -- <polecenie…>. Identyfikator pasuje do wzorca `^[0-9]{8}T[0-9]{6}Z-[a-z]+(?:-[a-z]+){0,3}$`; pola pliku stanu zadania: `id`, `akcja`, `stan`, `start`, `koniec`, `kod`, `etap`, `procent`, `blad`, `polecenie`; kody wyjścia — blokada zajeta: 75, zle uzycie: 2.

<!-- koniec -->
