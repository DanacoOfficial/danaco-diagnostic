# Konta w plikach scalonych pakietów W02, W03 i W06 — raport wykonawcy

| Pole | Wartość |
|---|---|
| Gałąź | `naprawa/konta-scalone` w `/home/user/wt/konta-scalone`, odgałęziona od `963f928` (W02, W03 i W06 scalone) |
| Zasady | `docs/audyt-2026-10-18/P3-konta.md` z `/home/user/danaco-diagnostic` w wersji `c572a0f` (trzy konta użytkowników, katalogi kont). Kopia P3 w tym drzewie jest starsza i niezmieniona (nie należy do mojego zakresu) |
| Commity | 12 zmian i ten raport (`git log --oneline 963f928..HEAD`); bez pushu, bez `rebase`, `--amend`, `stash` i `reset --hard` |
| Środowisko | kontener bez konta `admin`, root, bez `rsync`, bez `axe-core` (sprawdzenia dostępności są pomijane), Python 3.13, Node 22.22.0, Chromium z `/opt/pw-browsers` |

## 1. Wynik w liczbach

- Zamienionych miejsc: **234 w 28 plikach** (29. zmieniony plik to komentarz w `zrzuty.cjs`). Liczone jako wystąpienia konta `admin` (także `dom_admina`, `admin-cli`, `%28admin%29`, `danaco-admin@…`) w plikach pakietów W02, W03 i W06.
- Dodatkowo, w tych samych listach kont, krótkie `agent` zamieniono na `danaco-agent` w 17 miejscach (tam, gdzie stało obok `admin` w liście kont właściciela: makieta dostępu, formularz klucza, ACL, lista procesów).
- Pozostało w plikach W02, W03 i W06: 9 trafień `\badmin\b`, wszystkie z powodem (rozdział 4).
- Wszystkie 30 plików z trafieniami `admin` należących do W02, W03 i W06 przeszło przez ręczny przegląd; właściciela ustaliłem z `P1-wlasnosc-plikow.tsv` i `git diff -M -C --find-copies-harder c0c4da0 HEAD` (aliasy zostawione w starych ścieżkach wymagały wykrywania kopii, bo samo `-M` nie widzi przeniesień).

## 2. Przyjęte role (zasada „rola, nie słowo”)

| Rola w danych | Konto | Gdzie zastosowano |
|---|---|---|
| właściciel: połączenia SSH (`ssh_konto`, `ssh -G`, `setpriv --reuid`, `sshd-session`), właściciel plików i uprawnień, klucze logowania, `gh`, konto w formularzu dodawania serwera, konta w obszarach Dostęp i Konta, plik sudoers | `danaco-official` | `test_zapora_blokada`, `test_porzadek`, `test_procesy`, `test_serwer`, `stub-api.cjs`, `scenariusze.cjs`, `dostep-probny.json`, `bezpieczenstwo.cjs`, `dostep.js`, `konta.js`, `uwierzytelnienia.js` |
| sesje i procesy Claude (ścieżka programu w domu konta, `sesje/<konto>`, tabele sesji, grupy `session-N.scope`, sesje maszyn) | `danaco-agent` | `stan_probny.py`, `test_sesje`, `test_porzadek`, `test_procesy`, `test_zakonczenie_grup`, `test_maszyny`, `test_wyniki_maszyn`, `test_serwer_maszyny` |
| asystent panelu (`asystent.uzytkownik`, jego dom i katalog sesji, `Requested-By` instalacji apt) | `danaco-diagnostic-agent` | `test_danaco_code_cli_sessions*.py`, `sesje-claude.cjs`, `test_aktualizacje`, `test_kosz_kopie_aktualizacje_przegladarka`, `kosz-kopie-aktualizacje.cjs` |
| program (`danaco-diagnostic`) | nigdzie nie użyty jako konto | — |

Numery kont w danych, które je pokazują: `danaco-official` 1001, `danaco-agent` 1002 (jak w `test_konta_bezpieczenstwo.py`), `danaco-diagnostic-agent` 1018 (jak w `dokumentacja/ekran-dostepy.md`).

## 3. Zmienione pliki (liczba zamienionych miejsc)

### W06 (129)
| Plik | Miejsca | Co |
|---|---|---|
| `domeny/zarzadzanie/tokeny_github.py` | 8 | `dom_admina`, `_dom_admina` → `dom_wlasciciela`, `_dom_wlasciciela` (kod czytał już konto `danaco-official`) |
| `testy/test_tokeny_github.py` | 1 | argument `dom_wlasciciela=` |
| `szablon/komponenty/dostep/dostep.js` | 3 | „kont root, danaco-official i danaco-agent” (zgodnie z `KONTA` w `dostep_wzorzec.py`) |
| `szablon/komponenty/konta/konta.js` | 1 | j.w. |
| `szablon/komponenty/uwierzytelnienia/uwierzytelnienia.js` | 3 | „logowanie gh konta danaco-official”, „tylko konto danaco-official może go czytać” |
| `testy/przegladarka/dostep-probny.json` | 28 (+9 `agent`) | konta `danaco-official` i `danaco-agent`, ścieżki `domy/<konto>`, podręczny katalog nagrania, etykieta klucza `danaco-official@danaco-pc` |
| `testy/przegladarka/bezpieczenstwo.cjs` | 1 (+2 `agent`) | wiersz konta, wybór konta klucza |
| `testy/przegladarka/sesje-claude.cjs` | 1 | konto na liście zapisanych sesji |
| `testy/test_danaco_code_cli_sessions.py` | 65 | konto asystenta, dom (`dom_asystenta`), `sesje/<konto>`, klucze sesji, `uid_konta`, SSH do drugiego serwera z `danaco-official` |
| `testy/test_danaco_code_cli_sessions_przegladarka.py` | 5 | dom i katalog sesji pierwszego serwera |
| `testy/test_zapora_blokada.py` | 5 | `ssh_konto`, `ssh -G`, `setpriv --reuid` |
| `testy/test_zakonczenie_grup.py` | 2 | ścieżka programu Claude w domu `danaco-agent` |
| `testy/test_wyniki_maszyn.py` | 4 | sesja cudza `danaco-agent-cli` konta `danaco-agent` |
| `testy/test_serwer_maszyny.py` | 2 | komunikat o sesji `danaco-agent-cli` |

### W03 (37)
| Plik | Miejsca | Co |
|---|---|---|
| `testy/przegladarka/stub-api.cjs` | 15 (+2 `agent`) | właściciel plików i konto 1001, teksty kont krytycznych, członkowie grup, procesy, klucz publiczny, lista kont ACL |
| `testy/przegladarka/scenariusze.cjs` | 16 (+4 `agent`) | formularz serwera, uprawnienia, właściwości, Konta, Dostęp, plik sudoers, trasa grupy pamięci |
| `testy/zrzuty_ekranu.py` | 1 | zakodowana trasa grupy pamięci; przekazanie zmiennej `DANACO_ZRZUTY_PLIK_KRYTYCZNY` |
| `testy/przegladarka/zrzuty-stany.cjs` | 1 | plik krytyczny z danych próbnych zamiast literału |
| `testy/przegladarka/zrzuty.cjs` | 0 | opis nowej zmiennej w nagłówku |
| `testy/test_serwer.py` | 1 | `konto_ssh` |
| `testy/dane/README.md` | 3 | konto uruchamiające testy; kolumna „Kto tworzy” |

### W02 (68)
| Plik | Miejsca | Co |
|---|---|---|
| `testy/pomoce/stan_probny.py` | 19 | użytkownik procesów, grupy `session-12/13.scope`, konto sesji, katalog sesji, sesja maszyny |
| `testy/test_sesje.py` | 13 | sesje na koncie `danaco-agent`; wykaz kont posortowany po nazwie (`agent` przed `danaco-agent`) |
| `testy/test_porzadek.py` | 12 | ścieżki Claude i sesji, `sshd-session`, `ssh -G`, `ssh_konto` |
| `testy/test_procesy.py` | 13 | ścieżki Claude, `sshd`, etykiety grup użytkownika |
| `testy/test_maszyny.py` | 5 | sesja maszyny; rola `admin` zostaje |
| `testy/test_aktualizacje.py` | 4 | `Requested-By: danaco-diagnostic-agent (1018)` |
| `testy/test_kosz_kopie_aktualizacje_przegladarka.py` | 1 | dziennik apt dla testu strony |
| `testy/przegladarka/kosz-kopie-aktualizacje.cjs` | 1 | sprawdzenie konta bez numeru |

### Zmiany poza samą zamianą `admin` (z powodem)
- `agent` → `danaco-agent` w 17 miejscach, wyłącznie w listach, gdzie stał razem z `admin` i musi pasować do `KONTA` z kodu (Dostęp, Konta, ACL, wybór konta klucza, lista procesów).
- `claude-1001` → `claude-1002` w `test_porzadek.py` (numer konta agenta przy ścieżce w domu `danaco-agent`).
- `Testy: przeglądarkowy test sesji Code CLI` (`e0568b7`): próg `WPISY_NA_STRONE` jest w `sesje_code_cli_przebieg.py`, a test podmieniał go w module sesji; test padał błędem `AttributeError` jeszcze przed zmianą kont (regresja po podziale modułu). Bez tej poprawki nie dało się sprawdzić zamiany kont w tym teście.
- `zrzuty_ekranu.py` i `zrzuty-stany.cjs`: nazwa pliku sudoers była powtórzona w dwóch miejscach, z czego jedno należy do W07 (`dane_config.py`). Teraz narzędzie przekazuje ją zmienną `DANACO_ZRZUTY_PLIK_KRYTYCZNY`, więc zmiana nazwy w danych W07 i W10 niczego tu nie zepsuje.

## 4. Pozostawione z powodem

| Miejsce | Powód |
|---|---|
| `domeny/zarzadzanie/konta_serwera.py:42` (grupa `admin` na liście grup wrażliwych) | tabela 2 w P3: grupa Ubuntu, którą program ma nadal chronić |
| `domeny/zarzadzanie/tokeny_github.py:44` (`admin-danaco-nexus`, `admin-danaco-server`, `admin-danaco-vm-remote`) i `test_tokeny_github.py:40` | tabela 2: istniejące nazwy plików sekretów na serwerach, zmiana wymaga migracji |
| `stub-api.cjs:491` (konto poczty `admin`, `administrator: true`) i `scenariusze.cjs:3615` (`admin@danaco-group.pl`) | tabela 2: użytkownik API poczty Stalwart |
| `"rola": "admin"` w `test_maszyny.py` (2), `test_wyniki_maszyn.py` (1), `test_kontenery_maszyny_przegladarka.py` (1) | nazwa roli z zewnętrznej konfiguracji maszyn (`limity_roli`), zob. „Odłożone” |
| `test_porty_dockera.py:207` (`/nexus-admin-1`) | nazwa kontenera (usługa `admin` projektu nexus), nie konto |
| w kolumnie „Kto tworzy” README nowych katalogów W02, W03 i W06 stoi „administrator” | P1 §2.10 wymaga „administrator” (nie „admin”); to nie nazwa konta, więc ich nie ruszałem. Ten sam wybór zastosowałem w `testy/dane/README.md` |

## 5. Odłożone (wymaga potwierdzenia na serwerze lub w danaco-config)

1. Rola maszyn `"admin"` (`limity_roli(..., "admin")`, pole `rola` w danych maszyn) — nazwa roli z konfiguracji spoza repozytorium; zostaje w 4 miejscach powyżej.
2. Nazwy plików sekretów `admin-danaco-nexus`, `admin-danaco-server`, `admin-danaco-vm-remote` — zmiana nazwy pliku to migracja na serwerach.
3. Identyfikatory zadań maszyn w danych próbnych (`admin-cli`, `agent-cli`): zamieniłem `admin-cli` na `danaco-agent-cli`; nie wiem, czy rzeczywiste identyfikatory brokera maszyn mają postać `<konto>-cli`.

## 6. Do potwierdzenia

1. `danaco-diagnostic` w roli konta w kodzie W06: `KONTA_NIEUSUWALNE` w `konta_serwera.py:34` i odpowiadający mu fałszywy `passwd` w `test_konta_bezpieczenstwo.py:22,119`. Nie zmieniałem (reguła „katalogi kont”: nie przepisywać na domysł). Do sprawdzenia w `accounts.tsv`, czy katalogiem jest `danaco-diagnostic`, czy `danaco-diagnostic-agent`. Konto `danaco-diagnostic-agent` i tak łapie reguła prefiksu `danaco-` (ostrzeżenie „konto usługi Danaco”).
2. W `test_danaco_code_cli_sessions.py` i `…_przegladarka.py` dawne `admin` było jednocześnie kontem asystenta, właścicielem domu z sesjami i katalogiem `sesje/<konto>`. Zamieniłem je na jedno konto `danaco-diagnostic-agent` (zgodnie z rozstrzygnięciem o katalogach kont); wariant z podziałem (dom z sesjami: `danaco-agent`, asystent osobno) wymagałby rozdzielenia asercji o liczbie sesji na konto.
3. Kategorie sesji w kodzie nazywają się `wlasciciel-terminal` i `wlasciciel-aplikacja` (sesje uruchomione przez właściciela), a w danych próbnych konto tych sesji to `danaco-agent` (P3, wiersz „sesje agentów”). Gdyby właściciel chciał w tych kategoriach `danaco-official`, zmiana dotyczy `stan_probny.py`, `test_sesje.py`, `test_porzadek.py`, `test_procesy.py`.
4. Krótkie konto `agent` (bez `danaco-`) zostało obok `danaco-agent` w danych sesji i maszyn: `stan_probny.py` (`session-5.scope (agent)`, `agent-cli`, `katalogi`), `test_sesje.py`, `test_danaco_code_cli_sessions*.py`, `sesje-claude.cjs`, etykiety kluczy w `dostep-probny.json`. To nie `admin`, więc poza zadaniem; do decyzji, czy zamienić na `danaco-agent`.
5. `Requested-By` w historii apt przypisałem asystentowi (`apt-get install -y -q`, P3: „instalacje wykonane przez asystenta”), z numerem 1018. Gdyby instalował właściciel, byłby `danaco-official (1001)`.
6. Podręczny katalog nagrania makiety dostępu (`accounts/danaco-agent/tmp/...`) i konta `sshd-session` w testach procesów (`danaco-official`) to wybór bez wpływu na wynik testów.

## 7. Poza zakresem (inny pakiet)

Poniższych plików nie edytowałem; liczba to trafienia `\badmin\b` w ich obecnym stanie (razem 1047).

| Pakiet | Plik (trafienia) |
|---|---|
| W01 (400) | `app/README.md` (11), `app/danaco-diagnostic-wydanie` (2), `app/danaco-diagnostic-zainstaluj` (5), `app/danaco_diagnostic/README.md` (177), `app/danaco_diagnostic/oczyszczanie.py` (1), `app/danaco_diagnostic/opisy_uslug.py` (1), `app/danaco_diagnostic/ustawienia.py` (3), `app/systemd/README.md` (5), `app/testy/README.md` (161), `app/testy/podstawa.py` (2), `app/testy/test_caddy_odczyt.py` (2), `app/testy/test_oczyszczanie.py` (2), `app/testy/test_ustawienia.py` (6), `app/testy/test_wydanie_zdalne.py` (1), `diagnostic-config/README.md` (12), `diagnostic-config/ustawienia-danaco-nexus.json` (3), `diagnostic-config/ustawienia-danaco-server.json` (6) |
| W04 (63) | `app/danaco_diagnostic/akcje.py` (1), `app/szablon/komponenty/serwery-dodawanie/serwery-dodawanie.js` (2), `app/testy/e2e/README.md` (6), `app/testy/e2e/uruchom.sh` (1), `app/testy/przegladarka/narzedzia-napraw.cjs` (1), `app/testy/test_akcje.py` (2), `test_akcje_maszyn.py` (2), `test_dodawanie_serwerow.py` (10), `test_dostepy.py` (13), `test_odczyty_zarzadzania.py` (3), `test_poczta_serwerow.py` (1), `test_polaczenia.py` (1), `test_sasiedzi.py` (8), `test_sprawdzenie.py` (5), `test_usluga.py` (1), `test_usluga_probna.py` (2), `test_zadania_szczegoly.py` (4) |
| W05 (37) | `app/testy/test_eksplorator.py` (9), `test_terminal.py` (5), `test_terminal_api.py` (1), `test_uprawnienia.py` (20), `test_uprawnienia_api.py` (2) |
| W07 (28) | `app/danaco_diagnostic/config_instrukcje.py` (2), `config_nakladka.py` (1), `app/szablon/komponenty/config-miejsce/config-miejsce.js` (1), `app/testy/dane_config.py` (3), `modele_js/config-model.test.mjs` (2), `pomoce_config.py` (2), `przegladarka/danaco-config.cjs` (3), `test_config_code_cli_zapis.py` (1), `test_config_zapis.py` (1), `test_config_zasoby.py` (12) |
| W08 (29) | `app/danaco_diagnostic/config_accounts_akcje.py` (3), `config_hooks.py` (1), `config_rozpoznanie.py` (1), `danaco_too.py` (1), `app/testy/przegladarka/stub-narzedzia.cjs` (2), `test_config_code_cli_zgodnosc.py` (2), `test_config_hooki_zainstalowane.py` (3), `test_config_hooks.py` (2), `test_config_raport.py` (3), `test_config_rozpoznanie.py` (8), `test_config_zgodnosc.py` (2), `test_costs.py` (1) |
| W09 (15) | `app/danaco_diagnostic/odwiedziny_zbieranie.py` (2), `app/pomiar/README.md` (2), `app/szablon/wspolne/stale.js` (1), `app/testy/odwiedziny_pomoc.py` (2), `app/testy/pomiar/README.md` (2), `app/testy/test_odwiedziny_api.py` (6) |
| W10 (48) | `app/asystent/README.md` (2), `app/danaco_diagnostic/asystent.py` (1), `app/testy/mock_stalwart.py` (2), `przegladarka/stub-asystent.cjs` (1), `repozytorium_probne.py` (2), `test_asystent.py` (16), `test_asystent_api.py` (1), `test_asystent_polecenia.py` (2), `test_asystent_ustawienia.py` (4), `test_mowa_google.py` (2), `test_repozytorium_konfiguracji.py` (10), `test_zarzadzanie_poczta.py` (5) |
| W14 (29) | `README.md` (21), `dokumentacja/ekran-dostepy.md` (8) |
| W18 (36) | `app/testy/przegladarka/README.md` (36) |
| nikt (362) | `diagnostic-config/code-cli-config-index.json` (328) i `code-cli-config-variables.json` (6) — cudze dane, tabela 2; `app/szablon/edytor/edytor.js` (1), `app/szablon/edytor/zrodlo/README.md` (6), `app/szablon/terminal/zrodlo/README.md` (7) — źródła zewnętrzne; bez właściciela i bez wyłączenia: `app/szablon/edytor/README.md` (2), `app/szablon/terminal/README.md` (2), `app/szablon/zasoby/README.md` (8) (kolumna „Kto tworzy”), `diagnostic-config/dostepy.json` (2) |

Poza zakresem polecenia `git grep` są jeszcze `dokumentacja/README.md` (3), `data/README.md` (1), `docs/zaleglosci.md` (1) (W14), `logs/README.md` (1) i `dokumentacja/zamkniecie-zaleglosci-2026-10.md` (1) (bez właściciela) oraz dokumenty historyczne z tabeli 2.

### Zależności z innymi pakietami (do uwzględnienia przy scaleniu)
1. **W04, `serwery-dodawanie.js`**: domyślne konto formularza (`sw.formularz = { konto: "admin" }` oraz `(f.konto || "admin")`) musi stać się `danaco-official`. Do tego czasu sprawdzenie `dodawanie: formularz z kontem danaco-official` w `scenariusze.cjs` (scenariusz `scenariuszDodawaniaSerwera`) jest czerwone; to jedyne czerwone sprawdzenie związane z kontami.
2. **W07 i W10**: `dane_config.py:38` oraz `repozytorium_probne.py` nazywają plik `accounts/sudoers.d/admin`; narzędzie zrzutów bierze nazwę z `dane_config.PLIK_KRYTYCZNY`, więc zmiana nazwy tam nic tu nie psuje. W05 (`test_eksplorator.py`, `/etc/sudoers.d/admin`) i W10 powinny przyjąć tę samą nazwę `danaco-official`.
3. **W01**: moje testy nie wymagają atrapy `testy/pomoce/konta_systemowe.py` (żaden nie woła `getpwnam` dla nowych kont).

## 8. Testy i ruff

| Sprawdzenie | Wynik |
|---|---|
| `python3 -m unittest` dla 21 dotkniętych modułów (`test_tokeny_github`, `test_zapora_blokada`, `test_zakonczenie_grup`, `test_wyniki_maszyn`, `test_serwer_maszyny`, `test_danaco_code_cli_sessions`, `test_serwer`, `test_usluga`, `test_sesje`, `test_porzadek`, `test_procesy`, `test_maszyny`, `test_aktualizacje`, `test_dostep`, `kontraktowe.test_stan_ksztalt`, `test_strona`, `test_zrzuty_ekranu`, `test_konta_bezpieczenstwo`, `test_konta_serwera`, `test_odczyty_zarzadzania`, `test_porty_dockera`) | 720 testów, OK (2 pominięte jak przed zmianą) |
| `ruff check` na zmienionych plikach `.py` | czysto; `ruff check app` zgłasza nadal 12 błędów, wszystkie w plikach W01, W07 i W08 (tyle samo co w `01-testy-bazowe.md`) |
| `node --check` na zmienionych `.js` i `.cjs` | bez błędów |
| `test_strona_przegladarka` (pełny `scenariusze.cjs`, 444 s) | 979 sprawdzeń OK, 2 czerwone: `dodawanie: formularz z kontem danaco-official` (zależność od W04) i `scenariuszDziennikow` (pada też na czystym `git archive 963f928`, brak pola „Jednostka (puste: cały system)”, niezwiązane z kontami) |
| `test_bezpieczenstwo_przegladarka` | wynik identyczny jak przed zmianą: 86 OK i te same 3 czerwone sprawdzenia „omija UFW” (test oczekuje „Omija UFW”, komponent pisze „Omija zaporę”); niezwiązane z kontami |
| `test_danaco_code_cli_sessions_przegladarka` | OK (przed zmianą błąd `AttributeError: WPISY_NA_STRONE`, poprawione w `e0568b7`) |
| `test_kontenery_maszyny_przegladarka`, `test_kosz_kopie_aktualizacje_przegladarka`, `test_procesy_dyski_przegladarka`, `test_zrzuty_ekranu_przegladarka`, `test_sciezki_przegladarka`, `test_historia_napraw_przegladarka`, `test_alarmy_dzialania_przegladarka`, `test_uslugi_dzienniki_przegladarka` | OK |
| zrzut stanu `konfiguracja-ryzyko-zapisu` i widoku grupy `session-12.scope (danaco-agent)` narzędziem `zrzuty_ekranu` | 2 zrzuty, 0 błędów |
| błędy `getpwnam(): name not found: 'admin'` w moich plikach | brak; `test_danaco_code_cli_sessions.TestZbieraniaSesji` przechodzi (naprawione wcześniej commitem W06 `09e610f`, teraz także na koncie `danaco-diagnostic-agent`). Pozostałe grupy z tym błędem (`test_asystent*`, `test_dostepy.TestKluczy`) należą do W10 i W04 |
