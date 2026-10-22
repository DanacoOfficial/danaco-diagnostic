# app/testy

## Cel
Testy automatyczne programu: zbieracze na fałszywym drzewie `/proc` i na danych próbnych, oczyszczanie poleceń,
ocena i wykonanie akcji (także prawdziwe zakończenie procesu przez `pidfd`), hasło (na kopii skrótu w katalogu
tymczasowym), tokeny, limit prób i podpisy między serwerami, API HTTP, cała usługa i przepływ między dwiema usługami
na localhost, parser WireGuard (z prawdziwym interfejsem w osobnej przestrzeni sieci, gdy test działa jako root), zadania zaplanowane (opis
harmonogramu po polsku, wynik i zaległość, alarmy, akcje, przebiegi z dziennika systemd).

## Kto korzysta
Konto `danaco-official` i weryfikacja przed commitem: `cd <danaco-diagnostic>/app && /usr/bin/python3 -m unittest discover -s testy -t .`
(jako root dochodzi test WireGuard w przestrzeni sieci: `sudo /usr/bin/python3 -s -m unittest discover -s testy -t .`).
Szybciej, równolegle (tak uruchamia je `danaco-diagnostic-wydanie`): `cd app && /usr/bin/python3 -m testy.rownolegle jednostkowe|przegladarkowe|wszystkie`
— każda klasa testów jednostkowych w osobnym procesie (domyślnie połowa rdzeni naraz, `--procesy N`), pliki przeglądarkowe w kilku
procesach naraz (liczba na plik w `PROCESY_PRZEGLADARKI`, scenariusze dzielone przez `przegladarka/kolejka.cjs`, każdy proces z własnym
portem, katalogiem tymczasowym i serwerem próbnym); wypisuje wyjście nieudanych grup i jeden wiersz podsumowania, kod wyjścia 0 albo 1.
Pomiar 10.10.2026: jednostkowe ok. 21 s (sekwencyjnie 133 s), przeglądarkowe ok. 54 s (sekwencyjnie ok. 640 s). Nowy plik
przeglądarkowy działa w jednym procesie, dopóki nie dostanie wpisu w `PROCESY_PRZEGLADARKI` i kolejki w pętli scenariuszy.
Testy nie mogą zależeć od kolejności ani od stanu zostawionego przez inną klasę albo scenariusz; serwery próbne zamykają się
od razu (`serve_forever(poll_interval=0.02)`), zamiast czekać domyślne 0,5 s przy każdym zamknięciu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | danaco-official | tak |
| `podstawa.py` | wspólne pomoce: ustawienia próbne, fałszywy `/proc`, fałszywy zegar, moduł hasła z katalogu testu, limit awaryjny oczekiwania `LIMIT_AWARYJNY_S` i `czekaj_az` (patrz „Testy a obciążenie serwera”) | danaco-official | tak |
| `mock_stalwart.py` | mock API Stalwarta (JMAP w pamięci) dla testów poczty bez prawdziwego serwera | danaco-official | tak |
| `mock_printer.py` | mocki drukarki HP na localhost: serwer EWS (logowanie z CSRF i ciasteczkiem, formularze, zmiana hasła) i serwer IPP (atrybuty z odczytu prawdziwej drukarki), oba z wymaganym nagłówkiem Host | danaco-official | tak |
| `mock_escl.py` | mock skanera eSCL drukarki HP na localhost: `ScannerCapabilities` z `dane/escl-scanner-capabilities.xml`, `ScannerStatus`, `POST /eSCL/ScanJobs` z `Location` (adres drukarki z sieci biurowej), `NextDocument` (kolejne strony, 404 po ostatniej, 503 „jeszcze nie gotowy”), `DELETE` zadania, opóźnienie odpowiedzi na `POST` (jak w prawdziwej drukarce), wymagany nagłówek Host jak w mockach EWS i IPP | danaco-official | tak |
| `modele_js/mail-model.test.mjs` | Poczta (etap C5): wiersze i wymiary filtrów kont, domen, reguł i wiadomości, plany działań zbiorczych (pominięcie konta administracyjnego i domen z kontami), adresy kart, opisy pól formularzy; scenariusze Chromium w `przegladarka/scenariusze.cjs` (Poczta) | danaco-official | tak |
| `test_scanner_browser.py` | strona „Skaner” w Chromium (`DANACO_TESTY_PRZEGLADARKA=1`; scenariusze `przegladarka/scanner.cjs`, mock `przegladarka/scanner_mock.cjs`); testy modeli: `modele_js/scanner-model.test.mjs`, `modele_js/scanner-api.test.mjs` | danaco-official | tak |
| `test_printer_*.py` | moduł „Drukarka”: ustawienia i sekrety, klient EWS (logowanie i błędy, jedna sesja, parsowanie i zapis formularzy, hasła pomijane), kodowanie i klient IPP, monitor stanu z alarmami D5 i plikiem kontroli, druk z presetami (ocena według Validate-Job, walidacja pliku, audyt, stany zleceń; mock klienta IPP), skanowanie eSCL (`test_printer_scan.py`: możliwości, stan, ustawienia, zadanie z kolejnymi stronami, błędy 409 i 503, magazyn skanów z indeksem, retencją, limitem miejsca i koszem, trasy `/api/printer/scan*` i akcje `printer.scan.*`; mock `mock_escl.py`), trasy `/api/printer/*` (sesja, 503, 501, druk bez łączności) | danaco-official | tak |
| `test_preview_browser_*.py` | strona „Przeglądarka”: cele z Caddy i rejestrów wydań (`_targets`), proxy podglądu (`_proxy`: bilety, SSRF, przekierowania, nagłówki, basic-auth bez ujawnienia, przepisywanie, limity), trasy API przez prawdziwy serwer (`_routes`), zrzut na nexusie z podmienionym SSH (`_screenshot`) i scenariusze Chromium (`_browser`, serwer próbny `przegladarka/preview_browser_test_server.py`) | danaco-official | tak |
| `stan_probny.py` | stan zbiorczy w kształcie kontraktu (z przypadkami brzegowymi) dla testów strony, bez zbierania z systemu | danaco-official | tak |
| `pomoce_zarzadzania.py` | rozpakowanie poleceń poza sandboxem i podstawa testów obszarów zarządzania z mockiem systemu | danaco-official | tak |
| `rownolegle.py` | równoległe uruchamianie testów (klasy jednostkowe w osobnych procesach, pliki przeglądarkowe w kilku procesach ze wspólną kolejką scenariuszy; klasy z atrybutem `SEKWENCYJNA = True` po części równoległej, kolejno); używa go `danaco-diagnostic-wydanie` | danaco-official | tak |
| `pomoce_config.py` | pomoce testów zakładki Danaco Config: próbne repozytorium `danaco-config` w git, próbny magazyn Code CLI, mock `danaco-code-cli` (zloz, wroc, przypnij, sprawdz), wykonawca poleceń bez `systemd-run`, rekord uruchomienia według konfiguracji złożonej | danaco-official | tak |
| `test_config_*.py` | zakładka Danaco Config: rozpoznanie uruchomień, zdarzenia konektora i przegląd `/proc`, dziennik uruchomień, rejestr, zgodność piętnastu elementów, przeszukanie kodu, katalog opcji i zmiany pól, zapis z gitem (podgląd, zapis, cofnięcie próby, publikacja, cofnięcie zmiany, historia, drugi serwer), wersje Code CLI, raport i alarmy, trasy API, ustawienia | danaco-official | tak |
| `test_misc_pages_browser.py`, `przegladarka/misc-pages.cjs` | strony pomocnicze (etap C8) w Chromium: Pomoc (rozdziały jako karty, tabela napraw, skróty `g` z rejestru), „Nie ma takiej strony”, Profil (formularze z oknem potwierdzenia, kod e-mail, tabele urządzeń i sesji, usuwanie zbiorcze), 400 i 1366 px, axe-core; zrzuty do `DANACO_ZRZUTY`; scenariusze Profilu, telefonu, dodawania serwera i logowania są w `przegladarka/scenariusze.cjs`, a ustawień asystenta w `przegladarka/asystent-ustawienia.cjs` (selektory po `data-*` i `#form-…`) | danaco-official | tak |
| `test_*.py` | testy modułów pakietu `danaco_diagnostic` (jeden plik na moduł albo obszar) | danaco-official | tak |
| `test_login_history.py`, `login_history_helpers.py`, `login_history_browser_data.py`, `test_login_history_browser.py`, `modele_js/login-history-model.test.mjs`, `dane/login-history/` | Historia logowań: normalizacja zdarzeń SSH, sudo, su, konsoli (dziennik, `wtmp`, `btmp`) i Diagnostic na wycinkach dziennika, łączenie wierszy jednego połączenia, sekrety poza odpowiedzią, podsumowanie, nowe adresy, adresy własne, lokalizacja, filtry, sortowanie, strony, pamięć odczytu, awarie źródeł, odczyt przez rejestr odczytów zarządzania, pakiet widoku i rozmiar strony; model widoku w Node; scenariusze Chromium (`przegladarka/login-history.cjs`, mock `stub-login-history.cjs` liczy odczyty prawdziwym kodem) | danaco-official | tak |
| `odwiedziny_pomoc.py`, `mmdb_probny.py` | pomoce testów odwiedzin: wpisy dziennika Caddy, katalogi, baza lokalizacji próbna (zapis MMDB) | danaco-official | tak |
| `test_akcje_maszyn.py`, `test_wyniki_maszyn.py`, `test_serwer_maszyny.py`, `test_kontenery_maszyny_przegladarka.py` | maszyny wirtualne: uruchomienie w strefie (opis, start w tle, jeden na strefę, wpisy dziennika, ostrzeżenia przy zatrzymaniu), pobranie wyników (archiwum, jednorazowy link, sprzątanie, odmowy dla cudzej maszyny i złych ścieżek), trasy API wyników oraz scenariusze Chromium kontenerów (grupy projektów, usunięcie z wpisaniem nazwy, woluminy z eksploratorem) i maszyn (start, okno wyników przed zatrzymaniem) — `przegladarka/kontenery-maszyny.cjs`; przypadki usunięcia kontenera i montowań są w `test_kontenery_akcje.py`, pola strefy, start i pobranie w `test_maszyny.py` | danaco-official | tak |
| `test_ochrona_aliasow.py` | ochrona katalogów i kosza po obiekcie: aliasy (drugi punkt montowania, dowiązania, prawdziwe montowanie wiązane w przestrzeni `unshare -Urm`), brak wyścigu między sprawdzeniem a operacją | danaco-official | tak |
| `test_serwer_naprawczy.py` | serwer naprawczy: pliki startowe wszystkich serwerów (jeden `serwer_akcji`, moduł hasła tylko na nim, pełna lista sąsiadów zgodna z danaco-nexus), dostępność napraw z plikiem startowym danaco-server, naprawa własnego serwera lokalnie i innego serwera poleceniem podpisanym (dwie usługi na localhost), opcja `--serwer-akcji` instalatora w trybie próbnym | danaco-official | tak |
| `test_instalator_uklad.py` | układ danaco-services w instalatorze (tryb próbny `--korzen`): dziennik akcji w katalogu dzienników, przeniesienie dawnego układu z danymi i dziennikiem (ponawialne, odwracalne tą samą opcją `--wyjscie`, bez nadpisywania, z istniejącym szkieletem nowego katalogu), odinstalowanie, nazwa żywych ustawień (`settings.json`, przemianowanie dawnego `ustawienia.json`, wybór pliku na drugim serwerze), pliki startowe serwerów | danaco-official | tak |
| `test_orders.py` | Centrum zleceń (F-B3): odczyt agentów, zleceń i spraw na atrapie katalogów stanu, przebieg z redakcją sekretów, wywołania silnika przez systemd-run (atrapa), nadzór i alarmy, akcje (w tym równoległe zatrzymanie) oraz zgodność komponentu | danaco-official | tak |
| `test_konto_probne.py` | konto próbne panelu (decyzja 28): rola „dowody” — odmowa na usłudze z gniazdem Caddy albo adresem publicznym, 24 h bez przedłużania, tylko adres wydania, bez zapisu przy restarcie, trasy dozwolone i 403 dla plików, akcji, terminala, asystenta i zarządzania, klucz poza dziennikiem | danaco-official | tak |
| `test_releases.py` | wydania z panelu (F-B4): stan, kontrola, podgląd, zrzuty, postęp, uruchamianie przez systemd-run (atrapa), opakowanie zadania, akcje oraz polecenia `prepare`, `install-version`, `memory-check`, `push` narzędzia wydań | danaco-official | tak |
| `test_costs.py` | koszty i limity (F-B5): cennik, deduplikacja po `message.id`, agregacja przyrostowa, pamięć, konta modelu, progi 80 % / 100 %, alarmy i formularz limitów ze schematu | danaco-official | tak |
| `test_wydanie_ustawienia.py` | przycinanie żywych ustawień przed cofnięciem wydania (pola nieznane starszej wersji, także zagnieżdżone) | danaco-official | tak |
| `test_wydanie_walidator.py` | walidator interfejsu w narzędziu wydań: kod wyjścia, rewizja bazowa z rejestru, brak walidatora i brak wersji produkcji blokują wydanie | danaco-official | tak |
| `test_wydanie_zdalne.py` | narzędzie wydań na serwerze innym niż danaco-nexus: testy i staging przez SSH na serwerze testów, kopia kodu w `$TMPDIR` i jej usunięcie, zrzuty ekranu z powrotem, katalog projektu z nazwy serwera | danaco-official | tak |
| `test_odwiedziny_dokladnosc.py`, `test_odwiedziny_domeny.py` | dokładność odwiedzin: wizyty niepewne (zagraniczne wejścia bezpośrednie, słaby dowód, wiele odsłon bez dowodu), odsłony bez plików technicznych i żądań `fetch`, próby robotów, zachowanie historii przy zmianie wersji zbierania, kampanie Google Ads, zalogowani w aplikacji; hierarchia domen, aliasy, zakresy, ustawienia i zgodność plików startowych | danaco-official | tak |
| `test_agenci.py`, `test_zrodla_ruchu.py`, `test_mmdb.py`, `test_dzienniki_caddy.py`, `test_odwiedziny_*.py`, `test_search_console.py` | testy statystyk odwiedzin: parser User-Agent, źródła i kampanie reklamowe, MMDB i aktualizacja baz, dzienniki i rotacja, wizyty, roboty, rodzaje ruchu (sieci centrów danych, ruch wewnętrzny, adresy logowania, przeglądarka bez zasobów), czas z pomiaru, czyszczenie 90 dni i skracanie WAL, zapytania (poprzedni okres, witryny, teraz na stronach), API (401 bez sesji), drugi serwer, Search Console | danaco-official | tak |
| `test_danaco_code_cli_sessions.py`, `test_danaco_code_cli_sessions_przegladarka.py` | sesje Claude: zbieranie sesji z mocka katalogów kont, konfiguracji i procesów, odrzucanie znaczników szablonu, opis i przebieg stronami, rodzaj procesu, usuwanie do kosza i kończenie (także przez API akcji i odczytów, prawdziwy proces próbny) oraz scenariusze Chromium | danaco-official | tak |
| `test_katalog_terminala.py`, `test_sciezki_przegladarka.py` | katalog startowy terminala (istnienie, rodzaj, kosz po obiekcie, dostęp konta, łańcuch `danaco-diagnostic pliki`) i scenariusze Chromium elementu ścieżki, parametrów adresu, terminala w katalogu i operacji na wielu zaznaczonych (`przegladarka/sciezki.cjs`) | danaco-official | tak |
| `test_uslugi_dzienniki_przegladarka.py` | scenariusze Chromium usług niewczytanych (osobna grupa, akcje przez okno potwierdzenia, oba serwery), dziennika usługi w karcie (odczyt z filtrem jednostki, przedział, stany pusty i błędu), przejść usługa ↔ zadanie i filtra `?jednostka=` w Dziennikach, 400 i 1366 px, axe-core (`przegladarka/uslugi-dzienniki.cjs`) | danaco-official | tak |
| `test_procesy_lista.py`, `test_zdrowie_dyskow.py`, `test_usuniecie_katalogu.py`, `test_procesy_dyski_przegladarka.py` | pełna lista procesów na żądanie (wybór, szukanie, limit, wątki jądra, walidacja, zasłanianie sekretów także krótkich i szukanie fragmentu sekretu, zakończenie procesu z listy prawdziwym procesem), `/proc/mdstat` i odczyt dysków (oceny, zapamiętanie, brak `smartctl`, alarmy macierzy i dysków), usunięcie zmierzonego katalogu do kosza (potwierdzenie nazwą, odmowy, dziennik) oraz scenariusze Chromium tej paczki (`przegladarka/procesy-dyski.cjs`) |
| `test_caddy_walidacja.py`, `test_strony_na_zadanie.py`, `test_witryny_linki_przegladarka.py` | opis błędów `caddy validate` (komunikaty próbne i, gdy jest program `caddy`, prawdziwe wyniki walidacji plików próbnych), „Sprawdź teraz” celu strony z mockiem sondy oraz scenariusze Chromium przejść Witryn Caddy, sprawdzenia ustawień, „Sprawdź teraz” i karty wizyty (`przegladarka/witryny-linki.cjs`) | danaco-official | tak |
| `test_zapora_blokada.py`, `test_fail2ban.py`, `test_porty_dockera.py`, `test_konta_bezpieczenstwo.py`, `test_dostep_klucz.py`, `test_szablon_funkcje.py`, `test_bezpieczenstwo_przegladarka.py` | paczka bezpieczeństwa: blokada adresu w zaporze z mockiem ufw (pozycje IPv4 i IPv6) i bezpiecznikami (adres właściciela, serwery Danaco także z nazw domenowych i aliasów SSH, sieć prywatna, pętla zwrotna, wstrzymanie przy nierozwiązanej nazwie), odczyt i zdjęcie blokady Fail2ban, porty Dockera z gniazda próbnego, usunięcie konta (kosz, konta krytyczne z ostrzeżeniem, procesy) i ustawienie hasła (hasło poza dziennikiem, odpowiedzią, `repr` i argumentami polecenia), dodanie klucza SSH z `ssh-keygen` (mock i prawdziwy program), unikalność funkcji szablonu strony oraz scenariusze Chromium w `przegladarka/bezpieczenstwo.cjs` | danaco-official | tak |
| `test_historia_napraw.py`, `test_nazwy_akcji.py`, `test_historia_napraw_przegladarka.py` | historia napraw: wybór napraw, łączenie serii kosza (dawne wpisy po jednym elemencie i paczki), filtry, jeden wpis dziennika na paczkę kosza; każda akcja zapisywana przez usługę ma nazwę w `NAZWY_AKCJI` strony; scenariusze Chromium historii napraw (`przegladarka/historia-napraw.cjs`) | danaco-official | tak |
| `test_alarmy_dzialania.py`, `test_alarmy_dzialania_przegladarka.py` | wyciszanie alarmów (czas końca i limit doby, plik, akcje z oknem potwierdzenia i dziennikiem, dwa serwery ze wspólnym stanem zbiorczym, powiadomienia pomijają wyciszone), historia minionych alarmów oraz scenariusze Chromium (`przegladarka/alarmy-dzialania.cjs`) | danaco-official | tak |
| `repair_actions_helpers.py`, `test_repair_actions_veeam.py`, `test_repair_actions_process.py`, `test_repair_actions_io.py`, `test_repair_actions_disk.py`, `test_repair_actions_config.py`, `test_repair_actions_registry.py`, `modele_js/repair-actions-model.test.mjs`, `test_repair_actions_browser.py` | naprawy etapu 2 na mockach poleceń (bez wykonywania na prawdziwym systemie): uruchomienie kopii Veeam i katalog pamięci różnicowej, zombie przez pidfd, ograniczenie zapisu (ionice albo cgroup) z cofnięciem, sprzątanie dysku z planem `--dry-run` i wpisami kosza, opróżnienie kosza, wdrożenie obszaru konfiguracji z kopią plików; w każdej: przygotowanie niczego nie wykonuje, weryfikacja skutku i cofnięcie; rejestr (kontrakt weryfikatorów kolejki napraw, okna, hasło, blokada, brak uruchamiania samoczynnego), model przycisków karty alarmu w Node i scenariusze Chromium (`przegladarka/repair-actions.cjs`, mock `przegladarka/stub-repairs.cjs`) | danaco-official | tak |
| `test_backup_restore.py`, `test_backup_restore_actions.py`, `test_backup_restore_page.py`, `test_backup_restore_browser.py`, `backup_restore_helpers.py` | przywracanie z kopii: źródła i punkty, przeglądanie, podgląd i sekrety, różnica, szukanie, plan i przywrócenie z sumą (katalog testowy z kopią i mock agenta Veeam), akcja i trasy API, pakiet na żądanie oraz scenariusze Chromium (`przegladarka/backup-restore.cjs`) | danaco-agent | tak |
| `test_repair_queue.py`, `test_repair_queue_actions.py`, `test_repair_queue_settings.py`, `test_repair_preparers.py`, `test_repair_verification.py`, `test_repair_notifications.py`, `test_repair_queue_ui_contract.py`, `test_repair_queue_browser.py`, `modele_js/repair-queue-model.test.mjs` | kolejka przygotowanych napraw (decyzja „wszystkie za zgodą”: żadna naprawa nie rusza sama): maszyna stanów, deduplikacja, wygasanie i retencja, przygotowawcy z dowodem, że niczego nie wykonują, weryfikatory skutku i wątek weryfikacji, akcje odrzucenia, cofnięcia i przełącznika, zatwierdzenie (też polecenie podpisane na drugi serwer), powiadomienia (grupowanie, przypomnienia, push), ustawienia, zgodność strony z usługą (stany, przygotowawcy, pola) i model strony bez DOM; scenariusze Chromium (`przegladarka/repair-queue.cjs`, w `PROCESY_PRZEGLADARKI` dwa procesy): lista, filtry, sortowanie, panel szczegółów, zatwierdzenie pojedyncze i zbiorcze w jednym oknie, „Cofnij”, „Odrzuć”, odmowa bez sesji, przycisk w karcie alarmu, licznik na Pulpicie, kolumna „Weryfikacja” w historii, przełączniki przygotowawców, 1366 i 400 px, axe-core; przepływ przez dwie usługi na localhost jest w `test_serwer_naprawczy.py`, a filtr `kolejka` historii w `test_serwer.py` i `test_historia_napraw.py` | danaco-official | tak |
| `test_repair_preparers_stage2.py`, `test_repair_queue_decisions.py`, `test_repair_preflight.py`, `test_repair_verification_system.py`, `test_repair_stage2_flow.py`, część `test_akcje.py` (`TestHaslaDlaAkcjiNaDrugimSerwerze`) | kolejka napraw, etap 2 (`repairs2`): przygotowawcy nowych akcji (kopia Veeam i katalog migawek, agent Veeam, sprzątanie dysku i kosza, pamięci podręczne, zombie, zakończenie procesu, ograniczenie zapisu, brak pamięci, wdrożenie konfiguracji, Caddy, dostęp) na fałszywym stanie i udawanym `/proc`, z dowodem, że niczego nie zmieniają, a cele i cofnięcia przechodzą walidatory akcji; „Wymaga decyzji” (decyzje przygotowawców, wycofanie po odmowie przy zatwierdzaniu) i alarm krytyczny `naprawa-nieudana`; kontrola uprawnień (polkit, `drop_caches`); weryfikatory Caddy, procesu i dostępu oraz kontrole dodatkowe planu; przepływ przez całą kolejkę na prawdziwych akcjach z mockiem systemu (zatwierdzenie, weryfikacja odroczona, cofnięcie z numerem przebiegu); hasło dla akcji wysokiego ryzyka na drugim serwerze; scenariusz Chromium „Wymaga decyzji” i alarmu w `przegladarka/repair-queue.cjs` | danaco-official | tak |
| `zrzuty_ekranu.py`, `test_zrzuty_ekranu.py`, `test_zrzuty_ekranu_przegladarka.py` | narzędzie zrzutów ekranu widoków i stanów (lista widoków z rejestru tras strony, odczytanego w Node; jasny, ciemny, telefon) oraz porównania piksel po pikselu (`python3 -m testy.zrzuty_ekranu zrob|porownaj|powtarzalnosc`), jego testy jednostkowe (PNG, próg, tolerancja, rozmiary, katalogi) i test powtarzalności w Chromium | danaco-official | tak |
| `dane_config.py`, `test_dane_config.py` | dane widoków Danaco Config i repozytorium konfiguracji liczone prawdziwym kodem zaplecza na próbnych repozytoriach git (z normalizacją sum i skrótów), używane przez stub przeglądarkowy i zrzuty; testy ich spójności | danaco-official | tak |
| `modele_js/route-registry.test.mjs`, `modele_js/page-shell.test.mjs`, `modele_js/planned-pages.mjs` | rejestr tras (każda trasa ma jedną z 10 zakładek i rodzica, grupy Serwerów, brak pustych zakładek, opisy do 50 znaków, adresy istniejących stron jak w wydaniu fac5fe72, scalone pozycje Naprawy i Sesje, unikalne wzorce i skróty: cyfry to zakładki, litery tylko dla najczęstszych stron, układ menu z różnicą kolumn do 2 pozycji, rozbiór adresów, okruszki, rodzic dla „Wstecz”, adresy próbne, powiązanie z testem dostępności) oraz modele szkieletu strony (stos historii tras, świeżość odczytu, słownik etykiet); `planned-pages.mjs` to lista stron do zbudowania (bez pozycji w menu) i licznik wysokości kolumn menu | danaco-official | tak |
| `test_page_shell_browser.py`, `przegladarka/page-shell.cjs` | szkielet strony w Chromium: „Wstecz” ze stosu aplikacji i z rodzica (wejście z linku), okruszki, świeżość i ⟳ na każdej trasie rejestru, menu „Więcej ▾”, karty w adresie (`?karta=`, `?strona=`), skróty `u`, `Alt+←`, `r`, `[` `]`, menu ze wszystkimi trasami, pierwszy ekran 400 px, axe-core; z `DANACO_ZRZUTY` także zrzuty siedmiu widoków (1366 i 400 px); `rownolegle.py` rozpoznaje końcówki `_przegladarka` i `_browser` | danaco-official | tak |
| `modele_js/{resource-model,confirm-model,form-model,tile-group-model,data-table-model}.test.mjs` | logika klocków widoków bez DOM (etap B): maszyna stanów zasobu i spóźnione odpowiedzi, opis okna potwierdzenia i podgląd „było → będzie”, walidacja formularza, licznik zmian i ochrona przed utratą zmian, kolejność i ukrywanie kafelków, stan listy w adresie, filtrowanie listy, sortowanie i zaznaczanie w tabeli | danaco-official | tak |
| `test_obszary_c3b_browser.py`, `przegladarka/obszary-c3b.cjs` | widoki obszarów przeniesione na klocki w etapie C3b (Alarmy, Konta, Zapora, Uwierzytelnienia, Dostęp, Dzienniki, Kosz, Kopie, Naprawy) w Chromium: tabela albo formularz na każdej trasie, filtry w adresie (`?f=`), szczegóły (`?panel=`, `?row=`), stany bez połączenia, axe-core przy 1366 i 400 px; z `DANACO_ZRZUTY` zrzuty „po” każdego widoku; `rownolegle.py` rozpoznaje końcówkę `_browser` | danaco-official | tak |
| `test_view_blocks_browser.py`, `przegladarka/view-blocks.cjs` | każdy klocek widoków w widoku przykładowym `#/wzorce/<karta>` w Chromium (stany zasobu, potwierdzenie, formularz z paskiem akcji, sekcja, fakty, kafelki grup, karty, tabela z wierszem rozwijanym, lista z filtrem, panel szczegółów): selektory po `data-*`, 1366 / 1000 / 700 / 400 px, klawiatura, stan w adresie, axe-core; z `DANACO_ZRZUTY` zrzuty „po” każdej karty (1366 i 400 px); `rownolegle.py` rozpoznaje końcówkę `_browser` | danaco-official | tak |
| `modele_js/*.test.mjs`, `test_modele_js.py` | testy jednostkowe modułów bez DOM (`config-model`, `konfiguracja-model`, `roznice-model`) i pamięci odczytów `config-dane` z podmienionymi zależnościami przeglądarkowymi (brak pętli żądań po błędzie katalogu, ostatnie żądanie historii wygrywa) uruchamiane w Node (`node --test`) i ich wrapper w unittest | danaco-official | tak |
| `test_danaco_config_przegladarka.py`, `test_repozytorium_konfiguracji_przegladarka.py`, `przegladarka/{danaco-config,repozytorium-konfiguracji,pomoce-config,stub-config}.cjs` | scenariusze Chromium zakładek Danaco Config i widoku repozytorium konfiguracji (axe-core przy 1366 i 400 px, telefon, stany) oraz stub API ich danych | danaco-official | tak |
| `test_config_code_cli_katalog.py` | katalog pozycji Code CLI (`options/code-cli.json`; dawny plik zapasowy sprzed zmiany nazw nie jest czytany), pola nowego i dawnego układu, zasady serwera, źródło pól wyliczanych: opisy pól `code-cli:<id>`, tytuły grup, wartości bieżące i startowe, zmiany pozycji na obrazie dziewięciu plików miejsca, poziom polityki (przenoszenie między plikami, brak pozycji w obu), blokady, wartości zakazane, odporność na zbyt głęboki JSON; na serwerze z katalogiem także przejście przez wszystkie 1178 pozycji | danaco-official | tak |
| `test_config_code_cli_zapis.py` | miejsca w nowym układzie (dziewięć plików JSON): rejestr, znacznik wersji, podgląd („było → będzie”, ryzyko), zapis kilku plików jednym zatwierdzeniem, wycofanie przy błędzie, odmowa zapisu przez dowiązania, trasy HTTP i okno akcji, dane próbne dla przeglądarki | danaco-official | tak |
| `test_config_code_cli_cofniecie.py` | cofnięcie zmiany, która utworzyła plik miejsca w nowym układzie (pierwszy zapis `polityka.json`): historia pokazuje utworzone pliki, okno zapowiada usunięcie, plik znika nowym zatwierdzeniem z zachowaniem `izolacja.ukryj_polityke_anthropic`, nieudana próba przywraca plik, odmowy (`profile.json`, późniejsza zmiana, ręczne zmiany, dowiązanie), nakładka z plikiem usuniętym | danaco-official | tak |
| `test_config_code_cli_zgodnosc.py` | zgodność i raport miejsc w nowym układzie: pola wyliczane z plików, polityka własna z izolacji albo `polityka.json`, instrukcja (zastąp, dopisz, hook, pusta), źródła ustawień, `--strict-mcp-config`, zmienne usuwane, nakładka na aplikację, wiersz raportu obu układów | danaco-official | tak |
| `test_config_code_cli_przegladarka.py`, `przegladarka/config-code-cli.cjs` | scenariusze Chromium sekcji „Code CLI” na stronie miejsca: grupy z polskimi tytułami, wyszukiwarka, filtr, kontrolki, blokady, wartość startowa, podgląd (ryzyko, „było → będzie”) i zapis zmian `code-cli:<id>`, telefon, axe-core | danaco-official | tak |
| `test_terminal.py`, `test_terminal_api.py`, `test_terminal_przegladarka.py` | terminal: prawdziwe PTY z powłoką próbną (wejście, wyjście, rozmiar, wznawianie, limity, wylogowanie, bezczynność, rozłączenie, sprzątanie procesów), trasy API i scenariusze Chromium | danaco-official | tak |
| `test_wstrzymanie_pakietow.py`, `test_kosz_kopie_aktualizacje_przegladarka.py` | wstrzymanie pakietów (walidacja, opis, wykonanie z kontrolą stanu, blokada apt) oraz scenariusze Chromium opróżniania kosza, starszych sesji i dziennika kopii, wstrzymania pakietów i historii instalacji (`przegladarka/kosz-kopie-aktualizacje.cjs`; odczyty z prawdziwego kodu w pliku `kopie-aktualizacje.json`) | danaco-official | tak |
| `test_pliki.py` | zapis atomowy plików stanu: losowy plik tymczasowy bez podążania za dowiązaniem | danaco-official | tak |
| `test_file_editor.py`, `test_file_editor_api.py`, `test_shared_files.py` | edytor plików i repozytorium plików: konflikt wersji, kopia poprzedniej wersji w koszu (prawdziwa nakładka próbna), suma po zapisie, ochrona hasłem, możliwość zapisu, różnice, formatowanie JSON i YAML, podgląd z tokenem i hasłem, wpis w historii bez treści, ustawienia, szukanie po nazwie i treści, ulubione, limity wysyłania, trasy API | danaco-official | tak |
| `test_file_editor_browser.py`, `przegladarka/file-editor.cjs`, `przegladarka/stub-file-editor.cjs`, `modele_js/file-editor-model.test.mjs`, `modele_js/shared-files-model.test.mjs` | scenariusze Chromium edytora (karty na page-tabs, tryb odczytu, zapis w oknie potwierdzenia z różnicami, hasło, formatowanie, zmiana pliku na dysku) i repozytorium plików (katalogi, szukanie, ulubione, wysyłanie z limitem, stany), 400 i 1366 px, axe-core; stub API w pamięci i testy modeli w node | danaco-official | tak |
| `test_eksplorator_przegladarka.py`, `przegladarka/eksplorator.cjs` | scenariusze Chromium Eksploratora plików na wspólnych klockach: pasek akcji w szkielecie, lista na data-table z filtrami (szukaj, typ, rozmiar, data), działania wiersza i zbiorcze, okna potwierdzenia, Właściwości w panelu szczegółów (`?panel=`), szukanie w podkatalogach, 400 i 1366 px, axe-core | danaco-official | tak |
| `test_config_nakladka.py` | nakładka kandydata konfiguracji: dowiązania w katalogu miejsca nie przenoszą zapisu poza kopię | danaco-official | tak |
| `test_config_hooks.py` | edytor reguł hooków: schemat, walidacja panelu, cele nieblokowalne, różnice i podgląd, próby na atrapie silnika, adapter CLI, hasło dla straży krytycznych (prawdziwy pomocnik hasła), wyłącznik awaryjny, wznowienie i autowyłączenie | danaco-official | tak |
| `test_config_hooks_silnik.py` | test kontraktowy edytora hooków z prawdziwym silnikiem `hook_rules.py` z `danaco-config` (korzeń: `DANACO_HOOK_RULES_CONFIG_ROOT`, domyślnie `/danaco-server/danaco-config`; bez silnika pominięty): `validate`, `build_hooks`, `trial`, błąd silnika, zgodność kopii schematu | danaco-official | tak |
| `test_config_zasoby.py` | edytory konfiguracji spoza katalogu miejsca: dozwolone ścieżki, treść z okna, podstawa instrukcji, wykaz README, pola miejsca, polecenia hooków i kopia próbna z dowiązaniami (czyste funkcje; testy z potokiem zapisu dopisze weryfikator w etapie C) | danaco-official | tak |
| `test_wyscigi_dowiazan.py` | wyścigi z dowiązaniami (człon ścieżki podmieniony między sprawdzeniem a operacją): operacje eksploratora i kosza, opróżnianie kosza, usunięcie zmierzonego katalogu do kosza, katalog domowy usuwanego konta, dopisanie klucza SSH; wspólne funkcje względem deskryptora katalogu | danaco-official | tak |
| `repozytorium_probne.py` | pomoc testów repozytorium konfiguracji: prawdziwy git w katalogu testu z katalogiem narzędzi (wykaz wdrożenia, skrypty wdrożenia i testów) i wykonanie operacji `konfig-*` | danaco-official | tak |
| `test_git_repozytorium.py`, `test_kontrola_skladni.py`, `test_repozytorium_konfiguracji.py`, `test_konfiguracja_api.py` | podgląd i edycja repozytorium konfiguracji: git na prawdziwym repozytorium (historia ze zmianą nazwy i scaleniem poddrzewa, różnice, zatwierdzenie jednego pliku, cofnięcie i konflikt, haki i monitor z konfiguracji repozytorium nieuruchamiane, wzorce w ścieżkach dosłowne, blokada), kontrola składni, operacje `konfig-*` (zapis z kontrolą wersji, ryzyka i potwierdzenia, testy i wdrożenie z narzędziami próbnymi, przywrócenie treści, wyścig z podmianą katalogu na dowiązanie), trasy `/api/konfiguracja/*` (sesja, pola, dziennik akcji, czasy), łańcuch `danaco-diagnostic pliki konfig-… -` i ustawienia `konfiguracja_git` | danaco-official | tak |
| `dane/` | dane próbne (szablon strony używany w testach usługi) — opis w `dane/README.md` | danaco-official | tak |
| `pomiar/` | scenariusze skryptu pomiaru czasu na stronie w przeglądarce (Playwright) — opis w `pomiar/README.md` | danaco-official | tak |
| `test_aktualizacja_przegladarka.py` | samoczynna aktualizacja strony i propozycja powiadomień w Chromium (scenariusze `przegladarka/aktualizacja.cjs`, wolny, tylko z `DANACO_TESTY_PRZEGLADARKA=1`) | danaco-official | tak |
| `przegladarka/` | scenariusze testu strony w przeglądarce (Playwright), w tym makieta „sprawdź dostęp” `dostep-probny.json` — opis w `przegladarka/README.md` | danaco-official | tak |
| `e2e/` | test od początku do końca na prawdziwych serwerach (staging) — opis w `e2e/README.md` | danaco-official | tak |
| `modele_js/` | podkatalog | danaco-official | tak |
| `test_akcje.py` | testy: akcje | danaco-official | tak |
| `test_akcje_zadan.py` | testy: akcje zadan | danaco-official | tak |
| `test_aktualizacje.py` | testy: aktualizacje | danaco-official | tak |
| `test_alarmy.py` | testy: alarmy | danaco-official | tak |
| `test_alarmy_zadan.py` | Cały tor: polecenia systemctl → stan zadań → alarmy; po udanym przebiegu alarm znika sam. | danaco-official | tak |
| `test_archiwum_zip.py` | testy: archiwum zip | danaco-official | tak |
| `test_asystent.py` | testy: asystent | danaco-official | tak |
| `test_asystent_api.py` | Trasy API asystenta: sesja i źródło żądania, strumień zdarzeń, limity rozmiaru, zatrzymanie oraz mowa. | danaco-official | tak |
| `test_asystent_polecenia.py` | Rozpoznawanie poleceń asystenta: odczyt czy zmiana, serwer docelowy i opisy kroków. | danaco-official | tak |
| `test_asystent_przegladarka.py` | Asystent AI w prawdziwej przeglądarce: panel, znaczek, strumień odpowiedzi, mowa (mikrofon i synteza z mockami), 400 px i axe-core. | danaco-official | tak |
| `test_asystent_ustawienia.py` | Ustawienia asystenta: zapis, odczyt, walidacja i uszkodzony plik, lista i usuwanie rozmów z sesją Code CLI i załącznikami, instrukcja z historią wersji. | danaco-official | tak |
| `test_asystent_ustawienia_api.py` | Trasy API okna „Ustawienia asystenta”: sesja i źródło żądania, odmowy, zapis ustawień, rozmowy, instrukcja i wpisy w dzienniku akcji. | danaco-official | tak |
| `test_asystent_zalaczniki.py` | Załączniki rozmowy z asystentem: nazwy, typy i rozmiary, zapis, limity, prawa plików i podanie ścieżek w pytaniu. | danaco-official | tak |
| `test_caddy_odczyt.py` | testy: caddy odczyt | danaco-official | tak |
| `test_cloudflare_poczta.py` | testy: cloudflare poczta | danaco-official | tak |
| `test_config_api.py` | Trasy API zakładki Danaco Config: sesja, odczyty (raport, katalog, miejsce, historia, zmiana, wersje), podgląd zmiany i akcje przez okno potwierdzenia. | danaco-official | tak |
| `test_config_katalog_zmiany.py` | Katalog opcji i opis pól miejsca oraz nakładanie zmian: wybór z list, granice, pola nieedytowalne, zapis plików w układzie repozytorium. | danaco-official | tak |
| `test_config_kod.py` | Przeszukiwanie kodu projektów: wywołania CLI, SDK i API, treść zaszyta w kodzie, pomijanie katalogów, wyjątki i naruszenia. | danaco-official | tak |
| `test_config_przechwytywanie.py` | Dziennik uruchomień Claude i przechwytywanie: rozbiór zdarzeń konektora jądra, odczyt procesu z /proc, tryby pracy, deduplikacja, retencja. | danaco-official | tak |
| `test_config_raport.py` | Raport miejsc serwera: wiersze rejestru i uruchomień spoza rejestru, zgodność, naruszenia, sekcja stanu, alarmy i łączenie raportów serwerów. | danaco-official | tak |
| `test_config_rejestr.py` | Rejestr miejsc jako dane: pliki miejsc, sekcje treści, konfiguracja złożona z kontrolą skrótów, wyjątki, stan automatu i aktualność złożenia. | danaco-official | tak |
| `test_config_rozpoznanie.py` | Rozpoznanie uruchomienia Claude z danych procesu: rodzaj binarki i wersja, flagi (także puste wartości), miejsce z rejestru, kategoria, sekrety w środowisku. | danaco-official | tak |
| `test_config_ustawienia.py` | Ustawienia zakładki Danaco Config (`danaco_config`): wartości domyślne, ścieżki pochodne i odrzucanie niepoprawnych pól. | danaco-official | tak |
| `test_config_wersje.py` | Wersje Code CLI w zakładce Danaco Config: dane aktualizacji ze stanu automatu, naruszenia do alarmów i akcje „Wróć do poprzedniej” oraz ręczne przypięcie. | danaco-official | tak |
| `test_config_zapis.py` | Zapis konfiguracji miejsca z panelu: propozycja i podgląd, zapis w git ze złożeniem i próbą, publikacja, cofnięcie, historia i wdrożenie na drugim serwerze. | danaco-official | tak |
| `test_config_zgodnosc.py` | Porównanie uruchomienia z konfiguracją miejsca: piętnaście elementów profilu, binarka, wyjątki i status uruchomienia. | danaco-official | tak |
| `test_dns_publiczny.py` | Serwer DNS na UDP (i TCP) w pętli zwrotnej, odpowiadający według funkcji `odpowiedz(zapytanie_udp, przez_tcp)`. | danaco-official | tak |
| `test_dodawanie_serwerow.py` | Odpowiedzi poleceń według fragmentu wywołania; każde wywołanie trafia na listę. | danaco-official | tak |
| `test_dostep.py` | testy: dostep | danaco-official | tak |
| `test_dyski_szczegoly.py` | testy: dyski szczegoly | danaco-official | tak |
| `test_dziennik_systemowy.py` | testy: dziennik systemowy | danaco-official | tak |
| `test_list_paging.py` | testy: porcje list Kosza, Dzienników i Historii logowań (`limit`, `offset`, `before`, `total`, `has_more`, błędne parametry) | danaco-official | tak |
| `test_eksplorator.py` | Argumenty procesu widać w `ps`, w dzienniku `sudo` (SSH) i w opisie jednostki `systemd-run`, więc treść pliku musi iść stdin. | danaco-official | tak |
| `test_eksplorator_nazwy.py` | Nazwy plików spoza UTF-8 i bardzo długie nazwy w operacjach eksploratora (usterki wykryte na instancji próbnej 11.10.2026). | danaco-official | tak |
| `test_harmonogram.py` | testy: harmonogram | danaco-official | tak |
| `test_historia_sciezki.py` | testy: historia sciezki | danaco-official | tak |
| `test_danaco_official_access_file.py` | Plik pochodny pomocnika połączenia z komputerem (DIAG-1): tylko trzy pola, prawa 0644 i idempotentny zapis przy starcie usługi, wczytanie przez pomocnika (właściciel i prawa pliku, dowiązania, rozmiar, pola pomijane), polecenie `danaco-official-access` z plikiem pochodnym zamiast `settings.json` | danaco-official | tak |
| `test_instalator_serwer_akcji.py` | Opcja `--serwer-akcji` instalatora w trybie próbnym (`--korzen`): serwer naprawczy zadany z zewnątrz trafia tylko do nowo tworzonych ustawień. | danaco-official | tak |
| `test_jednostki.py` | testy: jednostki | danaco-official | tak |
| `test_kody_logowania.py` | Zgadywanie kodu z e-maila rozłożone na wiele prób oraz kolejność sprawdzeń przy zmianie zapomnianego hasła. | danaco-official | tak |
| `test_konta_modelu.py` | Widok „Konta modelu”: maskowanie tokenów, odczyt bez tokenów, hasło do odsłonięcia i zapisu, walidacja reguł, atrapa pomocnika roota. | danaco-official | tak |
| `test_konta_serwera.py` | testy: konta serwera | danaco-official | tak |
| `test_kontenery.py` | testy: kontenery | danaco-official | tak |
| `test_kontrole_zewnetrzne.py` | testy: kontrole zewnetrzne | danaco-official | tak |
| `test_kopie.py` | testy: kopie | danaco-official | tak |
| `test_kopie_punkty_api.py` | testy: kopie punkty api | danaco-official | tak |
| `test_kopiowanie.py` | Katalogi są otwierane raz; podmiana ich ścieżki na dowiązanie po otwarciu nie może przekierować operacji. | danaco-official | tak |
| `test_kosz.py` | testy: kosz | danaco-official | tak |
| `test_kosz_wpisy.py` | Układ danaco-server: kosz zapisuje `/danaco-users/x`, a `/danaco-users` to montowanie wiązane `/danaco-server/danaco-users`, które bywa odmontowane (wtedy jest pustym katalogiem na dysku systemowym). | danaco-official | tak |
| `test_logowanie.py` | Symulowane urządzenie z kluczem dostępu (jak Windows Hello): klucz EC P-256 i licznik podpisów. | danaco-official | tak |
| `test_mowa_google.py` | Klient Google Cloud do mowy: głosy, synteza, rozpoznawanie, błędy usługi i ffmpeg (bez sieci: żądania i program podstawione). | danaco-official | tak |
| `test_oczyszczanie.py` | Sekrety w formach, których nie wyłapywały wcześniejsze wzorce; to samo maskowanie stosuje asystent (`zamaskuj`). | danaco-official | tak |
| `test_odczyty_zarzadzania.py` | testy: odczyty zarzadzania | danaco-official | tak |
| `test_odwiedziny_api.py` | testy: odwiedziny api | danaco-official | tak |
| `test_odwiedziny_automaty.py` | testy: odwiedziny automaty | danaco-official | tak |
| `test_odwiedziny_godziny.py` | Kubełki godzinowe agregatów odwiedzin w dni zmiany czasu: godzina to zegar czasu polskiego, a nie liczba godzin od północy. | danaco-official | tak |
| `test_odwiedziny_klasyfikacja.py` | testy: odwiedziny klasyfikacja | danaco-official | tak |
| `test_odwiedziny_odpornosc.py` | testy: odwiedziny odpornosc | danaco-official | tak |
| `test_odwiedziny_zapytania.py` | testy: odwiedziny zapytania | danaco-official | tak |
| `test_odwiedziny_zbieranie.py` | testy: odwiedziny zbieranie | danaco-official | tak |
| `test_opisy_uslug.py` | testy: opisy uslug | danaco-official | tak |
| `test_pakiety_na_zadanie.py` | F-B6: jeden mechanizm pakietów (`GET /api/pakiet`), Danaco Config poza stroną główną, jedna kopia każdego modułu. | danaco-official | tak |
| `test_pamiec_procesu.py` | testy: pamiec procesu | danaco-official | tak |
| `test_poczta_serwerow.py` | testy: poczta serwerow | danaco-official | tak |
| `test_pomiar.py` | Skrypt pomiaru czasu na stronie: zobowiązania prywatności sprawdzane na tekście skryptu, bez przeglądarki. | danaco-official | tak |
| `test_pomiar_przegladarka.py` | Skrypt pomiaru czasu na stronie w prawdziwej przeglądarce: scenariusze Playwright (wolne, więc tylko na życzenie). | danaco-official | tak |
| `test_porzadek.py` | testy: porzadek | danaco-official | tak |
| `test_powiadomienia_alarmow.py` | Push idzie tym samym mechanizmem co e-mail, ale niezależnie od niego: błąd jednego kanału nie wstrzymuje drugiego. | danaco-official | tak |
| `test_powiadomienia_push.py` | Strona odbiorcy: klucze, które przeglądarka wysyła w subskrypcji, i odszyfrowanie tego, co przyszło z usługi push. | danaco-official | tak |
| `test_procesy.py` | testy: procesy | danaco-official | tak |
| `test_punkty_kopii.py` | testy: punkty kopii | danaco-official | tak |
| `test_rownolegle.py` | testy: rownolegle | danaco-official | tak |
| `test_sasiedzi.py` | Udaje `ssh -N` z gniazdem sterującym: zakłada plik gniazda (chyba że `tworzy_gniazdo` = False — połączenie wciąż się zestawia) i działa do terminate(); ustawienie `kod` udaje samoistne zerwanie połączenia. Zamiast prawdziwego gniazda Unix jest zwykły plik, bo ścieżka katalogu tymczasowego testu … | danaco-official | tak |
| `test_service_worker.py` | Skrypt service workera aplikacji (push, kliknięcie w powiadomienie, strona braku połączenia) w Node.js, bez przeglądarki. | danaco-official | tak |
| `test_serwer.py` | testy: serwer | danaco-official | tak |
| `test_serwer_poczta.py` | testy: serwer poczta | danaco-official | tak |
| `test_sesje.py` | testy: sesje | danaco-official | tak |
| `test_siec.py` | testy: siec | danaco-official | tak |
| `test_skladanie_interfejsu.py` | Składanie interfejsu: zwężanie arkuszy komponentów w jednej stronie. | danaco-official | tak |
| `test_sprawdzenie.py` | testy: sprawdzenie | danaco-official | tak |
| `test_strona.py` | testy: strona | danaco-official | tak |
| `test_strona_przegladarka.py` | Strona w prawdziwej przeglądarce: scenariusze Playwright na serwerze próbnym API (wolne, więc tylko na życzenie). | danaco-official | tak |
| `test_strony.py` | Zaprogramowane odpowiedzi sondy: host → kolejne wyniki (ostatni powtarzany); host bez wpisu odpowiada poprawnie. | danaco-official | tak |
| `test_strony_cele.py` | testy: strony cele | danaco-official | tak |
| `test_strony_historia.py` | testy: strony historia | danaco-official | tak |
| `test_strony_sondy.py` | testy: strony sondy | danaco-official | tak |
| `test_system.py` | testy: system | danaco-official | tak |
| `test_trend_i_stanu.py` | testy: trend i stanu | danaco-official | tak |
| `test_uprawnienia.py` | testy: uprawnienia | danaco-official | tak |
| `test_uprawnienia_api.py` | testy: uprawnienia api | danaco-official | tak |
| `test_uprawnienia_bezpieczenstwo.py` | testy: uprawnienia bezpieczenstwo | danaco-official | tak |
| `test_usluga.py` | Dwie usługi na localhost jako danaco-nexus i danaco-server: odpytywanie stanu i polecenia podpisane po HTTP. | danaco-official | tak |
| `test_usluga_probna.py` | Usługa próbna testu e2e: asystent ma uruchamiać testowany kod, a nie program zainstalowany na produkcji. | danaco-official | tak |
| `test_uslugi.py` | Usługi z plikiem włączonym lub wyłączonym, których `list-units --all` nie zwraca, bo systemd ich nie trzyma w pamięci. | danaco-official | tak |
| `test_ustawienia.py` | testy: ustawienia | danaco-official | tak |
| `test_uwierzytelnianie.py` | testy: uwierzytelnianie | danaco-official | tak |
| `test_wireguard.py` | testy: wireguard | danaco-official | tak |
| `test_witryny_caddy.py` | Mock systemd i `caddy validate` dla przeładowania i sprawdzenia ustawień Caddy. | danaco-official | tak |
| `test_wlasciwosci.py` | Wpis katalogu, który wygląda, jakby leżał na innym urządzeniu. | danaco-official | tak |
| `test_wlasciwosci_api.py` | testy: wlasciwosci api | danaco-official | tak |
| `test_zadania.py` | testy: zadania | danaco-official | tak |
| `test_zadania_szczegoly.py` | testy: zadania szczegoly | danaco-official | tak |
| `test_zakonczenie_grup.py` | Prawdziwe procesy `sleep` z python -c, a ocena (drzewo, cgroup, wiek) z podrobionego /proc o tych samych numerach i czasach startu. | danaco-official | tak |
| `test_zapora.py` | testy: zapora | danaco-official | tak |
| `test_zarzadzanie_poczta.py` | testy: zarzadzanie poczta | danaco-official | tak |
| `test_zarzadzanie_uslugami.py` | testy: zarzadzanie uslugami | danaco-official | tak |
| `test_printer_config.py` | testy: edytor konfiguracji drukarki i zmiana hasła administratora (mock klienta EWS) | danaco-official | tak |
| `test_printer_actions.py` | testy: akcje `printer.*` w oknie potwierdzenia (walidacja celu, opis, wykonanie, zadania w tle kopii z audytem, druk tylko z katalogu plików drukarki, import kopii bez zmiany źródła) i trasy integracji | danaco-official | tak |

## Testy a obciążenie serwera
`danaco-diagnostic-wydanie` uruchamia testy jednostkowe na nexusie w kilkunastu grupach naraz, często obok cudzych zadań, więc test
nie może zależeć od tego, że proces, wątek albo gniazdo zdąży w stałym czasie ściennym. Rozwiązanie jest jedno i proste:
**oczekiwanie na zdarzenie z limitem awaryjnym zamiast progu**, a dla testów, których kontraktem jest sam czas, **atrybut klasy
`SEKWENCYJNA`**.

- **Zdarzenie, nie próg.** Test czeka na to, na co naprawdę czeka kod (proces zniknął, wątek skończył, plik powstał, polecenie
  uruchomiło się w terminalu) i kończy się zaraz po zdarzeniu. Limit tylko przerywa zawieszenie, więc jest duży:
  `podstawa.LIMIT_AWARYJNY_S` (60 s, poniżej `TimeoutStopSec` usługi = 90 s). Do odpytywania służy `podstawa.czekaj_az(warunek)`
  (wraca od razu po spełnieniu warunku; fałsz dopiero po limicie). Nie stosuj stałych pauz (`time.sleep(0.5)` po wpisaniu polecenia)
  ani pętli `for _ in range(100): … sleep(0.02)`.
- **Co sprawdza test, zostaje.** Kod wyjścia po SIGTERM i SIGINT (`test_usluga.TestZatrzymaniaSygnalem`), przerwanie polecenia przez
  Ctrl+C (`test_terminal`), siła po prośbie o zakończenie (`test_zakonczenie_grup`) działają tak samo; zmienia się tylko czas
  oczekiwania na wynik. Zawieszenie nadal kończy test błędem po limicie awaryjnym.
- **Progi czasu, które są kontraktem kodu** (np. „zmiana rozmiaru terminala nie czeka za zablokowanym wejściem”) porównują się z
  limitem kodu, a nie z liczbą wziętą z powietrza: błąd trwałby co najmniej `terminal.LIMIT_ZAPISU_S`, więc operacja bez czekania ma
  zmieścić się w jego ułamku (`PROG_BEZ_CZEKANIA_S`), a wywołanie, które czeka do limitu, dostaje zapas (`ZAPAS_OBCIAZENIA_S`).
- **Złożoność liczy czas procesora** (`time.process_time()`), nie ścienny (`test_oczyszczanie.TestCzasuMaskowania`); równoległość
  wywołań sprawdza spotkanie wątków (`threading.Barrier`, `Event`), nie czas (`test_orders`, `test_cloudflare_poczta`).
- **Milczący serwer próbny** trzyma połączenie albo odpowiedź do końca testu (`Event` ustawiany w `addCleanup`), a nie przez stałe
  1,5 s; klient i tak kończy po własnym limicie (`test_strony_sondy`, `test_zapora_blokada`, `test_cloudflare_poczta`,
  `test_printer_scan`: opóźnienie odpowiedzi POST 10 s przy limicie klienta 1 s).
- **`SEKWENCYJNA = True`** na klasie testów (jak w `test_first_page_time.py`: pierwsza strona usługi w limicie 30 s i zimne składanie
  strony w 10 s) powoduje, że `testy.rownolegle` uruchamia ją dopiero po części równoległej, po jednej grupie naraz. Wiersz
  podsumowania pokazuje wtedy `(16 naraz + N kolejno)`. Atrybut ustawiaj tylko tam, gdzie czas jest tym, co sprawdza test; reszta ma
  być odporna przez zdarzenia.
- Nowy test z oczekiwaniem: użyj `czekaj_az` albo `Event.wait(LIMIT_AWARYJNY_S)`; przed zatwierdzeniem uruchom grupę pod
  obciążeniem (drugi przebieg `testy.rownolegle jednostkowe` naraz albo `stress-ng --cpu 8` z `nice -n 19`).

## Sprzątanie
Testy piszą wyłącznie do katalogów tymczasowych (`tempfile`), usuwanych po zakończeniu testu; procesy próbne są
kończone w sprzątaniu testu.
