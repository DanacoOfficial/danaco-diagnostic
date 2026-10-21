# app/danaco_diagnostic

## Cel
Pakiet Pythona usługi `danaco-diagnostic`: zbieranie stanu serwera, odpytywanie drugiego serwera, API HTTP, akcje
naprawcze z hasłem właściciela i generowanie `index.html`. Pola stanu, API i reguły akcji opisuje rozdział „Stan i API”
w `README.md` katalogu diagnostyki.

## Kto korzysta
`danaco-diagnostic.service` (`python3 -m danaco_diagnostic usluga`), polecenie `danaco-diagnostic` (`stan`, `strona`,
`wykonaj-podpisane`, `pliki`, `zadania-szczegoly`, `zarzadzanie-odczyt -`, `sprawdz`, `asystent`), testy w `../testy/`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `__init__.py` | stałe programu, wersja programu i kontraktu | danaco-official | tak |
| `__main__.py` | polecenia: `usluga`, `stan`, `strona`, `wykonaj-podpisane`, `sprawdz`, `pliki`, `zadania-szczegoly`, `zarzadzanie-odczyt` | danaco-official | tak |
| `ustawienia.py` | wczytanie i walidacja `settings.json` z wartościami domyślnymi | danaco-official | tak |
| `danaco_official_access_file.py` | plik pochodny `/etc/danaco/diagnostic/danaco-official-access.json` (0644, tylko `serwer`, `wyjscie`, `danaco_config.korzen`) zapisywany przy starcie usługi i wczytywany przez pomocnika połączenia z komputerem właściciela na kontach bez roota (kontrola właściciela i praw pliku) | danaco-official | tak |
| `krytyczne.py` | wbudowana lista obiektów krytycznych dla serwera (usługi, kontenery, zadania) i teksty ostrzeżeń „Obiekt krytyczny dla serwera. <skutek>” dla okien potwierdzenia; niczego nie blokuje | danaco-official | tak |
| `asystent.py` | asystent AI: konta Claude, rozmowy, strumień zdarzeń, kontekst ekranu, propozycje napraw, mowa (rozpoznawanie i synteza) | danaco-official | tak |
| `asystent_rozmowy.py` | historia rozmów asystenta na serwerze (`data/asystent/rozmowy.json`, 0600): wczytanie odporne na uszkodzenia, zapis atomowy, limit rozmów i retencja z ustawień (domyślnie 8 rozmów, 30 dni) | danaco-official | tak |
| `asystent_proces.py` | proces asystenta na koncie miejsca Code CLI: program, argumenty i zmienne od usługi, token potokiem (polecenie `asystent`) | danaco-official | tak |
| `asystent_miejsce.py` | wiersz polecenia asystenta z miejsca Code CLI (`danaco-code-cli command danaco-official/asystent`): odczyt, walidacja, błąd czytelny dla użytkownika | danaco-official | tak |
| `asystent_polecenia.py` | rozpoznawanie poleceń asystenta: czy zmieniają system, na którym serwerze działają i jak opisać krok słowami (dla dziennika akcji; polecenie nierozpoznane liczy się jako zmieniające) | danaco-official | tak |
| `asystent_zalaczniki.py` | pliki dołączone do rozmowy z asystentem: walidacja typu (sygnatura obrazu, UTF-8), rozmiaru i nazwy oraz zapis w katalogu roboczym rozmowy (`/run`, tmpfs) | danaco-official | tak |
| `asystent_ustawienia.py` | ustawienia asystenta zmieniane w oknie „Ustawienia asystenta” (`data/asystent/ustawienia-asystenta.json`, 0600) i instrukcja systemowa z historią 20 wersji | danaco-official | tak |
| `asystent_mowa.py` | mowa asystenta: Google Cloud najpierw, zapasowo lokalnie (faster-whisper i Piper w osobnych jednostkach na koncie bez uprawnień administratora) | danaco-official | tak |
| `mowa_google.py` | klient Google Cloud Text-to-Speech (Chirp 3 HD) i Speech-to-Text na bibliotece standardowej; nagranie zamieniane przez ffmpeg na PCM lokalnie albo na sąsiednim serwerze | danaco-official | tak |
| `terminal.py` | terminal w przeglądarce: PTY z konsolą z modelu dostępów na koncie z modelu (`systemd-run --pty` na tym serwerze; na drugim `ssh -tt` z kluczem Danaco Official w jednostce roota), bufor wyjścia z wznawianiem, limity, nadzór sesji, bezczynności i rozłączenia | danaco-official | tak |
| `mowa_zdalna.py` | zapasowa mowa lokalna na sąsiednim serwerze przez SSH (`asystent.mowa.mowa_serwer`): stałe polecenia rozpoznawania i Pipera, kody błędów połączenia, sprawdzenie programów na sąsiedzie | danaco-official | tak |
| `mowa_rozpoznawanie.py` | rozpoznawanie mowy w środowisku `python-mowa` (faster-whisper), parametry i nagranie ze standardowego wejścia | danaco-official | tak |
| `kontekst.py` | kontekst zbierania, uruchamianie poleceń bez powłoki, pomocnicze formatowanie (czas, rozmiary, liczby po polsku) | danaco-official | tak |
| `dziennik.py` | wpisy do dziennika systemowego (`danaco-diagnostic`) i dziennik akcji w `logs/` | danaco-official | tak |
| `pliki.py` | zapis plików stanu atomowo (plik tymczasowy i podmiana) | danaco-official | tak |
| `oczyszczanie.py` | maskowanie sekretów w poleceniach procesów i wierszach dziennika | danaco-official | tak |
| `system.py` | procesor, pamięć, swap, PSI, dyski, rozruch | danaco-official | tak |
| `procesy.py` | procesy, grupy pamięci, zombie, sieroty, wiszące, zapomniane, zatrzymane, ocena możliwości zakończenia | danaco-official | tak |
| `uslugi.py` | jednostki systemd | danaco-official | tak |
| `opisy_uslug.py` | opis usług, procesów i kontenerów prostym językiem: do czego służą, którego projektu dotyczą, ważność (słownik usług systemowych, wzorce nazw Danaco, katalog jednostki, projekt compose) | danaco-official | tak |
| `jednostki.py` | wspólne dla usług i zadań zaplanowanych: poprawność nazwy jednostki systemd (według rodzaju), odczyt `systemctl show` i czekanie na stan | danaco-official | tak |
| `zarzadzanie_uslugami.py` | ochrona usług, działania według stanu, zależności, dziennik i wykonanie akcji na jednostkach systemd | danaco-official | tak |
| `kontenery.py` | kontenery Docker (API przez gniazdo) | danaco-official | tak |
| `maszyny.py` | strefy środowisk: stan, uruchomienie (start w tle, jeden na strefę), pobranie wyników i zatrzymanie gniazda przez brokera stref | danaco-official | tak |
| `wyniki_maszyn.py` | pobranie wyników maszyny uruchomionej z tej strony: archiwum w `data/wyniki-maszyn/` i jednorazowy link | danaco-official | tak |
| `siec.py` | interfejsy, WireGuard, osiągalność drugiego serwera, monitoring sieci | danaco-official | tak |
| `wireguard.py` | odczyt interfejsu WireGuard przez generic netlink (bez narzędzia `wg`, bez kluczy) | danaco-official | tak |
| `sesje.py` | sesje Claude Code i agentów (rodzaj, miejsce Code CLI aplikacji), katalogi sesji, sekcje README sesji, ocena aktywności sesji | danaco-official | tak |
| `danaco_code_cli_sessions.py` | pełny wykaz sesji zapisanych wszystkich kont (katalogi sesji, transkrypty katalogów konfiguracji Claude), opis i przebieg rozmowy (odczyty `sesje-claude`, `sesja-opis`, `sesja-przebieg`), akcje `usun-sesje-claude` (do kosza) i `zakoncz-sesje-claude` | danaco-official | tak |
| `porzadek.py` | powiązanie procesów z sesjami, grupy (przeglądarki, procesy sesji, usługi, kontenery), bezczynność z historii próbek, pozostałości | danaco-official | tak |
| `zakonczenie_grup.py` | plan, podgląd i wykonanie zakończenia pozostałości: sygnały całej grupie przez `pidfd`, ponowne sprawdzenie numeru i czasu startu | danaco-official | tak |
| `kosz.py` | rozmiar i wiek kosza (pomiar w osobnym wątku) | danaco-official | tak |
| `kosz_wpisy.py` | kosz w eksploratorze: lista wpisów, rozmiary, przywracanie na miejsce źródłowe, usuwanie z kosza na stałe, kosz tylko do odczytu, jeden wpis dziennika akcji na paczkę (`wpis_dziennika_paczki`), opróżnienie całego kosza (`oproznij`, bez wpisywania słowa) | danaco-official | tak |
| `historia_napraw.py` | historia napraw z dziennika akcji: wybór napraw, filtr akcji, serwera i wyniku, łączenie serii operacji kosza w jeden wpis (`GET /api/akcje/dziennik`) | danaco-official | tak |
| `tokeny_kont.py` | nazwy kont Claude właściciela (pliki tokenów w kolejności użycia), wspólne dla asystenta, samokontroli i zakładki Danaco Config | danaco-official | tak |
| `config_rozpoznanie.py` | rozpoznanie uruchomienia Claude z danych procesu: rodzaj binarki i wersja, flagi (także puste wartości), kategoria, miejsce z rejestru, zmienne środowiska bez sekretów | danaco-official | tak |
| `config_przechwytywanie.py` | niezależne wychwytywanie uruchomień Claude: zdarzenia jądra z konektora procesów (`exec`/`exit`) i przegląd `/proc` jako siatka bezpieczeństwa, tryby pracy i statystyki | danaco-official | tak |
| `config_uruchomienia.py` | dziennik uruchomień Claude (`data/danaco-config/uruchomienia/`, 0600): deduplikacja, odczyt przyrostowy od ostatniej pozycji pliku (bez parsowania całych dzienników), wspólne obiekty rekordów (uruchomienia pomocnicze w zwartej postaci), limit rozmiaru pliku doby zamiast limitu wierszy, scalanie z końcem procesu, retencja | danaco-official | tak |
| `config_rejestr.py` | rejestr miejsc Code CLI jako dane (układ nowy z dziewięcioma plikami `danaco-<projekt>-config/<miejsce>/`, w tym opcjonalnym `polityka.json`, i dawny z `tresc/`): pliki miejsc, sekcje treści, konfiguracja złożona z kontrolą skrótów, wyjątki, stan automatu, aktualność złożenia | danaco-official | tak |
| `config_zgodnosc.py` | porównanie uruchomienia z konfiguracją miejsca (oba układy, `pola_oceny`): piętnaście elementów profilu, binarka, wyjątki, status; w nowym układzie polityka własna z `izolacja.ukryj_polityke_anthropic` albo `polityka.json`, instrukcja z `instrukcja.json`, źródła ustawień, `--strict-mcp-config`, zmienne usuwane i nakładka na aplikację | danaco-official | tak |
| `config_kod.py` | okresowe przeszukiwanie kodu projektów: wywołania CLI, SDK i API, treść zaszyta w kodzie (`data/danaco-config/kod.json`) | danaco-official | tak |
| `config_wersje.py` | wersje Code CLI ze stanu automatu: widok, naruszenia do alarmów, akcje `wroc-wersje-code-cli` i `przypnij-wersje-code-cli` | danaco-official | tak |
| `config_raport.py` | raport miejsc jednego serwera (wiersze rejestru w obu układach z polami `uklad`, `polityka`, `ukryj_polityke_anthropic` i uruchomień spoza rejestru, zgodność, naruszenia), sekcja stanu `danaco_config`, łączenie raportów serwerów | danaco-official | tak |
| `config_katalog.py` | katalog opcji i opis pól miejsca dla ekranu: listy wyboru z `options/`, profili, kont; pola nieedytowalne z powodem; pola mają oznaczenie `uklady` (nowy, dawny); pozycje Code CLI (`options/code-cli.json`) z polem źródłowym dla pozycji wyliczanych jako pola `code-cli:<id>` w kluczu `code_cli` z tytułami grup, wartością bieżącą, startową i poziomem (miejsce, polityka); pola miejsca `izolacja.*` | danaco-official | tak |
| `config_zmiany.py` | sprawdzenie wartości pól wobec katalogu, nałożenie zmian na plik miejsca, zapis plików w układzie repozytorium (czysty, bez dostępu do dysku); `zastosuj_code_cli`: zmiany pozycji `code-cli:<id>` na obrazie dziewięciu plików (typy, blokady, wartości zakazane, narzędzia, hooki, przenoszenie pozycji między plikiem podstawowym a `polityka.json`) | danaco-official | tak |
| `config_nakladka.py` | kandydat konfiguracji sprawdzony przez `danaco-code-cli render --no-trial` w nakładce (katalog miejsca w układzie, w którym obowiązuje albo wskazanym wprost; obok kopii dowiązania do sąsiednich repozytoriów `danaco-config`, których składanie wymaga: instrukcje, serwery MCP, zasady serwera; pliki tych repozytoriów można podmienić w kopii; plik z wartością `None` jest w kopii usunięty) i osobnym magazynie próbnym; różnice plików złożonych | danaco-official | tak |
| `config_git.py` | operacje git na `danaco-config` na wspólnym `git_repozytorium`: polecenia (w tym sieciowe z własnymi poświadczeniami), blokada zapisu, kontrola stanu repozytorium, ścieżki miejsc w obu układach (`rozbierz_plik_miejsca`, `plik_dozwolony`) | danaco-official | tak |
| `config_zapis.py` | odczyt miejsca do edycji, znacznik wersji miejsca (zatwierdzenie i skrót dziewięciu plików), propozycja zmiany z pozycjami Code CLI („było → będzie”, ocena ryzyka), zapis wielu plików jednym zatwierdzeniem bez dowiązań, cofnięcie (także zmiany, która utworzyła plik miejsca: plik jest usuwany w nowym zatwierdzeniu, nie dotyczy `profile.json`), publikacja i wdrożenie na drugim serwerze | danaco-official | tak |
| `config_historia.py` | historia zmian miejsc z gita (oba układy): autor (właściciel, agent), cofnięcia, pliki utworzone przez zmianę (`utworzone`) i możliwość cofnięcia, różnice zmiany | danaco-official | tak |
| `config_zmienne_danaco.py` | edytor „Zmienne Danaco”: zasady wydań z `zasady-wydan.json` (`DANACO_CODE_CLI_STAGING_GRACE_MINUTES`, `DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST`, `DANACO_CODE_CLI_ROLLBACK_POINT`, `DANACO_CODE_CLI_VERSION_FREEZE`; opisy z `opisy_zmiennych`) i rejestr `danaco-code-cli-variables.json` (zmienne `DANACO_CODE_CLI_*`, `DANACO_CODE_SESSIONS_*`); typy `liczba`, `tekst`, `lista`, `przelacznik`, pola `zakres`, `wartosci`, `zakladka`, `wykonanie`, kontrola kalendarza; rodzaj zmiany `zmienne-danaco`; krok `zastosuj-zmienne-danaco` (pobranie zmiany i `danaco-code-cli apply-variables`) rusza sam po zapisie na obu serwerach (drugi kanałem panelu), wynik w oknie i w `data/danaco-config/zastosowanie-zmiennych-danaco.json`, błąd (także `apply-variables.json` magazynu) jako alarm w sekcji `danaco_config` |
| `config_akcje.py` | akcje `zapisz-konfiguracje-miejsca`, `zapisz-zasob-konfiguracji`, `cofnij-zmiane-konfiguracji` (także zmian zakresów ze stopką `Zakres`), `opublikuj-konfiguracje`, `wdroz-konfiguracje-miejsca`, `wdroz-polityke-serwera`: walidacja celu, opis okna potwierdzenia, wykonanie | danaco-official | tak |
| `config_zakres.py` | typ `Zmiana` wspólny edytorów spoza katalogu miejsca, jawne wzorce dozwolonych ścieżek zapisu na rodzaj zmiany, odczyt plików repozytorium, znacznik wersji zbioru plików, wyznaczanie miejsc dotkniętych i serwerów | danaco-official | tak |
| `config_proba.py` | kopia próbna całego repozytorium konfiguracji (dowiązania do katalogów najwyższego poziomu, kandydat jako prawdziwe pliki) i równoległe złożenie dotkniętych miejsc programem `danaco-code-cli` bez próby uruchomienia | danaco-official | tak |
| `config_instrukcje.py` | odczyt i budowa zmian treści instrukcji miejsca (podstawa, dopisek, sposób, bloki) oraz bloków wspólnych (zwykłe, dowiązania do zasad serwera, kopie generowane) | danaco-official | tak |
| `config_mcp.py` | odczyt serwerów MCP, ich narzędzi i katalogu programów oraz budowa zmiany przydziału `narzedzia.json` miejsca | danaco-official | tak |
| `costs.py` | koszty i limity (F-B5): cennik, koszt z `usage` bez powtórzeń po `message.id`, agregacja przyrostowa transkryptów (`data/costs/`), konta modelu z `state.json`, zużycie wobec limitów, sprawy `l1` i plik alarmów `kontrole/koszty.json` | danaco-official | tak |
| `danaco_too.py` | Danaco Too w panelu: stan rdzenia i usług, wydania z `latest.json`, kolejka kont, urządzenia, dziennik; połączenie panelu z rdzeniem jako urządzenie (klucz Ed25519 w `data/danaco-too/urzadzenie.json` 0600, podpis ADR-12), wymiana klucza, pomiar kont i rozmowa z asystentem Too; trasy `/api/danaco-too/*` | danaco-official | tak |
| `config_limits.py` | edytor limitów pracy agentów (`danaco-server-config/hooks/work-mode/limits.json`) zbudowany ze schematu części A (rodzaj `limits` w potoku zapisu) | danaco-official | tak |
| `releases.py` | wydania z panelu (F-B4): stan, kontrola przed wydaniem, podgląd, zrzuty staging, postęp zadań i uruchamianie narzędzia wydań w jednostce systemd | danaco-official | tak |
| `orders.py` | Centrum zleceń (F-B3): odczyt agentów w tle (`agent.json`, ogon `przebieg.jsonl`), zleceń zespołów (`work-orders`) i spraw (`work-decisions`) oraz wywołania funkcji silnika `background_agents` przez `systemd-run --uid`; start zlecenia to pozycja kolejki dla silnika | danaco-official | tak |
| `orders_supervision.py` | nadzór Centrum zleceń: co 5 s po odciskach plików alarmy budżetu 80/100 %, braku postępu i spraw czekających na Danaco Official do `data/kontrole/zlecenia.json` | danaco-official | tak |
| `orders_actions.py` | akcje `run-order`, `pause-order`, `resume-order`, `stop-order`, `takeover-order`, `message-agent`, `stop-all-agents` (okno skutków i wywołanie silnika) | danaco-official | tak |
| `releases_actions.py` | akcje `release-prepare`, `release-run`, `release-rollback`, `push-main` (okno skutków i uruchomienie zadania) | danaco-official | tak |
| `config_podagenci.py` | odczyt i budowa zmiany konfiguracji podagentów w tle (`danaco-server-config/hooks/work-mode/agenci.json`): modele według typu i limity w granicach, konta i miejsca tylko do odczytu | danaco-official | tak |
| `config_hooks.py` | edytor reguł hooków (`danaco-server-config/hooks/work-mode/hook-rules.json`): odczyt, walidacja schematem bez bibliotek, cele nieblokowalne, różnice reguł i tekstowe, ryzyko, plik potrzeb, próby przez CLI silnika, dziennik, stan wykonania, wyłącznik awaryjny i wznowienie reguły; rodzaj zmiany `hook-rules` w potoku `config_zasoby` | danaco-official | tak |
| `config_hooks_akcje.py` | akcje `rules-kill-switch` (wyłącznik awaryjny reguł na serwerze) i `rule-resume` (wznowienie reguły wyłączonej samoczynnie): walidacja celu, opis okna potwierdzenia, wykonanie | danaco-official | tak |
| `hook_engine.py` | adapter silnika reguł hooków z `danaco-config`: interfejs `RuleEngine`, wywołanie CLI `hook_rules.py` (`validate`, `trial`, `replay` w jednostce z limitem pamięci) i atrapa `FakeHookEngine` do testów; kontrakt wywołań w nagłówku modułu | danaco-official | tak |
| `config_polityka.py` | odczyt i budowa zmiany polityki zarządzanej serwera z blokadami (pozycje zabronione, sekrety, hooki chronione, manifest), wdrożenie próbne i wdrożenie do `/etc/claude-code` | danaco-official | tak |
| `config_nowe_miejsce.py` | lista szablonów i budowa zmiany zakładającej nowe miejsce z szablonu (pliki miejsca, podstawa instrukcji, README katalogów) | danaco-official | tak |
| `config_zasoby.py` | potok zapisu zmian zakresów spoza katalogu miejsca (podgląd, zapis bez dowiązań, zatwierdzenie ze stopką `Zakres`, złożenie dotkniętych miejsc z cofnięciem całości), historia, cofnięcie i stan publikacji | danaco-official | tak |
| `config_usluga.py` | zakładka Danaco Config w usłudze: wątki przechwytywania i przeszukania kodu, raport obu serwerów, punkty wejścia dla tras API | danaco-official | tak |
| `alarmy.py` | alarmy z progów, stanu (także macierze RAID i zdrowie dysków) i dziennika powiadomień | danaco-official | tak |
| `wyciszenia_alarmow.py` | wyciszenia alarmów krytycznych na czas (1 h, 4 h, 24 h, do 8:00 rano, najdłużej doba): plik w `data/`, akcje `wycisz-alarm` i `zdejmij-wyciszenie-alarmu`, pole `wyciszony` w alarmie | danaco-official | tak |
| `historia_alarmow.py` | historia minionych alarmów serwera (`data/historia-alarmow.json`, 30 dni, najwyżej 500) i odczyt `alarmy-historia` | danaco-official | tak |
| `trend.py` | trend z ostatniej godziny (60 punktów co minutę, zapis do `/run`) | danaco-official | tak |
| `stan.py` | złożenie stanu serwera i stanu zbiorczego | danaco-official | tak |
| `sasiedzi.py` | stan drugiego serwera (HTTP, zapasowo SSH przez jedno trwałe połączenie) i przekazywanie mu podpisanych poleceń | danaco-official | tak |
| `uwierzytelnianie.py` | hasło właściciela, limit prób, tokeny akcji, podpisy HMAC i nonce | danaco-official | tak |
| `akcje.py` | zamknięta lista akcji: walidacja, opis dla okna potwierdzenia, wykonanie | danaco-official | tak |
| `strona.py` | `index.html` z szablonu i stanu, zapis atomowy; polityka treści ze skrótami skryptu strony oraz pakietów edytora, terminala i karty „Hooki” | danaco-official (obszar strony) | tak |
| `skladanie_interfejsu.py` | składanie komponentów z `szablon/` (arkusze, moduły ES, fragmenty `.html`) w jedną stronę przed wstawieniem stanu oraz składanie pakietów ładowanych na żądanie (`PAKIETY_NA_ZADANIE`: `zloz_pakiet` daje kod pakietu jako funkcję dostającą nazwy z programu głównego, `arkusz_pakietu` daje zwężony arkusz komponentów, których moduły są tylko w tym pakiecie — taki arkusz nie wchodzi do strony głównej, strona wstawia go przy ładowaniu pakietu, a `strona.py` dodaje jego skrót do `style-src`) | danaco-official (obszar strony) | tak |
| `serwer.py` | serwer HTTP: trasy, CORS, nagłówki, ograniczenie połączeń | danaco-official | tak |
| `usluga.py` | wątki zbierania, sąsiadów i strony, serwery HTTP, watchdog systemd (zgłasza się, dopóki zbieranie robi postęp) | danaco-official | tak |
| `pamiec_procesu.py` | pamięć procesu usługi: dwie areny malloc (`M_ARENA_MAX`) i `malloc_trim` po każdej próbce, żeby wątki żądań HTTP nie rozdymały zasobu | danaco-official | tak |
| `sprawdzenie.py` | samokontrola instalacji (`sprawdz`) | danaco-official | tak |
| `cbor.py` | dekoder CBOR dla kluczy dostępu (WebAuthn) | danaco-official | tak |
| `klucze_dostepu.py` | rejestracja i sprawdzanie kluczy dostępu (Windows Hello, odcisk palca) | danaco-official | tak |
| `logowanie.py` | logowanie dwuetapowe, profil właściciela, reset hasła, powiadomienia o logowaniu | danaco-official | tak |
| `profil.py` | profil właściciela: e-mail, urządzenia z kluczem dostępu i urządzenia z powiadomieniami push (`wlasciciel.json`, 0600) | danaco-official | tak |
| `poczta.py` | wysyłka poczty SMTP z STARTTLS (wersja tekstowa i HTML z logo) | danaco-official | tak |
| `wiadomosci.py` | treść wiadomości e-mail w wyglądzie Danaco Group | danaco-official | tak |
| `dodawanie_serwerow.py` | dodawanie, usuwanie i wyłączanie serwerów ze strony | danaco-official | tak |
| `eksplorator.py` | operacje na plikach serwera (`danaco-diagnostic pliki …`): lista, tekst, zapis, katalog, nazwa, kosz, pobranie, wysłanie, szukanie | danaco-official | tak |
| `git_repozytorium.py` | wspólne operacje git na repozytorium w katalogu serwera (dla funkcji zapisujących pliki repozytoriów): otwarcie bez dowiązań, stan, historia pliku (ze zmianą nazwy i historią sprzed scalenia poddrzewa), treść w rewizji, różnica dwóch treści (`git diff --no-index`), zatwierdzenie jednego pliku, cofnięcie rewizji, usunięcie pliku roboczego (`usun_roboczy`, kosz najpierw) i przywrócenie z głowy, odczyt i zapis pliku roboczego względem deskryptora katalogu, blokada między procesami | danaco-official | tak |
| `repozytorium_konfiguracji.py` | operacje `konfig-*` repozytorium `/<serwer>/danaco-config`: stan, pliki, plik, historia, zmiana, różnica, sprawdzenie, zapis z zatwierdzeniem, usunięcie pliku z zatwierdzeniem (`konfig-usun`: kosz serwera albo historia git, odmowa przy niezatwierdzonych zmianach), cofnięcie, wdrożenie i testy; ryzyko z wykazu wdrożenia katalogu | danaco-official | tak |
| `kontrola_skladni.py` | kontrola składni treści przed zapisem: JSON, YAML, TOML, Python, bash i sh (bez wykonywania treści) | danaco-official | tak |
| `wdrozenie_konfiguracji.py` | wdrożenie i testy katalogów repozytorium konfiguracji ich własnymi narzędziami (`deploy/`, `tests/`), z limitem czasu i obciętym wyjściem | danaco-official | tak |
| `uprawnienia.py` | uprawnienia plików i katalogów w eksploratorze: zasady drzew danych, otwieranie bez dowiązań, podgląd i zmiana (także rekurencyjna) właściciela, grupy, praw i ACL (`uprawnienia-odczyt`, `-podglad`, `-ustaw`) | danaco-official | tak |
| `wlasciwosci.py` | właściwości pliku i katalogu: dane z `lstat`, typ zawartości po początku pliku, system plików, rozmiar katalogu na żądanie z limitami, suma SHA-256 (`wlasciwosci-odczyt`, `-rozmiar`, `-suma`) oraz wykonawca łączący operacje przenoszenia, kopiowania i pakowania | danaco-official | tak |
| `historia_sciezki.py` | historia jednej ścieżki z dziennika akcji: zmiany zapisane przez stronę, wpisy „start” bez wyniku | danaco-official | tak |
| `kopiowanie.py` | przenoszenie i kopiowanie wpisu do katalogu na tym samym serwerze (`przenies`, `kopiuj`): konflikt nazwy jak przy przywracaniu z kosza, oznaczenie wpisów krytycznych (ostrzeżenie zamiast odmowy), kosz tylko do odczytu | danaco-official | tak |
| `archiwum_zip.py` | pakowanie pliku lub katalogu (albo kilku zaznaczonych wpisów jednego katalogu, `nazwy`) do ZIP obok źródła (`spakuj`): limity rozmiaru, wpisów i czasu, dowiązania bez rozwijania, archiwum składane pod nazwą tymczasową | danaco-official | tak |
| `katalog_terminala.py` | sprawdzenie katalogu startowego terminala (`katalog-terminala`, tylko odczyt): istnieje, jest katalogiem, nie leży w koszu (także po obiekcie), konto terminala może do niego wejść; wynik to ścieżka rzeczywista | danaco-official | tak |
| `podglady_uprawnien.py` | jednorazowe tokeny podglądu zmiany uprawnień (HMAC, 5 minut, zużywane raz) | danaco-official | tak |
| `acl_posix.py` | listy ACL POSIX jako atrybuty rozszerzone na deskryptorze (odczyt, zapis, serializacja w kolejności wymaganej przez jądro) | danaco-official | tak |
| `pliki_serwerow.py` | eksplorator po stronie serwera naprawczego: `systemd-run` na tym serwerze, SSH na pozostałych, tokeny pobrań | danaco-official | tak |
| `stalwart.py` | klient API zarządzania serwera pocztowego Stalwart (JMAP, logowanie kontem administratora z pliku 0600) | danaco-official | tak |
| `zarzadzanie_poczta.py` | operacje poczty na serwerze pocztowym (`danaco-diagnostic poczta …`): domeny, konta, aliasy, limity, hasła, rekordy DNS, podgląd skrzynek | danaco-official | tak |
| `poczta_serwerow.py` | poczta po stronie serwera naprawczego: zlecanie operacji serwerowi pocztowemu (`systemd-run` albo SSH), tokeny pobrań załączników, Cloudflare | danaco-official | tak |
| `cloudflare_poczta.py` | klient Cloudflare Email Routing: strefy, reguły przekazywania, adresy docelowe (token z pliku 0600) | danaco-official | tak |
| `printer_backup.py` | drukarka HP, kopie konfiguracji: import istniejącego pliku kopii do rejestru (`import_backup`, źródło bez zmian), utworzenie (formularz EWS `BackupAndRestore`, plik z udziału przez SFTP, SHA-256, prawa 0600), lista i rejestr `data/printer/backups.json` (zapis atomowy), przywracanie z czekaniem na powrót drukarki i sprawdzeniem logowania, usuwanie, retencja 10 kopii, lista kroków po reinstalacji komputera; jedna operacja naraz | danaco-official | tak |
| `printer_sftp.py` | drukarka HP: przenoszenie pliku kopii przez `sftp -b` (klucz ze ścieżki, przypięty klucz hosta, bez powłoki, walidacja nazw): lista, pobranie, wysłanie, usunięcie | danaco-official | tak |
| `resources/printer/` | skrypt odtworzenia ustawień komputera biurowego dla drukarki po reinstalacji Windows i jego opis (`README.md`) | danaco-official | tak |
| `kontrole_zewnetrzne.py` | wyniki monitorów aplikacji z `data/kontrole/*.json` (sekcja `kontrole` stanu; alarmy w obszarze `kontrola`) | danaco-official | tak |
| `printer_settings.py` | moduł „Drukarka”: sekcja `printer` ustawień (adres komputera biurowego, porty EWS i IPP, nagłówek Host drukarki, ścieżki sekretów, progi alarmów, strony zablokowane do edycji), odczyt sekretu z pliku, katalog `data/printer/` | danaco-official | tak |
| `printer_ews.py` | klient EWS drukarki HP: logowanie administratora (CSRF, ciasteczko, jedna sesja naraz), odczyt i zapis formularzy, zmiana hasła, wylogowanie, klasy błędów `Printer*` | danaco-official | tak |
| `printer_ipp.py` | klient IPP drukarki (RFC 8010/8011): Get-Printer-Attributes, Validate-Job, Print-Job, Get-Job-Attributes z nagłówkiem Host drukarki | danaco-official | tak |
| `printer_status.py` | monitor drukarki (wątek, IPP co 60 s): stan, materiały, podajniki, alarmy D5 w `data/kontrole/printer.json`, historia `data/printer/status-history.jsonl` | danaco-official | tak |
| `printer_routes.py` | trasy `/api/printer/*` (jeden wpis w `serwer.py`): stan i historia, kopie (lista, stan zadania w tle, kroki odtworzenia komputera), presety z katalogiem plików do druku, walidacja druku, stan zlecenia, grupy, strony i historia konfiguracji, stan hasła | danaco-official | tak |
| `printer_actions.py` | akcje zapisu drukarki w oknie potwierdzenia: `printer.backup.create`, `printer.backup.restore` (obie w tle), `printer.backup.delete`, `printer.backup.import`, `printer.print` (tylko pliki z `data/printer/uploads`), `printer.config.apply`, `printer.config.revert`, `printer.password.change`; wpis dziennika po końcu zadania w tle | danaco-official | tak |
| `printer_tasks.py` | zadania drukarki w tle (wątek) ze stanem w pamięci i w `data/printer/tasks.json`; jedno zadanie naraz w grupie, `interrupted` po restarcie usługi | danaco-official | tak |
| `printer_config.py` | edytor konfiguracji drukarki HP (grupy stron EWS, odczyt i zapis formularzy z weryfikacją, historia `data/printer/config-history.jsonl` i cofanie, strony zablokowane) oraz zmiana hasła administratora EWS z weryfikacją logowania i zapisem atomowym pliku hasła | danaco-official | tak |
| `printer_print.py` | drukowanie na drukarce HP przez IPP: presety z oceną wsparcia według Validate-Job drukarki (uwaga, gdy brak w `finishings-col-database`; pamięć 10 min, bez łączności migawka), Validate-Job bez druku z ostrzeżeniami o atrybutach ignorowanych, Print-Job (PDF, JPEG, TIFF po sygnaturze, limit rozmiaru) z audytem w `data/printer/print-audit.jsonl`, stan zlecenia | danaco-official | tak |
| `printer_presets.py` | dane presetów druku (atrybuty IPP, etykiety) i migawki z 2026-10-21 (baza wykończeń, podajniki, wynik Validate-Job każdego presetu) używane bez łączności z drukarką | danaco-official | tak |
| `dostep.py` | dostęp do serwera: klucze SSH, ustawienia sshd, tunel danaco-vrack i sesje Claude względem zapamiętanego wzorca (`wzorzec-dostepu.json`), przywracanie różnic | danaco-official | tak |
| `dostep_tunel.py` | tunel danaco-vrack (WireGuard w systemd-networkd): stan połączeń z drugim serwerem i komputerem właściciela, ponowne uruchomienie | danaco-official | tak |
| `klucze_ssh.py` | pliki `authorized_keys` i drop-iny sshd: rozbiór wierszy, odciski (bez treści kluczy), różnica ze wzorcem, atomowy zapis | danaco-official | tak |
| `kopie.py` | kopie zapasowe Veeam (tylko odczyt): zadania z retencją, sesje, ostatnia udana kopia, restore points, starsze sesje stronami i dziennik sesji na żądanie | danaco-official | tak |
| `punkty_kopii.py` | podgląd restore pointu Veeam i przywracanie z niego plików: montowanie tylko do odczytu (`point mount`), ochrona ścieżek w restore poincie, odmontowanie po bezczynności, przywracanie z koszem zamiast nadpisania, porównanie wersji (operacje `punkt-*`) | danaco-official | tak |
| `zadania.py` | zadania zaplanowane (timery systemd): odczyt, wynik ostatniego przebiegu, zaległość, ochrona, teksty alarmów | danaco-official | tak |
| `harmonogram.py` | opis harmonogramu timera po polsku z `OnCalendar` i `On…USec` oraz okres między uruchomieniami | danaco-official | tak |
| `zadania_szczegoly.py` | historia przebiegów i dziennik zadania z `journalctl`; odczyt na tym serwerze albo przez SSH | danaco-official | tak |
| `aktualizacje.py` | aktualizacje systemu (apt): lista poprawek z symulacji, powód restartu, ostatni przebieg automatycznych aktualizacji i zadanie instalacji uruchamiane poza usługą | danaco-official | tak |
| `akcje_zadan.py` | akcje `uruchom-zadanie-teraz`, `wlacz-zadanie`, `wylacz-zadanie`: walidacja celu, opis okna, wykonanie | danaco-official | tak |
| `powiadomienia_alarmow.py` | e-mail i push do właściciela przy alarmie krytycznym albo braku łączności z serwerem (osobny stan wysyłek każdego kanału); alarmy stron i kontroli od razu, osobne powiadomienie „wraca do normy” | danaco-official | tak |
| `powiadomienia_push.py` | powiadomienia push (Web Push): klucz VAPID, szyfrowanie aes128gcm, wysyłka do usługi push, subskrypcje urządzeń | danaco-official | tak |
| `poza_sandbox.py` | polecenia wykonywane poza sandboxem usługi (`systemd-run`), dla zmian w /etc | danaco-official | tak |
| `etapy_code_cli.py` | etapy wersji Code CLI (staging, produkcja) w danych magazynu Code CLI: odczyt nowej i dotychczasowej nazwy etapu, nazwa zapisywana w pliku miejsca | danaco-official | tak |
| `opis_akcji.py` | kształt opisu akcji dla okna potwierdzenia w obszarach zarządzania | danaco-official | tak |
| `akcje_zarzadzania.py` | rejestr akcji zarządzania serwerem (konta, zapora, kontenery, Caddy, sesje Claude, katalogi dysku) dla modułu `akcje` | danaco-official | tak |
| `odczyty_zarzadzania.py` | rejestr odczytów obszarów zarządzania na żądanie; lokalnie albo przez SSH (`zarzadzanie-odczyt -`, zlecenie na stdin) | danaco-official | tak |
| `konta_serwera.py` | konta użytkowników serwera: lista z grupami, powłoką, logowaniem i kluczami; zakładanie, blokowanie, grupy | danaco-official | tak |
| `zapora.py` | zapora UFW: lista reguł (IPv4 i IPv6 razem), dodawanie, blokowanie adresu i usuwanie, ochrona reguł SSH, diagnostyki i WireGuard; odczyt niesie sekcje Fail2ban i Dockera | danaco-official | tak |
| `wstrzymanie_pakietow.py` | akcje `wstrzymaj-pakiet` i `zdejmij-wstrzymanie-pakietu` (`apt-mark hold` i `unhold` poza sandboxem, z kontrolą stanu w bazie dpkg i blokady apt) | danaco-official | tak |
| `ochrona_adresow.py` | adresy, których nie wolno zablokować: źródło żądania, logowania właściciela, serwery Danaco (także nazwy rozwiązywane na IPv4 i IPv6), sieć prywatna, pętla zwrotna | danaco-official | tak |
| `fail2ban.py` | blokady Fail2ban: odczyt więzień z zablokowanymi adresami i zdjęcie blokady jednego adresu | danaco-official | tak |
| `porty_dockera.py` | porty działających kontenerów opublikowane przez Dockera i ich zasięg (omijają UFW) z uwzględnieniem odrzuceń w łańcuchu DOCKER-USER (`danaco-zapora-docker`) | danaco-official | tak |
| `konta_bezpieczenstwo.py` | usunięcie konta (katalog domowy do kosza) i ustawienie hasła konta (hasło poza celem akcji, plikiem 0600) | danaco-official | tak |
| `dziennik_systemowy.py` | przeglądarka dziennika systemowego (`journalctl`): jednostka, przedział, poziom, szukanie, strony z kotwicą czasu | danaco-official | tak |
| `kontenery_akcje.py` | kontenery Docker: uruchomienie, zatrzymanie, restart, usunięcie zatrzymanego kontenera, dziennik i woluminy kontenera przez gniazdo Dockera | danaco-official | tak |
| `witryny_caddy.py` | witryny z `caddy_odczyt` (pliki `strony.pliki_caddy`) z domenami i adresem strony do przejść, ważność certyfikatów z wyników `strony` albo z połączenia TLS z Caddy, przeładowanie Caddy po `caddy validate`, odczyt `caddy-sprawdzenie` (samo sprawdzenie ustawień) | danaco-official | tak |
| `caddy_walidacja.py` | czytelny opis błędu `caddy validate`: plik, wiersz, opis po polsku znanych komunikatów i oryginalny komunikat Caddy (przeładowanie, restart Caddy, „Sprawdź ustawienia”) | danaco-official | tak |
| `caddy_odczyt.py` | odczyt konfiguracji Caddy (Caddyfile i importy): witryny z dyrektywami i fragmenty (snippety), bez wykonywania konfiguracji | danaco-official | tak |
| `strony.py` | sprawdzanie stron i usług firmy z zewnątrz, krzyżowo między serwerami: potwierdzanie awarii, alarmy, historia dostępności (ustawienie `strony`) | danaco-official | tak |
| `strony_cele.py` | cele sprawdzania: z konfiguracji Caddy tego serwera, rekordów MX domen i ustawień, z oczekiwanym stanem i największym poziomem alarmu | danaco-official | tak |
| `strony_sondy.py` | pojedyncze sprawdzenie celu (strona https albo port poczty) przez publiczny DNS i ocena wyniku względem oczekiwanego stanu | danaco-official | tak |
| `strony_historia.py` | historia dostępności (`data/strony-historia.json`): liczniki godzinowe z 30 dni, przerwy, szereg czasów odpowiedzi | danaco-official | tak |
| `dns_publiczny.py` | zapytania DNS (A, AAAA, MX) wprost do publicznych resolwerów przez UDP z powtórzeniem przez TCP, z krótką pamięcią podręczną | danaco-official | tak |
| `strony_na_zadanie.py` | „Sprawdź teraz” celu strony (odczyt `strona-sprawdzenie`): cel z ostatniego `stan.json`, jedna próba sondą `strony_sondy`, bez zmian historii i alarmów | danaco-official | tak |
| `dyski_szczegoly.py` | montowania (`findmnt`), pomiar największych katalogów (`du`) w tle jako osobna jednostka systemd i akcja `usun-katalog` (zmierzony katalog do kosza, ochrona po obiekcie) | danaco-official | tak |
| `zdrowie_dyskow.py` | stan macierzy RAID (`/proc/mdstat`) i zdrowie dysków (`smartctl -j -a`, bez niego model i temperatura z sysfs), tylko odczyt; sekcja stanu `zdrowie_dyskow` i podstawa alarmów | danaco-official | tak |
| `procesy_lista.py` | pełna lista procesów na żądanie (odczyt `procesy-lista`): szukanie po nazwie, koncie, poleceniu i PID, wątki jądra na żądanie, polecenia z zasłoniętymi sekretami | danaco-official | tak |
| `aplikacja.py` | pliki aplikacji instalowanej (manifest, service worker, ikony) z `szablon/aplikacja/`; pakiety edytora i terminala (pakiety widoków: Config, Hooki, Wydania i Koszty idą jednym mechanizmem `GET /api/pakiet`, `skladanie_interfejsu.PAKIETY_NA_ZADANIE`) | danaco-official | tak |
| `odwiedziny.py` | statystyki odwiedzin w usłudze: wątek zbierania (dzienniki, Search Console), osobny wątek pobierania baz lokalizacji, zapytania obu serwerów (SSH) i ich scalanie | danaco-official | tak |
| `odwiedziny_zbieranie.py` | zbieranie z dzienników Caddy: wizyty, odsłony (bez plików technicznych i żądań z kodu strony), błędy, roboty, skanery, dowód przeglądarki mocny i słaby, czas na stronie z żądań pomiaru `/_o`, maskowanie identyfikatorów w ścieżkach, przeklasyfikowanie zapisanych wizyt, przebudowa dni z dzienników po zmianie wersji zbierania bez kasowania starszej historii | danaco-official | tak |
| `odwiedziny_domeny.py` | hierarchia domen: grupa hosta (witryny, aliasy, usługi, testowe, techniczne, zaparkowane) i domena nadrzędna z reguł i list w ustawieniach | danaco-official | tak |
| `odwiedziny_klasyfikacja.py` | rodzaj ruchu wizyty w jednym miejscu: ruch wewnętrzny (zakresy niepubliczne, adresy serwerów, adresy logowania właściciela), skaner, robot z nagłówka, centrum danych, prawdopodobny automat, zalogowany użytkownik aplikacji oraz wizyty niepewne (osobna klasa poza ludźmi) | danaco-official | tak |
| `adresy_wlasciciela.py` | plik z adresami pełnych logowań właściciela (zapis, odczyt, scalanie z drugiego serwera, jednorazowy import historii dzienników akcji) | danaco-official | tak |
| `sieci_centrow_danych.py` | numery ASN hostingów, chmur, VPN, proxy i skanerów internetu | danaco-official | tak |
| `odwiedziny_baza.py` | baza SQLite odwiedzin: schemat, dzienne agregaty trzech klas (ludzie, roboty, niepewni) z próbami robotów, usuwanie wizyt z pełnym IP po 90 dniach | danaco-official | tak |
| `odwiedziny_zapytania.py` | zestawienia: przegląd (z poprzednim okresem, niepewnymi, próbami robotów, hierarchią hostów i przypisami o zmianie źródła danych), „teraz na stronach”, lista i szczegóły wizyt, witryny; scalanie wyników serwerów; nazwy po polsku | danaco-official | tak |
| `dzienniki_caddy.py` | witryny z konfiguracji Caddy, odnajdywanie i parsowanie dzienników dostępu, czytanie przyrostowe jednym strumieniem (pozycja, rotacja, `.gz`, rozmiar `.gz` z rozpakowanego strumienia) | danaco-official | tak |
| `agenci.py` | rozpoznanie User-Agent: urządzenie, system, przeglądarka, rodzaje robotów oraz rodzaje ruchu „centrum danych”, „automat z chmury z przeglądarką”, „prawdopodobny automat”, „zalogowany użytkownik aplikacji”, „niepewny” i „ruch wewnętrzny” | danaco-official | tak |
| `zrodla_ruchu.py` | źródło wizyty (wyszukiwarka, serwis, kampania, strona) i język przeglądarki | danaco-official | tak |
| `weryfikacja_robotow.py` | potwierdzanie robotów wyszukiwarek odwrotnym DNS | danaco-official | tak |
| `mmdb.py` | czytnik baz MMDB (DB-IP) na bibliotece standardowej | danaco-official | tak |
| `geolokalizacja.py` | kraj, miasto i dostawca dla adresu IP; miesięczne pobieranie baz DB-IP Lite z limitem czasu i rozpakowania oraz kontrolą poprawności | danaco-official | tak |
| `kraje.py` | polskie nazwy krajów (kody alfa-2 i alfa-3), języków i polskich miast | danaco-official | tak |
| `search_console.py` | Google Search Console kontem usługi (JWT RS256), pobieranie do bazy i zestawienia | danaco-official | tak |
| `config_accounts.py` | Widok „Konta modelu”: konta modelu Danaco Official, ich tokeny i reguły przełączania. | danaco-official | tak |
| `dostepy.py` | model dostępów z danaco-config (`danaco-server-config/diagnostic/access.json`): terminal, asystent, konta techniczne, automaty, klucze wynikające z modelu; walidacja schematu, w kodzie żadnych nazw kont | danaco-official | tak |
| `dostepy_skutki.py` | skutki modelu w plikach danaco-config (konta, rejestr i pliki kluczy, authorized_keys, sudoers, AllowUsers, manifest, ssh_config Danaco Official, wpisy w ustawieniach programów); czysta funkcja treści | danaco-official | tak |
| `dostepy_klucze.py` | klucze SSH modelu na serwerze źródłowym: założenie pary (0600, bez nadpisywania) i klucz publiczny z odciskiem | danaco-official | tak |
| `dostepy_akcje.py` | ekran „Dostępy”: odczyt, podgląd (rodzaj `dostepy`), akcje `dostepy-klucze`, `zapisz-dostepy` (hasło, klucze po obu stronach, jedno zatwierdzenie) i `wdroz-dostepy` (kroki z modelu) | danaco-official | tak |
| `config_accounts_akcje.py` | Akcje widoku „Konta modelu”: odsłonięcie tokenu, zapis nowego tokenu, logowanie OAuth nowego tokenu i pomiar kont na żądanie. | danaco-official | tak |
| `config_accounts_oauth.py` | Logowanie OAuth nowego tokenu konta modelu (jak setup-token klienta Code CLI) bez wychodzenia z panelu poza stronę logowania dostawcy modelu. | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; `__pycache__` nie powstaje (`PYTHONDONTWRITEBYTECODE=1`).
