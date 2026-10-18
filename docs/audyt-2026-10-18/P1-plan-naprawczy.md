# P1 — Plan naprawczy programu danaco-diagnostic (iteracja 18.10.2026)

| Pole | Wartość |
|---|---|
| Stan wyjściowy | commit `b630fe5` (gałąź `danaco_worktree/cool-bell-27z0bm`), 18.10.2026 |
| Wejście | `00-rozpoznanie.md`, `01-testy-bazowe.md`, `P0-projekt-architektury.md`, raporty `A01`–`A10` (313 numerowanych ustaleń, tabele słownictwa, pytania do właściciela) |
| Wykonanie | fala 1: dziesięciu wykonawców równolegle (W01–W10), każdy w osobnym drzewie roboczym odgałęzionym od `b630fe5`; fala 2: dziewięć pakietów integracyjnych (W11–W19) równolegle, odgałęzionych od gałęzi głównej prac po scaleniu fali 1; fala 3 (propozycja, sekwencyjna): W21–W25 |
| Środowisko wykonawców | kontener bez serwerów Danaco, bez konta `admin`, jako root, bez `rsync`; Python 3.13, Node 22, ruff, Chromium/Playwright |
| Briefy | `P1-pakiety/W01.md` … `W19.md` (każdy samodzielny), własność plików `P1-wlasnosc-plikow.tsv`, kontrola `P1-kontrola-wlasnosci.py` |
| Autor | planista naprawy (sesja audytu 18.10.2026) |

Słowa zakazane z decyzji właściciela z 17.10.2026 występują w tym dokumencie wyłącznie jako cytaty identyfikatorów do usunięcia
(w tabeli ustaleń i słownika) — wykonawcy usuwają je z kodu, testów, dokumentacji i interfejsu według §2.1.

## 1. Cel, zakres iteracji, co jest odłożone

### 1.1 Cel
Jedna iteracja naprawcza, która: (1) usuwa wszystkie ustalenia o wadze krytycznej, wysokiej i średniej oraz tanie niskie;
(2) wprowadza docelowe słownictwo (polskie nazwy modułów, funkcji, komponentów i tekstów, bez słów zakazanych i żargonu) z zachowaniem
kontraktu zewnętrznego; (3) wykonuje etapy 0–2 architektury z P0 i przygotowuje etapy 3–5 tak, by każdy etap kończył się zielonymi
testami i czystym `ruff check app`.

### 1.2 Zakres (co robi iteracja)
| Etap P0 | Fala | Zakres w tej iteracji |
|---|---|---|
| 0 — bramki | 1 | `pyproject.toml` (bez zależności, `[tool.ruff]`), krok `ruff check app` w `danaco-diagnostic-wydanie`, `testy/architektura/test_ruff.py`; kontrakt zamrożony: `trasy-api.json`, `kody-bledow.json`, `kaskada.json` (W03), `akcje.json`, `podpolecenia.json`, `narzedzia.json`, `jednostki-systemd.json` (W04/W01), `ustawienia-pola.json` (W01), `stan-ksztalt.json` (W02); testy architektury z zapadkami (W01); `szablon/manifest.json` + `generuj_index.py` + testy manifestu i kaskady (W03); naprawa usterek testów (Node 22, duplikat `kluczSzkicu`/`zapiszSzkic`, próg pamięci, atrapa konta `admin`, `skipIf` root/`rsync`/`ssh-keygen`) |
| 1 — podpakiety z aliasami | 1 | każdy pakiet przenosi SWOJE moduły Pythona do `rdzen/ ustawienia/ wspolne/ interfejs/ zbieracze/ domeny/<domena>/` według C.2 (`git mv` + alias tożsamościowy w dawnej ścieżce), wykonuje podziały `D` oznaczone jako obowiązkowe, zakłada `README.md` i `__init__.py` nowych katalogów; testy zostają w `app/testy/` płasko (relokacja w fali 3 — §1.3, D-49) |
| 2 — rozbicie centrów | 1 (przygotowanie) + 2 | fala 1: poprawki błędów w `serwer.py`, `usluga.py`, `akcje.py`, `__main__.py` i kontrakty; fala 2: `serwer.py` → `http/` (W11), `usluga.py` → `usluga/`, `__main__.py` → `polecenia/` (W12), `akcje.py` → `akcje/` + moduły akcji domen (W13), `domeny/serwery/zdalne.py` + adaptery (W17) |
| 3 — interfejs | 1 + 2 (częściowo) | fala 1: manifest i generowany `index.html`, `kaskada.json`, reguły D.2 w `wspolne/` (rejestr rozbiorów tras, wywołania zwrotne historii), poprawki komponentów; fala 2: grupy komponentów w manifeście, zmiana nazw 6 komponentów narzędzi, README komponentów generowane, test importów (W15), arkusze podstawy (W16). Fizyczne przegrupowanie katalogów komponentów i podział `wspolne/` → fala 3 (D-05) |
| 4 — testy i dokumentacja | 1 + 2 | fala 1: nowe testy w nowych katalogach, README katalogów; fala 2: podział `README.md` korzenia na `dokumentacja/*.md`, rejestr decyzji, `architektura.md`, dziennik rozbudowy (W14); pomoce testów, równoległość, zależności Node (W18) |
| 5 — usunięcie aliasów | 3 | po dwóch falach (W21) |

### 1.3 Odłożone (z powodem)
| Co | Powód | Gdzie wraca |
|---|---|---|
| Relokacja 192 plików `test_*.py` do `testy/jednostkowe|integracyjne|przegladarkowe/` | 90 importów między modułami testów (`from .test_akcje import PodstawaAkcji` w 18 plikach, `PodstawaSerwera` w 11, `stan_zdrowy` w 6…); przeniesienie w fali 1 przez różne pakiety zerwałoby importy w cudzych drzewach roboczych, a alias dla modułu testowego powielałby testy w `discover`. Najpierw wspólne podstawy do `testy/pomoce/` (W18), potem jedna mechaniczna relokacja | fala 3 (W21) |
| Fizyczne przegrupowanie `komponenty/<nazwa>/` → `komponenty/<grupa>/<nazwa>/` i podział `wspolne/` na `podstawa/` i `program/` (D.1, D.5) | walidator `danaco-straznik-interfejsu` leży poza repozytorium i nie da się go uruchomić w kontenerze (decyzja H5); przeniesienie zmienia ścieżki importów w ~150 plikach JS, więc musi być jedynym pakietem dotykającym interfejs | fala 3 (W22) po próbie walidatora na danaco-nexus; do tego czasu grupy są polem `grupa` w `manifest.json` i w `komponenty/README.md` |
| `docs/` → `dokumentacja/audyty/` (H2) | raporty audytu i raporty wykonawców odwołują się do `docs/audyt-2026-10-18/` w trakcie prac | fala 3 (W23) |
| Podwarstwy kaskady `@layer aplikacja.<grupa>` (H6) | wymaga porównania zrzutów ekranu na danaco-nexus po przegrupowaniu | fala 3 (W24) |
| `E501` i `ruff format` (A01-27, A03-32, A03-33, A10-26) | 8 664 wierszy do zawinięcia we wszystkich plikach — konflikt z każdym pakietem; wykonalne tylko jako jedyny pakiet | fala 3 (W25), limit 160 (D-13) |
| Usunięcie aliasów tożsamościowych, przepisanie importów na nowe ścieżki, docelowa macierz warstw, bramki rozmiaru | wymaga scalonych obu fal | fala 3 (W21) |
| `kontrakt/pliki-danych.json` + `pliki_danych()` w każdej domenie | dotyka `__init__` wszystkich domen naraz | fala 3 |
| A03-22 (`ZadaniaSerwerow.szczegoly` jako odczyt rejestru) | rejestr odczytów (W13) i adapter (W17) powstają równolegle w fali 2 | fala 3 |
| A03-23 (jeden bufor migawek CPU) | nakład M, waga niska, dotyka dwu zbieraczy po zmianie protokołu zbieraczy | następna iteracja |
| A03-34 (`Any` → typy, `TypedDict`) | nakład L, waga niska; oczywiste `Callable` poprawiają właściciele plików przy okazji | następna iteracja |
| A07-27, A08-35, A09-08 (reszta) — własność klas CSS między komponentami | nakład M, zmiana wielu komponentów; po przegrupowaniu katalogów | fala 3 (W22) |
| A08-14, A08-15, A08-16, A08-34 — wspólne wzory obszarów (dziennik, ładowanie, tabele, odpytywanie) | nakład M, waga niska; dotyka 10+ komponentów różnych pakietów | następna iteracja (W16 może wykonać A08-14/15, jeśli zmieści) |
| A08-09, A09-12 (reszta), A10-15 (reszta) — nowe scenariusze przeglądarkowe obszarów na żądanie, kart Danaco Config i narzędzi | nakład L; weryfikacja wymaga pełnego przebiegu przeglądarkowego na danaco-nexus | fala 3 / następna iteracja |
| A05-13 (reszta duplikatów Danaco Config), A05-14 (funkcje > 60 wierszy), A05-26 (wydajność) | nakład M/L, niska waga; części S wykonują W07/W08 | następna iteracja |
| A10-19 (dawne układy w instalatorze), A10-29 (`.gitleaks.toml`), A10-45 (pakiety TSV), A05-15e (pliki indeksu) | wymagają wiedzy o stanie serwerów albo narzędzi spoza kontenera (decyzje D-47, D-48) | następna iteracja |
| Zmiany kontraktu zewnętrznego: polskie ścieżki API, nazwy akcji, pola JSON, podpolecenia, flagi, pola ustawień, podpolecenia narzędzia wydań | kontrakt zewnętrzny bez zmian w tej iteracji (D-04) | §8 zadłużenie |

## 2. Zasady wspólne dla wykonawców

### 2.1 Język i nazwy — słownik końcowy
Zasada: wszystko po polsku, identyfikatory bez znaków diakrytycznych; angielskie zostają tylko nazwy własne i cudze API (Code CLI, Caddy,
systemd, WebAuthn, OAuth, GitHub, Stalwart, Cloudflare, MMDB, Search Console, pola cudzych formatów JSON, zmienne środowiskowe cudzych
programów) oraz kontrakt zewnętrzny (ścieżki API, pola JSON odpowiedzi, nazwy akcji, podpolecenia, pola ustawień — §8).
Słowa zakazane w tekstach dla właściciela i we własnych identyfikatorach (kod, testy, komentarze, dokumentacja, interfejs): „silnik”,
„brama”, „pośrednik” — poza cudzymi nazwami (`hook_rules.py`, moduł rozpoznawania mowy, klucze katalogu Code CLI `ustawia_silnik`,
`wersja_silnika`, jednostka `ekancelaria-silnik.service`, nazwa gałęzi `funkcja-silnik-panel`, ścieżka URL witryn `/silnik/`). Teksty
interfejsu bez żargonu według `dokumentacja/danaco-code-cli-config/zrodla/zasady-prostego-jezyka.md`.

| Dziś | Docelowo | Gdzie / kto | Uwaga |
|---|---|---|---|
| `config_*.py` (33 moduły) | `domeny/konfiguracja_code_cli/{serwis,akcje,git_zapis,etapy,synchronizacja}.py`, podpakiety `miejsca/`, `zasoby/`, `uruchomienia/`, `hooki/` (bez przedrostka `config_`) | W07, W08 | ścieżki `/api/danaco-config/*`, `data/danaco-config/` zostają |
| `costs`, `config_limits` | `domeny/koszty/{koszty,limity}.py` | W08 | `limits.json`, `limits.schema.json` to cudzy format |
| `orders`, `orders_actions`, `orders_supervision` | `domeny/zlecenia/{zlecenia,akcje,nadzor}.py` | W08 | |
| `releases`, `releases_actions` | `domeny/wydania/{wydania,akcje}.py` | W08 | |
| `config_accounts`, `config_accounts_akcje`, `config_accounts_oauth` | `domeny/konta_modelu/{konta,akcje,oauth}.py` | W08 | stałe `REVEAL`→`ODSLON`, `SET`→`USTAW`, `CHECK`→`SPRAWDZ`, `OAUTH_START`→`OAUTH_POCZATEK`, `OAUTH_FINISH`→`OAUTH_KONIEC`; funkcje `helper`→`pomocnik`, `mask`→`zamaskuj`, `mask_text`→`zamaskuj_tekst`, `read_documents`→`wczytaj_dokumenty`, `read_accounts`→`wczytaj_konta`, `validate_rules`→`sprawdz_reguly`, `build_accounts`→`zbuduj_zmiane_kont`, `validate_token_secret`→`sprawdz_sekret_tokenu`; wartości tekstowe akcji bez zmian |
| `config_hooks`, `config_hooks_akcje`, `hook_engine`, `config_hooki_zainstalowane` | `domeny/konfiguracja_code_cli/hooki/{reguly,akcje,adapter,zainstalowane}.py` | W08 | klasy `RuleEngine`→`AdapterRegul`, `CliHookEngine`→`AdapterRegulCli`, `FakeHookEngine`→`AtrapaRegul` (do `testy/pomoce/atrapa_regul.py`); funkcje `evaluate`→`ocen`, `validate`→`sprawdz`, `validate_schema`→`sprawdz_schemat`, `normalize_rule`→`znormalizuj_regule`, `build_hooks`→`zbuduj_zmiane`, `read_document`→`wczytaj_dokument`, `read_hooks`→`wczytaj_hooki`, `runtime_state`→`stan_wykonania`, `risk`→`ryzyko`, `needs`→`potrzeby`, `rule_differences`→`roznice_regul`, `text_diff`→`roznice_tekstu`, `requires_password`→`wymaga_hasla`, `commit_requires_password`→`zatwierdzenie_wymaga_hasla`, `proposal_requires_password`→`propozycja_wymaga_hasla`, `make_engine`→`utworz_adapter`, `apply_operations`→`zastosuj_operacje`, `scope`→`zasieg`, `journal`→`dziennik_wykonan`, `notifications`→`powiadomienia`, `trial`→`proba`, `trial_24h`→`proba_24h`, `trial_24h_result`→`wynik_proby_24h`, `set_kill_switch`→`wlacz_wylacznik_awaryjny`, `resume_rule`→`wznow_regule`, `events`→`zdarzenia`, `schema`→`schemat`, `registrations`→`rejestracje`, `protected_targets`→`cele_chronione`; stałe `KILL_SWITCH`→`WYLACZNIK_AWARYJNY`, `RESUME`→`WZNOW`; pola odpowiedzi `engine`, `kill_switch`, `counters`, `auto_disabled` zostają (kontrakt) |
| identyfikatory z zakazanym słowem nr 1 | `orders.py`: `silnik()`→`program_zespolu()`, `polecenie_silnika`→`polecenie_programu_zespolu`, zmienna środowiska → `DANACO_DIAGNOSTIC_PROGRAM_ZESPOLU` (stara nazwa czytana zapasowo, D-09); `config_hooks.py`: `HOOK_SILNIKA`→`POLECENIE_HOOKA`, `FABRYKA_SILNIKA`→`FABRYKA_ADAPTERA`, `_silnik_cli`→`adapter_cli`; testy: `test_config_hooks_silnik.py`→`test_hooki_adapter_zewnetrzny.py`, `class Silnik`→`ProgramZespolu`, `self.silnik`→`self.adapter`; komentarze `akcje_zarzadzania.py:27` „kolejki Code CLI” | W08, W04, W01 (README) | pole JSON `"silnik"` w `/api/orders/*` zostaje (kontrakt, §8) |
| „silnik reguł”, „Silnik niedostępny”, „silnik zespołu/agentów” w tekstach | „program reguł hooków (`hook_rules.py`)” / „ocena reguł niedostępna”, „zespół agentów w tle” / „program zespołu agentów”, „kolejka Code CLI” | W08, W04, W07, W15 | pełna lista cytatów: A05-20, A09-01, A08-02, A07-23 |
| „serwer pośredniczący HTTP”, „błąd serwera pośredniczącego” | „proxy HTTP” | W03, W09 | decyzja właściciela 17.10.2026 |
| `danaco_code_cli_sessions.py` | `domeny/zarzadzanie/sesje_code_cli.py` (+ `sesje_code_cli_przebieg.py`) | W06 | podpolecenie `code-cli-sessions-dry-run` zostaje |
| `system.py` | `zbieracze/zasoby.py` | W02 | |
| `poczta.py` (SMTP), `wiadomosci.py` | `wspolne/email_smtp.py`, `wspolne/wiadomosci_email.py` | W01 | zwalnia `poczta` dla domeny |
| `jednostki.py` | `wspolne/jednostki_systemd.py` | W01 | |
| `zarzadzanie_uslugami.py`, `akcje_zadan.py`, `powiadomienia_alarmow.py` | `domeny/zarzadzanie/uslugi_akcje.py`, `domeny/zarzadzanie/zadania_akcje.py`, `domeny/alarmy/powiadomienia.py` | W06, W02 | |
| `strony*.py`, `odwiedziny_*.py`, `asystent_*.py` | bez przedrostka w `domeny/strony/`, `domeny/odwiedziny/`, `domeny/asystent/` (C.2) | W09, W10 | `odwiedziny_domeny`→`hierarchia_domen`; `odwiedziny.py`→`usluga.py`; `asystent.py`→`usluga.py` |
| `pliki_serwerow.py`, `poczta_serwerow.py` | `domeny/pliki/serwerow.py`, `domeny/poczta/serwerow.py` | W04 (fala 1 przenosi), W17 (adaptery) | |
| `MAX_POWIADOMIEN`, `STANY_DLUGO_DZIALAJACE`, `NAZWY_CZASOMIERZA`, `termin_z_czasomierza` | `MAKS_POWIADOMIEN`, `TYPY_USLUG_STALYCH`, `NAZWY_TIMERA_CZYSZCZENIA`, `termin_z_timera` (stare nazwy jako aliasy do fali 3) | W02 | |
| `MAKS_WIEK_PROBKI_DLA_WATCHDOGA_S` | `MAKS_BRAK_POSTEPU_DLA_WATCHDOGA_S` | W04 | |
| `_walidacja_caddy_jako_root` | `_walidacja_caddy_przez_sudo` | W06 | |
| `WYJSCIE_PROCESU`/`KOD_PROCESU` (identyfikatory komunikatów systemd) | `SUKCES_JEDNOSTKI`/`WYJSCIE_PROCESU` | W06 | |
| `_poczekaj(nazwa, …)` w `kontenery_akcje` | `_poczekaj(adres, …)` | W06 | |
| `polaczenia.py`: `tcp`, `http_get`, `websocket`, `ssh`, `dns`; `Wynik` | `sprawdz_port`, `pobierz_http`, `uzgodnij_websocket`, `sprawdz_ssh`, `rozwiaz_nazwe`; `WynikPolaczenia` (w `strony_sondy`: `WynikSondy`) | W04, W09 | pola `Sondy` tak samo |
| `WZOR_ID` (trzy różne wzorce) | `WZOR_ID_POLACZENIA`, `WZOR_ID_KONSOLI`, `WZOR_ID_WYDANIA` | W04, W08 | |
| `_handshake`, `master` | `_uzgodnienie_tls`, `nadrzedny` | W06, W05 | |
| `Transport` (dwa typy) | `TransportStalwart`, `TransportCloudflare` | W10 | |
| `test_tokenu`, `test_klucza` (funkcje produkcyjne) | `sprawdz_token`, `sprawdz_klucz` | W06 | |
| zmienna `origin` w `serwer.py` | `pochodzenie` | W03 | |
| `engine` (zmienna, wpis dziennika) w `asystent_mowa.py` | `rozpoznawanie` („google”/„lokalnie”); teksty: „program rozpoznawania mowy” | W10 | pole JSON `engine` w odpowiedzi zostaje (D-29) |
| klucz `"prompt"` w protokole usługa→proces asystenta, katalog `dom` | `"pytanie_dla_modelu"`, `katalog_pracy_cli` | W10 | oba końce w W10 |
| `agenci.py` | `domeny/odwiedziny/agenci.py` (nazwa zostaje; docstring „rozpoznanie User-Agent przeglądarek”) | W09 | |
| komponenty `config-costs`, `config-orders`, `config-releases`, `config-accounts`, `config-dostepy`, `config-hooks` | `koszty`, `zlecenia`, `wydania`, `konta-modelu`, `dostepy`, `hooki` (klasy CSS, katalogi, selektory testów) | W15 (fala 2) | trasy `#/koszty` itd. bez zmian; wewnętrzne nazwy funkcji `hooks*`→`reguly*`, `HOOKS_*`→`REGULY_*`, `hooksState`→`stanRegul`, identyfikatory `config-hooks-name`→`config-hooks-nazwa` itd. robi W08 w fali 1 (katalog zmienia W15) |
| `stanZlec`, `poleZlec`, `usdZlec`, `polaczonyZlec`, `polaczonyWydania`, `polaczonyKoszty`, `kontaModeluPolaczony`, `dostepyPolaczone`, `polaczonyToo`, `polaczonyPakiety` | `stanZlecen`, `poleZlecenia`, `kwotaZlecen`; jeden `polaczonyZUsluga()` eksportowany z `wspolne/stale.js` (W09 dodaje w fali 1; komponenty przełączają w fali 3) | W08, W09 | |
| `kicker`, `lead`, `k-kicker`, `k-lead`, `h1Dlugi`, `opisRef`, `data-opis-ref`, `wpis.api`, `cf` | `nadtytul`, `wstep`, `k-nadtytul`, `k-wstep`, `tytulDlugi`, `odwolanieOpisu`, `data-opis-odwolanie`, `wpis.interfejs`, `cloudflare` | W09 (styl `podstawa.css` — W03 na zgłoszenie) | |
| klucze `role:`, `class:`, `"aria-label":` w `h()`/`s()` | `rola:`, `klasa:`, `etykieta:` | W09, W04, W08 | |
| `OPISY.sekcje.*` | `OPISY.obszary.*` | W09 | |
| „drugi serwer”, „oba serwery”, „drugiemu serwerowi” | „inny serwer Danaco”, „pozostałe serwery”, „sąsiad” | wszyscy (A01-17: 20 miejsc) | |
| „jednostka” (w tekstach dla właściciela) | „usługa” (`ssh.service`), „element systemu” | W06, W02 | |
| „Timer”, „Timer stoi”, „Plik timera”; „czasomierz” | „Harmonogram”, „Harmonogram nie działa”, „Plik harmonogramu”; „zadanie zaplanowane” jako obiekt; „timer” tylko jako nazwa jednostki systemd | W02, W07, W09 | D-22 |
| „CPU” (nagłówki kolumn), „Swap zajęty”, „Przenoszenie do swapu”, „Swap najwyżej”, „swap 12 MiB” | „Procesor”, „Pamięć zapasowa zajęta”, „Przenoszenie do pamięci zapasowej”, „Pamięć zapasowa najwyżej”, „w pamięci zapasowej 12 MiB”; raz na stronie „Pamięć zapasowa (swap)” | W02, W06, W09 | |
| „Więzienie”, „(więzienie sshd)” | „Reguła Fail2ban”, „(reguła Fail2ban sshd)” | W06, W04 | |
| „Wolumeny” / „Woluminy”, „wolumeny” (zaplecze) | „woluminy” | W06 | D-40 |
| „Restarty”, „ponownych startów”, „restartów” | „Ponowne uruchomienia”, „ponownych uruchomień” | W02, W06, W08 | |
| „Zatrzymany”/„Zakończone” (stan kontenera) | „Zatrzymany”/„Zatrzymane” | W06 | |
| „Uwaga” (plakietki, oceny) vs „Ostrzeżenie” (alarmy) | „Ostrzeżenie” | W09 (`plakietka`, `oceny.js`, `pomoc.js`), W02 (`alarm`) | D-32 |
| „SIGTERM”, „SIGKILL”, „uchwyt procesu (pidfd)” w oknach | „prośba o zamknięcie, po 10 sekundach zakończenie siłą”; „Zakończenie trafia dokładnie w ten proces…” | W06 | |
| „Jednostka (puste: cały system)”, „Priorytet dziennika: 6 (…)”, „Czas wpisu: 2026-…Z (UTC)” | „Usługa (puste: cały system)”, „Ważność według systemu: informacja”, `dataGodzina(x.czas)` | W06 | |
| „token”, „tokeny”, „Pokaż token”, „Nowy token”, „Konta i tokeny” | „klucz dostępu”, „klucze dostępu”, „Pokaż klucz”, „Nowy klucz”, „Konta i klucze dostępu” | W08, W09, W06 | D-35 |
| „OAuth”, „PKCE”, „oat01/api03” w tekstach | „logowanie do subskrypcji”, „(klucz z logowania „oat01” albo klucz usługi „api03”)” | W08 | |
| „commit/commity”, „push”, „Wypchnij”, „Wypchnięto” | „zatwierdzenie/zatwierdzenia”, „wysłanie do GitHuba”, „Wyślij zmiany do GitHuba”, „Wysłano do repozytorium” | W07, W08, W10, W04 | D-23 |
| „staging”, „przedsionek”, „Przedsionek i produkcja” | „staging” (przyjęta nazwa własna z planu E1), „Staging i produkcja” | W07, W08, W09 | D-23 |
| „worktree”, „Effort” (`low/medium/high`), „binarka” | „osobna kopia robocza repozytorium”, „Wysiłek” (niski/średni/wysoki; wartości wysyłane bez zmian), „program” | W08, W07 | |
| „rewizja”, „Odłączona głowa”, „indeks” (teksty gita) | „zatwierdzenie”/„wersja zmiany”, „Repozytorium nie stoi na żadnej gałęzi”, „zmiany przygotowane do zatwierdzenia”; nazwy operacji z opisem („przenoszenie zmian (rebase)”) | W10, W01, W07 | |
| „MCP”, „Serwery MCP”, „hook”/„hooki” w tekstach | „narzędzia Danaco (MCP)” przy pierwszym użyciu, dalej „narzędzia Danaco”; „hooki” zostają jako pojęcie Code CLI z objaśnieniem przy pierwszym użyciu („hooki — skrypty uruchamiane przez Code CLI przy zdarzeniach”) | W07, W08, W09 | D-03, D-42 |
| „prompt”, „flaga”, „zmienne środowiska” (teksty) | „polecenie dla modelu”, „opcja uruchomienia”, „ustawienia środowiska” | W07, W08, W10 | |
| „ACL”, „i-węzeł”, „setuid/setgid/sticky”, „Restore points” | „dodatkowe prawa (ACL)” raz, dalej „dodatkowe prawa”; „numer wpisu w systemie plików”; „bity specjalne (…)”; „punkty przywracania” | W05 (+ zgłoszenie do W03 dla `scenariusze.cjs`/`stub-api.cjs`) | D-43 |
| „CTR”, „IP geolocation by DB-IP” | „odsetek kliknięć (CTR)”; podpis zostaje (licencja) + „Położenie według adresu: DB-IP” | W09 | |
| „vRack”, „UID”, „ForceCommand”, „sudoers”, „administrators_authorized_keys” | „sieć prywatna (vRack)”, „numer konta”, „polecenie wymuszone przy logowaniu”, „uprawnienia sudo konta”, „plik kluczy administratorów Windows (…)” | W04 | |
| „minisign”, „SHA-256 …”, „Ed25519”, „worker”, „Tryb: zdegradowany” | opisy skutków w wierszu, szczegóły techniczne w dymku; „Tryb awaryjny: żadne konto modelu nie jest dostępne” | W08 | |
| „Chwileczkę…”, „Zadaj pytanie węziej.”, „najwięcej załączników”, „administrator” (w komunikatach dla właściciela) | „Zapisuję…”/„Dodaję…”, „Zadaj węższe pytanie.”, „nie można dodać więcej załączników (najwyżej 20 plików, 20 MB łącznie)”, odesłanie do „Ustawienia asystenta › Diagnoza” / dziennika usługi | W05, W04, W10, W09 | D-31 |
| „Stan serwerów Danaco” / „Danaco Diagnostyka” / „Diagnostyka” / „pulpit stanu serwerów” | „Stan serwerów Danaco” (tytuł, manifest, powiadomienia), „Diagnostyka” tylko jako krótka nazwa ikony; „usługa diagnostyki” dla procesu | W03 (manifest), W09, W05 | D-30 |
| „panel” = cały program | „strona” (to, co widzi właściciel) / „program”; „panel” tylko dla panelu nawigacji i panelu asystenta | W09, W07, W08 | D-31 |
| „naprawa”/„czynność”/„działanie” | „naprawa” — akcje z listy przez okno skutków; „działanie” — kolumny z przyciskami; „akcja” — tylko w kodzie; tytuły okna dla innych kontekstów neutralne („Wykonano”, „Nie udało się”) | W04, W09 | D-33 |
| „ekran”/„karta”/„zakładka”/„podkarta”/„panel”/„okno”/„obszar” | ekran (pozycja nawigacji: Odwiedziny, Poczta, Danaco Config), karta (zakładka wewnątrz ekranu), podkarta, panel (boczny/wysuwany), okno (dialog), obszar (serwera), blok | W14 (słowniczek), W07, W15 | A10-42 |
| „atrapa” / „mock” / „stub” (nazwy pomocy testów) | „atrapa” w nowych nazwach (`AtrapaRegul`, `pomoce/atrapy.py`); `mock_stalwart.py` → `pomoce/atrapa_stalwart.py`, `stub-*.cjs` → `atrapa-*.cjs` w fali 3 | W08, W18, W21 | D-45 |
| „konto `admin`”, `--uid=admin`, `install -o admin` | `danaco-official` (konto Danaco Official), `danaco-diagnostic-agent` (asystent) w dokumentacji; w instalatorze zmienne `KONTO_WLASCICIELA`/`KONTO_SSH` zamiast literałów | W01, W14, W04 | A10-18 |
| komentarze-dzienniki („Wycofane 11.10.2026”, „po zmianie nazw”, „sprawdzone na danaco-nexus”), kody planów („F-B3”, „B5 planu części B”, „decyzja 28”, „Q-B11”, „D-48”, „K-16”, „R-08”, „W-G”, „punkt 49b”), odwołania „kontrakt rozdz. 4.2/5/6” | opis bieżącego działania; decyzje → `dokumentacja/decyzje-wlasciciela.md` (W14) z odwołaniem „(decyzja D-…)”; rozdziały README → nazwy rozdziałów dokumentacji | wszyscy | A01-14, A01-15, A02-20, A03-26, A04-18, A05-24, A07-10, A09-20 |
| „dokleione”, „i i bez”, „makierka”, `RWNOLEGLE_PROBY`, „razem z danami”, „w międzyczasie” | „doklejone”, „i bez”, „makieta”, `ROWNOLEGLE_PROBY`, „razem z danymi”, „w tym czasie” | W01, W05, W08, W07, W14 | literówki |
| nazwy testów z ogonkami (`test_konto_usługi_…`, `test_adres_z_puli_komórkowej_…`) | ASCII | W01, W09 | |
| `test_konto_wejdzie_bez_roota.py`, `test_trend_i_stanu.py`, `test_instalator_serwer_akcji.py`, `test_costs/orders/releases.py` | `test_katalog_terminala_bez_roota.py`, `test_trend.py`, `test_instalator_serwer_naprawczy.py`, `test_koszty/zlecenia/wydania.py` | W05, W02, W01, W08 | tylko pliki nieimportowane przez inne testy |

### 2.2 Warstwy i importy (P0 B.1)
| Warstwa | Pakiet | Może importować |
|---|---|---|
| 0 | `rdzen/` | tylko `rdzen` i bibliotekę standardową |
| 1 | `ustawienia/` | 0 |
| 2 | `wspolne/`, `interfejs/` | 0–1 i własna |
| 3 | `zbieracze/` | 0–2 i własna |
| 4 | `domeny/<domena>/` | 0–3, własna domena bez ograniczeń; inne domeny wyłącznie przez `domeny/<inna>/__init__.py` |
| 5 | `akcje/` | 0–4 |
| 6 | `http/` | 0–5 |
| 7 | `usluga/`, `polecenia/` | wszystko |

W fali 1 obowiązuje reguła przejściowa: **moduł przeniesiony importuje nadal z dawnych ścieżek korzenia pakietu** (`from ... import kontekst`,
`from ...uwierzytelnianie import BladAkcji`), bo w drzewie roboczym wykonawcy inne pakiety jeszcze nie przeniosły swoich modułów. Liczba kropek
zależy od głębokości: `domeny/<d>/x.py` → `from ... import kontekst` (trzy kropki), `domeny/konfiguracja_code_cli/miejsca/x.py` → cztery.
Importy wewnątrz jednego nowego podpakietu są względne jedną kropką (`from . import kosz_wpisy`). Importy między pakietami na nowe
ścieżki przepisuje W21 (fala 3) narzędziem; test warstw w fali 1 ma zamrożoną listę dzisiejszych naruszeń (zapadka: lista nie rośnie).
Zależność „w górę” tylko przez wstrzyknięcie do `Kontekst` albo konstruktor współpracownika (B.1 reguła 2).

### 2.3 Alias tożsamościowy (etap 1, usuwany w fali 3)
Po `git mv` modułu w dawnej ścieżce powstaje plik o DOKŁADNIE takiej treści (pierwszy wiersz docstringu rozpoznaje go
`testy/architektura/test_aliasy.py`):
```python
"""Alias zgodności: moduł przeniesiony do `domeny/serwery/sasiedzi.py` (etap 1 migracji)."""
import sys as _sys

from .domeny.serwery import sasiedzi as _modul

_sys.modules[__name__] = _modul
```
Dzięki podmianie w `sys.modules` działają bez zmian: `from . import sasiedzi`, `import danaco_diagnostic.sasiedzi`,
`mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root")`, `from danaco_diagnostic.releases import …` w `danaco-diagnostic-wydanie`.
Dwa commity na przeniesienie: (1) sam `git mv` („Rdzeń: przeniesienie `kontekst.py` do `rdzen/` (etap 1)”), (2) alias + poprawione importy
modułu — wtedy `git log --follow` zachowuje historię. Dla pomocy testów to samo (`testy/podstawa.py` → alias `testy.pomoce.podstawa`);
**modułów testowych `test_*.py` nie aliasujemy** (discover powieliłby testy) i nie przenosimy w fali 1 (§1.3).
Sprawdzenie po przeniesieniu: `cd app && /usr/bin/python3 -c "import danaco_diagnostic.sasiedzi, danaco_diagnostic.domeny.serwery.sasiedzi as m; assert danaco_diagnostic.sasiedzi is m"`,
`grep -n "__file__"` w przeniesionym module (ścieżki liczone od pliku zmieniają głębokość: `asystent.py:99`, `config_hooks.py:107-108`,
`costs.py:110`, `dostepy_akcje.py:50`), testy modułu, `ruff check app`.

### 2.4 Zapis atomowy, wyjątki, dziennik (P0 B.5–B.7)
- Każdy zapis pliku stanu/danych/sekretów przez `pliki.zapisz_atomowo` albo `zapisz_atomowo_w_katalogu` (W01 dodaje `fsync` pliku i katalogu);
  lokalne kopie zapisu atomowego znikają (W05, W08, W19). Nowy kod nie używa `write_text`/`open(..., "w")` dla plików danych.
- Wyjątki: `BladAkcji(kod, komunikat, **dodatkowe)` dla odmów widocznych dla klienta (import w fali 1 nadal z `uwierzytelnianie`; od fali 2
  `rdzen.bledy`), `BladZrodla`/`BladPolecenia`/`BladLimituCzasu` dla źródeł danych; komunikat po polsku dla właściciela, szczegóły
  techniczne przez `dziennik.blad_zrodla(zrodlo, blad)`. `except Exception` tylko na granicach (pętla wątku, `bezpiecznie()`, HTTP, CLI)
  z `# noqa: BLE001 — powód`. W fali 1 nie dodajemy nowych kodów błędów ani nowych statusów HTTP.
- Dziennik akcji (`dziennik.akcja`) piszą tylko moduły akcji i serwisy domen; trasy HTTP tylko wołają serwis (W11 przenosi 4 wpisy z `serwer.py`).

### 2.5 Commity
Po polsku, jedno zdanie w stylu „Obszar: co zmieniono (powód)”, np. „Zbieracze: `czy_claude(argv)` dopasowuje program, nie argumenty (A03-04)”.
Jeden commit na przeniesienie modułu, osobne na podział, zmianę nazw, naprawę ustalenia (numer ustalenia w nawiasie). Zakończenie
commitów zgodnie z atrybucją sesji (wiersze `Co-Authored-By`/`Claude-Session` wymagane przez środowisko). Bez commitów na gałęzi głównej.

### 2.6 Testy przed każdym commitem
`cd app && ruff check .` (0 błędów w całym `app`, nie tylko we własnych plikach) oraz `cd app && /usr/bin/python3 -m unittest testy.<moduł>`
dla każdego własnego testu i nowego testu; przed raportem końcowym dodatkowo `cd app && /usr/bin/python3 -m testy.rownolegle jednostkowe --procesy 3`
(ok. 2,5 min) — nieudane mogą być tylko grupy ze listy środowiskowej `01-testy-bazowe.md` (konto `admin`, `rsync`, root, inny system plików),
pomniejszonej o te, które pakiet naprawia.

### 2.7 Raport wykonawcy
Plik `docs/audyt-2026-10-18/P2-raporty/W<nn>.md` (tworzy wykonawca; jedyny plik poza listą własności, który wolno dodać), sekcje:
1. **Zrobione** — lista zmian z odwołaniem do commitów.
2. **Ustalenia naprawione** — numery `Axx-yy` z jednym zdaniem o sposobie; osobno „częściowo” z tym, co zostało.
3. **Zgłoszenia do plików styku** — dla każdego pliku spoza listy: ścieżka, dokładny diff (`diff -u`) albo gotowe wiersze do wstawienia
   i powód; adresat (właściciel z §4/§5).
4. **Odłożone** — ustalenia z listy pakietu, których nie wykonano, z powodem.
5. **Wynik testów i ruff** — polecenia i wyniki (liczby testów, nieudane grupy z klasyfikacją środowisko/błąd), `ruff check app` = 0.
6. **Nowe testy** — pliki i co sprawdzają.
7. **Słowa zakazane** — wynik polecenia z §6.2 pkt 4 na własnych plikach (oczekiwane 0 poza cudzymi nazwami).

### 2.8 Pliki szkieletowe wspólne (identyczna treść = brak konfliktu scalania)
Katalog nowego podpakietu może być potrzebny kilku pakietom (np. `domeny/`). Każdy wykonawca, który go potrzebuje, tworzy brakujący plik
`__init__.py` **dokładnie** poniższą treścią (git scala identyczne dodania bez konfliktu); `README.md` tych katalogów pisze wyłącznie
właściciel wskazany w nawiasie, z pełnym wykazem z planu.

| Plik | Treść (jedna linia docstringu) | README pisze |
|---|---|---|
| `app/danaco_diagnostic/domeny/__init__.py` | `"""Warstwa 4: domeny programu. Każdy podpakiet to logika jednej dziedziny; inne domeny importują ją wyłącznie przez jej `__init__`."""` | W01 |
| `app/danaco_diagnostic/wspolne/__init__.py` | `"""Warstwa 2: dostęp do systemu i wiedza o Danaco bez znajomości domen (systemd, Caddy, DNS, WireGuard, ACL, git, SMTP, bezpieczne ścieżki)."""` | W01 |
| `app/danaco_diagnostic/domeny/konfiguracja_code_cli/__init__.py` | `"""Domena Danaco Config: zaplecze zakładki (miejsca Code CLI, zasoby, uruchomienia i zgodność, hooki, synchronizacja)."""` | W07 |
| `app/testy/jednostkowe/__init__.py` | `"""Testy jednostkowe: układ katalogów odbija pakiet `danaco_diagnostic` (warstwa albo domena w nazwie katalogu)."""` | W01 |
| `app/testy/jednostkowe/interfejs/__init__.py` | `"""Testy składania strony, szablonu, manifestu i pakietów na żądanie."""` | W01 |
| `app/testy/kontraktowe/__init__.py` | `"""Testy kontraktu zewnętrznego: porównują kod z plikami zamrożonymi w `kontrakt/`."""` | W01 |
| `app/testy/architektura/__init__.py` | `"""Testy architektury: warstwy, cykle, rozmiary, słownictwo, wyjątki, zapis atomowy, README katalogów, aliasy."""` | W01 |
| `app/testy/pomoce/__init__.py` | `"""Pomoce testów: podstawy przypadków, atrapy, dane próbne."""` | W01 |

Pozostałe nowe podpakiety mają jednego właściciela (np. `zbieracze/` — W02, `domeny/pliki/` — W05), który pisze i `__init__.py`, i `README.md`.
Każde `__init__.py` domeny (jeden właściciel) ma: docstring, `KODY_BLEDOW: dict[str, HTTPStatus]` (kody tej domeny przepisane z
`serwer.STATUSY_BLEDOW`, patrz lista w briefie) i `__all__` z nazwami modułów — **bez importów modułów domeny** (cykle). Wyjątek:
`konfiguracja_code_cli/__init__.py` (dwóch właścicieli) ma tylko docstring; `KODY_BLEDOW` tej domeny leżą w `konfiguracja_code_cli/serwis.py`
(W07) i `konfiguracja_code_cli/hooki/__init__.py` (W08).

### 2.9 Zakazy
- Nie dotykasz żadnego pliku spoza listy własności swojego briefu (także README i testów). Potrzebną zmianę zapisujesz jako zgłoszenie (§2.7 pkt 3).
  Wyjątek: pliki szkieletowe z §2.8 (identyczna treść) i własny raport.
- Nie zmieniasz kontraktu zewnętrznego: ścieżki `/api/...`, format `GET /api/stan` i stanu lokalnego, lista i nazwy akcji (także angielskie),
  podpolecenia i ich argumenty, pola `ustawienia.json`, nazwy plików w katalogach sekretów/danych/stanu, jednostki systemd, polecenia instalatora i
  narzędzia wydań, pola JSON odpowiedzi. Zmiana nazwy pola/ścieżki/akcji = zadłużenie w raporcie, nie zmiana.
- Zmieniając nazwę publicznej stałej/funkcji/klasy używanej przez plik innego pakietu, zostawiasz stary identyfikator jako alias
  (`NAZWY_CZASOMIERZA = NAZWY_TIMERA_CZYSZCZENIA`) z komentarzem „alias do fali 3”; nowych nazw z cudzych pakietów nie importujesz (nie ma ich w Twoim drzewie).
- Bez nowych zależności spoza biblioteki standardowej; `cryptography` i PyYAML wyłącznie przez import leniwy (D-12).
- Bez nowych podpoleceń, tras, akcji, pól ustawień, kodów błędów.
- Słowa zakazane nie wchodzą do żadnego nowego tekstu ani identyfikatora.

### 2.10 README każdego nowego katalogu
Układ obowiązkowy (sprawdza `testy/architektura/test_readme_katalogow.py`): `# <ścieżka>`, `## Cel`, `## Kto korzysta`, `## Wykaz`
(tabela `Plik/katalog | Rola | Kto tworzy | Trwały`; w podpakietach kolumna „Rola” podaje też warstwę), `## Sprzątanie`. Kolumna „Kto tworzy”:
„administrator” (nie „admin”). README komponentu: dodatkowo sekcje „Kto korzysta” z listą importerów i „Publiczny interfejs” (W15 generuje je w fali 2 — w fali 1 poprawiasz ręcznie tylko to, co dotyczy Twoich zmian).

### 2.11 Zgłoszenia do plików styku
Właściciele plików styku w fali 1 (nikt inny ich nie edytuje): `app/danaco_diagnostic/__init__.py`, `kontekst.py`, `ustawienia.py`, `pliki.py`,
`dziennik.py`, `pyproject.toml`/`ruff.toml`, `.gitignore`, instalator, `-wydanie`, `-release-job`, `app/systemd/*`, `diagnostic-config/*`,
`testy/__init__.py`, `testy/podstawa.py`, `testy/rownolegle.py`, `testy/README.md`, `app/README.md`, `app/danaco_diagnostic/README.md` → **W01**;
`serwer.py`, `strona.py`, `skladanie_interfejsu.py`, `app/szablon/index.html`, `style/*`, `aplikacja/*`, `szablon/README.md` → **W03**;
`usluga.py`, `__main__.py`, `akcje.py`, `akcje_zarzadzania.py` (rejestr `MODULY`), `odczyty_zarzadzania.py` (`ODCZYTY`) → **W04**;
`stan.py`, `zbieracze/__init__.py` → **W02**; `uwierzytelnianie.py` → **W05**; `wspolne/{trasy,rejestr-obszarow,widoki,stale,komunikacja,rysowanie-widoku,uruchomienie,…}.js`, `wspolne/README.md` → **W09**;
`README.md` korzenia, `dokumentacja/*.md`, `docs/zaleglosci.md`, `data/README.md` → nikt w fali 1 (zgłoszenia zbiera **W14** w fali 2);
`komponenty/README.md` → **W15** (fala 2); `testy/przegladarka/README.md` → **W18** (fala 2).
Właściciele plików styku w fali 2: `serwer.py` → **W11**; `usluga.py`, `__main__.py` → **W12**; `akcje.py`, `akcje_zarzadzania.py`, `odczyty_zarzadzania.py` → **W13**; `README.md` korzenia,
`app/README.md`, `dokumentacja/**`, `data/README.md` → **W14**; `index.html`, `manifest.json`, `wspolne/*.js` (poza `zarzadzanie.js` i `elementy-config.js` → **W16**), `wspolne/README.md`, `komponenty/README.md`,
`szablon/README.md`, `interfejs/*` → **W15**; `testy/__init__.py`, `testy/podstawa.py`, `testy/rownolegle.py`, `testy/README.md`, `testy/pomoce/srodowisko.py` → **W18**; `rdzen/**`, `ustawienia/**`,
`wspolne/*.py` (poza `poza_sandbox.py` → **W13**), `pyproject.toml`, `.gitignore`, instalator, `-wydanie`, `-release-job`, `app/systemd/*`, `diagnostic-config/*`, `app/danaco_diagnostic/README.md`,
`domeny/wlasciciel/uwierzytelnianie.py` (reeksport `BladAkcji`) → **W19**; `zbieracze/stan.py`, `zbieracze/__init__.py`, `style/*` poza W16 — nikt w fali 2.
Zgłoszenie = dokładny diff w raporcie. Właściciel wprowadza zgłoszenia z fali 1 jako pierwszy krok swojej pracy w fali 2 (tabela w §5), a te,
które dotyczą jego własnych plików w fali 1 — tylko jeśli dostał je przed końcem własnej pracy (raporty są czytane przez orkiestratora po scaleniu).

## 3. Mapa ustaleń → pakiet

Każdy numer dokładnie raz. „Pakiet” = kto wykonuje naprawę (główna część); w kolumnie „Zakres” udział innych pakietów w swoich plikach oraz
decyzje domyślne (D-nn, §7). Wagi: K krytyczna, W wysoka, Ś średnia, N niska. „Decyzja” = ustalenie rozstrzygnięte bez zmiany zachowania
(uzasadnienie w §7), „Odłożone” = §1.3.

### A01 — rdzeń usługi i HTTP
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A01-01 | W | W03 | `serwer.py`: w `_zadanie_akcji`, `_pliki_zalogowany`, `_profil_zalogowany`, `_terminal_zadanie` kolejność źródło → sesja → treść; przy odmowie `_odrzuc_tresc`; test dużej treści bez sesji |
| A01-02 | Ś | W03 | `SerwerHTTPGniazdo.server_bind` z `umask 0o177` na czas `bind`, chown/chmod przed `listen`; test praw gniazda |
| A01-03 | Ś | Decyzja D-14 | prawa `stan.json` bez zmian (wymaga grupy/sudoers na serwerach); W14 opisuje w `bezpieczenstwo.md` |
| A01-04 | N | W04 | `Usluga.start`: `_ostatnia_probka = _ostatni_postep = time.monotonic()`; test `wiek_bez_postepu()` świeżej usługi < 1 s |
| A01-05 | Ś | W11 | tablica tras budowana raz — rejestr `http/rejestr_tras.py` (= A02-18) |
| A01-06 | Ś | W01 | `dziennik.ostatnie_akcje` czyta plik od końca blokami i przerywa po `limit`; test na 100 000 wierszy |
| A01-07 | Ś | W03 | domieszka `OgraniczenieLiczbyPolaczen` dla `SerwerHTTP` i `SerwerHTTPGniazdo` |
| A01-08 | W | W11 | podział `Obsluga` na moduły tras (`http/`), `_config_odczyt` jako słownik; część `Usluga` — W12 |
| A01-09 | N | W04 | usunąć krotkę `nasluchy` i parametr `przez_caddy` w `SerwerHTTP` (zgłoszenie do W03 dla sygnatury konstruktora) |
| A01-10 | N | W01 | `bajty_tekst`: pętla po `(jednostka, mnożnik)` z jednym `return`; test |
| A01-11 | N | W04 | `__main__.py`: usunąć powtórzony import `BladAkcji`, importy na górze modułu |
| A01-12 | N | W04 | docstring `__main__` z 15 poleceniami + kontrakt `podpolecenia.json`; W01 — README pakietu; W14 — README korzenia |
| A01-13 | Ś | W14 | tabele tras i kodów generowane z `kontrakt/trasy-api.json`, `kody-bledow.json` (W03) do `dokumentacja/kontrakt-api.md`; wartości domyślne i limity treści poprawione |
| A01-14 | N | W02 | `stan.py:1,19` odwołania do rozdziałów → nazwy rozdziałów dokumentacji; W01 `kontekst.py:178`; W03 `serwer.py:1` |
| A01-15 | N | W01 | `ustawienia.py:66,1099`, `pamiec_procesu.py:5`, `systemd/README.md`, `diagnostic-config/README.md` bez kodów planów i dat; W03 `serwer.py:253,514,1368,1779`, `skladanie_interfejsu.py:28`; W04 `usluga.py:298`, `sasiedzi.py:54` |
| A01-16 | N | W03 | komentarz `serwer.py:250-251` o nasłuchu TCP i gnieździe Caddy („proxy HTTP”) |
| A01-17 | Ś | W04 | „drugi serwer” → „inny serwer Danaco”/„sąsiad” w `sasiedzi.py` (4), `usluga.py` (3), `__main__.py:271`, `sprawdzenie.py:49`; W03 `serwer.py` (5 komunikatów); W02 `stan.py:1`, `siec.py:1`; W01 `kontekst.py:89`, `ustawienia.py:146,322`; W14 `README.md:614` |
| A01-18 | W | W08 | polskie nazwy modułów `orders*`, `costs`, `releases*`, `config_accounts*`, `config_limits`, `hook_engine` (C.2); W03 komentarz `serwer.py:716`; trasy, parametry, pole `engine`, podpolecenie `code-cli-sessions-dry-run`, flaga `--all`, pole `gh_config_dir` → §8 (D-04) |
| A01-19 | Ś | W03 | `test_serwer`: `mock.patch.object(serwer, "moze_zmieniac_wlasciciela", return_value=False)` w `utworz_gniazdo_bez_roota` + drugi test z `True` |
| A01-20 | N | W01 | `test_pamiec_procesu`: pomiar na dużej różnicy (alokacja ≥ 50 MB, spadek ≥ 1 MB) albo tolerancja 256 KB |
| A01-21 | Ś | W01 | nowe `test_dziennik.py`, `test_kontekst.py`, `test_poza_sandbox.py`; opisy w `testy/README.md`; W03 rozszerza `test_skladanie_interfejsu` i dodaje `test_aplikacja.py`; W04 `test_main.py` (parser, `stan`, `strona`, `sprawdz` na atrapach) |
| A01-22 | N | W04 | `PolaczenieSsh.gniazdo_gotowe`: czekanie na gniazdo poza blokadą |
| A01-23 | N | W04 | `sasiedzi.py`: komentarz o umowie ścieżek między serwerami; W02 `siec.py:116` — zapasowy `siec.json` opisany w docstringu (zachowanie bez zmian) |
| A01-24 | N | W01 | `Kontekst.uruchom_z_bledami(argv, czas_s)` (drugi wykonawca) i `poza_sandbox.uruchom` bez `sh -c` |
| A01-25 | N | W07 | `config_zasoby.zloz_miejsca` publiczne; w `synchronizacja.py` `wiersze` zamiast `dziennik`, `krok` zamiast `k`, bez `__future__` |
| A01-26 | N | W03 | typy w `serwer.py` (`Ustawienia`, `Protocol` dla usługi) i `strona.py`; W04 `usluga.py:273,307`; W01 `kontekst.py:75` — tylko oczywiste przypadki |
| A01-27 | N | W03 | `tablica_bledow` pod stałe (dwa puste wiersze); E501 → fala 3 (D-13) |
| A01-28 | N | W01 | docstring `blad_zrodla`: „ten sam typ błędu z tego samego źródła” |
| A01-29 | N | W03 | `aplikacja.odczytaj` rzuca `KeyError`, typ `tuple[bytes, str]`; usunąć `katalog_szablonu` |
| A01-30 | N | W01 | `domyslny_katalog_serwera()`/`domyslny_katalog_sekretow()` wołane w `z_slownika`; pole `katalog_logow_ustawien` + właściwość `katalog_logow`; pola dataclass razem; `port_caddy` usunięty z pliku startowego (D-57) |
| A01-31 | Ś | Decyzja D-14 | wyjątek dla narzędzi lokalnych bez zmian; W14 dokumentuje w `bezpieczenstwo.md` |
| A01-32 | N | W03 | `_releases_odczyt`: jedna zmienna `nazwa = parametry.get("name", "")` |
| A01-33 | N | W03 | `_tresc_surowa(maks_b)` używany przez `_tresc_json` i `_wewnetrzna`; usunąć `X-Accel-Buffering` i `close_connection` |
| A01-34 | N | W03 | `_odciski` odświeżane co 5 s; jedna blokada wokół składania |
| A01-35 | Ś | W04 | `_po_zmianie` ustawia `threading.Event` budzący `_petla_zbierania`; odpowiedź HTTP wraca od razu; test |
| A01-36 | N | W03 | docstring `serwer.py:1470`: „wywołują program reguł hooków (`hook_rules.py`)” |
| A01-37 | N | W01 | `systemd/README.md`: Cel z jednostką i timerem kosztów; bez „po zmianie instalatora” |
| A01-38 | N | W01 | `jednostki.poczekaj_na_stan`: `odstep_s <= 0` → `ValueError` |
| A01-39 | N | W01 | `dns_publiczny`: usuwanie starych wpisów pamięci podręcznej; sprawdzanie adresu nadawcy UDP |
| A01-40 | N | W04 | `sprawdzenie.py`: kontrola gniazda Caddy (istnienie, 0660, grupa) i `katalog_stanu`; usunąć puste wiersze :170 |
| A01-41 | N | W01 | usunąć `"port_caddy": null` z `ustawienia-danaco-server.json`; nazwa pliku tokenu Cloudflare zostaje (wartość odpowiada plikowi na serwerze) — komentarz w `diagnostic-config/README.md` |
| A01-42 | N | W01 | `ustawienia.py`: `_calkowita(...)`, `z_slownika` podzielona przy podziale na `ustawienia/`; W04 `__main__.py:118-120` łańcuch wykonawców w nazwanych krokach, import 15 modułów w kilku wierszach |
| A01-43 | N | W01 | `autor_email` domyślnie z `email_wlasciciela`, zapasowo `noreply@danaco-group.pl`; test |
| A01-44 | N | W03 | `_tresc_json`: `bajty_tekst(maks_b)`; osobne komunikaty „brak długości” / „za duże” |
| A01-45 | N | W03 | nagłówki `Cross-Origin-Resource-Policy` (`same-origin`, dla plików aplikacji i pakietów `cross-origin`) i `Permissions-Policy: camera=(), geolocation=(), microphone=(self)` — ostrożnie, test strony w Playwright |

### A02 — bezpieczeństwo, logowanie, konta, dostęp
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A02-01 | W | W05 | `Uwierzytelnianie.podpisz(tresc, dla=None)` dopisuje `"dla"`; `zweryfikuj_podpis` odrzuca `dla != ustawienia.serwer`, gdy pole jest obecne (okres przejściowy — D-15); W04 w `Sasiedzi.wyslij_polecenie` przekazuje `dla=serwer` do `podpisz` (zgłoszenie W05 o sygnaturze; nazwa pola ustalona: `dla`); test: polecenie dla B odrzucone przez C |
| A02-02 | W | Decyzja D-16 | szablon jednostki bez zmian funkcjonalnych (brak jednostki produkcyjnej w repozytorium); W01 komentarz w szablonie o źródle prawdy i `WatchdogSec`; W04 `sprawdz` ostrzega, gdy usługa działa jako UID 0; W14 `bezpieczenstwo.md` |
| A02-03 | Ś | Decyzja D-14 | lokalne procesy bez sesji — zachowanie bez zmian; W14 dokumentuje |
| A02-04 | Ś | W05 | osobne kolejki `_wstepne` dla resetów i logowań; e-maile o resecie najwyżej 1 na 10 min na adres; globalna blokada po 5 błędnych hasłach zostaje (D-17); testy |
| A02-05 | Ś | W03 | pełna CSP (identyczna z `<meta>`) także w nagłówku HTTP dla `/`; bez `'strict-dynamic'` (D-18); test |
| A02-06 | Ś | W01 | `pliki.zapisz_atomowo*`: `fsync` pliku przed `replace` i katalogu po; W05 przepisuje `uwierzytelnianie._zapisz_blokade`, `zapisz_sesje`, `adresy_wlasciciela._zapisz`, `profil`, `powiadomienia_push` na `pliki.zapisz_atomowo` |
| A02-07 | Ś | W05 | `test_wyscigi_dowiazan`: przodek „z zapisem dla innych” tworzony jawnie albo `mock.patch.object(eksplorator, "nazwy_zmienia_tylko_zaufany")` + `skipIf(geteuid()==0)` dla przypadków zależnych od właściciela; W03 `test_serwer` (= A01-19) |
| A02-08 | Ś | W06 | `tokeny_github`: test tylko dla wartości pasujących do `WZOR_TOKENU` albo zmiennych `GH_TOKEN`/`GITHUB_TOKEN`/`GITHUB_PAT`; inne → `{"stan": "nieznany", …}` |
| A02-09 | Ś | W01 | instalator: `/usr/bin/python3 -c 'import cryptography'` z komunikatem; `pyproject.toml` komentarz o pakiecie systemowym; `app/README.md`; W04 `sprawdzenie.py` kontrola; W05 `klucze_dostepu`, `powiadomienia_push` import leniwy; W09 `search_console` import leniwy (A06-04); W14 dokumentacja (D-12) |
| A02-10 | N | W01 | pliki dziennika akcji 0640; instalator nie rozszerza praw `$LOGI` do 0644; katalog bez zmian (D-19); test trybu nowego pliku |
| A02-11 | N | W05 | `klucze_dostepu._klucz_z_cose`: odrzucić RSA `key_size < 2048` |
| A02-12 | N | W05 | `logowanie.rozpocznij_reset`: sprawdzenie pochodzenia przed `uw.rozpocznij_reset` |
| A02-13 | N | W06 | `dostep._pliki_sshd_z_config`: odrzucić `pola[1]` z `..` albo bezwzględne |
| A02-14 | N | W06 | `tokeny_github`: usunąć człon `os.sep`; `test_tokenu`→`sprawdz_token`, `test_klucza`→`sprawdz_klucz` (stare nazwy jako aliasy do fali 3) |
| A02-15 | N | W14 | wymagania Caddy (limit czasu treści, `rate_limit` na `/api/sesja/*`) w `bezpieczenstwo.md`; kod — odłożone |
| A02-16 | N | W06 | `tokeny_github`: opublikowane klucze hostów GitHuba w `github-known-hosts` + `StrictHostKeyChecking=yes`; „Dodaj serwer” (odcisk hosta) — D-20 |
| A02-17 | N | W19 | `BladAkcji` → `rdzen/bledy.py` (W01 zakłada `rdzen/bledy.py` z `BladProgramu`, `BladZrodla`, `BladPolecenia`, `BladLimituCzasu`, `BladUstawien`); `uwierzytelnianie.py` reeksportuje |
| A02-18 | N | W11 | = A01-05; test „każda trasa POST przechodzi kontrolę źródła” na rejestrze |
| A02-19 | N | W06 | `dostep.py`: wybór katalogu odblokowań i pliku skrótu w `Dostep.__init__` (obie nazwy nadal czytane); W01 docstring `uprawnienia_uslugi` |
| A02-20 | N | W05 | `uwierzytelnianie.py:48,69` bez „kontrakt rozdz. 6”, „Q-B11”; W03 `serwer.py:1,253,1368,1779`; W01 `kontekst.py:178`; W06 `konta_serwera.py:31` |
| A02-21 | N | W14 | README: `Origin: null` odrzucane przez Caddy; przedłużanie sesji przez większość POST; najwyżej 10 sesji |
| A02-22 | N | W01 | `test_uprawnienia_uslugi`: nazwy ASCII, zamiast tautologii podstawiony `/proc/self/status`; W06 atrapa w `test_tokeny_github` bez nazwy funkcji produkcyjnej |

### A03 — zbieracze, alarmy, naprawy, zarządzanie
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A03-01 | W | W14 | `dokumentacja/akcje.md` generowana z `kontrakt/akcje.json` (W04, fala 1) i opisów akcji; test zgodności |
| A03-02 | W | W06 | `_opis_zaleznosci(z, czynnosc)` z trybem „wyłączenie”: „Po następnym uruchomieniu serwera nie wystartują też usługi, które jej wymagają: …”; test |
| A03-03 | Ś | W14 | README: `usun-kontener` zatrzymuje i usuwa działający, adresowanie identyfikatorem; wiersze `wstrzymaj-kontener`, `wznow-kontener` |
| A03-04 | Ś | W02 | `procesy.czy_claude(argv)`: dopasowanie do `argv[0]` (dla interpreterów do skryptu); testy z fałszywymi dopasowaniami (D-51) |
| A03-05 | Ś | W02 | komentarz `BEZCZYNNA_CPU_PROC` opisuje, że próg jest tylko pokazywany; pole `progi.bezczynna_cpu_proc` zostaje (format stanu, D-21) |
| A03-06 | Ś | W02 | `zapisz_migawke` zastępuje `stan.migawki` nową krotką; to samo `procesy._migawka_procesora`; test współbieżny |
| A03-07 | Ś | W08 | nazwy modułów (= A01-18); 18 angielskich nazw akcji → §8 (D-04) |
| A03-08 | Ś | W13 | jedna reprezentacja opisu: `zarzadzanie_uslugami.przygotuj` i `akcje_zadan.przygotuj` zwracają `OpisAkcji`; `_opis_przygotowania(opis)` |
| A03-09 | Ś | W01 | łatka `_dziala_jako_root` przeniesiona do `testy/pomoce/srodowisko.py` (wołane z `testy/__init__.py`, bez E402); właściwe usunięcie — W18 |
| A03-10 | N | W14 | README `uruchom-zadanie-teraz`: ostrzeżenie z ryzykiem wysokim, bez odmowy |
| A03-11 | N | W14 | README: konto dodawania z ustawień, domyślne zdalne `danaco-official`, komunikat „dodawanie wyłączone” |
| A03-12 | N | W04 | usunąć martwy warunek w `_zatrzymaj_maszyne` |
| A03-13 | N | W06 | `akcje_zadan`: rozpoznanie zadania kosza po `kosz.NAZWY_CZASOMIERZA` (stary identyfikator; W02 zakłada alias nowej nazwy) |
| A03-14 | N | W01 | `opisy_uslug.opisz_kontener`: dopasowanie po członach nazwy i pełnych słowach |
| A03-15 | N | W02 | `zdrowie_dyskow`: `shutil.which("smartctl")` przed wywołaniem; rozróżnienie brak programu / błąd uruchomienia |
| A03-16 | N | W05 | docstring `punkty_kopii.przywroc` zgodny z kodem |
| A03-17 | N | W04 | `dodawanie_serwerow._wymagaj_konta_ssh()`; docstring na początku funkcji |
| A03-18 | N | W06 | `_walidacja_caddy_przez_sudo` przez `k.uruchom`, docstring o działaniu; W04 dodaje publiczne `sasiedzi.dziala_jako_root` (stare `_dziala_jako_root` zostaje jako alias dla testów) |
| A03-19 | N | W13 | jedno źródło polecenia „poza piaskownicą” (`poza_sandbox.POLECENIE`, `uruchom`) w `kopie`, `akcje_zadan`, `aktualizacje` |
| A03-20 | N | W13 | duplikaty `ETYKIETY_STANU`, `STANY_PO_POLSKU`, ścieżki programu, `_iso` — jedno miejsce, importy |
| A03-21 | N | W19 | `wyciszenia_alarmow`, `historia_alarmow`: `pliki.zapisz_atomowo` (z `fsync` po A02-06) zamiast prywatnych kopii |
| A03-22 | N | Odłożone | fala 3 (rejestr odczytów W13 i adapter W17 równolegle) |
| A03-23 | N | Odłożone | §1.3 |
| A03-24 | N | W05 | publiczne nazwy dla używanych na zewnątrz: `eksplorator.punkt_montowania`, `odmowa_systemu`, `kosz_wpisy.odczyt_montowan`, `odkoduj_montowanie` (prywatne zostają jako aliasy); W02 `sesje.rekordy`, `rekord_procesu`, `ostatni_slad`, `kontenery.PolaczenieUnixowe`; W04 `zadania_szczegoly.odmowa`, `sasiedzi.dziala_jako_root`; konsumenci przełączają w fali 3 |
| A03-25 | N | W02 | usunąć `OKNO_SREDNIEJ_CPU_S`, `MAKS_WIEK_CACHE_SRODOWISKA`, parametr `zakoncz_dozwolone(…, p)`; W01 `opisy_uslug._nexus_1(…, opis_systemd)`; W06 `procesy_lista.odczytaj_zywe(k, parametry)` |
| A03-26 | N | W04 | `akcje_zarzadzania.py:25-29` opis słowny zamiast F-B2/3/4; W01 `opisy_uslug.py:180`; W02 `kosz.py:25`; W05 `punkty_kopii.py:686`, `uwierzytelnianie.py:69` |
| A03-27 | N | W04 | `akcje_zarzadzania.py:27`: „start do kolejki Code CLI” |
| A03-28 | N | W02 | `alarmy.py:184-193`: `poziom_pamieci`, `poziom_wymiany` |
| A03-29 | N | W02 | `alarmy.py:299`: pomijać zombie bez poprawnego `od` |
| A03-30 | N | W02 | `aktualizacje.py:222-226` docstring zgodny z miejscem zapisu |
| A03-31 | N | W02 | stałe nazwane w `porzadek`, `alarmy`, `procesy`; W04 `akcje.py:91` (`MAKS_PID`); W06 `kontenery_akcje.py:305,320` |
| A03-32 | N | Odłożone | reguły E2/E3 razem z `ruff format` w fali 3 (D-13) |
| A03-33 | N | Decyzja D-13 | E501 w fali 3 z limitem 160 |
| A03-34 | N | Odłożone | §1.3 (oczywiste `Callable` przy okazji) |
| A03-35 | N | W06 | test odczytu `procesy-zywe` na fałszywym `/proc` |
| A03-36 | N | W02 | `test_kosz` mniej plików, `test_alarmy_dzialania` mniejsze `MAKS_MINIONYCH`; W04 `test_dodawanie_serwerow` wstrzyknięty wykonawca SSH |

### A04 — pliki, terminal, połączenia, witryny, poczta, repozytorium konfiguracji
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A04-01 | W | W05 | `eksplorator.wyslij`: `rodzaj_pliku_krytycznego` celu, bufor do `MAKS_TEKST_B`, `_sprawdz_krytyczny` przed `_zapisz_obok`; większy plik krytyczny → `za-duzy` z radą; `eksplorator.js` pokazuje opis skutku w oknie „Zastąp”; test (D-52) |
| A04-02 | W | W01 | `git_repozytorium.zastosuj_cofniecie`: po `revert -n` bez zmian w indeksie `git revert --quit` (nowa funkcja `porzuc_cofniecie`); test; W10 `repozytorium_konfiguracji.cofnij` woła `odrzuc_indeks` bezwarunkowo w `except` i test „cofnięcie bez zmian, następny zapis działa” |
| A04-03 | Ś | W04 | `polaczenia._odczytaj(gniazdo, ile, bufor)`: puste `recv` → `ConnectionResetError`; długość 127 → „pierwsza wiadomość jest za duża”; testy z atrapą |
| A04-04 | Ś | W01 | `caddy_odczyt`: adresy w kilku wierszach zakończonych przecinkiem; test z przykładem z dokumentacji Caddy |
| A04-05 | Ś | W05 | `nazwy_zmienia_tylko_zaufany`: sprawdzenie `staty[0]` (zapis dla grupy/innych bez sticky); test z `0777`/`0775` |
| A04-06 | Ś | W05 | `PodstawaWyscigow.setUp`: przodek z zapisem dla innych tworzony jawnie; opis założenia w README testów (zgłoszenie do W01) |
| A04-07 | Ś | W14 | rozdział „Terminal w przeglądarce” według kodu (konto i konsole z Dostępów) |
| A04-08 | Ś | W14 | kody błędów i trasy generowane z kontraktu; wiersz `/api/konfiguracja/usun`; zdanie o katalogach MCP |
| A04-09 | Ś | W05 | słownik polskich opisów `errno` w `_odmowa_systemu`; `katalog()` sprawdza `nazwa_pliku` |
| A04-10 | N | W04 | `pliki_serwerow`: `dziennik.blad_zrodla` z końcem stderr (do 2 KB, zamaskowanym) przy kodach spoza (0, 2, 255) |
| A04-11 | N | W05 | `KRYTYCZNE`: `.socket`, `.mount`, `.path`, `.target`, drop-iny `*.d/*.conf` (weryfikacja całej jednostki na kopii katalogu) — opcjonalne M (D-53) |
| A04-12 | N | W05 | `re.fullmatch` w `terminal.WZOR_KATALOGU_STARTOWEGO`, `katalog_terminala.WZOR_KONTA`; W01 `git_repozytorium.WZOR_REWIZJI`; W10 `zarzadzanie_poczta.py:21-24`; testy z `\n` |
| A04-13 | N | W05 | `archiwum_zip._informacje`: `time.localtime` |
| A04-14 | N | W01 | `kontrola_skladni._powloka`: zdjęcie przedrostka wyrażeniem `^\S*/?(ba)?sh: `; test |
| A04-15 | N | W09 | `strony_sondy`: `QUIT`/`LOGOUT` dla `smtps`, `pop3`, `imap`, `sieve` |
| A04-16 | N | W04 | `WZOR_ID_POLACZENIA` (`polaczenia`), `WZOR_ID_KONSOLI` (`dostepy`); W08 `WZOR_ID_WYDANIA`; `KOD_ODMOWY` i `_jednostka_caddy` — jedno źródło w fali 3 |
| A04-17 | N | W05 | usunąć `terminal.MAKS_OPIS_URZADZENIA`; W04 `pliki_serwerow.LIMIT_TEKSTU_S` |
| A04-18 | N | W05 | komentarze-dzienniki `terminal.py:283`, `katalog_terminala.py:96-98`, `eksplorator.py:974`; W09 `strony_sondy.py:188`; W10 `wdrozenie_konfiguracji.py:47,60`, `zarzadzanie_poczta.py:216-217` |
| A04-19 | N | W10 | `zarzadzanie_poczta.zalacznik`: osobny komunikat o nieznanym rozmiarze; `json.JSONDecodeError` zamiast `ValueError` w `main` |
| A04-20 | N | W09 | `strony_cele._nadrzedne`: lista sufiksów publicznych wykluczonych (D-24) |
| A04-21 | N | W10 | `cloudflare_poczta.przeglad`: krótszy `timeout` stref, pula zamykana w tle |
| A04-22 | N | W05 | docstring `przemianuj_bez_nadpisania` z ograniczeniem drogi zapasowej |
| A04-23 | N | W05 | `szukaj`: pomijanie innego `st_dev`, `POMIJANE` po `realpath` |
| A04-24 | N | W05 | testy A04-01, A04-05; `test_terminal` czekanie na warunek zamiast `sleep`, asercja w `test_zamkniecie_zwalnia_miejsce`; W04 test A04-03; W01 testy A04-02, A04-04 |
| A04-25 | N | W01 | `kontrola_skladni._yaml`: PyYAML opcjonalny, udokumentowany komunikat „bez kontroli składni YAML” (D-12) |

### A05 — Danaco Config, narzędzia
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A05-01 | W | W07 | jedna funkcja miejsc nowego układu w `config_rejestr` oparta na `projekt_z_katalogu`; `config_zakres.miejsca_nowego_ukladu` z niej korzysta; testy z katalogiem `danaco-official-config`; W04 `dostepy_skutki` używa `config_git.rozbierz_plik_miejsca` zamiast `WZOR_PLIKU_MIEJSCA` |
| A05-02 | W | W07 | `config_historia._rekord` przez `rozbierz_plik_miejsca`; pathspec i `zmiana()` obejmują `danaco-users-config/danaco-*-config`; test w `test_config_uklad_kont` |
| A05-03 | W | W07 | `config_zapis._pliki_po_cofnieciu`: `GIT_CEILING_DIRECTORIES` i kontrola, że wynik różni się od wejścia; test z katalogiem danych w świeżym `git init` |
| A05-04 | Ś | W08 | słownik dawna → nowa nazwa programów hooków czytany w obu brzmieniach (`config_hooks`, `config_hooki_zainstalowane`); fikstury z dawnymi nazwami (D-25) |
| A05-05 | Ś | W08 | `costs.przetworz_plik`: wkład pliku odejmowany przy skróceniu (sumy per plik) albo pełna przebudowa w tym samym `agreguj`; test |
| A05-06 | Ś | W07 | `config_zasoby.historia`: `--diff-filter=A` → `mozna_cofnac=False` z powodem |
| A05-07 | Ś | W08 | `trial_24h_result` sprawdza wiek pliku wejścia/stan jednostki i po limicie zwraca `done` z błędem; `sprzatnij()` publiczne (podpięcie do wątku okresowego — W12) |
| A05-08 | Ś | W04 | `dostepy_akcje.sprawdz_program` dla każdego argumentu będącego ścieżką bezwzględną (D-54); opis w `ekran-dostepy.md` — W14 |
| A05-09 | Ś | W11 | trasy Danaco Too w `http/trasy/danaco_too.py` bez prywatnych metod handlera; akcje przez okno skutków — D-26 (§8) |
| A05-10 | Ś | W07 | `config_katalog`: modele i narzędzia z pliku `opcje/` z zapasem w kodzie; W14 README |
| A05-11 | Ś | W14 | README i kontrakt do stanu kodu (`render --no-trial`, limit rozmiaru doby, ścieżki hooków, `--check`); W07 docstringi `config_proba.py:5`, `config_polityka`; W08 `config_wersje.py:42` |
| A05-12 | Ś | W14 | rozdziały dla kosztów, zleceń, wydań, dostępów, kont modelu, hooków, zmiennych Danaco, Danaco Too; `ekran-dostepy.md` (stan wdrożenia, ścieżki) |
| A05-13 | Ś | W07 | (b) wspólny rekord historii z gita (`konfiguracja_code_cli/historia_git.py`), (c) jedno `_rozbierz`, (g) stałe układu w jednym miejscu, (i) `config_rejestr` jedynym źródłem miejsc; W08 (d) `plik_startowy(nazwa)`, (h) jeden `WZOR_WERSJI`; (a), (e), (f), (j) — odłożone |
| A05-14 | N | W07 | `config_akcje.przygotuj` jako słownik akcja → funkcja; `elementy_zgodnosci` (W08) jako tabela `(nazwa, funkcja)` — opcjonalne |
| A05-15 | N | W07 | (a) `_zastosuj_code_cli` bez `getattr`, (b) F401, (c) nieużywane parametry; W08 (d) `FakeHookEngine` → `testy/pomoce/atrapa_regul.py`, wstrzyknięcia zamiast globalnych przełączników; (e), (f) — D-48 |
| A05-16 | N | W07 | E741 w `config_mcp`, `config_nowe_miejsce`; F401 `config_zapis`; B017 w `test_config_uklad_kont`; W08 RUF100 `danaco_too`, `test_danaco_too` |
| A05-17 | N | W07 | `_konta` z blokadą i czasem ważności; `config_mcp._pamiec`; W08 `orders._pamiec_agentow` |
| A05-18 | N | W08 | literały serwerów/kont/ścieżek jako nazwane stałe modułu z komentarzem (do ustawień w następnej iteracji — D-56); W04 `dostepy_klucze.py:22`; W07 `config_rejestr.py:262`, `config_zakres.py:36`, `config_usluga.py:107`, `config_zmiany.py:284` |
| A05-19 | N | W08 | `config_hooks.ryzyka` obejmuje reguły usunięte; test |
| A05-20 | Ś | W08 | słowo zakazane w tekstach i identyfikatorach (`config_hooks`, `config_hooks_akcje`, `hook_engine`, `orders*`, `costs`, `config_limits`) według §2.1; W07 `config_zasoby.py:274,276`; W01 `app/danaco_diagnostic/README.md:79,84,86` |
| A05-21 | N | W08 | `costs`: `kontekst.iso`/`unix_z_iso`, podpis „doba UTC” w interfejsie (D-27); W04 `dostepy_akcje`: `wygasa` porównywane liczbowo i wymagane; W07 `config_zmienne_danaco` porównanie czasów po sekundach |
| A05-22 | N | W04 | `dostepy_skutki.py:121,129` jeden zapis tabulatora; opisy kont w `dostepy.json` z polskimi znakami — zgłoszenie do W01; W07 `ROWNOLEGLE_PROBY`; W08 `hook_engine.py:9` „makieta” |
| A05-23 | N | W08 | spójne skracanie identyfikatorów; dopisek „stawka szacunkowa” dla `basis: assumption` |
| A05-24 | N | W07 | komentarze-dzienniki w `config_git`, `config_rejestr`, `config_katalog`, `config_zakres`; W08 `config_kod`, `config_rozpoznanie`, `config_zgodnosc`, `config_wersje`, `hook_engine`, `config_hooks`; W06 `danaco_code_cli_sessions.py:40-41,248`; W01 README pakietu |
| A05-25 | Ś | W08 | `releases` czyta `etap`/`procent` z pliku zadania, zapasowo dawne rozpoznanie dziennika; W01 `release-job` zapisuje `etap`, `procent` |
| A05-26 | N | W07 | `pola_code_cli_miejsca` raz na katalog; W06 rozmiar sesji z bufora — opcjonalne |
| A05-27 | N | W07 | porządki przy A05-13/14 |
| A05-28 | N | W07 | `etapy_code_cli` jednym miejscem nazw pliku stanu i etykiet; `config_zmienne_danaco.OPISY_ZASAD` „staging”; W08 komunikat o braku stanu w `config_wersje` |
| A05-29 | N | W09 | `agenci.py` → `domeny/odwiedziny/agenci.py` z docstringiem (nazwa zostaje, P0) |

### A06 — asystent, mowa, odwiedziny, pomiar
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A06-01 | Ś | W09 | `mmdb.Dekoder.dekoduj` łapie `TypeError`, klucz nie-tekst → `BladBazy`; `aktualizuj()` traktuje każdy wyjątek sprawdzania jak `BladPobierania`; test |
| A06-02 | Ś | W10 | `os.fchown` wewnątrz `with` w `_zapisz` i `Zalaczniki.zapisz`; test z dowiązaniem |
| A06-03 | W | Decyzja D-28 | zerwane połączenie nadal kończy odpowiedź (zachowanie zamierzone); W14 dokumentuje |
| A06-04 | Ś | W09 | `search_console`: import `cryptography` leniwy w `KontoUslugi.zlozony_jwt`; kontrola w `sprawdz` — W04 (A02-09) |
| A06-05 | Ś | W10 | `asystent_mowa._uruchom_z_wejsciem`: `stderr=PIPE`, pierwsze 2000 B zamaskowane do `dziennik.ostrzezenie`; test |
| A06-06 | N | W09 | `odwiedziny_zapytania.szereg`: `range(24)` |
| A06-07 | N | W10 | usunąć `MAKS_ROZMOW` |
| A06-08 | N | W10 | `sprawdz_ustawienia_miejsca`; usuwanie dawnego pliku — zgłoszenie do W01 (instalator), kod zostaje do fali 3 |
| A06-09 | N | W10 | jedno źródło `WZOR_GLOSU`, `WZOR_ROZMOWY`, kodów SSH, `SasiadMowy`, `polecenie_piper`; W09 `odwiedziny_zapytania` importuje `nastepny_dzien`, `polaczenie_odczytu` ze wspólnymi pragmami |
| A06-10 | N | W09 | `geolokalizacja._pobierz_miesiac`: przywrócenie pierwszego pliku przy błędzie drugiego |
| A06-11 | N | W09 | `odwiedziny`: `co_ile_s` czytane w pętli; `teraz` przekazane do `pusty_wynik_dla` |
| A06-12 | N | W10 | `mowa_google`: usunąć parametr `jezyk`, jeden `env`, lista głosów poza blokadą |
| A06-13 | N | W10 | `asystent_miejsce.z_danych`: `RuntimeMaxSec` z sufiksami `s/min/h` albo czytelny błąd; test |
| A06-14 | N | W09 | host i ścieżka aplikacji jako nazwane stałe z komentarzem; słownik `ASN_MOBILNE` z nazwami operatorów (pole ustawień → §8) |
| A06-15 | N | W10 | osobny komunikat dla `error_max_turns` |
| A06-16 | N | W10 | „root” → „konto usługi” w komentarzach `asystent_rozmowy`, `asystent_ustawienia`; W09 `search_console.py:4`; W14 README |
| A06-17 | N | W14 | siedem zdań README o asystencie; W01 docstring `ustawienia.py:302`; W10 `app/asystent/README.md` |
| A06-18 | N | W10 | podstawy testów asystenta: `mock.patch.object(asystent, "moze_zmieniac_wlasciciela", return_value=False)` (i `asystent_zalaczniki`); jeden test ścieżki `chown` na istniejącym koncie |
| A06-19 | N | W10 | asercja w `test_instrukcja_domyslna_przechodzi_walidacje`; nowe testy A06-02/05/13; W09 nazwa testu `komorkowej`, test A06-01/06 |
| A06-20 | N | W09 | `app/pomiar/README.md`: wymaganie `connect-src 'self'` |
| A06-21 | N | W10 | `przejmij_pozostalosci` tylko przy pierwszym użyciu po starcie; łączny limit załączników — D-50 |
| A06-22 | N | W09 | usunąć zbędne alternatywy w `zrodla_ruchu`; typ „asystent AI” — odłożone (decyzja właściciela) |
| A06-23 | N | W10 | zostaje (D-58: bez zmian); docstring opisuje zamiar |
| A06-24 | N | W10 | odczyt `_ostatnie_konto` pod blokadą; losowy przyrostek nazwy jednostki próbnej |

### A07 — interfejs: szkielet i komponenty podstawowe
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A07-01 | W | W09 | `ustawAtrybuty` oznacza węzeł z `wartosc`; `uzgodnijWezel` przypisuje `value` dla `INPUT`/`TEXTAREA` (gdy nie ma fokusu) i `selected` dla `OPTION`; test modelu w Node (`modele_js`) + scenariusz „Wyczyść” (zgłoszenie do W03 `scenariusze.cjs`), test profilu — W05 |
| A07-02 | Ś | W09 | `.dziennik-zadania.blok-polecenia` z własną specyficznością; nowy `testy/jednostkowe/interfejs/test_kaskada_klas.py` z listą 14 zamierzonych par (nowa para blokuje test); zapis listy w `szablon/README.md` — zgłoszenie do W03 |
| A07-03 | Ś | W03 | komentarz CSP w `strona.py` i `szablon/README.md` o pakietach na żądanie i `blob:` (D-18) |
| A07-04 | Ś | W09 | `ilosc()`/`mnoga()` w `zaznaczanie-hurtowe.js`, `telefon.js`, `szukaj.js` |
| A07-05 | Ś | W15 | generator `narzedzia/interfejs/readme_komponentow.py` (importerzy, eksporty, wykaz = `ls`), test `test_readme_komponentow.py`; poprawki (d)–(e); W09 w fali 1 `wspolne/README.md:21` (f) |
| A07-06 | Ś | W09 | usunąć `export` bez importera i `akcjaNaprawy`; klasy-widma; 13 opisów podłączone (`OPISY.obszary.*` jako opisy nagłówków obszarów) albo usunięte; W05 `profil.zastosujWielkoscTekstu`; W03 9 zmiennych `motyw.css` (zgłoszenie) |
| A07-07 | N | W09 | `panel-nawigacji-temat-grupy` |
| A07-08 | Ś | W16 | `.k-etykieta`/zmienne typografii etykiet w ≥ 8 arkuszach; `.tylko-czytnik`; usunięcie duplikatów `[hidden]`, `:focus-visible`; scalenie `@media` |
| A07-09 | N | W09 | klucze `rola:`, `klasa:`, `etykieta:`; `ustawAtrybuty` ostrzega w testach o `role`/`class`/`aria-label` |
| A07-10 | N | W09 | komentarze nagłówkowe `naglowek.js:42`, `naglowek-strony.js:5`, `stan-polaczenia.js:9`, `pakiet-na-zadanie.js:101`, `szukaj/README.md:4`; W03 `skladanie_interfejsu.py:28`, `test_pakiety_na_zadanie.py:11,47`, `test_strona.py:22`; W10 `asystent-stale.js:86` |
| A07-11 | Ś | W04 | `okno-naprawy`: fokus na tytule okna (`tabindex=-1`), „Wykonaj” osiągalny Tabem (D-34) |
| A07-12 | N | W09 | `asystPobierzStanGdyPotrzebny()` z `rysujPolaczenie` do `cykl()` w `komunikacja.js` |
| A07-13 | N | W09 | unieważnianie list w `poZmianieAdresu`, nie w `zbudujWidok` |
| A07-14 | N | W09 | pola `app.zrodloStanu`, `serwerUslugi`, `cyklTrwa` zadeklarowane w `stale.js`; test zbioru kluczy |
| A07-15 | N | W03 | `index.html:124` dwa wpisy w osobnych wierszach (generator robi to sam) |
| A07-16 | N | W16 | wspólny kontener dolny komunikatów albo `bottom` z zmiennej |
| A07-17 | N | W16 | etykiety 0,75 rem (D-37) |
| A07-18 | N | W16 | `szukaj.css`: tło zaznaczenia z `--powierzchnia-*`, zmienne promieni |
| A07-19 | N | W16 | `position: sticky` do `obszary.css`; pomoc używa `uklad-obszaru` |
| A07-20 | Ś | W03 | `test_pakiety_na_zadanie`: nazwy importowane z programu nie są deklarowane w pakiecie; `test_szablon_funkcje` sprawdza obecny tekst; `scenariusze.cjs`: `waitForFunction` zamiast pauz 500 ms, zegar zamiast 5 600 ms; scenariusz A07-01 (zgłoszenie W09) |
| A07-21 | N | W09 | `dataGodzina`: w trybie z pliku daty bezwzględne (D-38); porównanie dni przez `fDzien` |
| A07-22 | N | W09 | `szczegoly.js:394` „GB (dziesiętne)”; stała liczba miejsc w kolumnach procentowych |
| A07-23 | — | W08 | słowo zakazane w `config-orders`, `config-hooks`, `config-costs` (= A09-01); `historia-napraw.js:78` — W04 (A08-02); `komponenty/README.md:43` — W15 |
| A07-24 | Ś | W09 | komunikaty `pakiet-na-zadanie.js` po polsku; `blad.message` do `console.error` (D-39) |
| A07-25 | N | W05 | `logowanie.js`: dwa zdania zamiast zamiennika „naprawczym” |
| A07-26 | N | W09 | `pulpit.js` buduje kartę „Brak łączności” przez `kartaAlarmu` z `alarm.js` (istniejący eksport) albo zgłoszenie do W02 o wariant |
| A07-27 | N | Odłożone | §1.3 (fala 3) |
| A07-28 | N | W09 | `nowa-wersja.js`: odstęp 5–10 s albo sprawdzanie przy zdarzeniach |
| A07-29 | N | W09 | `szukaj.js:24`: zapis `̀-ͯ` |
| A07-30 | N | W04 | `okno-naprawy`: konteksty podają `tytulSukcesu`/`tytulBledu`, domyślne neutralne (D-33); W09 `szukaj.js:32-35` podaje tytuły |

### A08 — interfejs: obszary serwera i zarządzania
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A08-01 | Ś | W06 | `procesy.js`: odpytywanie żywotności i porządku pomija serwer wyłączony/niedostępny (`kontekstSerwera` z `serwery.js`); `blokPorzadku` pokazuje informację zamiast błędu |
| A08-02 | Ś | W04 | `historia-napraw.js:78`: „Zlecenie w kolejce Code CLI”; `komponenty/README.md` wiersz `config-orders/` — W15 |
| A08-03 | Ś | W06 | `komponenty/uwierzytelnienia/README.md` w układzie z wykazem i eksportami |
| A08-04 | Ś | W02 | `pamiec.js`: jedna funkcja `ruchWymiany(m)` (suma we + wy) w ocenie, zdaniu i statystyce |
| A08-05 | Ś | W02 | `kontenery.py:141`: brak Dockera → `dostepne: true, lista: [], uwaga: "…"`; awaria Dockera → `dostepne: false` (D-41); W06 `kontenery.js` czyta `uwaga`; werdykt pulpitu (`serwery.js`) bez zmian w tej iteracji |
| A08-06 | Ś | W02 | `CZASY_WYCISZENIA_ALARMU` z gotową frazą z przyimkiem (`okres`); „Wycisz alarm ” + `c.okres` w `alarmy.js`, `alarmy-dzialania.js` |
| A08-07 | Ś | W06 | `procesy.js:297-301,326-327`: zdania z okna pojedynczego, bez SIGTERM/SIGKILL/pidfd |
| A08-08 | Ś | W06 | `kontenery.js`: ryzyko hurtowe z `krytyczny` jak w procesach i usługach |
| A08-09 | Ś | Odłożone | §1.3; W04 poprawia docstring `test_narzedzia_napraw_przegladarka.py:1` |
| A08-10 | N | W02 | `dyski.js`: `niedostepna(st.dyski)` i lista z `st.dyski.lista` |
| A08-11 | N | W06 | `kontenery.js:361`: etykieta stanu z `STANY_KONTENEROW` |
| A08-12 | N | W06 | `maszyny.js:142`: suma `strefa.wolne_gniazda` |
| A08-13 | N | W02 | `pamiec.js:62-67`: segment podręczny `max(0, razem − uzyte − wolne)` albo opisy zgodne z `MemAvailable` |
| A08-14 | N | Odłożone | §1.3 (W16, jeśli zmieści) |
| A08-15 | N | Odłożone | §1.3 (W16, jeśli zmieści) |
| A08-16 | N | Odłożone | §1.3 |
| A08-17 | N | W02 | `zadania.js`: „Harmonogram”, „Harmonogram nie działa”, „Plik harmonogramu” (D-22); W09 `dla-obszarow.js:11` |
| A08-18 | N | W06 | `dzienniki.js`: „Usługa (puste: cały system)”, podpowiedzi bez „jednostka”; W02 `uslugi.js:127` |
| A08-19 | N | W02 | `pamiec.js`, `wykres.js`: „Pamięć zapasowa (swap)” raz, dalej „Pamięć zapasowa”; dymek „stron pamięci (4 KiB) na sekundę”; W06 `procesy.js:118` |
| A08-20 | N | W06 | `kontenery.js`: „Zatrzymane”, „Ponowne uruchomienia”, „woluminy” (także `kontenery_akcje.py:315`); W02 `uslugi.js:296`; W08 `danaco-too.js:95` |
| A08-21 | N | W04 | `historia-napraw.js:108`: „potwierdzenie niezgodne” |
| A08-22 | N | W02 | `uslugi.js:203-204`: słownik gotowych zdań na akcję; dopisek o krytycznych tylko dla akcji niszczących |
| A08-23 | N | W02 | `uslugi.js:115,117`: uzupełnić „Wymaga potwierdzenia.” i „Ryzyko: …” |
| A08-24 | N | W04 | `historia-napraw.js:375`: `fDzien.format(Date.now())` |
| A08-25 | N | W06 | `dzienniki.js:122-123`: `dataGodzina`, ważność słowami |
| A08-26 | N | W15 | README obszarów generowane (importerzy, eksporty); wiersz `kontenery/` w `komponenty/README.md` |
| A08-27 | N | W06 | `procesy.js`: usunąć `export` z `elementProcesu`, `akcjaZakonczProcesy`, `zaznaczanieProcesow` |
| A08-28 | N | W08 | `danaco-too.js`: szczegóły techniczne do dymków, „Tryb awaryjny…” (D-55); W06 `uwierzytelnienia.js:48,53,64` |
| A08-29 | N | W06 | `witryny.js:87` „adres z gwiazdką (*.domena)”, `maszyny.js:159-160` „archiwum (plik .tar.gz)”; W02 `kosz.js:323`, `dyski.js:110,116,216`; W04 `centrum-napraw-ladowanie.js:55,65` |
| A08-30 | N | W02 | `procesor.js:82`, `pamiec.js:115`: nagłówek „Procesor” |
| A08-31 | N | W06 | `zapora.js`: „Reguła Fail2ban”, „Omija zaporę”, UFW objaśnione w dymku; W04 `historia-napraw.js:205` |
| A08-32 | N | W02 | `procesor.js:48,64`: fragmenty tylko przy znanych wartościach |
| A08-33 | N | W06 | `maszyny.js:124`: `bajty(strefa.wolne_gb * 1e9)` albo dopisek |
| A08-34 | N | Odłożone | §1.3 |
| A08-35 | N | Odłożone | §1.3 (fala 3 z A07-27, A09-08) |

### A09 — interfejs: narzędzia, Danaco Config, repozytorium konfiguracji
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A09-01 | W | W08 | teksty w `config-hooks.js`, `config-orders.js`, `config-costs.js` (14 miejsc + komentarze + README) według §2.1; W07 dodaje do `danaco-config.cjs` sprawdzenie `!/silnik/i` w `#widok` dla `#/danaco-config/hooki`, `#/zlecenia`, `#/koszty` |
| A09-02 | W | W09 | `nowa-wersja.js`: `zarejestrujBlokadePrzeladowania(fn)` i `BLOKADY.some(...)`; W07 `wczytajSzkic` komunikat zamiast milczenia, `przygotujStan` komunikat przy nowej wersji z niezapisanymi zmianami; rejestracje w komponentach `config-*`, `konfiguracja-edycja`, `dostepy`, `konta-modelu`, `zlecenia` — W15 (fala 2) |
| A09-03 | W | W03 | `test_modele_js`: lista plików `*.test.mjs`, `--test-reporter=spec`, asercje zgodne z Node 20 i 22; README testów (zgłoszenie W01) |
| A09-04 | Ś | W07 | `PROSTE_JSON` z kluczem `miejsce|id` albo `clear()` przy zmianie miejsca; test w `config-code-cli.cjs` |
| A09-05 | Ś | W07 | `odswiezWidok()` w każdym `oninput` (`config-mcp`, `config-podagenci`, `config-polityka`, `config-nowe-miejsce`); `blokPodgladuZasobu` czyta `stan.podglad` w chwili kliknięcia; W08 `config-accounts`, `config-costs`, `config-orders` |
| A09-06 | Ś | W07 | `plakietkaRyzyka(ryzyko)` w `wspolne/elementy-config.js` użyta w `config-edycja`, `config-podglad-zasobu`; `danaco-config.cjs:186` → „Ryzyko: średnie”; W08 `config-hooks.js:563`, `config-releases.js:211` i W04 `config-dostepy.js:356` lokalnie przez `ETYKIETY_RYZYKA` z `wspolne/dla-obszarow.js` (fala 3: wspólna funkcja) |
| A09-07 | Ś | W15 | README komponentów generowane (lista 20 README); W09 `wspolne/README.md:22`, `odwiedziny/README.md` Wykaz; W07 `config-zmienne-danaco/README.md` układ, `config-nowe-miejsce.js:65`; W10 `asystent-plik-wejscie/README.md:7` |
| A09-08 | Ś | W07 | `config-zmienne-danaco.js:174` własna klasa listy; `zakladka-config.js:84` własna klasa; reszta (wlasciwosci, przywracanie-kopii, uprawnienia, poczta, odwiedziny, edytor, pasek-wierzch) — odłożone (fala 3, §1.3) |
| A09-09 | Ś | W08 | polskie identyfikatory w `config-hooks.js`, `config-hooks-data.js` (71 funkcji, 18 stałych, `hooksState`, identyfikatory elementów), `config-orders.js`, `config-releases.js`, `config-costs.js`, `config-accounts.js` (przyrostki → przedrostki); katalogi 6 komponentów — W15 (fala 2) |
| A09-10 | Ś | W08 | żargon w tekstach `config-hooks`, `config-accounts`, `config-releases`, `config-wersje`, `config-alarmy`, `config-raport`, `config-uruchomienia` według §2.1 i tabeli A09 rozdz. 4; W07 `config-polityka`, `config-mcp`, `config-instrukcja`, `config-edycja`, `config-miejsce`, `config-code-cli`, `config-zasoby`, `config-zmienne-danaco`, `config-podagenci`; W05 `wlasciwosci`, `przywracanie-kopii`, `uprawnienia`; W09 `odwiedziny`; W10 `ustawienia-asystenta`, `repozytorium-konfiguracji`, `konfiguracja-plik`; W04 `config-dostepy` |
| A09-11 | Ś | W09 | teksty: `widoki.js:26`, `szukaj.js` — „konfiguracja miejsc Code CLI” (zakładka Danaco Config) vs „Pliki konfiguracji serwera” (repozytorium); W10 `repozytorium-konfiguracji` teksty; W04 kicker okna z nazwą repozytorium (D-42); przedrostki w kodzie bez zmian |
| A09-12 | Ś | W07 | `danaco-config.cjs:46` liczba kart z `KARTY_CONFIG`, `:186`; `stub-config.cjs` rozszerzony o odczyty zasobów z `dane_config.py`; nowe scenariusze podkart i narzędzi — odłożone (§1.3) |
| A09-13 | Ś | W10 | budowa widoków asystenta (`asystBuduj*`, menu, przeciąganie, załączniki, dyktowanie) do `komponenty/asystent/asystent-widok.js`; w `ustawienia-asystenta` zostaje okno ustawień; komentarze o Nexusie usunięte; README obu |
| A09-14 | N | W09 | `pakiet-na-zadanie.js` porównuje `odp.dane.wersja` z wersją strony i przy różnicy zgłasza `nowa-wersja`; komentarz CSP — W03 (A07-03) |
| A09-15 | N | W07 | jedna `WAGA_STATUSU`, `wyborAutora` w `elementy-config.js`, usunąć `pokaz`, `widokRoznic` w historii zasobów, jeden komunikat o przycięciu; W08 `hooksDiffRows` → `rozbierzRozniceZunifikowane` + `widokRoznic`; W09 `polaczonyZUsluga()` w `stale.js` (konsumenci — fala 3) |
| A09-16 | N | W07 | 7 martwych klas `config-code-cli.css`; eksporty bez importera w `config-*`; W10 `konfiguracja-model.js`; W09 `odwiedziny-adresy.js`; W08 `HOOKS_PATH` |
| A09-17 | N | W07 | `config-nowe-miejsce.js:65`, `config-instrukcja.js:102`, `konfiguracja-historia` (W10), `config-code-cli.css:2`; W08 `config-uruchomienia.js:46`, `config-hooks.js:396`; W09 `pakiet-na-zadanie.js:4,7`; W03 `index.html:124`; W05 `eksplorator.js:183,604` |
| A09-18 | N | W08 | `aria-current` zamiast `aria-selected` w tabelach, `rola:`/`opis:`, `hooksTouch` przez stan + `odswiezWidok()`; W04 `config-dostepy.js` `rola:` |
| A09-19 | N | W07 | `uniewaznijDaneConfig` zeruje `pamiec.katalog`; W10 `uniewaznijKonfiguracje` woła `uniewaznijDaneConfig()` |
| A09-20 | N | W07 | kody planów w README `config-publikacja`, `config-polityka`, `config-historia-zasobow`, `config-instrukcja`, `config-mcp`, `config-podglad-zasobu`, `config-nowe-miejsce`, `config-model.js:10`; W09 `pakiet-na-zadanie.js:10`; W08 `config-orders.js:17`, `config-costs.js:15`, README obu; W05 `eksplorator.js:185` |
| A09-21 | N | W08 | `config-orders.js:352` bez „Wersja 1:”; `config-accounts.js` serwer zapisu z odpowiedzi; W07 `config-code-cli.js:698` z powodem, `ETYKIETY_RODZAJOW["model-accounts"]` |
| A09-22 | N | W10 | poczta: bez żądań na serwerze z `poczta: false` w stanie; eksplorator ZIP przy wielu plikach — odłożone |

### A10 — testy, narzędzia, konfiguracja, dokumentacja
| Nr | Waga | Pakiet | Zakres naprawy / uwaga |
|---|---|---|---|
| A10-01 | K | W01 | `ustawienia.py`: `NAZWY_PLIKU_USTAWIEN = ("ustawienia.json", "settings.json")`, `sciezka_ustawien()` wybiera istniejący (pierwszeństwo `ustawienia.json`), `SCIEZKA_USTAWIEN` jako wartość zgodna; instalator i `-wydanie` tą samą regułą (`WYBOR_USTAWIEN` sprawdza obie nazwy w obu katalogach); test instalacji próbnej; W04 `uruchom.sh:19`, `dodawanie_serwerow.py:50-51` tą samą regułą (D-11) |
| A10-02 | W | W01 | `podstawa.py`: konto próbne przez `testy/pomoce/konta_systemowe.py` (atrapa `pwd.getpwnam`/`grp.getgrnam` dla brakującego konta, włączana w `PrzypadekZKatalogiem`); `test_instalator_serwer_akcji` `skipUnless(shutil.which("rsync"))`; sekcja „Wymagania środowiska” w `testy/README.md`; W04 `test_dostepy.TestKluczy` `skipUnless(ssh-keygen)`; W03 `test_serwer`; W05 `test_kopiowanie` (`mountinfo` podstawione), `test_wyscigi`; W10 `test_asystent*` (A06-18) |
| A10-03 | W | W01 | instalator: układ liczony pod `$KORZEN` w trybie próbnym (albo `--katalog-serwera`); `test_instalator_uklad` bez `skipUnless` |
| A10-04 | Ś | W18 | `testy/pomoce/przegladarka.py`: `srodowisko_przegladarki`, `uruchom_scenariusz`; 21 plików przeglądarkowych po kilka wierszy; stałe ścieżek w jednym miejscu |
| A10-05 | Ś | W18 | `app/testy/package.json` + lock z `playwright`, `axe-core`; `NODE_PATH` domyślnie `testy/node_modules`; `.gitignore` (zgłoszenie W19) |
| A10-06 | Ś | W01 | łatka i odbiorca dziennika w `testy/pomoce/srodowisko.py` wołanym z `testy/__init__.py` (bez E402); `usluga_probna.py` — bez zmian (import przez alias) |
| A10-07 | Ś | W18 | `testy/pomoce/atrapy.py` z jedną wersją `FalszywyResolwer`, `FalszywyDocker`, `FalszywePolaczenie`, `FalszywiSasiedzi`, `UrzadzenieProbne`; przełączenie importów w testach-właścicielach (W18 edytuje tylko te pliki, które nie są w zakresie W11–W17: lista w briefie); W08 `FakeHookEngine` → `pomoce/atrapa_regul.py` (fala 1) |
| A10-08 | Ś | W06 | `test_dyski_szczegoly` `addCleanup(p.stop)`; W04 `test_serwer_naprawczy`; W05 `test_eksplorator`; W01 `test_pamiec_procesu`, test porządkowy „po discover `mock._patch._active_patches` puste” (W18) |
| A10-09 | Ś | W18 | wykaz `testy/README.md` generowany z docstringów; `test_readme_testow` |
| A10-10 | N | W18 | `przegladarka/README.md`: 3 brakujące wiersze, dokończone zdania |
| A10-11 | N | W01 | `test_rownolegle`: każdy klucz `PROCESY_PRZEGLADARKI` ma plik; każdy scenariusz z `przejmij(` ma wpis |
| A10-12 | N | W07 | usunąć martwy `skipTest` w `test_config_code_cli_zapis.py:562-563` |
| A10-13 | N | W01 | `pyproject.toml` z `[tool.ruff]` (reguły jak dziś + `per-file-ignores` dla testów), krok `ruff check app` w `przygotuj_wersje()`, `testy/__init__.py` E402; W07 B017/F401/E741; W08 RUF100/F401 |
| A10-14 | N | W04 | `test_usluga`: `czekaj(...)` zamiast `sleep`, stała lista chwil z `subTest`; W05 `test_terminal`; W06 `test_zakonczenie_grup`; W03 `scenariusze.cjs` pauzy (A07-20) |
| A10-15 | Ś | W01 | `test_opis_akcji.py`, `test_tokeny_kont.py`; W07 `test_etapy_code_cli.py`; scenariusze komponentów bez testów — odłożone (§1.3) |
| A10-16 | Ś | W10 | `test_asystent.py` podzielony na 3–4 pliki według klas; podkatalogi testów — fala 3 (D-49) |
| A10-17 | N | W04 | `e2e/README.md` „Wymagania”; komentarz `uruchom.sh:5` bez „admin” |
| A10-18 | W | W01 | instalator: zmienne `KONTO_WLASCICIELA`/`KONTO_SSH` zamiast literałów `admin` (`install -o`, `id -u`, komentarz 677); `app/README.md:9,15`; W14 README korzenia, `ekran-dostepy.md`; W04 `uruchom.sh:5` |
| A10-19 | Ś | Decyzja D-47 | gałęzie dawnych układów zostają do potwierdzenia stanu serwerów |
| A10-20 | Ś | W01 | heredoc `krok_ustawienia` → `ustawienia/scalanie.py` (`scal(zywe, startowe, …)`, `python3 -m danaco_diagnostic.ustawienia.scalanie`) z testami; programy w `-wydanie` → `app/narzedzia_wydania.py`? — opcjonalne (jeśli nie, zostaje) |
| A10-21 | Ś | W01 | `sciezka_ustawien()` w Pythonie jako jedyna reguła; instalator i `-wydanie` wołają `/usr/bin/python3 -c 'from danaco_diagnostic.ustawienia import sciezka_ustawien; …'` tam, gdzie pakiet jest dostępny, inaczej ta sama reguła powłoki; `uruchom.sh`/`dodawanie_serwerow` — W04 (reguła powłoki) |
| A10-22 | N | Zadłużenie | podpolecenia narzędzia wydań angielskie (kontrakt, D-04) |
| A10-23 | Ś | W01 | instalator: katalog usług `-o root -g root` albo zmienna konta (c); `--korzen` blokowany pod `sudo` (b); `accept-new` dla „Dodaj serwer” — D-20 |
| A10-24 | Ś | W01 | komentarz w szablonie o `WatchdogSec` 90 s + 120 s bez postępu; W14 tabela limitów jednostki w `instalacja-i-wydania.md`; źródło prawdy jednostek — D-16 |
| A10-25 | N | W01 | `release-job:57`: `if proces.stdout is None: raise RuntimeError(...)` |
| A10-26 | Ś | W01 | `[tool.ruff]` w `pyproject.toml`, `[format]`, `per-file-ignores`; E501 → fala 3 (D-13) |
| A10-27 | N | W01 | `pyproject.toml`; brak CI/haka — D-46 |
| A10-28 | Ś | W01 | `.gitignore` zredukowany do wpisów tego repozytorium, bez komentarza-dziennika (`node_modules/` pod `app/testy/` zostaje dla A10-05) |
| A10-29 | N | W01 | `.gitleaksignore`: usunąć wpis z dawną ścieżką; `.gitleaks.toml` — odłożone |
| A10-30 | W | W14 | podział README na dokumenty E.2 (skrypt po nagłówkach, test sumy treści) |
| A10-31 | W | W14 | tabela tras z `kontrakt/trasy-api.json` (W03) |
| A10-32 | W | W14 | tabela akcji z `kontrakt/akcje.json` (W04) |
| A10-33 | W | W14 | rozdziały obsługi: Zlecenia, Wydania, Koszty i limity, Dostępy, Danaco Too, Konta modelu, Automatyzacje |
| A10-34 | Ś | W14 | `dokumentacja/ustawienia.md` z `kontrakt/ustawienia-pola.json` (W01); W01 `POLA_WYCOFANE` w `ustawienia` czytane przez instalator |
| A10-35 | Ś | W14 | tabela kodów z `kontrakt/kody-bledow.json` (W03) |
| A10-36 | Ś | W14 | tabela podpoleceń z `kontrakt/podpolecenia.json` (W04); W01 README pakietu |
| A10-37 | Ś | W14 | README korzenia (`docs/`, `.gitleaksignore`), README raportów agentów; W01 README pakietu (5 modułów) i `test_readme_katalogow`; W15 `komponenty/README.md`; W07 `config-zmienne-danaco/README.md`; W09 `odwiedziny/README.md` |
| A10-38 | Ś | W14 | `rozbudowa.md` → `dziennik-rozbudowy.md` (zamrożony) + `zaleglosci.md` (← `docs/zaleglosci.md`) + `decyzje-wlasciciela.md`; archiwum `docs/` — fala 3 (D-02) |
| A10-39 | N | W14 | czas teraźniejszy w dokumentacji, decyzje jako odwołania D-nn |
| A10-40 | N | W14 | „danymi”, „w tym czasie”, „wersja kopii (restore point)” → „punkt przywracania” (D-43) |
| A10-41 | Ś | W08 | `test_config_hooks_silnik.py` → `test_hooki_adapter_zewnetrzny.py`; `class Silnik`, zmienna środowiska, `self.silnik` według §2.1; W01 `testy/README.md:40,70,71` |
| A10-42 | Ś | W14 | słowniczek ekran/karta/podkarta/panel/okno/obszar w `obsluga-strony.md`; README komponentów — W15 |
| A10-43 | N | W01 | `test_instalator_serwer_akcji.py` → `test_instalator_serwer_naprawczy.py`; zdanie w słowniczku — W14 |
| A10-44 | N | W08 | `test_costs.py`→`test_koszty.py`, `test_orders.py`→`test_zlecenia.py`, `test_releases.py`→`test_wydania.py`, metody `test_run_order_…` itd. po polsku; `stub-*`/`mock_*` — fala 3 (D-45) |
| A10-45 | N | W14 | zdanie o śledzeniu katalogu w `dokumentacja/danaco-code-cli-config/README.md`; pakiety TSV — D-48 |

Tabele „Słownictwo i nazwy” raportów A01–A10 (ok. 230 pozycji) wchodzą w zakres właścicieli plików według §2.1 i briefów; pozycje
dotyczące kontraktu zewnętrznego — §8.

## 4. Fala 1 — pakiety W01–W10 (równoległe, baza `b630fe5`)

Liczba w nagłówku pakietu = szacowany nakład w osobodniach pracy wykonawcy (skala z tabeli pakietów P0; sesja z testami i raportem).
Wspólne dla wszystkich: lista plików własności = wiersze z `P1-wlasnosc-plikow.tsv` o danym pakiecie (pełna lista ścieżek w briefie);
pliki przenoszone należą do pakietu, który je przenosi; nikt nie przenosi testów (§1.3) ani nie edytuje `README.md` korzenia i `dokumentacja/`
(zgłoszenia do W14). Kryteria odbioru wspólne: `ruff check app` = 0; testy własnych modułów i nowe testy zielone; pełny przebieg równoległy
bez nowych nieudanych grup; `git diff --stat b630fe5...HEAD --name-only` ⊆ lista własności + pliki szkieletowe (§2.8) + raport; brak słów
zakazanych w plikach pakietu (polecenie §6.2 pkt 4; wyjątki = cudze nazwy); README każdego nowego katalogu w układzie §2.10; raport §2.7.
Nakład w osobodniach sesji agenta (orientacyjnie).

### W01 — Rdzeń, ustawienia, wspólne, bramki i narzędzia instalacji (6–7)
- **Cel**: etap 0 (bramki, pyproject, testy architektury, kontrakt ustawień/jednostek/narzędzi), etap 1 dla warstw 0–2 (`rdzen/`, `ustawienia/`, `wspolne/`), naprawa błędów rdzenia i narzędzi instalacji, rozjazd `settings.json`/`ustawienia.json`, atrapa konta `admin`.
- **Właściciel plików**: moduły `__init__`, `dziennik`, `pliki`, `kontekst`, `oczyszczanie`, `uprawnienia_uslugi`, `pamiec_procesu`, `opis_akcji`, `ustawienia`, `jednostki`, `poza_sandbox`, `wireguard`, `caddy_odczyt`, `caddy_walidacja`, `dns_publiczny`, `acl_posix`, `git_repozytorium`, `kontrola_skladni`, `poczta`, `wiadomosci`, `krytyczne`, `opisy_uslug`, `harmonogram`, `tokeny_kont`; narzędzia `danaco-diagnostic-zainstaluj`, `-wydanie`, `-release-job`; `ruff.toml`, `.gitignore`, `.gitleaksignore`; `app/systemd/*`; `diagnostic-config/*` (edytowalne tylko `README.md` i `ustawienia-*.json`); testy `__init__`, `podstawa`, `rownolegle`, `test_rownolegle`, `test_pliki`, `test_oczyszczanie`, `test_pamiec_procesu`, `test_uprawnienia_uslugi`, `test_ustawienia`, `test_config_ustawienia`, `test_jednostki`, `test_caddy_odczyt`, `test_caddy_walidacja`, `test_dns_publiczny`, `test_harmonogram`, `test_opisy_uslug`, `test_kontrola_skladni`, `test_wireguard`, `test_git_repozytorium`, `test_instalator_uklad`, `test_instalator_serwer_akcji`, `test_wydanie_ustawienia`, `test_wydanie_walidator`, `test_wydanie_zdalne`; dokumenty `app/README.md`, `app/danaco_diagnostic/README.md`, `app/testy/README.md`, `app/systemd/README.md`, `diagnostic-config/README.md`.
- **Tworzy**: `pyproject.toml`; `rdzen/{__init__,README.md,bledy,czas,teksty,polecenia,adresy_ip,wersja}.py` + przeniesione; `ustawienia/{__init__,README.md,model,domyslne,wartosci,podstawa,strony,odwiedziny,asystent,konfiguracja_code_cli,poczta,wczytanie,scalanie}.py`; `wspolne/{__init__,README.md}` + przeniesione (15); `domeny/README.md`; `narzedzia/{README.md,przenies_modul.py,architektura/graf_importow.py}`; `testy/pomoce/{__init__,README.md,podstawa,srodowisko,konta_systemowe}.py`; `testy/architektura/{__init__,README.md,test_warstwy,test_cykle,test_rozmiary,test_slownictwo,test_wyjatki,test_zapis_atomowy,test_readme_katalogow,test_aliasy,test_ruff}.py`; `testy/kontraktowe/{__init__,README.md,test_ustawienia_pola,test_jednostki_systemd,test_narzedzia}.py`, `testy/kontraktowe/kontrakt/{README.md,ustawienia-pola.json,jednostki-systemd.json,narzedzia.json}`; `testy/jednostkowe/{__init__,README.md}`, `testy/jednostkowe/{rdzen,ustawienia,wspolne}/{__init__,README.md}` z nowymi testami `test_dziennik`, `test_kontekst`, `test_poza_sandbox`, `test_opis_akcji`, `test_tokeny_kont`, `test_ustawienia_scalanie`; README `testy/jednostkowe/{interfejs,http,domeny}/` i `testy/integracyjne/README.md`.
- **Kroki**: (1) `pyproject.toml` z treścią `ruff.toml` (reguły bez zmian + `per-file-ignores`), usunięcie `ruff.toml`, krok `ruff check app` w `przygotuj_wersje()`, `test_ruff.py`; (2) A10-01 (obie nazwy pliku ustawień) + instalator + `-wydanie`; (3) `rdzen/` (podział `kontekst.py`, `rdzen/bledy.py` bez `BladAkcji`), aliasy; (4) `ustawienia/` (podział D), kontrakt `ustawienia-pola.json`, `POLA_WYCOFANE`, `scalanie.py` (A10-20); (5) `wspolne/` przeniesienia (`jednostki`→`jednostki_systemd`, `poczta`→`email_smtp`, `wiadomosci`→`wiadomosci_email`), aliasy; (6) naprawy A01/A02/A04/A10 z listy; (7) `testy/pomoce/` (`podstawa` alias, `srodowisko`, `konta_systemowe` dla konta `admin`), `testy/__init__.py` bez E402; (8) testy architektury z zapadkami zamrożonymi na stanie bieżącym; (9) README katalogów i poprawki dokumentów własnych (A01-12, A01-37, A01-47, A01-48, A05-20 README pakietu, A10-18 `app/README.md`, A10-37); (10) pełny przebieg równoległy.
- **Ustalenia**: A01-06, A01-10, A01-14 (część), A01-15, A01-17 (część), A01-20, A01-21, A01-24, A01-28, A01-30, A01-37, A01-38, A01-39, A01-41, A01-42 (część), A01-43, A01-47, A01-48, A02-02 (komentarz), A02-06, A02-09, A02-10, A02-19 (część), A02-20 (część), A02-22, A03-09, A03-14, A03-25 (część), A03-26 (część), A04-02, A04-04, A04-12 (część), A04-14, A04-24 (część), A04-25, A05-20 (README), A05-22 (`dostepy.json` na zgłoszenie W04), A05-24 (README), A05-25 (`release-job`), A06-17 (docstring), A10-01, A10-02, A10-03, A10-06, A10-08 (część), A10-11, A10-13, A10-15 (część), A10-18, A10-20, A10-21, A10-23, A10-24, A10-25, A10-26, A10-27, A10-28, A10-29, A10-34 (`POLA_WYCOFANE`), A10-36 (README), A10-37 (część), A10-41 (README), A10-43.
- **Przeniesienia**: C.2 warstwy 0–2 (24 moduły → `rdzen/`, `ustawienia/`, `wspolne/`), `testy/podstawa.py` → `testy/pomoce/podstawa.py` (aliasy).
- **Kryteria odbioru dodatkowe**: `ruff check app` = 0 na całym repozytorium (4 błędy w plikach W07/W08 naprawiają ich właściciele w fali 1; w drzewie W01 `ruff` może je jeszcze pokazywać — po scaleniu fali 1 wynik 0); `testy.kontraktowe`, `testy.architektura` zielone; instalacja próbna `--korzen` tworzy plik pod `sciezka_ustawien()`.
- **Pliki styku, których jest właścicielem**: §2.11 (rdzeń, ustawienia, narzędzia, testy wspólne, README `app/`, pakietu i testów, `diagnostic-config`).
- **Oczekiwane zgłoszenia od innych**: W04 (`dostepy.json` teksty, A05-22), W05 (`PodstawaWyscigow` założenie do `testy/README.md`), W09/W03 (`motyw.css` nie — to W03), W10 (instalator usuwa dawny plik ustawień CLI, A06-08), wszyscy (wiersze „Wymagania środowiska” testów).

### W02 — Zbieracze stanu, alarmy, aktualizacje i obszary zasobów (5–6)
- **Cel**: etap 1 dla `zbieracze/`, `domeny/alarmy/`, `domeny/aktualizacje/`; tablica `SEKCJE`; kontrakt `stan-ksztalt.json`; usunięcie odwróconej zależności alarmy→akcja i podział `aktualizacje.py`; naprawy A03 i A08 w obszarach zasobów.
- **Właściciel plików**: moduły `stan`, `trend`, `system`, `procesy`, `uslugi`, `kontenery`, `maszyny`, `siec`, `sesje`, `kosz`, `kopie`, `zadania`, `aktualizacje`, `zdrowie_dyskow`, `kontrole_zewnetrzne`, `porzadek`, `alarmy`, `historia_alarmow`, `wyciszenia_alarmow`, `powiadomienia_alarmow`, `wstrzymanie_pakietow`; komponenty `alarmy`, `alarm`, `alarmy-dzialania`, `procesor`, `pamiec`, `dyski`, `uslugi`, `zadania`, `kosz`, `kopie`, `aktualizacje`, `wykres`; testy `stan_probny.py`, 17 testów zbieraczy, `test_alarmy_dzialania`, `test_powiadomienia_alarmow`, `test_wstrzymanie_pakietow`, `test_kosz_kopie_aktualizacje_przegladarka`, `test_alarmy_dzialania_przegladarka`, `przegladarka/{kosz-kopie-aktualizacje,alarmy-dzialania,stub-kosz-kopie-aktualizacje}.cjs`.
- **Tworzy**: `zbieracze/{__init__ (SEKCJE),README.md}`; `domeny/aktualizacje/{__init__,README.md,zadanie.py}`; `domeny/alarmy/{__init__,README.md,wyciszenia_akcje.py}`; `testy/kontraktowe/test_stan_ksztalt.py`, `kontrakt/stan-ksztalt.json`; `testy/pomoce/stan_probny.py` (alias w `testy/stan_probny.py`); `testy/jednostkowe/zbieracze/{__init__,README.md}` (puste do fali 3 — tylko README i `__init__`), `testy/jednostkowe/domeny/{alarmy,aktualizacje}/{__init__,README.md}`.
- **Kroki**: (1) `stan-ksztalt.json` z `stan_probny` i test; (2) przeniesienia do `zbieracze/` (`system`→`zasoby`), aliasy, `SEKCJE` w `zbieracze/__init__.py` z `stan.zbierz_serwer` iterującym tablicę (kształt wyniku bez zmian — test); `k.sekcja_konfiguracji_code_cli` zamiast importu `config_raport` — pole w `Kontekst` to plik W01 → do fali 2 (W13); w fali 1 `stan.py` nadal importuje `config_raport` (alias); (3) podziały D: `aktualizacje` → zbieracz + `domeny/aktualizacje/zadanie.py`; `wyciszenia_alarmow` → model/odczyt + `domeny/alarmy/wyciszenia_akcje.py` (`AKCJE`, `waliduj_cel`, `przygotuj`, `wykonaj`) — `akcje_zarzadzania.MODULY` nadal importuje `wyciszenia_alarmow` (alias eksportuje nazwy akcji: alias wskazuje moduł zbieracza, który reeksportuje API akcji z `domeny.alarmy.wyciszenia_akcje`); `powiadomienia_alarmow` → `domeny/alarmy/powiadomienia.py`; `wstrzymanie_pakietow` → `domeny/aktualizacje/`; (4) naprawy A03 (procesy, porzadek, alarmy, zdrowie_dyskow, kontenery); (5) komponenty: A08-04/05/06/10/13/17/18/19/20/22/23/29/30/32, A07 słownictwo „Ostrzeżenie”; (6) testy.
- **Ustalenia**: A01-14, A01-17 (część), A01-23 (część), A03-04, A03-05, A03-06, A03-15, A03-24 (część), A03-25, A03-26 (część), A03-28, A03-29, A03-30, A03-31, A03-36, A08-04, A08-05, A08-06, A08-10, A08-13, A08-17, A08-18 (`uslugi.js`), A08-19, A08-20 (`uslugi.js`), A08-22, A08-23, A08-29 (część), A08-30, A08-32; słownictwo A03 (`MAKS_POWIADOMIEN`, `TYPY_USLUG_STALYCH`, `NAZWY_TIMERA_CZYSZCZENIA` z aliasami), A08.
- **Kryteria dodatkowe**: `test_stan_ksztalt` zielony; `stan_probny` bez zmian kształtu; grupy `test_alarmy_dzialania`, `test_kosz` krótsze.
- **Pliki styku własne**: `stan.py`, `zbieracze/__init__.py`, `stan_probny.py`.
- **Zgłoszenia**: do W09 (`serwery.js` — werdykt „brak danych” po A08-05, odłożone), do W01 (`Kontekst.sekcja_konfiguracji_code_cli` — pole wstrzyknięcia, wprowadza W19 w fali 2), do W04 (`akcje_zarzadzania.MODULY` wskazuje `domeny.alarmy.wyciszenia_akcje` — W13).

### W03 — HTTP, składanie strony, kontrakt API i manifest interfejsu (6–7)
- **Cel**: naprawy bezpieczeństwa i wydajności `serwer.py` (bez podziału), kontrakt `trasy-api.json` i `kody-bledow.json`, przeniesienie `skladanie_interfejsu`/`strona`/`aplikacja` do `interfejs/`, `manifest.json` jako źródło kolejności arkuszy, modułów i pakietów na żądanie, generowany `index.html`, `kaskada.json`, naprawa testów (Node 22, root, duplikaty nazw pakietów).
- **Właściciel plików**: moduły `serwer`, `skladanie_interfejsu`, `strona`, `aplikacja`; `app/szablon/index.html`, `app/szablon/README.md`, `style/*`, `aplikacja/**`; testy `test_serwer`, `test_konto_probne`, `test_skladanie_interfejsu`, `test_strona`, `test_szablon_funkcje`, `test_pakiety_na_zadanie`, `test_service_worker`, `test_modele_js`, `test_zrzuty_ekranu`, `zrzuty_ekranu.py`, `test_zrzuty_ekranu_przegladarka`, `test_strona_przegladarka`, `test_dostepnosc_tras_przegladarka`, `test_aktualizacja_przegladarka`, `przegladarka/{scenariusze,stub-api,kolejka,pomoce-filtrow,zrzuty,zrzuty-czas,zrzuty-stany,aktualizacja,dostepnosc-tras,service-worker}.cjs`, `testy/dane/*`.
- **Tworzy**: `interfejs/{__init__,README.md,manifest.py,katalog_komponentow.py}` + przeniesione `skladanie.py`, `strona.py`, `aplikacja.py`; `app/szablon/manifest.json`; `narzedzia/interfejs/{README.md,generuj_index.py}`; `narzedzia/kontrakt/{README.md,trasy_api.py}` (ekstraktor AST z `serwer.py`); `testy/kontraktowe/{test_trasy_api,test_kody_bledow,test_index_z_manifestu,test_kolejnosc_kaskady}.py`, `kontrakt/{trasy-api,kody-bledow,kaskada}.json`; `testy/jednostkowe/interfejs/{test_aplikacja,…}.py`.
- **Kroki**: (1) `kody-bledow.json` ze `STATUSY_BLEDOW` + test; (2) ekstraktor `trasy-api.json` (metoda, ścieżka, metoda obsługi, `sesja`, `zrodlo_strony`, `maks_tresci_b`, `dowody`, `tylko_z_sasiada`) + przegląd ręczny + test porównujący z ekstrakcją; (3) naprawy `serwer.py`: A01-01, A01-02, A01-07, A01-16, A01-27, A01-29, A01-32, A01-33, A01-36, A01-44, A01-45, A02-05, A01-17/A01-15/A02-20 teksty; (4) `test_serwer` (A01-19/A02-07), `test_modele_js` (A09-03), `test_pakiety_na_zadanie` (A07-20b), `test_szablon_funkcje`; (5) `interfejs/` przeniesienia z aliasami (uwaga: ścieżki od `__file__` do `szablon/`); (6) `manifest.json` wygenerowany z `index.html` (nazwy `komponent:<nazwa>`, arkusze, moduły, kontenery, pakiety na żądanie, zależności kaskady), `katalog_komponentow.py`, `manifest.py`, `skladanie.py` czyta pakiety z manifestu, `generuj_index.py`, `index.html` wygenerowany (identyczny poza A07-15), `kaskada.json`, testy; (7) A01-34 odciski, A07-03 komentarz CSP, `szablon/README.md`; (8) `scenariusze.cjs` pauzy (A07-20d) i scenariusz A07-01 (ze zgłoszenia W09, jeśli dotrze; inaczej W16).
- **Ustalenia**: A01-01, A01-02, A01-07, A01-14 (część), A01-15 (część), A01-16, A01-17 (część), A01-18 (komentarz), A01-19, A01-21 (część), A01-26, A01-27, A01-29, A01-32, A01-33, A01-34, A01-36, A01-44, A01-45, A02-05, A02-07 (część), A02-20 (część), A07-03, A07-06 (`motyw.css`), A07-10 (część), A07-15, A07-20, A09-03, A09-14 (komentarz), A09-17 (`index.html`), A10-02 (`test_serwer`), A10-14 (`scenariusze.cjs`); słownictwo A01/A02 (`origin`→`pochodzenie`, komunikaty 1552, 381), A07 (nazwa produktu w `index.html`/manifeście — D-30).
- **Kryteria dodatkowe**: `test_trasy_api`, `test_kody_bledow`, `test_index_z_manifestu`, `test_kolejnosc_kaskady` zielone; `python3 -m narzedzia.interfejs.generuj_index --sprawdz` = brak różnic; złożony `<style>`/`<script>` identyczny bajtowo przed i po manifeście (test migracyjny).
- **Pliki styku własne**: `serwer.py`, `strona.py`, `skladanie_interfejsu.py`, `index.html`, `manifest.json`, `style/*`, `szablon/README.md`.
- **Zgłoszenia oczekiwane**: W09 (scenariusz A07-01 w `scenariusze.cjs`, zmienne `motyw.css`, klasy `k-nadtytul`/`k-wstep` w `podstawa.css`, lista par kaskady do `szablon/README.md`), W05 (teksty „punkty przywracania” w `scenariusze.cjs`/`stub-api.cjs`), W04 (sygnatura `SerwerHTTP` bez `przez_caddy`), W02/W06/W08/W10 (komunikaty tras w `serwer.py` z ich obszarów — np. A06 pole `engine` zostaje).

### W04 — Usługa, polecenia, akcje, serwery i dostępy (6–7)
- **Cel**: naprawy `usluga.py`, `__main__.py`, `akcje.py`, `sasiedzi`, `polaczenia`, `dostepy*`; kontrakt `akcje.json`, `podpolecenia.json`; etap 1 dla `domeny/serwery/`, `domeny/dostepy/`, `akcje/historia_napraw` (bez podziału `akcje.py`); komponenty okna naprawy i narzędzi napraw.
- **Właściciel plików**: moduły `usluga`, `__main__`, `akcje`, `akcje_zarzadzania`, `odczyty_zarzadzania`, `historia_napraw`, `sprawdzenie`, `sasiedzi`, `dodawanie_serwerow`, `polaczenia`, `dostep_tunel`, `pliki_serwerow`, `poczta_serwerow`, `zadania_szczegoly`, `dostepy`, `dostepy_akcje`, `dostepy_klucze`, `dostepy_skutki`; komponenty `okno-naprawy`, `panel-akcji`, `historia-napraw`, `centrum-napraw`, `polaczenia`, `serwery-dodawanie`, `config-dostepy`; testy `test_usluga`, `test_usluga_probna`, `test_serwer_naprawczy`, `test_akcje`, `test_akcje_maszyn`, `test_historia_napraw`, `test_nazwy_akcji`, `test_odczyty_zarzadzania`, `test_sprawdzenie`, `test_sasiedzi`, `test_dodawanie_serwerow`, `test_polaczenia`, `test_dostepy`, `test_zadania_szczegoly`, `test_poczta_serwerow`, `test_historia_napraw_przegladarka`, `test_narzedzia_napraw_przegladarka`, `przegladarka/{historia-napraw,narzedzia-napraw}.cjs`, `testy/e2e/*`.
- **Tworzy**: `domeny/serwery/{__init__,README.md}` + `sasiedzi`, `dodawanie_serwerow`, `polaczenia`, `dostep_tunel`; `domeny/dostepy/{__init__,README.md}` + `model`, `akcje`, `klucze`, `skutki`; `domeny/pliki/serwerow.py`, `domeny/poczta/serwerow.py`, `domeny/zarzadzanie/zadania_szczegoly.py` (przeniesienia do katalogów cudzych domen — tylko te trzy pliki; `__init__.py` tych katalogów tworzy właściciel domeny, W04 tworzy go tylko, jeśli brak, treścią z briefu W05/W06/W10 — identyczną); (`historia_napraw.py` zostaje w korzeniu do fali 2 — pakiet `akcje/` tworzy W13, bo moduł `akcje.py` i pakiet `akcje/` nie mogą istnieć równocześnie); `testy/kontraktowe/{test_lista_akcji,test_podpolecenia}.py`, `kontrakt/{akcje,podpolecenia}.json`; `testy/jednostkowe/{akcje,usluga,polecenia}/{__init__,README.md}`, `test_main.py`; `testy/jednostkowe/domeny/{serwery,dostepy}/{__init__,README.md}`.
- **Kroki**: (1) kontrakt `akcje.json` (`AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `TYLKO_LOKALNIE`, akcje z sekretem) i `podpolecenia.json` z `zbuduj_parser()`; testy; (2) naprawy `usluga.py` (A01-04, A01-09, A01-35, słownictwo), `__main__.py` (A01-11, A01-12, A01-42), `akcje.py` (A03-12, A03-31, A02-01 część), `akcje_zarzadzania` (A03-26, A03-27), `sasiedzi` (A01-22, A01-23, A03-18 publiczne `dziala_jako_root`, A02-01 `dla=serwer`), `sprawdzenie` (A01-40, A02-09, A02-02 ostrzeżenie UID 0), `polaczenia` (A04-03, A04-16, nazwy funkcji), `pliki_serwerow` (A04-10, A04-17), `dodawanie_serwerow` (A03-17, A10-01 reguła powłoki), `dostepy*` (A05-08, A05-18, A05-21, A05-22, A05-01 część); (3) przeniesienia `domeny/serwery/`, `domeny/dostepy/`, adaptery do katalogów domen; (4) komponenty: A07-11, A07-30, A08-02, A08-21, A08-24, A08-29, A08-31, A09-06/09-10/09-18 (`config-dostepy`), słownictwo (`okno-naprawy` „Wysłano do repozytorium”, „Element krytyczny” — tylko po stronie JS; prefiks z zaplecza `krytyczne.py` to W01 → zgłoszenie); (5) testy: `test_main`, `test_dostepy` skip `ssh-keygen`, `test_dodawanie_serwerow` szybki, `test_usluga` bez `sleep`, `test_serwer_naprawczy` patch cleanup, e2e README.
- **Ustalenia**: A01-04, A01-09, A01-11, A01-12, A01-15 (część), A01-17, A01-21 (`test_main`), A01-22, A01-23, A01-26 (część), A01-35, A01-40, A01-42 (część), A02-01 (część), A02-02 (`sprawdz`), A02-09 (`sprawdz`), A03-12, A03-17, A03-18 (część), A03-24 (część), A03-26, A03-27, A03-31 (część), A03-36 (część), A04-03, A04-10, A04-16, A04-17 (część), A04-24 (część), A05-01 (część), A05-08, A05-18 (część), A05-21 (część), A05-22, A07-11, A07-30, A08-02, A08-09 (docstring), A08-21, A08-24, A08-29 (część), A08-31 (część), A09-06 (część), A09-10 (część), A09-11 (część), A09-18 (część), A10-01 (część), A10-02 (`test_dostepy`), A10-08 (część), A10-14, A10-17, A10-18 (`uruchom.sh`).
- **Pliki styku własne**: `usluga.py`, `__main__.py`, `akcje.py`, `akcje_zarzadzania.py` (`MODULY`), `odczyty_zarzadzania.py` (`ODCZYTY`).
- **Zgłoszenia oczekiwane**: W02 (`MODULY` → `domeny.alarmy.wyciszenia_akcje`), W06/W07/W08 (wpisy `MODULY`/`ODCZYTY` po zmianach nazw — nie są potrzebne dzięki aliasom), W05 (sygnatura `podpisz(..., dla=)`), W03 (`SerwerHTTP` bez `przez_caddy`).

### W05 — Pliki, terminal i właściciel (6–7)
- **Cel**: etap 1 dla `domeny/pliki/`, `domeny/terminal/`, `domeny/wlasciciel/` i `wspolne/{sciezki,zasady_kosza}.py` (podział `eksplorator.py`, cykl z `kosz_wpisy`); naprawy A04 (wysyłanie plików krytycznych, wyścigi), A02 (podpis z adresatem, limity resetu, zapis atomowy, WebAuthn), komponenty plików i logowania.
- **Właściciel plików**: moduły `eksplorator`, `kosz_wpisy`, `kopiowanie`, `archiwum_zip`, `wlasciwosci`, `uprawnienia`, `punkty_kopii`, `katalog_terminala`, `historia_sciezki`, `podglady_uprawnien`, `terminal`, `uwierzytelnianie`, `logowanie`, `klucze_dostepu`, `cbor`, `profil`, `powiadomienia_push`, `adresy_wlasciciela`; komponenty `eksplorator`, `edytor`, `element-sciezki`, `wlasciwosci`, `uprawnienia`, `przywracanie-kopii`, `tabela-plikow`, `terminal`, `samouczek`, `logowanie`, `profil`; testy `test_eksplorator`, `test_eksplorator_nazwy`, `test_archiwum_zip`, `test_kopiowanie`, `test_kosz_wpisy`, `test_wlasciwosci`, `test_uprawnienia`, `test_uprawnienia_bezpieczenstwo`, `test_punkty_kopii`, `test_katalog_terminala`, `test_historia_sciezki`, `test_konto_wejdzie_bez_roota`, `test_terminal`, `test_terminal_api`, `test_uwierzytelnianie`, `test_logowanie`, `test_kody_logowania`, `test_powiadomienia_push`, `test_ochrona_aliasow`, `test_wyscigi_dowiazan`, `test_kopie_punkty_api`, `test_wlasciwosci_api`, `test_uprawnienia_api`, `test_sciezki_przegladarka`, `test_terminal_przegladarka`, `przegladarka/{sciezki,terminal,stub-terminal}.cjs`.
- **Tworzy**: `wspolne/sciezki.py`, `wspolne/zasady_kosza.py`; `domeny/pliki/{__init__,README.md,kosz_operacje.py}` + przeniesione; `domeny/terminal/{__init__,README.md}` + `terminal.py`; `domeny/wlasciciel/{__init__,README.md}` + przeniesione; `testy/jednostkowe/domeny/{pliki,terminal,wlasciciel}/{__init__,README.md}`; nowe testy w `app/testy/` (płasko): `test_eksplorator_krytyczne_wysylanie.py` (albo w `test_eksplorator`).
- **Kroki**: (1) A04-01, A04-05, A04-06, A04-09 w `eksplorator`/testach; (2) A02-01 (`podpisz(tresc, dla=None)`, weryfikacja pola), A02-04, A02-06, A02-11, A02-12 w `uwierzytelnianie`, `logowanie`, `klucze_dostepu`, `adresy_wlasciciela`, `profil`, `powiadomienia_push` (+ import leniwy `cryptography`); (3) podział `eksplorator` → `wspolne/sciezki.py` (prymitywy), `wspolne/zasady_kosza.py`, `domeny/pliki/eksplorator.py` (operacje; cykl z `kosz_wpisy` znika), `kosz_wpisy` → `kosz_wpisy` + `kosz_operacje` (dopuszczalne), przeniesienia reszty, aliasy; (4) `domeny/terminal/`, `domeny/wlasciciel/`; (5) komponenty: A07-25, A07-06 (`profil`), A09-10 (`wlasciwosci`, `przywracanie-kopii` „punkty przywracania”, `uprawnienia`), A09-17 (`eksplorator`), A09-20, teksty A04 (`eksplorator.js` ostrzeżenie „Zastąp” z opisem skutku krytycznego); (6) testy: `test_wyscigi` (A02-07/A04-06/A10-02), `test_kopiowanie` (`mountinfo` podstawione), `test_terminal` (A04-24, A10-14), `test_eksplorator` cleanup (A10-08), `test_konto_wejdzie_bez_roota` → `test_katalog_terminala_bez_roota`.
- **Ustalenia**: A02-01, A02-04, A02-06 (część), A02-07, A02-11, A02-12, A02-17 (reeksport zostaje), A02-20 (część), A03-16, A03-24, A03-26 (część), A04-01, A04-05, A04-06, A04-09, A04-11, A04-12, A04-13, A04-17, A04-18, A04-22, A04-23, A04-24, A07-01 (test profilu), A07-06 (część), A07-25, A09-08 (odłożone poza W07), A09-10 (część), A09-17 (część), A09-20 (część), A10-02 (część), A10-08 (część), A10-14 (część); słownictwo A02 (`klucze_dostepu` komunikaty, `uwierzytelniacz`), A04 (`master`→`nadrzedny`, komunikat JSON, literówka `kopiowanie.py:126`), A09 („Restore points”, „i-węzeł”, „ACL”).
- **Pliki styku własne**: `uwierzytelnianie.py` (`BladAkcji` zostaje tu do fali 2), `wspolne/sciezki.py`, `wspolne/zasady_kosza.py`.
- **Zgłoszenia oczekiwane**: W04 (`sasiedzi.wyslij_polecenie` przekazuje `dla`), W01 (`git_repozytorium` i `system` przełączają na `wspolne.sciezki` — fala 3), W07 (`config_*` używa `eksplorator` prymitywów — fala 3).

### W06 — Zarządzanie serwerem (6–7)
- **Cel**: etap 1 dla `domeny/zarzadzanie/` (19 modułów; `danaco_code_cli_sessions` → `sesje_code_cli` + `sesje_code_cli_przebieg`, `zarzadzanie_uslugami` → `uslugi_akcje`, `akcje_zadan` → `zadania_akcje`, `dostep` → `dostep` + `dostep_wzorzec`); naprawy A03-02, A02-08/13/14/16/19, A08 w obszarach zarządzania; README `uwierzytelnienia`.
- **Właściciel plików**: moduły `konta_serwera`, `konta_bezpieczenstwo`, `zapora`, `fail2ban`, `porty_dockera`, `ochrona_adresow`, `kontenery_akcje`, `witryny_caddy`, `dziennik_systemowy`, `dyski_szczegoly`, `procesy_lista`, `zarzadzanie_uslugami`, `akcje_zadan`, `klucze_ssh`, `dostep`, `zakonczenie_grup`, `wyniki_maszyn`, `danaco_code_cli_sessions`, `tokeny_github`; komponenty `kontenery`, `procesy`, `maszyny`, `siec`, `konta`, `zapora`, `dzienniki`, `witryny`, `dostep`, `uwierzytelnienia`, `sesje-claude`, `formularz-zarzadzania`; testy `pomoce_zarzadzania.py`, 21 testów zarządzania (E.1) + `test_usuniecie_katalogu`, `test_serwer_maszyny`, 6 przeglądarkowych (`danaco_code_cli_sessions`, `kontenery_maszyny`, `uslugi_dzienniki`, `witryny_linki`, `procesy_dyski`, `bezpieczenstwo`), `przegladarka/{sesje-claude,stub-sesje,kontenery-maszyny,stub-maszyny,uslugi-dzienniki,witryny-linki,procesy-dyski,bezpieczenstwo}.cjs`, `dostep-probny.json`.
- **Tworzy**: `domeny/zarzadzanie/{__init__,README.md,dostep_wzorzec.py,sesje_code_cli_przebieg.py}` + przeniesione (19); `testy/pomoce/zarzadzanie.py` (alias `testy/pomoce_zarzadzania.py`); `testy/jednostkowe/domeny/zarzadzanie/{__init__,README.md}`; `komponenty/uwierzytelnienia/README.md`; test `procesy-zywe` (A03-35).
- **Kroki**: (1) A03-02 (okno wyłączenia), A03-18, A02-08, A02-13, A02-14, A02-16 (GitHub known_hosts), A02-19, A03-13, A03-24, A03-25, A03-31, A05-24 (`danaco_code_cli_sessions`); (2) przeniesienia z aliasami, podziały D; `KODY_BLEDOW` domeny; (3) komponenty A08-01/03/07/08/11/12/18/20/25/27/28/29/31/33 + słownictwo; (4) testy A03-35, A10-08 (`test_dyski_szczegoly`), A10-14 (`test_zakonczenie_grup`), A02-22 (`test_tokeny_github`).
- **Ustalenia**: A02-08, A02-13, A02-14, A02-16, A02-19, A02-20 (`konta_serwera`), A02-22 (część), A03-02, A03-13, A03-18, A03-25 (część), A03-31 (część), A03-35, A05-24 (część), A05-26 (opcjonalnie), A08-01, A08-03, A08-05 (`kontenery.js`), A08-07, A08-08, A08-11, A08-12, A08-18, A08-19 (`procesy.js`), A08-20, A08-25, A08-27, A08-28 (`uwierzytelnienia`), A08-29, A08-31, A08-33, A10-08.
- **Pliki styku własne**: brak (domena); `pomoce_zarzadzania.py` (używany tylko przez W06).
- **Zgłoszenia oczekiwane**: W04 (`sasiedzi.dziala_jako_root` publiczne — W06 używa starej nazwy do fali 3), W02 (`kosz.NAZWY_TIMERA_CZYSZCZENIA` — W06 używa starej nazwy), W01 (`jednostki.jednostka_caddy` — fala 3).

### W07 — Danaco Config: miejsca, zasoby, git, serwis, synchronizacja (6–7)
- **Cel**: etap 1 dla `domeny/konfiguracja_code_cli/` (serwis, akcje, git_zapis, etapy, synchronizacja, `miejsca/`, `zasoby/`); cykle A6 nr 4 (`miejsca/wartosci.py`) i nr 5 (`zasoby/rejestr_rodzajow.py`); naprawy A05-01/02/03/06/10/13/15/16/17 oraz A09 w komponentach zakładki Danaco Config i modelach wspólnych.
- **Właściciel plików**: moduły `config_usluga`, `config_akcje`, `config_git`, `config_rejestr`, `config_katalog`, `config_zmiany`, `config_nakladka`, `config_zapis`, `config_historia`, `config_nowe_miejsce`, `config_zasoby`, `config_zakres`, `config_proba`, `config_instrukcje`, `config_mcp`, `config_polityka`, `config_podagenci`, `config_zmienne_danaco`, `synchronizacja`, `etapy_code_cli`; komponenty `zakladka-config`, `config-miejsce`, `config-edycja`, `config-code-cli`, `config-zmiany`, `config-zasoby`, `config-podglad-zasobu`, `config-instrukcja`, `config-mcp`, `config-podagenci`, `config-polityka`, `config-nowe-miejsce`, `config-historia-zasobow`, `config-publikacja`, `config-zmienne-danaco`, `automatyzacje`; `wspolne/{config-model,config-dane,config-akcje,elementy-config,config-zasoby-dane,config-zasoby-akcje}.js`; `modele_js/{config-model,config-dane}.test.mjs`; testy `pomoce_config.py`, `dane_config.py`, `test_dane_config`, `test_config_code_cli_cofniecie`, `test_config_code_cli_katalog`, `test_config_code_cli_zapis`, `test_config_git_projekty`, `test_config_katalog_zmiany`, `test_config_nakladka`, `test_config_rejestr`, `test_config_zapis`, `test_config_zasoby`, `test_config_zmienne_danaco`, `test_config_uklad_kont`, `test_synchronizacja`, `test_config_api`, `test_danaco_config_przegladarka`, `test_config_code_cli_przegladarka`, `przegladarka/{danaco-config,config-code-cli,pomoce-config,stub-config}.cjs`.
- **Tworzy**: `domeny/konfiguracja_code_cli/{README.md,serwis.py (z KODY_BLEDOW),akcje.py,git_zapis.py,etapy.py,synchronizacja.py,historia_git.py}`, `miejsca/{__init__,README.md,wartosci.py}` + 7 przeniesionych, `zasoby/{__init__,README.md,rejestr_rodzajow.py}` + 8 przeniesionych; `testy/pomoce/{konfiguracja_code_cli,dane_config}.py` (aliasy `pomoce_config.py`, `dane_config.py`); `testy/jednostkowe/domeny/konfiguracja_code_cli/{__init__,README.md}`; `test_etapy_code_cli.py`.
- **Kroki**: (1) A05-01, A05-02, A05-03, A05-06 z testami; (2) ruff (A05-16, A10-12/13), A01-25, A05-15, A05-17, A05-24, A05-27, A05-28; (3) przeniesienia i podziały (`config_katalog`/`config_zmiany` → `miejsca/wartosci.py`; `config_zasoby` → `zasoby/potok.py` z `rejestr_rodzajow` i zapasowym importem `dostepy_akcje`), aliasy; A05-13 (b,c,g,i); (4) komponenty: A09-04, A09-05, A09-06 (`plakietkaRyzyka`), A09-08 (część), A09-10 (część), A09-15, A09-16, A09-17, A09-19, A09-20, A09-21 (część), A09-02 (`wczytajSzkic`, `przygotujStan` komunikaty), duplikat `kluczSzkicu`/`zapiszSzkic` → `kluczSzkicuCodeCli`/`zapiszSzkicCodeCli`, słownictwo (commit/push/hook/MCP/token/binarka/Harmonogram w `automatyzacje` OK); `config-zmienne-danaco/README.md` układ; (5) testy: `danaco-config.cjs:46,186`, `!/silnik/i`, `stub-config.cjs` odczyty zasobów (A09-12 część), `test_etapy_code_cli`.
- **Ustalenia**: A01-25, A05-01, A05-02, A05-03, A05-06, A05-10, A05-11 (docstringi), A05-13 (część), A05-14 (opcjonalnie), A05-15, A05-16, A05-17, A05-18 (część), A05-20 (`config_zasoby`), A05-21 (część), A05-22 (`ROWNOLEGLE_PROBY`), A05-24, A05-26 (opcjonalnie), A05-27, A05-28, A07-20b (duplikat), A09-01 (test), A09-02 (część), A09-04, A09-05, A09-06, A09-07 (część), A09-08 (część), A09-10 (część), A09-12 (część), A09-15, A09-16, A09-17, A09-19, A09-20, A09-21 (część), A10-12, A10-13 (część), A10-15 (`test_etapy_code_cli`).
- **Pliki styku własne**: `domeny/konfiguracja_code_cli/__init__.py` (szkielet §2.8), `wspolne/elementy-config.js`, `wspolne/config-dane.js` (W10 importuje `uniewaznijDaneConfig` — istniejące).
- **Zgłoszenia oczekiwane**: W08 (`__init__` szkielet, README domeny wymienia podpakiety `uruchomienia/`, `hooki/`), W04 (rejestracja rodzaju `dostepy` w `rejestr_rodzajow` — W12), W01 (`Kontekst.sekcja_konfiguracji_code_cli`).

### W08 — Danaco Config: uruchomienia i hooki; narzędzia (konta modelu, koszty, zlecenia, wydania, Danaco Too) (6–7)
- **Cel**: etap 1 dla `konfiguracja_code_cli/uruchomienia/`, `konfiguracja_code_cli/hooki/`, `domeny/{konta_modelu,koszty,zlecenia,wydania,danaco_too}/`; polskie nazwy modułów, funkcji i stałych (B.3); usunięcie słowa zakazanego z tekstów i identyfikatorów (115 ze 119 wystąpień); naprawy A05-04/05/07/19/25 i A09 w komponentach narzędzi.
- **Właściciel plików**: moduły `config_przechwytywanie`, `config_rozpoznanie`, `config_uruchomienia`, `config_zgodnosc`, `config_kod`, `config_raport`, `config_wersje`, `config_hooks`, `config_hooks_akcje`, `hook_engine`, `config_hooki_zainstalowane`, `config_accounts`, `config_accounts_akcje`, `config_accounts_oauth`, `costs`, `config_limits`, `orders`, `orders_actions`, `orders_supervision`, `releases`, `releases_actions`, `danaco_too`; komponenty `config-uruchomienia`, `config-alarmy`, `config-raport`, `config-wersje`, `config-hooks`, `config-releases`, `config-costs`, `config-orders`, `config-accounts`, `danaco-too`; `wspolne/config-hooks-data.js`; testy `test_config_przechwytywanie`, `test_config_rozpoznanie`, `test_config_raport`, `test_config_zgodnosc`, `test_config_code_cli_zgodnosc`, `test_config_kod`, `test_config_wersje`, `test_config_hooks`, `test_config_hooks_silnik`, `test_config_hooki_zainstalowane`, `test_konta_modelu`, `test_costs`, `test_orders`, `test_releases`, `test_danaco_too`, `przegladarka/stub-narzedzia.cjs`.
- **Tworzy**: `konfiguracja_code_cli/uruchomienia/{__init__,README.md}` + 7 przeniesionych; `konfiguracja_code_cli/hooki/{__init__ (KODY_BLEDOW),README.md}` + `reguly`, `akcje`, `adapter`, `zainstalowane`; `domeny/{konta_modelu,koszty,zlecenia,wydania,danaco_too}/{__init__,README.md}` + przeniesione; `testy/pomoce/atrapa_regul.py`; `testy/jednostkowe/domeny/{konta_modelu,koszty,zlecenia,wydania,danaco_too}/{__init__,README.md}`; testy przemianowane (`test_koszty`, `test_zlecenia`, `test_wydania`, `test_hooki_adapter_zewnetrzny`).
- **Kroki**: (1) A05-04, A05-05, A05-07, A05-19, A05-25 z testami; (2) słownik B.3 w identyfikatorach i tekstach (A05-20, A09-01, A09-09, A09-10, A10-41, A10-44), zmienna środowiska z zapasem (D-09); (3) przeniesienia z aliasami (uwaga `__file__` w `config_hooks.py:107-108`, `costs.py:110`); `FakeHookEngine` → `testy/pomoce/atrapa_regul.py`; (4) komponenty: A08-28, A09-05 (część), A09-06 (lokalnie), A09-09, A09-15 (`hooksDiffRows`), A09-16, A09-17, A09-18, A09-20, A09-21, słownictwo (token, OAuth, staging, commit, push, Effort, worktree, SDK/API); (5) testy i README.
- **Ustalenia**: A01-18 (nazwy modułów), A03-07 (nazwy modułów), A04-16 (`WZOR_ID_WYDANIA`), A05-04, A05-05, A05-07, A05-11 (`config_wersje:42`), A05-13 (d, h), A05-14 (`elementy_zgodnosci` — opcjonalnie), A05-15 (d), A05-16 (część), A05-17 (`orders`), A05-18, A05-19, A05-20, A05-21 (`costs`), A05-22 (`hook_engine`), A05-23, A05-24 (część), A05-25, A05-28 (`config_wersje`), A07-23, A08-20 (`danaco-too`), A08-28, A09-01, A09-05 (część), A09-06 (część), A09-09, A09-10, A09-15 (część), A09-16 (część), A09-17 (część), A09-18, A09-20 (część), A09-21, A10-07 (`FakeHookEngine`), A10-13 (część), A10-41, A10-44.
- **Pliki styku własne**: brak; `konfiguracja_code_cli/__init__.py` tylko szkielet (§2.8).
- **Zgłoszenia oczekiwane**: W04 (`akcje_zarzadzania.MODULY`/`SEKRETY`/`TYLKO_LOKALNIE` — nowe stałe `USTAW`, `OAUTH_KONIEC`; stare nazwy zostają aliasami, więc zgłoszenie informacyjne na falę 3), W03 (`serwer.py` importy `orders`, `costs`, `releases`, `config_accounts`, `config_limits` — aliasy; fala 3), W15 (katalogi 6 komponentów), W01 (`release-job` pisze `etap`/`procent`).

### W09 — Interfejs: moduły wspólne, komponenty podstawowe i szkielet; odwiedziny, strony, pomiar (6–7)
- **Cel**: naprawa uzgadniania DOM (A07-01), reguły D.2 w `wspolne/` (rejestr rozbiorów tras, wywołania zwrotne historii), rejestr blokad przeładowania (A09-02), słownictwo i porządek w 47 komponentach podstawy/szkieletu; etap 1 dla `domeny/odwiedziny/`, `domeny/strony/`; naprawy A06 odwiedzin, A04 stron.
- **Właściciel plików**: moduły `odwiedziny`, `odwiedziny_baza`, `odwiedziny_domeny`, `odwiedziny_klasyfikacja`, `odwiedziny_zapytania`, `odwiedziny_zbieranie`, `agenci`, `zrodla_ruchu`, `sieci_centrow_danych`, `weryfikacja_robotow`, `geolokalizacja`, `mmdb`, `kraje`, `dzienniki_caddy`, `search_console`, `strony`, `strony_cele`, `strony_historia`, `strony_sondy`, `strony_na_zadanie`; `app/pomiar/*`; `wspolne/{stale,drzewo-dom,uzgadnianie,formatowanie,oceny,opisy,trasy,historia-przegladarki,komunikacja,rysowanie-widoku,widoki,rejestr-obszarow,rejestry-zarzadzania,serwery,dla-obszarow,zarzadzanie,pakiet-na-zadanie,uruchomienie}.js`, `wspolne/README.md`; komponenty podstawy (25) i szkieletu (20: bez `okno-naprawy`, `panel-akcji`) + `odwiedziny`, `strony`; testy `odwiedziny_pomoc.py`, `mmdb_probny.py`, 13 testów odwiedzin, `test_odwiedziny_api`, 5 testów stron, `test_pomiar`, `test_pomiar_przegladarka`, `testy/pomiar/*`.
- **Tworzy**: `domeny/odwiedziny/{__init__,README.md,wizyty.py (opcjonalnie)}` + przeniesione (15); `domeny/strony/{__init__,README.md}` + `monitor`, `cele`, `historia`, `sondy`, `na_zadanie`; `testy/pomoce/{odwiedziny,mmdb_probny}.py` (aliasy); `testy/jednostkowe/domeny/{odwiedziny,strony}/{__init__,README.md}`, `testy/jednostkowe/pomiar/{__init__,README.md}`; `testy/jednostkowe/interfejs/test_kaskada_klas.py`; `modele_js/uzgadnianie.test.mjs` (jeśli moduł da się przetestować w Node bez DOM — inaczej scenariusz do W03).
- **Kroki**: (1) A07-01 + test; (2) `trasy.js` rejestr rozbiorów (`zarejestrujRozbior("odwiedziny", fn)` z `uruchomienie.js`), `historia-przegladarki.js` wywołania zwrotne, `nowa-wersja.js` rejestr blokad; (3) A07-04/06/07/09/12/13/14/21/22/24/26/28/29, A09-14, A09-11 (teksty), słownictwo A07 (lista rozdz. 3 raportu: nazwa produktu w tekstach, `panel`, `token`, `Ostrzeżenie`, `k-nadtytul`… — `podstawa.css` to W03 → zgłoszenie z aliasami klas), `polaczonyZUsluga()` w `stale.js`; (4) `domeny/odwiedziny/`, `domeny/strony/` przeniesienia i aliasy; A06-01/04/06/09/10/11/14/19/20/22, A04-15/18/20, A05-29; (5) `wspolne/README.md` (A07-05f, A09-07), `odwiedziny/README.md`; (6) testy.
- **Ustalenia**: A04-15, A04-18 (część), A04-20, A05-29, A06-01, A06-04, A06-06, A06-09 (część), A06-10, A06-11, A06-14, A06-16 (część), A06-19 (część), A06-20, A06-22, A07-01, A07-02, A07-04, A07-05 (f), A07-06, A07-07, A07-09, A07-10, A07-12, A07-13, A07-14, A07-21, A07-22, A07-24, A07-26, A07-28, A07-29, A07-30 (część), A08-17 (`dla-obszarow`), A09-02 (mechanizm), A09-07 (część), A09-10 (`odwiedziny`), A09-11, A09-14, A09-15 (`polaczonyZUsluga`), A09-16 (część), A09-17 (część), A09-20 (część), A10-37 (`odwiedziny/README.md`).
- **Pliki styku własne**: `wspolne/*.js` (18), `wspolne/README.md`.
- **Zgłoszenia oczekiwane**: W02/W06/W04/W07/W08/W10 (wpisy do rejestrów `widoki.js`, `rejestr-obszarow.js`, `trasy.js` — w tej iteracji nie przewidziano nowych widoków), W03 (zmienne `motyw.css`, klasy w `podstawa.css`).

### W10 — Poczta, repozytorium konfiguracji, asystent i mowa (6–7)
- **Cel**: etap 1 dla `domeny/poczta/`, `domeny/repozytorium_konfiguracji/`, `domeny/asystent/` (podział `asystent.py` na `usluga`/`konta`/`strumien` dopuszczalny); naprawy A06 asystenta i mowy, A04 poczty i repozytorium; wydzielenie widoku asystenta z `ustawienia-asystenta` (A09-13); podział `test_asystent.py`.
- **Właściciel plików**: moduły `stalwart`, `zarzadzanie_poczta`, `cloudflare_poczta`, `repozytorium_konfiguracji`, `wdrozenie_konfiguracji`, `asystent`, `asystent_miejsce`, `asystent_mowa`, `asystent_polecenia`, `asystent_proces`, `asystent_rozmowy`, `asystent_ustawienia`, `asystent_zalaczniki`, `mowa_google`, `mowa_rozpoznawanie`, `mowa_zdalna`; `app/asystent/*`; komponenty `poczta`, `repozytorium-konfiguracji`, `konfiguracja-drzewo`, `konfiguracja-plik`, `konfiguracja-historia`, `konfiguracja-edycja`, `konfiguracja-wdrozenie`, `asystent`, `asystent-plik-wejscie`, `pasek-wierzch`, `ustawienia-asystenta`; `wspolne/{konfiguracja-model,konfiguracja-dane,roznice-model,asystent-stale}.js`; `modele_js/{konfiguracja-model,roznice-model}.test.mjs`; testy `mock_stalwart.py`, `repozytorium_probne.py`, `test_zarzadzanie_poczta`, `test_cloudflare_poczta`, `test_serwer_poczta`, `test_repozytorium_konfiguracji`, `test_konfiguracja_api`, `test_repozytorium_konfiguracji_przegladarka`, `test_asystent`, `test_asystent_polecenia`, `test_asystent_regula_glosu`, `test_asystent_ustawienia`, `test_asystent_zalaczniki`, `test_mowa_google`, `test_asystent_api`, `test_asystent_ustawienia_api`, `test_asystent_przegladarka`, `przegladarka/{repozytorium-konfiguracji,asystent,asystent-glos,asystent-pasek-wierzch,asystent-pomoce,asystent-ustawienia,stub-asystent}.cjs`.
- **Tworzy**: `domeny/poczta/{__init__,README.md}` + `stalwart`, `zarzadzanie`, `cloudflare`; `domeny/repozytorium_konfiguracji/{__init__,README.md}` + `operacje`, `wdrozenie`; `domeny/asystent/{__init__,README.md,konta.py,strumien.py}` + przeniesione (11); `testy/pomoce/{atrapa_stalwart,repozytorium_probne}.py` (aliasy); `testy/jednostkowe/domeny/{poczta,repozytorium_konfiguracji,asystent}/{__init__,README.md}`; `komponenty/asystent/asystent-widok.js`; `test_asystent_*.py` po podziale (nowe nazwy plików w `app/testy/`, bez importów z innych testów poza istniejącymi).
- **Kroki**: (1) A06-02, A06-05, A06-18 (podstawy testów), A04-02 (`cofnij`), A04-19, A04-21; (2) A06-07/08/09/12/13/15/16/21/24, A04-12, A04-18, słownictwo A06 (`engine`→`rozpoznawanie` wewnątrz; teksty STT/TTS, „administrator”, załączniki, `prompt`, `dom`); (3) przeniesienia z aliasami (uwaga `asystent.py:99` ścieżka do `app/asystent`), podział `asystent.py` (dopuszczalny), `KODY_BLEDOW`; (4) komponenty: A09-13 (widok asystenta), A09-10 (teksty), A09-11 („Pliki konfiguracji serwera”), A09-16, A09-17, A09-19, A09-22 (poczta), `asystent-plik-wejscie/README.md`; (5) `test_asystent.py` podział (A10-16), asercja A06-19, nowe testy.
- **Ustalenia**: A04-02 (część), A04-12 (część), A04-18 (część), A04-19, A04-21, A06-02, A06-05, A06-07, A06-08, A06-09, A06-12, A06-13, A06-15, A06-16, A06-17 (`app/asystent/README.md`), A06-18, A06-19, A06-21, A06-23, A06-24, A07-10 (`asystent-stale`), A09-07 (część), A09-10 (część), A09-11 (część), A09-13, A09-16 (część), A09-17 (część), A09-19 (część), A09-22, A10-02 (testy asystenta), A10-16.
- **Pliki styku własne**: brak.
- **Zgłoszenia oczekiwane**: W03 (komunikaty tras asystenta/poczty w `serwer.py`), W01 (instalator — dawny plik ustawień CLI), W14 (README asystenta, terminala).

## 5. Fala 2 — pakiety integracyjne W11–W19 (równoległe, baza = gałąź główna po scaleniu fali 1)

Liczba w nagłówku = nakład w osobodniach (jak w §4). Zasady: każdy pakiet najpierw wprowadza zgłoszenia z raportów fali 1 (`P2-raporty/W01..W10.md`) dotyczące jego plików; listy plików
W11–W19 są rozłączne (kontrola §9); ścieżki w briefach to stan po fali 1 (moduły przeniesione, aliasy w korzeniu). Pakiety nie przenoszą
testów (fala 3) i nie przepisują importów na nowe ścieżki poza plikami, które same tworzą lub przenoszą.

### W11 — HTTP: podział `serwer.py` na `http/` (6–7)
- **Cel**: C.3 etap 2a (mechanicznie) i 2b (deklaratywnie): `http/{serwer,obsluga,zadanie,bledy,limity,rejestr_tras}.py`, `http/trasy/*.py` (19 modułów), `serwer.py` jako alias reeksportujący `Obsluga`, `SerwerHTTP`, `SerwerHTTPGniazdo`, `adresy_sasiadow`, `dozwolone_zrodla`, `STATUSY_BLEDOW`, stałe limitów; kody błędów scalone z `KODY_BLEDOW` domen; `BladToo(BladAkcji)` razem z przeniesieniem tras Too (reszta hierarchii wyjątków — W19).
- **Pliki (po fali 1)**: `app/danaco_diagnostic/serwer.py`, `http/**` (nowe), `domeny/danaco_too/danaco_too.py` (funkcja `trasy()` → `http/trasy/danaco_too.py`; `BladToo(BladAkcji)`), `app/testy/test_serwer.py`, `test_konto_probne.py`, `test_danaco_too.py`, `testy/kontraktowe/test_trasy_api.py`, `test_kody_bledow.py`, `kontrakt/{trasy-api,kody-bledow}.json` (treść bez zmian; nowe pola etapu 2b dopuszczalne), `narzedzia/kontrakt/{trasy_api.py,README.md}`, `README.md` katalogów `http/`, `http/trasy/`. Lista wiążąca: `P1-pakiety/W11.md`.
- **Kroki**: (1) zgłoszenia fali 1 do `serwer.py`; (2) `http/zadanie.py`, `http/limity.py`, `http/bledy.py` (scalenie `KODY_BLEDOW` z `domeny/*/__init__.py`, `konfiguracja_code_cli/serwis.py`, `hooki/__init__.py` + `KODY_HTTP`; test równości ze `kody-bledow.json`, test braku kolizji), `http/rejestr_tras.py` (`Trasa`, `Sesja`, `trasa()`, `TRASY`, `trasa_dla_dowodow`), `http/serwer.py`; (3) 2a: metody tras z `Obsluga` do `http/trasy/<domena>.py` jako funkcje `(z: Zadanie) -> Odpowiedz | None` z zachowaniem treści; `http/obsluga.py` ≤ 300 wierszy; `test_trasy_api` porównuje `TRASY` z `trasy-api.json`; (4) 2b: `Trasa.sesja`/`zrodlo_strony`/`maks_tresci_b`/`dowody` zamiast wywołań w treści (porównanie z `trasy-api.json`); wpisy dziennika `_dziennik_poczty`, `_dziennik_asystenta`, `_pliki_zmiana`, `_config_hooki_zapis` do serwisów domen (zgłoszenia do W12/W13 albo własne pliki domen, jeśli trasa jest jedynym wołającym — tylko `http/trasy/*`); (5) `BladToo(BladAkcji)` razem z przeniesieniem `trasy()` (hierarchię pozostałych wyjątków robi W19); (6) `test_serwer` dostosowany (importy przez alias nadal działają), A02-18 test „każda trasa POST ma `zrodlo_strony` albo czyta treść sama”.
- **Ustalenia**: A01-05, A01-08 (HTTP), A02-18, A05-09 (część), B.5 (`BladToo`), B.6 (dziennik z HTTP).
- **Kryteria**: `test_trasy_api`, `test_kody_bledow`, `test_serwer`, wszystkie `test_*_api`, `test_serwer_*` zielone; `http/obsluga.py` ≤ 300, moduł trasy ≤ 300 wierszy; `serwer.py` alias; `ruff` = 0.

### W12 — Usługa i polecenia: `usluga/`, `polecenia/`, ustawienia żywe, pętle (5–6)
- **Cel**: C.4: `usluga/{__init__ (Usluga),kompozycja,ustawienia_zywe,watki,probka,watchdog}.py`; `__main__.py` → `polecenia/{__init__,<15 podpoleceń>,sprawdzenie}.py` + `domeny/pliki/lancuch.py`; `UstawieniaZywe` zamiast 13 lambd; `Petla` zamiast 6 kopii pętli; rejestracja rodzaju `dostepy` w `rejestr_rodzajow`, wstrzyknięcia `Kontekst`; podpięcie `sprzatnij()` prób hooków do wątku okresowego (A05-07).
- **Pliki (po fali 1)**: `usluga.py` (→ usunięty; pakiet `usluga/` przejmuje ścieżkę importu `danaco_diagnostic.usluga`), `__main__.py` (cienki), `sprawdzenie.py` (→ `polecenia/sprawdzenie.py`), `usluga/**`, `polecenia/**`, `domeny/pliki/lancuch.py`; testy `test_usluga`, `test_usluga_probna`, `test_serwer_naprawczy`, `test_sprawdzenie`, nowe `test_main`, `test_ustawienia_zywe`, `test_watki`; `testy/e2e/**`; `testy/kontraktowe/test_podpolecenia.py`, `kontrakt/podpolecenia.json`; README `usluga/`, `polecenia/`. Lista wiążąca: `P1-pakiety/W12.md`.
- **Kroki**: (1) zgłoszenia do `usluga.py`/`__main__.py`; (2) `usluga/ustawienia_zywe.py`, `watki.py` (`Petla`, `Watki`), `probka.py`, `watchdog.py`, `kompozycja.py` (`Wspolpracownicy`, `zbuduj`), `usluga/__init__.py` z `Usluga` (ścieżka `danaco_diagnostic.usluga.Usluga` zostaje); `start()`/`zatrzymaj()` jako jawne listy kroków w dzisiejszej kolejności; (3) `polecenia/` z `zbuduj_parser`, `POLECENIA`, `main`; `__main__.py` = `from .polecenia import main`; `test_podpolecenia` zielony bez zmiany kontraktu; (4) `test_ustawienia_zywe.py`; `test_usluga` bez `sleep` (jeśli W04 nie dokończył).
- **Ustalenia**: A01-08 (usługa), A05-07 (podpięcie), B.8, C.4; wstrzyknięcia B.1 reguła 2 (`Kontekst.sekcja_konfiguracji_code_cli` — pole dodaje W19 w `rdzen/kontekst.py`; W12 ustawia je w kompozycji; zgłoszenie między W12 a W19 rozstrzyga orkiestrator: W19 dodaje pole, W12 używa `getattr` z zapasem do scalenia).
- **Kryteria**: `test_usluga` (dwie usługi na localhost), `test_usluga_probna`, `test_main`, `test_podpolecenia`, `test_sprawdzenie` zielone; `usluga/__init__.py` ≤ 400 wierszy.

### W13 — Akcje: `akcje/`, moduły akcji domen, cykl zbieraczy usług (6–7)
- **Cel**: C.6: `akcje.py` → `akcje/{__init__ (reeksport Akcje, AKCJE…),rejestr,cele,wykonanie,zdalnie,odczyty,historia_napraw}.py`; `akcje_zarzadzania.py` → `akcje/rejestr.py`; `odczyty_zarzadzania.py` → `akcje/odczyty.py`; etap 2d: `domeny/zarzadzanie/{procesy_akcje,maszyny_akcje,serwer_akcje,dostep_akcje}.py`, `domeny/aktualizacje/akcje.py`, `domeny/serwery/polaczenia.py` w protokole modułu akcji; A03-08 (`OpisAkcji` jedną reprezentacją); cykl `uslugi`→`zarzadzanie_uslugami`→`zadania_szczegoly`→`zadania`→`uslugi` (`restart_dozwolony`, `ocen_akcje` do `zbieracze/uslugi.py`); A03-19/20 duplikaty; `MODULY` wskazuje nowe ścieżki (`domeny.alarmy.wyciszenia_akcje` itd.).
- **Pliki (po fali 1)**: `akcje.py` (→ usunięty; pakiet `akcje/` przejmuje ścieżkę importu `danaco_diagnostic.akcje`), `akcje_zarzadzania.py` (→ alias do `akcje.rejestr`), `odczyty_zarzadzania.py` (→ alias), `historia_napraw.py` (→ `akcje/historia_napraw.py`), `akcje/**`, `domeny/zarzadzanie/{procesy_akcje,maszyny_akcje,serwer_akcje,dostep_akcje,uslugi_akcje,zadania_akcje}.py`, `domeny/zarzadzanie/README.md`, `domeny/aktualizacje/{akcje.py,README.md}`, `domeny/alarmy/{wyciszenia_akcje.py,README.md}`, `domeny/serwery/polaczenia.py`, `zbieracze/{uslugi,zadania,kopie,aktualizacje}.py` (cykl, A03-19/20), `wspolne/poza_sandbox.py` (`POLECENIE`, `uruchom` — jeśli W01 nie dodał); testy `test_akcje`, `test_akcje_maszyn`, `test_akcje_zadan`, `test_zadania`, `test_zarzadzanie_uslugami`, `test_odczyty_zarzadzania`, `test_historia_napraw`, `test_nazwy_akcji`, `test_polaczenia`, `test_dostep`, `test_dostep_klucz`, `test_procesy_lista`, `test_zakonczenie_grup`, `test_usuniecie_katalogu`, nowy `test_rejestr_akcji`; `testy/kontraktowe/test_lista_akcji.py`, `kontrakt/akcje.json`; README `akcje/`. `test_zadania_szczegoly.py` i `domeny/zarzadzanie/zadania_szczegoly.py` należą do W17. Lista wiążąca: `P1-pakiety/W13.md`.
- **Kroki**: (1) zgłoszenia do `akcje.py`/`akcje_zarzadzania.py`; (2) `akcje/rejestr.py` (`REJESTR` z jawnej listy modułów, `AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `WALIDATORY_CELU`, `SEKRETY`, `TYLKO_LOKALNIE`; test protokołu `ModulAkcji` na każdym module), `cele.py`, `zdalnie.py`, `wykonanie.py` (klasa `Akcje` ≤ 400 wierszy), `odczyty.py`, `akcje/__init__.py` reeksportuje dzisiejsze nazwy (`Akcje`, `AKCJE`, `WALIDATORY_CELU`, …) — `test_lista_akcji` równy `akcje.json`; (3) 2d: metody akcji procesów, maszyn, pamięci/restartu, dostępu, aktualizacji, połączeń do modułów domen; (4) A03-08; (5) cykl A6 nr 3; (6) A03-19, A03-20; (7) testy.
- **Ustalenia**: A03-08, A03-19, A03-20, A09 (`akcje`) — oraz A01-08 (część akcji), C.6, A7 (`uslugi.py` odwrócona zależność).
- **Kryteria**: `test_lista_akcji`, `test_nazwy_akcji`, `test_akcje*`, `test_zarzadzanie_uslugami`, `test_odczyty_zarzadzania`, `test_historia_napraw` zielone; `akcje/wykonanie.py` ≤ 400; `test_cykle` lista cykli krótsza o jeden (zapadka).

### W14 — Dokumentacja: podział README, rejestr decyzji, zgłoszenia (5–6)
- **Cel**: E.2: `README.md` ≤ 150 wierszy (Cel/Kto korzysta/Wykaz/Sprzątanie + mapa dokumentów), `dokumentacja/{obsluga-strony,zarzadzanie-serwerem,kontrakt-api,akcje,ustawienia,instalacja-i-wydania,danaco-config,asystent,terminal,odwiedziny,poczta,kontrole-i-powiadomienia,bezpieczenstwo,rozwiazywanie-problemow,decyzje-wlasciciela,architektura,dziennik-rozbudowy,zaleglosci,README}.md`; tabele generowane z kontraktu (`narzedzia/dokumentacja/tabela_tras.py`: trasy, kody, akcje, podpolecenia, pola ustawień); wprowadzenie zgłoszeń README z fali 1; słowniczek interfejsu; rejestr decyzji z §7 i decyzji rozsianych po README/`rozbudowa.md`.
- **Pliki**: `README.md`, `app/README.md` (wykaz dokumentów), `data/README.md`, `docs/zaleglosci.md` (→ `dokumentacja/zaleglosci.md`), `dokumentacja/**` (istniejące: `README.md`, `code-cli-panel-kontrakt.md`, `ekran-dostepy.md`, `rozbudowa.md` → `dziennik-rozbudowy.md`; w `danaco-code-cli-config/` tylko pliki `README.md` — D-48), `narzedzia/README.md`, `narzedzia/dokumentacja/{README.md,tabela_tras.py,podziel_readme.py}`, `app/testy/dokumentacja/{__init__.py,README.md,test_odsylacze.py,test_tabele_kontraktu.py,test_podzial_readme.py}`. Lista wiążąca: `P1-pakiety/W14.md`.
- **Kroki**: (1) `podziel_readme.py` po nagłówkach (test sumy treści bez nagłówków przed/po); (2) generowane tabele; (3) zgłoszenia README z raportów W01–W10 (A01-12/13/17, A02-21, A03-03/10/11, A04-07/08, A05-11/12, A06-16/17, A10-18/30–40/42/45); (4) `decyzje-wlasciciela.md` (D-01…D-58 + decyzje z README i `rozbudowa.md` z datami: 06.10, 07.10, 08.10, 11.10, 16.10, 17.10), `architektura.md` (warstwy, słownik §2.1, jak dodać domenę/trasę/akcję/komponent), `dziennik-rozbudowy.md` (zamrożony), `zaleglosci.md`; (5) `dokumentacja/README.md` wykaz; odsyłacze w kodzie do `README.md#…` — zgłoszenia do W19/W15 (wykaz w raporcie).
- **Ustalenia**: A01-13, A02-15 (dokumentacja), A02-21, A03-01, A03-03, A03-10, A03-11, A04-07, A04-08, A05-11, A05-12, A06-17, A10-30, A10-31, A10-32, A10-33, A10-34, A10-35, A10-36, A10-37 (część), A10-38, A10-39, A10-40, A10-42, A10-45 oraz dokumentacja decyzji D-14, D-16, D-28.
- **Kryteria**: `test_readme_katalogow` zielony dla `dokumentacja/`; `testy.dokumentacja` (`test_odsylacze`, `test_tabele_kontraktu`, `test_podzial_readme`) zielone; suma treści README przed i po podziale równa (poza celowo przepisanymi zdaniami, wymienionymi w raporcie); 0 słów zakazanych w `dokumentacja/*.md` (poza `dziennik-rozbudowy.md` oznaczonym jako historyczny i cudzymi nazwami Code CLI).

### W15 — Interfejs: manifest z grupami, nazwy komponentów narzędzi, README komponentów, blokady przeładowania (5–6)
- **Cel**: pole `grupa` w `manifest.json` (14 grup z D.1) i `komponenty/README.md` z podziałem na grupy; zmiana nazw 6 komponentów (`config-costs`→`koszty`, `config-orders`→`zlecenia`, `config-releases`→`wydania`, `config-accounts`→`konta-modelu`, `config-dostepy`→`dostepy`, `config-hooks`→`hooki`: katalogi, pliki, klasy CSS, identyfikatory, selektory testów, wpisy manifestu); `narzedzia/interfejs/readme_komponentow.py` (bloki „Moduły importujące”, „Publiczny interfejs” generowane) + `test_readme_komponentow`; `testy/architektura/test_importy_interfejsu.py` z zamrożoną listą `importy-interfejsu.json` (zapadka); rejestracje blokad przeładowania (A09-02) w komponentach formularzy.
- **Pliki (po fali 1)**: `app/szablon/manifest.json`, `app/szablon/index.html` (generowany), `szablon/README.md`, `komponenty/README.md`, `komponenty/*/README.md` (wszystkie — generator), katalogi 6 komponentów (stare → nowe nazwy), moduły `.js` 9 komponentów z formularzami dla A09-02 (`config-edycja`, `config-code-cli`, `konfiguracja-edycja`, `config-mcp`, `config-polityka`, `config-podagenci`, `config-instrukcja`, `config-zmienne-danaco`, `config-nowe-miejsce` — tylko wiersz rejestracji; `hooki`, `dostepy`, `konta-modelu`, `zlecenia` leżą w katalogach zmienianych), `wspolne/**` (zgłoszenia fali 1; poza `zarzadzanie.js` i `elementy-config.js` → W16), `wspolne/README.md`, `interfejs/**` (`skladanie.py`, `manifest.py` — grupy, `katalog_komponentow.py`), `narzedzia/interfejs/**` (`generuj_index.py`, nowe `przenies_komponent.py`, `readme_komponentow.py`), `testy/przegladarka/{dostepnosc-tras,stub-narzedzia,danaco-config,scenariusze}.cjs` (selektory), `testy/architektura/{test_importy_interfejsu.py,importy-interfejsu.json}`, `testy/jednostkowe/interfejs/**` (poza `test_kaskada_klas.py`, `kaskada-pary.json` → W16; nowy `test_readme_komponentow.py`), `testy/kontraktowe/{test_index_z_manifestu,test_kolejnosc_kaskady}.py`, `kontrakt/kaskada.json`, `zrzuty_ekranu.py`, `test_zrzuty_ekranu.py`, `test_pakiety_na_zadanie.py`, `test_strona.py`, `test_szablon_funkcje.py`, `test_skladanie_interfejsu.py`. Lista wiążąca: `P1-pakiety/W15.md`.
- **Kroki**: (1) zgłoszenia fali 1 do `index.html`/manifestu/`wspolne/*.js`; (2) `przenies_komponent.py` (narzędzie: zmiana nazwy katalogu i przedrostka klas, przepisanie importów i selektorów) → 6 zmian nazw jednym commitem; `index.html` wygenerowany; (3) `readme_komponentow.py` + test; A07-05 (d)(e), A08-02 README, A08-26, A09-07; (4) `test_importy_interfejsu` (lista zamrożona z Z.2); (5) A09-02 rejestracje; (6) `zrzuty_ekranu.py` trasy `#/wydania`, `#/koszty`, `#/zlecenia`, `#/konta-modelu`, `#/dostepy`, `#/danaco-config/zasoby`, `#/danaco-config/hooki`.
- **Ustalenia**: A07-05, A07-23 (README), A08-02 (README), A08-26, A09-02 (rejestracje), A09-07, A09-09 (katalogi), A10-37 (komponenty), D-01, D-05 (grupy w manifeście), D-44.
- **Kryteria**: `test_index_z_manifestu`, `test_kolejnosc_kaskady`, `test_readme_komponentow`, `test_importy_interfejsu`, `test_pakiety_na_zadanie` zielone; brak klas `config-costs-*`, `config-orders-*`, `config-releases-*`, `config-accounts-*`, `config-dostepy-*`, `config-hooks-*` w repozytorium; przeglądarkowe (jeśli środowisko pozwala) dla tras narzędzi.

### W16 — Interfejs: arkusze podstawy i szkieletu (kaskada, duplikaty, czytelność) (3–4)
- **Cel**: A07-08 (typografia etykiet `.k-etykieta`/zmienne, `.tylko-czytnik`, usunięcie duplikatów `[hidden]`, `:focus-visible`, scalenie `@media`), A07-16, A07-17 (0,75 rem), A07-18, A07-19; opcjonalnie A08-14/15 (moduł `dziennik-zadania`, `ladowanieZarzadzania`, `przyciskPonow`) i A07-27 (plakietka ryzyka jako wariant `plakietka`).
- **Pliki**: `app/szablon/style/{motyw,podstawa,uklad}.css`, `style/README.md`, arkusze i moduły komponentów podstawy i szkieletu (bez README — W15): `pole`, `tabela`, `naglowek-strony`, `filtry`, `panel-nawigacji`, `kafelek`, `stan-polaczenia`, `komunikat-aplikacji`, `powiadomienie`, `naglowek`, `szukaj`, `pomoc`, `obszary`, `plakietka`, `dziennik-zadania`, `okno-naprawy` (`.css` i `.js` — A07-27), `formularz-zarzadzania`; dla A08-14/15: `komponenty/{uslugi,kontenery,zadania,kopie}/*.js`, `wspolne/zarzadzanie.js`, `wspolne/elementy-config.js` (`ladowanie()`); testy: `testy/jednostkowe/interfejs/{test_kaskada_klas.py,kaskada-pary.json}` (lista par po zmianach). Lista wiążąca: `P1-pakiety/W16.md`.
- **Kryteria**: `test_kaskada_klas`, `test_kolejnosc_kaskady` zielone; zrzuty ekranu bez różnic poza zmianą rozmiaru etykiet (D-37) — porównanie na danaco-nexus przez orkiestratora; `ruff`/walidator klas (przedrostki) bez naruszeń.

### W17 — Wykonawca zdalny: `domeny/serwery/zdalne.py` i adaptery (4–5)
- **Cel**: C.7: `WykonawcaZdalny` (lokalnie przez `systemd-run --pipe` poza piaskownicą, zdalnie przez `ssh -F … sudo -n …`, parametry na stdin, `uruchom`, `json`, odmowa kod 2 → `BladAkcji`, 255 → ponowienie dla odczytów, „invalid choice” → `program-przestarzaly`); adaptery `domeny/pliki/serwerow.py` (`PlikiSerwerow` ≤ 120 wierszy), `domeny/poczta/serwerow.py`, `domeny/zarzadzanie/zadania_szczegoly.py` (`ZadaniaSerwerow`), `domeny/asystent/mowa_zdalna.py`, `domeny/odwiedziny/usluga.py` (zestawienia z sąsiada); stałe `NAKLADKA`, `ARGUMENT_PARAMETROW`, `KOD_ODMOWY`, `URUCHOM_POZA_SANDBOX`, `MAKS_BLAD_B`, `ZNACZNIK_NIEZNANEJ_OPERACJI` w jednym miejscu (A08 duplikaty z P0, A04-16 `KOD_ODMOWY`).
- **Pliki (po fali 1)**: `domeny/serwery/{zdalne.py (nowy),sasiedzi.py (publiczne tylko `ssh_do`, `jako_konto`, `StanSasiada`, `SekcjeSasiadow`),README.md}`, `domeny/pliki/{serwerow.py,README.md}`, `domeny/poczta/{serwerow.py,README.md}`, `domeny/zarzadzanie/zadania_szczegoly.py`, `domeny/asystent/{mowa_zdalna.py,README.md}`, `domeny/odwiedziny/{usluga.py,README.md}`; testy `test_poczta_serwerow`, `test_zadania_szczegoly` (W13 go nie edytuje — importuje tylko `FalszywyProces`), `test_sasiedzi`, nowe `test_zdalne`, `test_mowa_zdalna`, `test_pliki_serwerow`. Lista wiążąca: `P1-pakiety/W17.md`.
- **Kryteria**: testy adapterów i nowy `test_zdalne` zielone; `test_serwer_naprawczy` (dwie usługi) zielony; `OdczytySerwerow` (w `akcje/odczyty.py`, W13) bez zmian — przełączenie w fali 3.

### W18 — Testy: pomoce, równoległość, przeglądarkowe, zależności Node (4–5)
- **Cel**: A10-04 (`testy/pomoce/przegladarka.py`, 21 plików przeglądarkowych po kilka wierszy), A10-05 (`app/testy/package.json` + lock), A10-07 (`testy/pomoce/atrapy.py` ze wspólnymi klasami; przełączenie importów w testach spoza zakresu W11–W17), A10-09 (`testy/README.md` wykaz generowany + `test_readme_testow`), A10-10, `rownolegle.py` po pakietach (`rglob` dla przeglądarkowych, `PROCESY_PRZEGLADARKI` po nazwie modułu), test porządkowy aktywnych łatek (A10-08), właściwe usunięcie globalnej łatki `_dziala_jako_root` (A03-09/A10-06) z pełnym przebiegiem; `.gitignore` wpis `app/testy/node_modules/` — zgłoszenie do W19.
- **Pliki**: `app/testy/{__init__,podstawa,rownolegle}.py`, `testy/README.md`, `testy/pomoce/{README.md,srodowisko.py,dane_config.py}` + nowe `atrapy.py`, `przegladarka.py`, `testy/przegladarka/README.md`, 21 × `test_*_przegladarka.py`, `test_rownolegle.py`, nowe `test_srodowisko_testow.py`, `test_readme_testow.py`, `app/testy/package.json`, `package-lock.json`; testy-właściciele i konsumenci wspólnych podstaw spoza zakresu W11–W13/W17/W19: `test_uwierzytelnianie`, `test_logowanie`, `test_kody_logowania`, `test_terminal`, `test_powiadomienia_push`, `test_powiadomienia_alarmow`, `test_kopiowanie`, `test_punkty_kopii`, `test_konta_serwera`, `test_konta_bezpieczenstwo`, `test_kosz_wpisy`, `test_uprawnienia`, `test_uprawnienia_bezpieczenstwo`, `test_config_api`, `test_config_zapis`, `test_config_nakladka`, `test_config_code_cli_zapis`, `test_wyscigi_dowiazan`; duplikaty z A10-07: `test_strony_cele`, `test_strony_sondy`, `test_kontenery_akcje`, `test_kontenery`, `test_maszyny` (`test_sasiedzi` — W17, zgłoszenie). Nie dotyka: `test_akcje`, `test_zadania`, `test_dostep*` (W13), `test_serwer`, `test_konto_probne` (W11), `test_usluga` (W12), `test_zadania_szczegoly` (W17), `test_alarmy*` (W19), podstaw asystenta (fala 3), `zrzuty_ekranu.py` i `.cjs` (W15/nikt). Lista wiążąca: `P1-pakiety/W18.md`.
- **Kryteria**: pełny przebieg równoległy zielony (jak §6); liczba testów nie maleje; `test_readme_testow`, `test_rownolegle` zielone.

### W19 — Rdzeń w fali 2: wyjątki, zapis atomowy, zapadki, zgłoszenia do rdzenia (3–4)
- **Cel**: A02-17: `BladAkcji(BladProgramu)` w `rdzen/bledy.py` z reeksportem w `domeny/wlasciciel/uwierzytelnianie.py`; B.5: `BladKosztow`, `BladZlecen`, `BladWydania`, `BladDostepu`, `BladMiejsca` (te, które HTTP tłumaczy ręcznie; `BladToo` — W11 razem z przeniesieniem tras) dziedziczą z `BladAkcji`; A03-21 (`wyciszenia_alarmow`, `historia_alarmow` → `pliki.zapisz_atomowo(fsync)`); `test_zapis_atomowy`, `test_wyjatki` z docelowymi listami wyjątków; pole `Kontekst.sekcja_konfiguracji_code_cli` (A7); wprowadzenie zgłoszeń fali 1 do `rdzen/`, `ustawienia/`, `wspolne/*.py`, `pyproject.toml`, `.gitignore`, instalatora, `-wydanie`, `systemd/`, `diagnostic-config/`; `graf_importow.py` zapis stanu po fali 1 do raportu.
- **Pliki (po fali 1)**: `rdzen/**`, `ustawienia/**`, `wspolne/*.py` (poza `poza_sandbox.py` — W13), `app/danaco_diagnostic/README.md`, `pyproject.toml`, `.gitignore`, `.gitleaksignore`, `app/danaco-diagnostic-*`, `app/systemd/*`, `diagnostic-config/*`, `domeny/wlasciciel/uwierzytelnianie.py` (tylko reeksport `BladAkcji`), `domeny/{koszty/koszty,zlecenia/zlecenia,wydania/wydania,dostepy/model,asystent/miejsce}.py` (tylko definicje klas wyjątków; `danaco_too.py` — W11), `zbieracze/{wyciszenia_alarmow,historia_alarmow}.py`, `testy/architektura/**` (poza `test_importy_interfejsu.py`, `importy-interfejsu.json` — W15), `narzedzia/architektura/**`, testy modułów rdzenia, wspólnych i instalatora (`test_pliki`, `test_kontekst`, `test_dziennik`, `test_bledy`, `test_ustawienia`, `test_config_ustawienia`, `test_oczyszczanie`, `test_pamiec_procesu`, `test_uprawnienia_uslugi`, `test_jednostki`, `test_wireguard`, `test_caddy_*`, `test_dns_publiczny`, `test_git_repozytorium`, `test_kontrola_skladni`, `test_harmonogram`, `test_opisy_uslug`, `test_instalator_*`, `test_wydanie_*`), `test_alarmy`, `test_alarmy_dzialania`. Lista wiążąca: `P1-pakiety/W19.md`.
- **Kryteria**: `testy.architektura` zielone z zaostrzonymi listami; `test_wyjatki` ≤ liczba z fali 1; `ruff` = 0.

### 5.1 Fala 3 (propozycja; sekwencyjnie, po scaleniu fali 2)
| Pakiet | Zakres | Warunek |
|---|---|---|
| W21 Usunięcie aliasów i relokacja testów | `narzedzia/przenies_modul.py --przepisz-importy` na całym pakiecie i testach; usunięcie aliasów z korzenia i `testy/`; relokacja `test_*.py` do `jednostkowe/…`, `integracyjne/`, `przegladarkowe/` (+ `przegladarka/`, `modele_js/`), `rownolegle.py` po pakietach; `test_warstwy` z docelową macierzą, `test_rozmiary` i `C901`/`PLR0915` jako bramka, `test_aliasy` pusty; usunięcie testu migracyjnego `<style>`; konsumenci nowych nazw (`sciezki`, `adresy_ip`, `jednostka_caddy`, `polaczonyZUsluga`, `plakietkaRyzyka`); `danaco-diagnostic-wydanie:640` nowa ścieżka `domeny.wydania` | po W11–W19 |
| W22 Przegrupowanie komponentów i podział `wspolne/` | `przenies_komponent.py` dla 126 komponentów według D.5 i 30 modułów wspólnych → `wspolne/podstawa/`, `wspolne/program/`; `konfiguracja-model`, `roznice-model`, `asystent-stale`, `config-*` do katalogów gospodarzy; własność klas (A07-27, A08-35, A09-08) | po próbie walidatora `danaco-straznik-interfejsu` na danaco-nexus (H5) |
| W23 Archiwum dokumentacji | `docs/` → `dokumentacja/audyty/2026-10-11`, `2026-10-18`, `zmiana-nazw-e1.md`; `dokumentacja/danaco-code-cli-config/audyt-2026-10-11` → archiwum; README „materiał historyczny” | po zakończeniu iteracji (raporty wykonawców zamknięte) |
| W24 Kaskada `@layer aplikacja.<grupa>` | `style/warstwy.css`, podwarstwy w arkuszach, `kaskada.json` przestaje decydować | po W22 i porównaniu zrzutów |
| W25 `E501` i `ruff format` | `line-length = 160`, `E501`, `E2`/`E3` w `select`, jednorazowe `ruff format` całego `app` | jako jedyny pakiet w swoim oknie czasowym |

## 6. Kolejność scalania i lista kontrolna orkiestratora

### 6.1 Kolejność
- **Fala 1**: W01 → W02 → W05 → W06 → W09 → W03 → W10 → W07 → W08 → W04. Uzasadnienie: W01 pierwszy (szkielet katalogów, `pyproject`, `pomoce/`), potem domeny bez zależności od plików styku (W02, W05, W06), interfejs wspólny (W09) przed W03 (manifest czyta komponenty), W10/W07/W08 (najwięcej aliasów), W04 ostatni (`usluga.py`/`__main__.py`/`akcje_zarzadzania.py` importują moduły wszystkich domen — po scaleniu reszty widać od razu, czy aliasy działają). Pliki są rozłączne, więc konflikty scalania nie powinny wystąpić; po każdym scaleniu pełny przebieg (6.2 pkt 1–3).
- **Fala 2**: W19 → W18 → W16 → W15 → W14 → W17 → W13 → W12 → W11. Uzasadnienie: W19 (pole `Kontekst`, hierarchia wyjątków) i W18 (pomoce) są podstawą; W11 ostatni (największa zmiana, najwięcej testów do uruchomienia; `http/bledy.py` scala kody z domen już scalonych).
- **Fala 3**: W21 → W22 (po decyzji H5) → W24 → W23 → W25.

### 6.2 Lista kontrolna po każdym scaleniu
1. `cd app && ruff check .` → 0 błędów.
2. `cd app && /usr/bin/python3 -m testy.rownolegle jednostkowe --procesy 3` → nieudane grupy tylko ze listy środowiskowej `01-testy-bazowe.md` pomniejszonej o naprawione (po fali 1: `test_modele_js`, `test_pakiety_na_zadanie`, `test_pamiec_procesu`, grupy z kontem `admin`, `test_serwer.TestCaddyPrzezGniazdo` i `test_dostepy.TestKluczy` mają być zielone albo czytelnie pominięte); liczba testów ≥ 4 235 + nowe.
3. `cd app && /usr/bin/python3 -m unittest testy.kontraktowe testy.architektura -q` → zielone (zapadki: liczniki w `test_cykle`, `test_warstwy`, `test_wyjatki`, `test_importy_interfejsu` nie rosną).
4. Słowa zakazane: `grep -rniE 's[i]lnik|\bbr[a]m[aąęy]\b|po[śs]rednik' app dokumentacja README.md --include=*.py --include=*.js --include=*.css --include=*.html --include=*.md --include=*.cjs --include=*.mjs --include=*.json | grep -viE 'hook_rules|rozpoznawan|ustawia_silnik|wersja_silnika|domyslna_silnika|ekancelaria-silnik|funkcja-silnik-panel|/silnik/|code-cli-config-index|dziennik-rozbudowy|audyt-2026-10|docs/audyt|danaco-code-cli-config/audyt|danaco-code-cli-config/przekazanie|danaco-code-cli-config/plan-audytu|zrodla/buduj|P1-plan-naprawczy'` → po fali 1 dopuszczalne wystąpienia tylko w plikach, które zmienia fala 2 (`README.md` korzenia, `dokumentacja/*.md`, `komponenty/README.md`, `komponenty/*/README.md`); po fali 2 → 0 wierszy.
5. Składanie strony: `cd app && /usr/bin/python3 -m unittest testy.test_strona testy.test_pakiety_na_zadanie -q` oraz (od scalenia W03) `python3 narzedzia/interfejs/generuj_index.py --sprawdz` → `index.html` zgodny z manifestem, bez różnic.
6. Kontrakt: `python3 -m unittest testy.kontraktowe -q` (pkt 3) + `git diff --stat <baza> -- app/testy/kontraktowe/kontrakt` → brak zmian plików kontraktu (poza jawnie opisanymi w raporcie).
7. `git status --short` → czysto; `git diff --name-only <baza>...HEAD` gałęzi pakietu ⊆ lista własności + szkielet + raport (skrypt `P1-kontrola-wlasnosci.py --galaz <nazwa> --pakiet Wnn`; dla fali 2 dodatkowo `--baza <SHA po scaleniu fali 1>`).
8. Zrzut `git status` i wyników do `docs/audyt-2026-10-18/P2-raporty/scalanie-<data>.md`.
9. Na danaco-nexus (poza kontenerem, po każdej fali): `testy.rownolegle przegladarkowe`, `python3 -m testy.zrzuty_ekranu porownaj`, `danaco-diagnostic-wydanie prepare` (walidator interfejsu, staging).

## 7. Decyzje przyjęte domyślnie (do potwierdzenia przez właściciela)

Właściciel nie odpowiada w trakcie prac; każda decyzja z P0 (H1–H10) i z raportów została rozstrzygnięta zgodnie z rekomendacją
projektanta/audytora albo najbezpieczniejszym wariantem zachowującym obecne zachowanie. Zmiana którejkolwiek decyzji po iteracji jest
osobnym, małym zadaniem (wskazano, czego dotyczy).

| Nr | Decyzja | Wariant przyjęty | Uzasadnienie | Co zmienić, gdy właściciel zdecyduje inaczej |
|---|---|---|---|---|
| D-01 | H1 — nazwy `config-*`, `zakladka-config` | zostają (pochodne nazwy własnej „Danaco Config”); 6 komponentów narzędzi spoza Danaco Config → polskie nazwy (W15) | rekomendacja P0; zmiana 25 komponentów `config-*` to ok. 6 500 wierszy bez korzyści dla właściciela | W22/następna iteracja: `przenies_komponent.py` dla `config-*` |
| D-02 | H2 — `docs/` | zostaje do fali 3; `docs/zaleglosci.md` → `dokumentacja/zaleglosci.md` już w W14 | raporty audytu i wykonawców odwołują się do `docs/audyt-2026-10-18/` | W23 |
| D-03 | H3 — „hook/hooki” | zostaje jako pojęcie Code CLI (w tekstach objaśnione przy pierwszym użyciu); karta „Hooki” zostaje | rekomendacja P0; inna nazwa myli wobec dokumentacji Code CLI i plików `hooki.json`, `hook-rules.json`; zasady prostego języka podają „skrypt kontrolny” — używane tylko w objaśnieniu | zamiana tekstów w `hooki`, `config-polityka`, `config-instrukcja` (W15 w fali 2 albo osobno) |
| D-04 | H4 — angielskie ścieżki API, nazwy akcji, pola JSON, podpolecenia, flagi, pola ustawień, podpolecenia narzędzia wydań | bez zmian (kontrakt zewnętrzny); wykaz w §8 | zlecenie właściciela; zmiana wymaga okresu podwójnej obsługi i wydania strony razem z usługą | następna iteracja: aliasy polskie + wycofanie angielskich po jednym wydaniu |
| D-05 | H5 — zagnieżdżone katalogi komponentów | w tej iteracji katalogi płaskie; grupy jako pole `grupa` w `manifest.json` i sekcje w `komponenty/README.md`; próba walidatora na danaco-nexus przed W22 | walidator `danaco-straznik-interfejsu` poza repozytorium, niedostępny w kontenerze; zmiana bez próby grozi zablokowaniem wydań | W22 po próbie (a)/(b) |
| D-06 | H6 — podwarstwy `@layer` | kolejność z `kaskada.json` (jawna, testowana); podwarstwy w fali 3 | wymaga porównania zrzutów na danaco-nexus | W24 |
| D-07 | H7 — konto `admin` w testach | atrapa `pwd.getpwnam`/`grp.getgrnam` w `testy/pomoce/konta_systemowe.py`; testy ścieżki `chown` na koncie istniejącym | testy niezależne od środowiska (reguła `testy/README.md`) | — |
| D-08 | H8 — limity rozmiaru modułu/funkcji | ostrzeżenie (raport `test_rozmiary`, `C901`/`PLR0915` w `pyproject` jako wyłączone z komentarzem) w falach 1–2; bramka od W21 z listą wyjątków z terminem | rekomendacja P0 | W21 |
| D-09 | H9 — identyfikatory z zakazanym słowem w kodzie | zmieniane wszędzie poza cudzymi nazwami; wyjątki: pole JSON `"silnik"` w `/api/orders/*` (kontrakt pól JSON → §8), zmienna środowiska `DANACO_DIAGNOSTIC_SILNIK_AGENTOW` czytana zapasowo po nowej `DANACO_DIAGNOSTIC_PROGRAM_ZESPOLU` (jednostka produkcyjna może ją ustawiać) | rekomendacja P0 (a); zmiana pola JSON i zmiennej środowiska mogłaby zepsuć zewnętrzne ustawienia | następna iteracja: usunięcie zapasu i zmiana pola JSON razem ze stroną |
| D-10 | H10 — Danaco Config jako domena w repozytorium | (a) domena `domeny/konfiguracja_code_cli/` z twardą granicą | rekomendacja P0; pomiar sprzężeń po migracji | wydzielenie do osobnej usługi — osobny projekt |
| D-11 | A10-01 — nazwa pliku ustawień | usługa, narzędzie wydań, e2e i dodawanie serwerów czytają obie nazwy (`ustawienia.json` pierwszeństwo, `settings.json` zapasowo) w obu katalogach sekretów; instalator tworzy `ustawienia.json`; dokumentacja mówi „`ustawienia.json`” | reguła „wszystko po polsku” wskazuje `ustawienia.json`; nie wiadomo, który plik leży dziś na serwerach, więc żadna nazwa nie może przestać działać | po potwierdzeniu stanu serwerów: usunięcie zapasu i jednorazowa zmiana nazwy pliku instalatorem |
| D-12 | A02-09, A04-25, A06-04 — `cryptography`, PyYAML | jedyne dopuszczone zależności opcjonalne; importy leniwe (usługa startuje bez nich, funkcje zgłaszają czytelny brak), kontrola w `sprawdz` i instalatorze (ostrzeżenie, nie błąd), `pyproject.toml` z `dependencies = []` i komentarzem o pakietach systemowych `python3-cryptography`, `python3-yaml`; dokumentacja w `instalacja-i-wydania.md` | WebAuthn i Web Push bez `cryptography` są niewykonalne w rozsądnym nakładzie; reguła właściciela wymaga biblioteki standardowej → zależność opcjonalna, udokumentowana | wymaganie twarde: instalator kończy błędem |
| D-13 | A01-27, A03-32, A03-33, A10-26 — długość wiersza, `ruff format` | w tej iteracji `line-length = 130` bez `E501` (stan dzisiejszy); fala 3 (W25): `E501` z limitem 160, `E2`/`E3`, jednorazowe `ruff format` | 8 664 wierszy do zawinięcia dotyka każdego pliku — tylko jako jedyny pakiet | W25 |
| D-14 | A01-03, A01-31, A02-03 — `stan.json` 0644, lokalne procesy bez sesji | zachowanie bez zmian; opisane w `bezpieczenstwo.md` jako znane ryzyko z wariantami naprawy | wymaga zmian na serwerach (grupa konta zdalnego, sudoers, konta narzędzi); właściciel nie odpowiada | plik-żeton 0600 dla narzędzi lokalnych albo wyłączenie wyjątku ustawieniem; `stan.json` 0640 z grupą |
| D-15 | A02-01 — adresat w podpisie między serwerami | pole `dla` dopisywane do każdego polecenia; odbiorca odrzuca polecenie z `dla` innym niż własna nazwa, a polecenie bez pola nadal przyjmuje (okres przejściowy jednego wydania) | wdrożenie na pięciu serwerach nie jest jednoczesne | po wdrożeniu wszędzie: wymaganie pola (jedna linia + test) |
| D-16 | A02-02, A10-24 — szablony systemd a jednostka produkcyjna | szablony bez zmian funkcjonalnych; komentarze o źródle prawdy i o zależności `WatchdogSec`/120 s; `sprawdz` ostrzega, gdy usługa działa jako UID 0 | jednostka produkcyjna żyje w `danaco-config` (poza repozytorium); dodanie `User=`/uprawnień do szablonu bez jej treści mogłoby unieruchomić serwer instalowany z szablonu | uzgodnienie szablonu z jednostką produkcyjną + test porównawczy |
| D-17 | A02-04 — blokada hasła | globalna blokada po 5 błędnych hasłach zostaje (decyzja właściciela z 07.10.2026); osobne kolejki `_wstepne` dla resetów i logowań; e-maile o resecie najwyżej 1 na 10 min na adres docelowy; kontrola pochodzenia przed zużyciem limitu resetu | zmiana progu blokady odwracałaby jawną decyzję właściciela; reszta tylko wzmacnia dostępność | próg na adres + wyższy globalny |
| D-18 | A02-05, A07-03 — CSP | pełna CSP (z skrótami SHA-256) także w nagłówku HTTP, identyczna z `<meta>`; `blob:` zostaje (pakiety na żądanie, AudioWorklet); bez `'strict-dynamic'` | `strict-dynamic` zmienia semantykę ładowania pakietów i wymaga przebudowy składania | osobne zadanie po stabilizacji manifestu |
| D-19 | A02-10 — prawa dziennika akcji | nowe pliki 0640; instalator nie rozszerza praw plików do 0644; katalog bez zmian | nie wiadomo, jakie konto czyta dziennik na serwerach poza usługą | 0750 katalog + grupa |
| D-20 | A02-16, A10-23 — klucze hostów SSH | „Dodaj serwer” bez zmian (okno z odciskiem hosta to zmiana interfejsu i przebiegu); dla GitHuba opublikowane klucze hostów w `github-known-hosts` i `StrictHostKeyChecking=yes` | ryzyko MITM przy dodawaniu serwera jest jednorazowe i wymaga obecności właściciela; klucze GitHuba są publiczne | okno z odciskiem i `hosts.tsv` z `danaco-config` |
| D-21 | A03-05 — `progi.bezczynna_cpu_proc` | pole stanu zostaje (format stanu to kontrakt); komentarz wyjaśnia, że próg jest tylko pokazywany; §8 | usunięcie pola = zmiana formatu stanu | usunięcie pola + `BEZCZYNNA_CPU_PROC` w następnej iteracji |
| D-22 | A03-q5, A08-17 — „timer”/„harmonogram”/„czasomierz” | „harmonogram” dla przełącznika i kolumny, „zadanie zaplanowane” dla obiektu, „timer” tylko jako nazwa jednostki systemd (także w identyfikatorach: `NAZWY_TIMERA_CZYSZCZENIA`) | spójność Zadania/Automatyzacje/alarmy; „czasomierz” nie występuje nigdzie poza koszem | — |
| D-23 | A04-q2, A07-q7, A09-q5 — słownik gita i środowisk | „zatwierdzenie” (commit), „wysłanie do GitHuba” (push), „wersja zmiany” (rewizja), „repozytorium nie stoi na żadnej gałęzi”; nazwy operacji gita z opisem; „staging” zostaje (nazwa przyjęta w planie zmiany nazw E1), „przedsionek” → „staging” | zasady prostego języka; E1 zaakceptował „staging” | — |
| D-24 | A04-q3 — domeny poczty | z domen nadrzędnych witryn Caddy z listą wykluczonych sufiksów publicznych (`co.uk`, `com.pl`, `org.pl`, `net.pl`, `edu.pl`, `gov.pl`, `com`, `pl`, …) | bez zmiany ustawień (kontrakt) | jawna lista `strony.domeny_poczty` w następnej iteracji |
| D-25 | A05-04, A05-q2 — nazwy programów hooków | panel czyta oba brzmienia (dawne `danaco-praca-hook`… i planowane `danaco-work-hook`…) przez słownik w `hooki/zainstalowane.py` | nie wiadomo, kiedy wchodzą planowane nazwy | usunięcie słownika po zmianie nazw na serwerach |
| D-26 | A05-09, A05-q6 — akcje Danaco Too przez okno skutków | w tej iteracji bez zmiany (nowe nazwy akcji = zmiana listy akcji); trasy Too w `http/trasy/danaco_too.py` bez prywatnych metod handlera | kontrakt listy akcji | następna iteracja: akcje `too-polacz`, `too-odlacz`, `too-rotacja-klucza`, `too-pomiar-kont` z hasłem |
| D-27 | A05-q8 — koszty dzienne | doba UTC z podpisem „doba UTC” w interfejsie; kwoty ze stawek `basis: assumption` oznaczone „stawka szacunkowa” | przeliczenie na czas polski zmienia klucze `day-<data>` (dane) | przeliczenie na `Europe/Warsaw` |
| D-28 | A06-03 — zerwane połączenie strony a odpowiedź asystenta | bez zmian (zerwanie kończy jednostkę; test tego wymaga); opisane w `asystent.md` | zachowanie zamierzone; alternatywa to zmiana projektu (bufor zdarzeń) | buforowanie zdarzeń i dokończenie odpowiedzi do limitu czasu |
| D-29 | A06-q3 — `engine` | pole JSON i wpis README zostają (kontrakt); zmienne i wpis dziennika `rozpoznawanie=google`; teksty „program rozpoznawania mowy” | kontrakt pól JSON | zmiana pola razem ze stroną |
| D-30 | A07-q1 — nazwa produktu | „Stan serwerów Danaco” w tytule karty, manifeście PWA i powiadomieniach; „Diagnostyka” tylko jako krótka nazwa ikony; „usługa diagnostyki” dla procesu | jedna nazwa; tytuł karty już tak brzmi | — |
| D-31 | A07-q2, A07-q11, A06-q8 — „strona”/„program”/„panel”, „właściciel”/„administrator” | „strona” — to, co widzi właściciel; „program” — oprogramowanie; „panel” — tylko panel nawigacji i panel asystenta; w interfejsie „właściciel”, komunikaty o błędach odsyłają do „Ustawienia asystenta › Diagnoza” i dziennika usługi; „administrator” tylko w README (kolumna „Kto tworzy”) | właściciel jest jedynym użytkownikiem | — |
| D-32 | A07-q3 — poziom bursztynowy | „Ostrzeżenie” (plakietki, oceny, alarmy, pomoc) | jedno słowo, zgodne z alarmami | — |
| D-33 | A07-q4, A07-30 — „naprawa” | „naprawa” tylko dla akcji z zamkniętej listy przez okno skutków; konteksty spoza napraw podają własne tytuły; domyślne tytuły okna neutralne („Wykonano”, „Nie udało się”) | okno mówi prawdę o tym, co zrobiło | — |
| D-34 | A07-q5, A07-11 — fokus w oknie potwierdzenia | na tytule okna (`tabindex=-1`), „Wykonaj” osiągalny Tabem; przy ryzyku wysokim zawsze tytuł | Enter nie wykonuje naprawy bez przeczytania skutków; R-08 nie wymaga fokusu na „Wykonaj” | — |
| D-35 | A07-q6, A09-q6 — „token” | „klucz dostępu” (konta modelu, GitHub); „hasło dostępu” tylko dla haseł kont | zasady prostego języka zakazują „token”; „klucz” jest dokładniejszy dla kluczy API | — |
| D-36 | A07-q8 — „straż krytyczna”, „Danaco Official” | zostają jako nazwy własne | ustalone w tekstach i w `krytyczne.py` | — |
| D-37 | A07-q9, A07-17 — etykiety 11 px | 0,75 rem (12 px); ustawienie „Mniejszy (90 %)” zostaje | czytelność; zrzuty ekranu zmienią się minimalnie (do akceptacji na danaco-nexus) | przywrócić 0,6875 rem |
| D-38 | A07-q10, A07-21 — „dziś/wczoraj” w trybie z pliku | daty bezwzględne, gdy `app.tryb !== "na-zywo"` | jednoznaczność; stan z pliku bywa sprzed dni | liczyć względem zegara przeglądarki |
| D-39 | A07-q12, A07-24 — komunikaty błędów | tylko polskie zdania dla właściciela; `blad.message` do `console.error` | zasady prostego języka | — |
| D-40 | A08-q1 — „wolumin”/„wolumen” | „wolumin/woluminy” (strona i zaplecze) | forma słownikowa; jedna forma w jednym pliku | — |
| D-41 | A08-q3, A08-05 — serwer bez Dockera | stan normalny: `kontenery` zwraca `dostepne: true, lista: [], uwaga` (brak gniazda); awaria Dockera nadal `dostepne: false`; werdykt pulpitu bez zmian w tej iteracji | kafelek „Wymaga uwagi — brak danych” mylił dla serwerów bez Dockera; pole `uwaga` jest dodatkowe (kształt sekcji bez zmian) | ostrzegać przy braku gniazda |
| D-42 | A09-q1, A09-q3, A09-11 — „Danaco Config” vs repozytorium konfiguracji | nazwa własna „Danaco Config” zostaje; teksty mówią „konfiguracja miejsc Code CLI” (zakładka) i „Pliki konfiguracji serwera” (repozytorium `/<serwer>/danaco-config`); nadtytuł okna potwierdzenia zawsze z nazwą repozytorium; przedrostki w kodzie bez zmian | zmiana przedrostków `config-*`/`konfiguracja-*` to L bez korzyści dla właściciela | W22/następna iteracja |
| D-43 | A09-q4, A10-40 — „Restore points” | „punkty przywracania” (etykiety, README, testy); nazwa własna Veeam w nawiasie przy pierwszym użyciu | zasady prostego języka; forma odmienna „restore pointu” brzmi obco | przywrócenie „restore point” nieodmiennego |
| D-44 | A09-q7, A09-02 — formularze przy samoczynnym przeładowaniu | rejestr blokad przeładowania (`zarejestrujBlokadePrzeladowania`) i rejestracje wszystkich formularzy Danaco Config, repozytorium, dostępów, kont, zleceń; szkic Code CLI z inną wersją bazy nie jest porzucany po cichu (komunikat „pokaż/odrzuć”) | wariant zalecany przez A09 | zapisywanie szkiców wszystkich formularzy |
| D-45 | A10-q5, A10-44 — „atrapa”/„mock”/„stub” | „atrapa” (polskie) w nowych nazwach; istniejące `mock_stalwart.py`, `stub-*.cjs` zmienia W21 | reguła „wszystko po polsku” ma pierwszeństwo przed decyzją E1 („mock”) | przywrócić „mock” |
| D-46 | A10-q7, A10-27 — bramki | `ruff check app` w `danaco-diagnostic-wydanie` (błąd wydania, nie pominięcie) + `test_ruff`; bez CI w GitHubie i bez haka `pre-commit` | decyzja właściciela „GitHub tylko jako repozytorium”; hak wymagałby instalacji u każdego agenta | hak `pre-commit` z `ruff` i szybkimi testami |
| D-47 | A10-19, A10-q3 — kod dawnych układów w instalatorze | zostaje | nieznany stan obu serwerów | usunięcie po potwierdzeniu układu `danaco-services` i sekretów |
| D-48 | A05-q5, A05-15e, A10-45, A10-q10 — pliki `code-cli-config-index.json`, `code-cli-config-variables.json`, pakiety TSV/JSON | zostają bez zmian (nikt nie edytuje); README mówi prawdę o śledzeniu | usunięcie danych wymaga zgody właściciela | przeniesienie do `dokumentacja/…/zrodla/` albo usunięcie |
| D-49 | A10-16, A10-q12 — struktura testów | podkatalogi lustrzane do podpakietów (E.1), ale relokacja dopiero w fali 3 po wyniesieniu wspólnych podstaw do `pomoce/`; w fali 1 `test_asystent.py` dzielony na pliki w miejscu | 90 importów między testami (§1.3) | — |
| D-50 | A06-q6, A06-21 — załączniki w tmpfs | bez łącznego limitu w tej iteracji; `przejmij_pozostalosci` raz po starcie | zmiana miejsca przechowywania to decyzja projektowa | limit łączny 100 MB albo `data/asystent/zalaczniki` |
| D-51 | A03-q7, A03-04 — rozpoznanie sesji Claude | dopasowanie do programu (`argv[0]`) i skryptu interpretera, nie do dowolnego argumentu | fałszywe dopasowania (`tail -f /var/log/claude`) ukrywały sieroty i podnosiły ryzyko | przywrócić luźny wzorzec |
| D-52 | A04-q1, A04-01 — wysyłanie plików krytycznych | to samo sprawdzenie i okno ostrzeżenia co zapis z edytora; większy niż `MAKS_TEKST_B` plik krytyczny → odmowa z radą „otwórz w edytorze” | uszkodzony `sudoers`/`sshd_config` odcina serwer | odmowa dla wszystkich plików krytycznych |
| D-53 | A04-q7, A04-11 — drop-iny systemd jako krytyczne | tak (`.socket`, `.mount`, `.path`, `.target`, `*.d/*.conf`), jeśli W05 zmieści w pakiecie; inaczej fala 3 | błąd w drop-inie unieruchamia jednostkę tak samo | — |
| D-54 | A05-q7, A05-08 — kontrole dostępów jako root | `sprawdz_program` dla każdego argumentu będącego ścieżką bezwzględną | zamyka wykonanie kodu z klonu repozytorium przy „Zapisz dostępy” | ograniczenie do `/usr/local/sbin` |
| D-55 | A08-q2, A08-28 — skróty techniczne | „PID”, „UFW”, „SMART”, „MTU”, „UID” zostają z dymkiem; szczegóły Danaco Too (Ed25519, minisign, SHA-256, worker) do dymków, w wierszu skutek | objaśnione; pełne słowa zaciemniłyby kolumny | — |
| D-56 | A05-q10, A05-18 — wartości na stałe (konta, korzeń, adresy) | nazwane stałe modułu z komentarzem; przeniesienie do `ustawienia.json`/modelu dostępów w następnej iteracji (zmiana pól ustawień = kontrakt) | kontrakt pól ustawień | nowe pola ustawień |
| D-57 | A01-41 — nazwa pliku tokenu Cloudflare w pliku startowym | wartość `cloudflare-mail.token` zostaje (odpowiada plikowi na serwerze); komentarz w `diagnostic-config/README.md`; `port_caddy: null` usunięty | zmiana nazwy pliku tokenu wymaga działania na serwerze | zmiana nazwy pliku i wartości |
| D-58 | A06-q9, A06-23 — zdalna mowa | treść skryptu rozpoznawania nadal w poleceniu SSH (niezależność od wersji na sąsiedzie); docstring opisuje zamiar | zachowanie zamierzone | uruchamianie skryptu wdrożonego na sąsiedzie |
| D-59 | A06-q7, A06-22 — asystenci AI jako źródło ruchu | bez zmian (liczeni jako „wyszukiwarka”) | zmiana klasyfikacji to decyzja właściciela o zestawieniach | osobny typ „asystent AI” |
| D-60 | A02-q8 — czas życia sesji | bez zmian (odnawiana aktywnością) | decyzja właściciela | limit bezwzględny 24 h |
| D-61 | A10-q11 — pomiar pokrycia | nie w tej iteracji | wymaga `coverage` spoza biblioteki standardowej poza serwerami | jednorazowy pomiar w kontenerze |

## 8. Zadłużenie na następną iterację

| Obszar | Pozycje | Źródło |
|---|---|---|
| Angielskie ścieżki API | `/api/releases/{state,preview,screenshot,progress,check}`, `/api/orders/{list,details,agents,decisions,trace}`, `/api/costs/{accounts,usage,limits}`, `/api/model-accounts`, `/api/danaco-config/hooki/{scope,journal,notifications,trial-24h,validate,trial}`; parametry `rule`, `since`, `version`, `name`, `nr`, `group`, `from`, `to`, `rule_id`, `id` | A01-18, A02 słownictwo, A05 3.3 |
| Angielskie nazwy akcji (29) | `run-order`, `pause-order`, `resume-order`, `stop-order`, `takeover-order`, `message-agent`, `stop-all-agents`, `release-prepare`, `release-run`, `release-rollback`, `push-main`, `model-account-reveal`, `model-account-token-set`, `model-account-check`, `model-account-oauth-start`, `model-account-oauth-finish`, `rules-kill-switch`, `rule-resume` i pozostałe z Z4 raportu A10 | A03-07, A05 3.2 |
| Pola JSON odpowiedzi | `engine` (`/api/asystent/rozpoznaj`), `silnik`, `statystyki`, `kolejka` (`/api/orders/*`), `kill_switch`, `counters`, `auto_disabled`, `diff` (hooki), `id`, `email`, `routing`, `catch_all`, `konto_id` (poczta, Cloudflare), `ctr` (odwiedziny), `wolne_gb` (maszyny, GB dziesiętne), pola żądania zleceń `goal`, `roles`, `effort`, `max_turns`, `budget_usd`, `max_minutes`, `no_progress_turns`, `write_scope`, `worktree`, wartości `group` kosztów `session/day/account/model/agent/project` | A06, A04, A05, A08-33 |
| Podpolecenia i flagi | `code-cli-sessions-dry-run --all` (→ `sesje-code-cli --proba --wszystkie`); `danaco-diagnostic-wydanie`: `prepare`, `install-version`, `memory-check`, `preview`, `push`, `--require-main` | A01-18, A10-22 |
| Pola ustawień | `gh_config_dir` (→ `katalog_gh`), `logi`/`katalog_logow` (nazwa klucza JSON), `odwiedziny.aplikacja` (nowe, zamiast stałych w kodzie), `strony.domeny_poczty`, listy kont agregacji kosztów/zleceń, konto wydań, adres Danaco Too, `narzedzia_lokalne_bez_sesji` | A01-18, A01-30, A06-14, A04-20, A05-18, A02-03 |
| Format stanu | pole `progi.bezczynna_cpu_proc` (martwy próg), `kontenery.dostepne` semantyka (A08-05 druga część: werdykt pulpitu), `kopie` czas dziennika jako ISO | A03-05, A08-05, A08-14 |
| Pliki danych | `data/costs/current.json`, `day-<data>.json`, `data/orders/queue/` (odbiorca kolejki nieznany), `limits.json` | A05 3.3, A05-q9 |
| Architektura | usunięcie aliasów i przepisanie importów (W21), relokacja testów (W21), przegrupowanie komponentów i podział `wspolne/` (W22), `@layer` (W24), `E501`/`ruff format` (W25), `pliki-danych.json`, własność klas CSS (A07-27, A08-35, A09-08), wspólne wzory obszarów (A08-14/15/16/34), `OdczytySerwerow` przez `WykonawcaZdalny`, A03-22, A03-23 | §1.3 |
| Bezpieczeństwo (decyzje) | D-14 (lokalne procesy bez sesji, `stan.json`), D-16 (jednostka systemd), D-17 (próg na adres), D-19 (katalog dziennika), D-20 (odcisk hosta), D-26 (akcje Too), D-60 (czas życia sesji) | §7 |
| Testy | scenariusze przeglądarkowe dla 27 komponentów bez testu (A08-09, A09-12, A10-15), pokrycie (`coverage` jednorazowo), czekanie na warunek w pozostałych `.cjs` | A10 |
| Dokumentacja | archiwum `docs/` (W23), `dokumentacja/stan.md` (żywy stan prac), decyzje z `rozbudowa.md` przeniesione do rejestru (W14 robi pierwszy przebieg) | A10-38 |

## 9. Kontrola rozłączności plików

Plik `P1-wlasnosc-plikow.tsv` (kolumny `sciezka<TAB>pakiet`, pakiet ∈ {W01…W19, nikt}) powstał skryptem z `git ls-tree -r b630fe5`
(1 035 plików); każdy plik występuje raz. W fali 1 pakiety W01–W10 edytują wyłącznie swoje pliki z TSV (plus pliki nowe i szkieletowe
wymienione w briefie); `W14`, `W15`, `W18` w TSV oznaczają pliki, których w fali 1 nikt nie dotyka (zgłoszenia zbiera właściciel z fali 2);
`nikt` — pliki, których nie zmienia żadna fala tej iteracji. Listy fali 2 (bloki „Pliki po fali 1” w `P1-pakiety/W11.md`…`W19.md`) opisują
stan po scaleniu fali 1: `katalog/**` = cały katalog, `*` = wzorzec w jednym segmencie ścieżki, `! ścieżka` = wyłączenie z wzorca pakietu.

Kontrola:

```sh
cd /home/user/danaco-diagnostic && python3 docs/audyt-2026-10-18/P1-kontrola-wlasnosci.py
# po otrzymaniu gałęzi wykonawcy fali 1:
python3 docs/audyt-2026-10-18/P1-kontrola-wlasnosci.py --galaz <gałąź> --pakiet W05
# fali 2 (baza = SHA gałęzi głównej po scaleniu W01–W10):
python3 docs/audyt-2026-10-18/P1-kontrola-wlasnosci.py --galaz <gałąź> --pakiet W13 --baza <SHA>
```

Skrypt sprawdza: (1) każdy plik z `git ls-tree -r b630fe5` ma dokładnie jeden wiersz w TSV i każdy wiersz TSV wskazuje istniejący plik;
(2) dla każdego briefu `P1-pakiety/W*.md` zbiór ścieżek w bloku „Istniejące w repozytorium (stan HEAD)” równa się zbiorowi wierszy TSV tego
pakietu; (3) bloki „Pliki po fali 1” pakietów W11–W19 są parami rozłączne (z uwzględnieniem `**`, `*` i wyłączeń `!`); (4) z opcją
`--galaz <gałąź> --pakiet Wnn [--baza <SHA>]` porównuje `git diff --name-only <baza>...<gałąź>` z listą pakietu (dozwolone dodatkowo: pliki
szkieletowe `__init__.py` z §2.8, `docs/audyt-2026-10-18/P2-raporty/Wnn.md`, pliki z bloku „Nowe pliki” briefu, a dla fali 2 — wzorce bloku
„Pliki po fali 1”).

Wynik na stanie planu (18.10.2026): 1 035 plików, bez naruszeń; podział: W01 69, W02 80, W03 46, W04 65, W05 79, W06 89, W07 99, W08 70,
W09 194, W10 80, W14 10, W15 1, W18 1, nikt 152. Bloki fali 2: W11 12, W12 16, W13 39, W14 8, W15 45, W16 44, W17 18, W18 33, W19 45 wpisów.
