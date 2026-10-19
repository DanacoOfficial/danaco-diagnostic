# app/testy

## Cel
Testy automatyczne programu: zbieracze na fałszywym drzewie `/proc` i na danych próbnych, oczyszczanie poleceń,
ocena i wykonanie akcji (także prawdziwe zakończenie procesu przez `pidfd`), hasło (na kopii skrótu w katalogu
tymczasowym), tokeny, limit prób i podpisy między serwerami, API HTTP, cała usługa i przepływ między dwiema usługami
na localhost, parser WireGuard (z prawdziwym interfejsem w osobnej przestrzeni sieci, gdy test działa jako root), zadania zaplanowane (opis
harmonogramu po polsku, wynik i zaległość, alarmy, akcje, przebiegi z dziennika systemd), kontrakt zewnętrzny programu (`kontraktowe/`)
i reguły architektury (`architektura/`).

Układ: nowe testy powstają w podkatalogach według tego, co sprawdzają — `jednostkowe/<warstwa albo domena>/`, `kontraktowe/`, `architektura/`,
`integracyjne/` — a wspólne podstawy leżą w `pomoce/`. Płaskie pliki `test_*.py` w tym katalogu to testy w dotychczasowym położeniu; przeniesie
je do podkatalogów jedna mechaniczna relokacja w późniejszej fali prac, razem z odesłaniem starych adresów przez aliasy.

## Kto korzysta
Konto właściciela `danaco-official` i weryfikacja przed commitem: `cd <danaco-diagnostic>/app && /usr/bin/python3 -m unittest discover -s testy -t .`
(jako root dochodzi test WireGuard w przestrzeni sieci: `sudo /usr/bin/python3 -s -m unittest discover -s testy -t .`).
Podkatalogi mają własne polecenia: `discover -s testy/kontraktowe -t . -q` i `discover -s testy/architektura -t . -q` (ich `__init__.py` jest
jednowierszowy, więc samo `python3 -m unittest testy.kontraktowe` nie znajdzie testów) oraz `python3 -m unittest testy.jednostkowe.rdzen -q`
(podkatalogi `jednostkowe/` z testami mają `load_tests` w `__init__.py`).
Szybciej, równolegle (tak uruchamia je `danaco-diagnostic-wydanie`): `cd app && /usr/bin/python3 -m testy.rownolegle jednostkowe|przegladarkowe|wszystkie`
— każda klasa testów jednostkowych w osobnym procesie (domyślnie połowa rdzeni naraz, `--procesy N`), pliki przeglądarkowe w kilku
procesach naraz (liczba na plik w `PROCESY_PRZEGLADARKI`, scenariusze dzielone przez `przegladarka/kolejka.cjs`, każdy proces z własnym
portem, katalogiem tymczasowym i serwerem próbnym); wypisuje wyjście nieudanych grup i jeden wiersz podsumowania, kod wyjścia 0 albo 1.
Pomiar na danaco-nexus: jednostkowe ok. 21 s (sekwencyjnie 133 s), przeglądarkowe ok. 54 s (sekwencyjnie ok. 640 s). Nowy plik
przeglądarkowy działa w jednym procesie, dopóki nie dostanie wpisu w `PROCESY_PRZEGLADARKI` i kolejki w pętli scenariuszy.
Testy nie mogą zależeć od kolejności ani od stanu zostawionego przez inną klasę albo scenariusz; serwery próbne zamykają się
od razu (`serve_forever(poll_interval=0.02)`), zamiast czekać domyślne 0,5 s przy każdym zamknięciu.

## Wymagania środowiska
Zestaw ma przechodzić na zwykłej maszynie programisty i w kontenerze bez serwera Danaco: nie potrzebuje kont ani plików serwera. Poza biblioteką
standardową Pythona wymaga tego, co w tabeli; test, któremu czegoś brakuje, kończy się pominięciem z powodem (`skipTest`), chyba że zaznaczono inaczej.

| Co | Które testy | Gdy brakuje |
|---|---|---|
| Python 3.13 jako `/usr/bin/python3` | wszystkie (tylko biblioteka standardowa) | nic nie działa |
| Konta `danaco-official`, `danaco-diagnostic-agent`, `danaco-agent` | ustawienia próbne asystenta, uprawnienia, dostępy, pliki, terminal | nie są potrzebne: `PrzypadekZKatalogiem` podstawia `pwd.getpwnam` i `grp.getgrnam` (`pomoce/konta_systemowe.py`) z UID i GID bieżącego procesu; konto istniejące w systemie zostaje prawdziwe, a katalogi domowe atrapy leżą w osobnym katalogu tymczasowym, nie w katalogu testu |
| Root albo konto zwykłe | testy odmów praw, wyścigów z dowiązaniami, zmiany tożsamości procesu | jako root dochodzi `test_wireguard` w przestrzeni sieci i jeden test w `test_katalog_terminala`, a pomijany jest drugi, który wymaga konta zwykłego; `test_wyscigi_dowiazan` i `test_kopiowanie` zakładają konto zwykłe i prawdziwe montowania maszyny, więc jako root dopóty zgłaszają błędy, dopóki nie zostaną dostosowane — pełny zestaw uruchamiaj z konta zwykłego |
| `rsync` | `test_instalator_uklad`, `test_instalator_serwer_naprawczy` (instalator kopiuje nim program) | pominięte |
| `ssh-keygen` | `test_dostep`, `test_dostep_klucz` (prawdziwy program obok atrapy), `test_dostepy.TestKluczy` | pominięte (w `test_dostepy` błąd środowiska, dopóki testy klucza nie dostaną tego samego warunku) |
| `git` | repozytorium konfiguracji: `test_git_repozytorium`, `test_repozytorium_konfiguracji`, `test_config_zapis` (prawdziwe repozytorium w katalogu testu), `architektura/test_readme_katalogow` | testy repozytorium kończą się błędem; test README pomija się |
| `caddy`, `visudo`, `ruff` | prawdziwa walidacja plików w `test_caddy_walidacja`, jeden test w `test_eksplorator`, `architektura/test_ruff` | pominięte |
| `unshare` i przestrzeń nazw montowań bez roota | `test_ochrona_aliasow`, `test_wyscigi_dowiazan` (prawdziwe montowanie wiązane) | pominięte |
| Pakiet `python3-cryptography` | `test_logowanie`, `test_powiadomienia_push`, `test_search_console`, `test_strony_sondy`, `test_danaco_too` importują go wprost; w `test_witryny_caddy` pomijane są dwa testy | pliki wprost zależne nie wczytują się (błąd); pozostałe pominięte |
| Biblioteka `jsonschema` | jeden test zgodności schematu w `test_config_hooks` | pominięty |
| Node 22 (`node --test` przyjmuje wzorce plików, nie katalogi) | `test_modele_js`, `test_service_worker`, kontrola składni skryptu w `test_strona` i inne testy wołające `node`, testy przeglądarkowe | pominięte |
| Playwright z Chromium (`PLAYWRIGHT_BROWSERS_PATH`), `axe-core` | testy `*_przegladarka.py` (wolne; uruchamiane tylko z `DANACO_TESTY_PRZEGLADARKA=1`) | pominięte |
| Montowania i ACL maszyny | `test_kopiowanie` (czyta `mountinfo`), `test_uprawnienia`, `test_uprawnienia_bezpieczenstwo` (ACL w katalogu tymczasowym) | ACL: pominięte; montowania: błąd, gdy maszyna ma inny układ niż serwer Danaco |
| Fragmenty serwera Danaco | `test_maszyny` (gniazdo brokera stref), `test_config_code_cli_katalog` (repozytorium `danaco-config`), `test_hooki_adapter_zewnetrzny` (program reguł hooków; korzeń `DANACO_HOOK_RULES_CONFIG_ROOT`) | pominięte |

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |
| `pomoce/` | podstawa przypadków z katalogiem tymczasowym, łatki środowiska i atrapa kont systemowych (opis w `pomoce/README.md`) | administrator | tak |
| `jednostkowe/` | testy jednostkowe w układzie pakietu: podkatalog na warstwę albo domenę (`rdzen/`, `ustawienia/`, `wspolne/`, `interfejs/`, `http/`, `domeny/`) — opis w `jednostkowe/README.md` | administrator | tak |
| `kontraktowe/` | testy kontraktu zewnętrznego: pola ustawień, jednostki systemd i podpolecenia narzędzi porównane z plikami zamrożonymi w `kontrakt/` — opis w `kontraktowe/README.md` | administrator | tak |
| `architektura/` | testy reguł architektury: kierunek importów, cykle, rozmiary modułów, słownictwo, szerokie wyjątki, zapis atomowy, README katalogów, aliasy i lint — opis w `architektura/README.md` | administrator | tak |
| `integracyjne/` | miejsce na testy łączące kilka elementów albo potrzebujące czegoś z zewnątrz (opis w `integracyjne/README.md`) | administrator | tak |
| `podstawa.py` | alias zgodności do `pomoce/podstawa.py` (dawny adres wspólnych pomocy: ustawienia próbne, fałszywy `/proc`, fałszywy zegar, moduł hasła z katalogu testu, `PrzypadekZKatalogiem` z atrapą kont); do czasu relokacji testów w późniejszej fali | administrator | tak |
| `mock_stalwart.py` | mock API Stalwarta (JMAP w pamięci) dla testów poczty bez prawdziwego serwera | administrator | tak |
| `stan_probny.py` | stan zbiorczy w kształcie kontraktu (z przypadkami brzegowymi) dla testów strony, bez zbierania z systemu | administrator | tak |
| `pomoce_zarzadzania.py` | rozpakowanie poleceń poza sandboxem i podstawa testów obszarów zarządzania z mockiem systemu | administrator | tak |
| `rownolegle.py` | równoległe uruchamianie testów (klasy jednostkowe w osobnych procesach, pliki przeglądarkowe w kilku procesach ze wspólną kolejką scenariuszy); używa go `danaco-diagnostic-wydanie` | administrator | tak |
| `pomoce_config.py` | pomoce testów zakładki Danaco Config: próbne repozytorium `danaco-config` w git, próbny magazyn Code CLI, mock `danaco-code-cli` (zloz, wroc, przypnij, sprawdz), wykonawca poleceń bez `systemd-run`, rekord uruchomienia według konfiguracji złożonej | administrator | tak |
| `test_config_*.py` | zakładka Danaco Config: rozpoznanie uruchomień, zdarzenia konektora i przegląd `/proc`, dziennik uruchomień, rejestr, zgodność piętnastu elementów, przeszukanie kodu, katalog opcji i zmiany pól, zapis z gitem (podgląd, zapis, cofnięcie próby, publikacja, cofnięcie zmiany, historia, drugi serwer), wersje Code CLI, raport i alarmy, trasy API, ustawienia | administrator | tak |
| `test_*.py` | testy modułów pakietu `danaco_diagnostic` (jeden plik na moduł albo obszar) | administrator | tak |
| `odwiedziny_pomoc.py`, `mmdb_probny.py` | pomoce testów odwiedzin: wpisy dziennika Caddy, katalogi, baza lokalizacji próbna (zapis MMDB) | administrator | tak |
| `test_akcje_maszyn.py`, `test_wyniki_maszyn.py`, `test_serwer_maszyny.py`, `test_kontenery_maszyny_przegladarka.py` | maszyny wirtualne: uruchomienie w strefie (opis, start w tle, jeden na strefę, wpisy dziennika, ostrzeżenia przy zatrzymaniu), pobranie wyników (archiwum, jednorazowy link, sprzątanie, odmowy dla cudzej maszyny i złych ścieżek), trasy API wyników oraz scenariusze Chromium kontenerów (grupy projektów, usunięcie z wpisaniem nazwy, woluminy z eksploratorem) i maszyn (start, okno wyników przed zatrzymaniem) — `przegladarka/kontenery-maszyny.cjs`; przypadki usunięcia kontenera i montowań są w `test_kontenery_akcje.py`, pola strefy, start i pobranie w `test_maszyny.py` | administrator | tak |
| `test_ochrona_aliasow.py` | ochrona katalogów i kosza po obiekcie: aliasy (drugi punkt montowania, dowiązania, prawdziwe montowanie wiązane w przestrzeni `unshare -Urm`), brak wyścigu między sprawdzeniem a operacją | administrator | tak |
| `test_serwer_naprawczy.py` | serwer naprawczy: pliki startowe wszystkich serwerów (jeden `serwer_akcji`, moduł hasła tylko na nim, pełna lista sąsiadów zgodna z danaco-nexus), dostępność napraw z plikiem startowym danaco-server, naprawa własnego serwera lokalnie i innego serwera poleceniem podpisanym (dwie usługi na localhost), opcja `--serwer-akcji` instalatora w trybie próbnym | administrator | tak |
| `test_instalator_uklad.py` | układ danaco-services w instalatorze (tryb próbny `--korzen`; wymaga programu `rsync`, bez niego pominięty): dziennik akcji w katalogu dzienników, przeniesienie dawnego układu z danymi i dziennikiem (ponawialne, odwracalne tą samą opcją `--wyjscie`, bez nadpisywania, z istniejącym szkieletem nowego katalogu), odinstalowanie, pliki startowe serwerów | administrator | tak |
| `test_orders.py` | Centrum zleceń: odczyt agentów, zleceń i spraw na atrapie katalogów stanu, przebieg z redakcją sekretów, wywołania programu agentów (`background_agents`) przez systemd-run (atrapa), nadzór i alarmy, akcje (w tym równoległe zatrzymanie) oraz zgodność komponentu | administrator | tak |
| `test_konto_probne.py` | konto próbne panelu (decyzja 28): rola „dowody” — odmowa na usłudze z gniazdem Caddy albo adresem publicznym, 24 h bez przedłużania, tylko adres wydania, bez zapisu przy restarcie, trasy dozwolone i 403 dla plików, akcji, terminala, asystenta i zarządzania, klucz poza dziennikiem | administrator | tak |
| `test_releases.py` | wydania z panelu: stan, kontrola, podgląd, zrzuty, postęp, uruchamianie przez systemd-run (atrapa), opakowanie zadania, akcje oraz polecenia `prepare`, `install-version`, `memory-check`, `push` narzędzia wydań | administrator | tak |
| `test_costs.py` | koszty i limity: cennik, deduplikacja po `message.id`, agregacja przyrostowa, pamięć, konta modelu, progi 80 % / 100 %, alarmy i formularz limitów ze schematu | administrator | tak |
| `test_wydanie_ustawienia.py` | przycinanie żywych ustawień przed cofnięciem wydania (pola nieznane starszej wersji, także zagnieżdżone) | administrator | tak |
| `test_wydanie_walidator.py` | walidator interfejsu w narzędziu wydań: kod wyjścia, rewizja bazowa z rejestru, brak walidatora i brak wersji produkcji blokują wydanie | administrator | tak |
| `test_wydanie_zdalne.py` | narzędzie wydań na serwerze innym niż danaco-nexus: testy i staging przez SSH na serwerze testów, kopia kodu w `$TMPDIR` i jej usunięcie, zrzuty ekranu z powrotem, katalog projektu z nazwy serwera | administrator | tak |
| `test_odwiedziny_dokladnosc.py`, `test_odwiedziny_domeny.py` | dokładność odwiedzin: wizyty niepewne (zagraniczne wejścia bezpośrednie, słaby dowód, wiele odsłon bez dowodu), odsłony bez plików technicznych i żądań `fetch`, próby robotów, zachowanie historii przy zmianie wersji zbierania, kampanie Google Ads, zalogowani w aplikacji; hierarchia domen, aliasy, zakresy, ustawienia i zgodność plików startowych | administrator | tak |
| `test_agenci.py`, `test_zrodla_ruchu.py`, `test_mmdb.py`, `test_dzienniki_caddy.py`, `test_odwiedziny_*.py`, `test_search_console.py` | testy statystyk odwiedzin: parser User-Agent, źródła i kampanie reklamowe, MMDB i aktualizacja baz, dzienniki i rotacja, wizyty, roboty, rodzaje ruchu (sieci centrów danych, ruch wewnętrzny, adresy logowania, przeglądarka bez zasobów), czas z pomiaru, czyszczenie 90 dni i skracanie WAL, zapytania (poprzedni okres, witryny, teraz na stronach), API (401 bez sesji), drugi serwer, Search Console | administrator | tak |
| `test_danaco_code_cli_sessions.py`, `test_danaco_code_cli_sessions_przegladarka.py` | sesje Claude: zbieranie sesji z mocka katalogów kont, konfiguracji i procesów, odrzucanie znaczników szablonu, opis i przebieg stronami, rodzaj procesu, usuwanie do kosza i kończenie (także przez API akcji i odczytów, prawdziwy proces próbny) oraz scenariusze Chromium | administrator | tak |
| `test_katalog_terminala.py`, `test_sciezki_przegladarka.py` | katalog startowy terminala (istnienie, rodzaj, kosz po obiekcie, dostęp konta, łańcuch `danaco-diagnostic pliki`) i scenariusze Chromium elementu ścieżki, parametrów adresu, terminala w katalogu i operacji na wielu zaznaczonych (`przegladarka/sciezki.cjs`) | administrator | tak |
| `test_uslugi_dzienniki_przegladarka.py` | scenariusze Chromium usług niewczytanych (osobna grupa, akcje przez okno potwierdzenia, oba serwery), dziennika usługi w karcie (odczyt z filtrem jednostki, przedział, stany pusty i błędu), przejść usługa ↔ zadanie i filtra `?jednostka=` w Dziennikach, 400 i 1366 px, axe-core (`przegladarka/uslugi-dzienniki.cjs`) | administrator | tak |
| `test_procesy_lista.py`, `test_zdrowie_dyskow.py`, `test_usuniecie_katalogu.py`, `test_procesy_dyski_przegladarka.py` | pełna lista procesów na żądanie (wybór, szukanie, limit, wątki jądra, walidacja, zasłanianie sekretów także krótkich i szukanie fragmentu sekretu, zakończenie procesu z listy prawdziwym procesem), `/proc/mdstat` i odczyt dysków (oceny, zapamiętanie, brak `smartctl`, alarmy macierzy i dysków), usunięcie zmierzonego katalogu do kosza (potwierdzenie nazwą, odmowy, dziennik) oraz scenariusze Chromium tej paczki (`przegladarka/procesy-dyski.cjs`) | administrator | tak |
| `test_caddy_walidacja.py`, `test_strony_na_zadanie.py`, `test_witryny_linki_przegladarka.py` | opis błędów `caddy validate` (komunikaty próbne i, gdy jest program `caddy`, prawdziwe wyniki walidacji plików próbnych), „Sprawdź teraz” celu strony z mockiem sondy oraz scenariusze Chromium przejść Witryn Caddy, sprawdzenia ustawień, „Sprawdź teraz” i karty wizyty (`przegladarka/witryny-linki.cjs`) | administrator | tak |
| `test_zapora_blokada.py`, `test_fail2ban.py`, `test_porty_dockera.py`, `test_konta_bezpieczenstwo.py`, `test_dostep_klucz.py`, `test_szablon_funkcje.py`, `test_bezpieczenstwo_przegladarka.py` | paczka bezpieczeństwa: blokada adresu w zaporze z mockiem ufw (pozycje IPv4 i IPv6) i bezpiecznikami (adres właściciela, serwery Danaco także z nazw domenowych i aliasów SSH, sieć prywatna, pętla zwrotna, wstrzymanie przy nierozwiązanej nazwie), odczyt i zdjęcie blokady Fail2ban, porty Dockera z gniazda próbnego, usunięcie konta (kosz, konta krytyczne z ostrzeżeniem, procesy) i ustawienie hasła (hasło poza dziennikiem, odpowiedzią, `repr` i argumentami polecenia), dodanie klucza SSH z `ssh-keygen` (mock i prawdziwy program), unikalność funkcji szablonu strony oraz scenariusze Chromium w `przegladarka/bezpieczenstwo.cjs` | administrator | tak |
| `test_historia_napraw.py`, `test_nazwy_akcji.py`, `test_historia_napraw_przegladarka.py` | historia napraw: wybór napraw, łączenie serii kosza (dawne wpisy po jednym elemencie i paczki), filtry, jeden wpis dziennika na paczkę kosza; każda akcja zapisywana przez usługę ma nazwę w `NAZWY_AKCJI` strony; scenariusze Chromium historii napraw (`przegladarka/historia-napraw.cjs`) | administrator | tak |
| `test_alarmy_dzialania.py`, `test_alarmy_dzialania_przegladarka.py` | wyciszanie alarmów (czas końca i limit doby, plik, akcje z oknem potwierdzenia i dziennikiem, dwa serwery ze wspólnym stanem zbiorczym, powiadomienia pomijają wyciszone), historia minionych alarmów oraz scenariusze Chromium (`przegladarka/alarmy-dzialania.cjs`) | administrator | tak |
| `zrzuty_ekranu.py`, `test_zrzuty_ekranu.py`, `test_zrzuty_ekranu_przegladarka.py` | narzędzie zrzutów ekranu widoków i stanów (jasny, ciemny, telefon) oraz porównania piksel po pikselu (`python3 -m testy.zrzuty_ekranu zrob|porownaj|powtarzalnosc`), jego testy jednostkowe (PNG, próg, tolerancja, rozmiary, katalogi) i test powtarzalności w Chromium | administrator | tak |
| `dane_config.py`, `test_dane_config.py` | dane widoków Danaco Config i repozytorium konfiguracji liczone prawdziwym kodem zaplecza na próbnych repozytoriach git (z normalizacją sum i skrótów), używane przez stub przeglądarkowy i zrzuty; testy ich spójności | administrator | tak |
| `modele_js/*.test.mjs`, `test_modele_js.py` | testy jednostkowe modułów bez DOM (`config-model`, `konfiguracja-model`, `roznice-model`) i pamięci odczytów `config-dane` z podmienionymi zależnościami przeglądarkowymi (brak pętli żądań po błędzie katalogu, ostatnie żądanie historii wygrywa) uruchamiane w Node 22 (`node --test`; od Node 21 argumentem są wzorce plików, nie katalog) i ich wrapper w unittest | administrator | tak |
| `test_danaco_config_przegladarka.py`, `test_repozytorium_konfiguracji_przegladarka.py`, `przegladarka/{danaco-config,repozytorium-konfiguracji,pomoce-config,stub-config}.cjs` | scenariusze Chromium zakładek Danaco Config i widoku repozytorium konfiguracji (axe-core przy 1366 i 400 px, telefon, stany) oraz stub API ich danych | administrator | tak |
| `test_config_code_cli_katalog.py` | katalog pozycji Code CLI (`opcje/code-cli.json`; dawny plik zapasowy sprzed zmiany nazw nie jest czytany), pola nowego i dawnego układu, zasady serwera, źródło pól wyliczanych: opisy pól `code-cli:<id>`, tytuły grup, wartości bieżące i startowe, zmiany pozycji na obrazie dziewięciu plików miejsca, poziom polityki (przenoszenie między plikami, brak pozycji w obu), blokady, wartości zakazane, odporność na zbyt głęboki JSON; na serwerze z katalogiem także przejście przez wszystkie 1178 pozycji | administrator | tak |
| `test_config_code_cli_zapis.py` | miejsca w nowym układzie (dziewięć plików JSON): rejestr, znacznik wersji, podgląd („było → będzie”, ryzyko), zapis kilku plików jednym zatwierdzeniem, wycofanie przy błędzie, odmowa zapisu przez dowiązania, trasy HTTP i okno akcji, dane próbne dla przeglądarki | administrator | tak |
| `test_config_code_cli_cofniecie.py` | cofnięcie zmiany, która utworzyła plik miejsca w nowym układzie (pierwszy zapis `polityka.json`): historia pokazuje utworzone pliki, okno zapowiada usunięcie, plik znika nowym zatwierdzeniem z zachowaniem `izolacja.ukryj_polityke_anthropic`, nieudana próba przywraca plik, odmowy (`profile.json`, późniejsza zmiana, ręczne zmiany, dowiązanie), nakładka z plikiem usuniętym | administrator | tak |
| `test_config_code_cli_zgodnosc.py` | zgodność i raport miejsc w nowym układzie: pola wyliczane z plików, polityka własna z izolacji albo `polityka.json`, instrukcja (zastąp, dopisz, hook, pusta), źródła ustawień, `--strict-mcp-config`, zmienne usuwane, nakładka na aplikację, wiersz raportu obu układów | administrator | tak |
| `test_config_code_cli_przegladarka.py`, `przegladarka/config-code-cli.cjs` | scenariusze Chromium sekcji „Code CLI” na stronie miejsca: grupy z polskimi tytułami, wyszukiwarka, filtr, kontrolki, blokady, wartość startowa, podgląd (ryzyko, „było → będzie”) i zapis zmian `code-cli:<id>`, telefon, axe-core | administrator | tak |
| `test_terminal.py`, `test_terminal_api.py`, `test_terminal_przegladarka.py` | terminal: prawdziwe PTY z powłoką próbną (wejście, wyjście, rozmiar, wznawianie, limity, wylogowanie, bezczynność, rozłączenie, sprzątanie procesów), trasy API i scenariusze Chromium | administrator | tak |
| `test_wstrzymanie_pakietow.py`, `test_kosz_kopie_aktualizacje_przegladarka.py` | wstrzymanie pakietów (walidacja, opis, wykonanie z kontrolą stanu, blokada apt) oraz scenariusze Chromium opróżniania kosza, starszych sesji i dziennika kopii, wstrzymania pakietów i historii instalacji (`przegladarka/kosz-kopie-aktualizacje.cjs`; odczyty z prawdziwego kodu w pliku `kopie-aktualizacje.json`) | administrator | tak |
| `test_pliki.py` | zapis atomowy plików stanu: losowy plik tymczasowy bez podążania za dowiązaniem, `fsync` pliku przed podmianą nazwy i katalogu po niej (także katalog otwarty jako `O_PATH`), brak pliku tymczasowego po nieudanym zapisie | administrator | tak |
| `test_config_nakladka.py` | nakładka kandydata konfiguracji: dowiązania w katalogu miejsca nie przenoszą zapisu poza kopię | administrator | tak |
| `test_config_hooks.py` | edytor reguł hooków: schemat, walidacja panelu, cele nieblokowalne, różnice i podgląd, próby na atrapie programu reguł, adapter CLI, hasło dla straży krytycznych (prawdziwy pomocnik hasła), wyłącznik awaryjny, wznowienie i autowyłączenie | administrator | tak |
| `test_hooki_adapter_zewnetrzny.py` | test kontraktowy edytora hooków z prawdziwym programem reguł `hook_rules.py` z `danaco-config` (korzeń: `DANACO_HOOK_RULES_CONFIG_ROOT`, domyślnie `/danaco-server/danaco-config`; bez tego programu pominięty): `validate`, `build_hooks`, `trial`, błąd programu, zgodność kopii schematu | administrator | tak |
| `test_config_zasoby.py` | edytory konfiguracji spoza katalogu miejsca: dozwolone ścieżki, treść z okna, podstawa instrukcji, wykaz README, pola miejsca, polecenia hooków i kopia próbna z dowiązaniami (czyste funkcje; testy z potokiem zapisu dopisze weryfikator w etapie C) | administrator | tak |
| `test_wyscigi_dowiazan.py` | wyścigi z dowiązaniami (człon ścieżki podmieniony między sprawdzeniem a operacją): operacje eksploratora i kosza, opróżnianie kosza, usunięcie zmierzonego katalogu do kosza, katalog domowy usuwanego konta, dopisanie klucza SSH; wspólne funkcje względem deskryptora katalogu | administrator | tak |
| `repozytorium_probne.py` | pomoc testów repozytorium konfiguracji: prawdziwy git w katalogu testu z katalogiem narzędzi (wykaz wdrożenia, skrypty wdrożenia i testów) i wykonanie operacji `konfig-*` | administrator | tak |
| `test_git_repozytorium.py`, `test_kontrola_skladni.py`, `test_repozytorium_konfiguracji.py`, `test_konfiguracja_api.py` | podgląd i edycja repozytorium konfiguracji: git na prawdziwym repozytorium (historia ze zmianą nazwy i scaleniem poddrzewa, różnice, zatwierdzenie jednego pliku, cofnięcie i konflikt, haki i monitor z konfiguracji repozytorium nieuruchamiane, wzorce w ścieżkach dosłowne, blokada), kontrola składni, operacje `konfig-*` (zapis z kontrolą wersji, ryzyka i potwierdzenia, testy i wdrożenie z narzędziami próbnymi, przywrócenie treści, wyścig z podmianą katalogu na dowiązanie), trasy `/api/konfiguracja/*` (sesja, pola, dziennik akcji, czasy), łańcuch `danaco-diagnostic pliki konfig-… -` i ustawienia `konfiguracja_git` | administrator | tak |
| `dane/` | dane próbne (szablon strony używany w testach usługi) — opis w `dane/README.md` | administrator | tak |
| `pomiar/` | scenariusze skryptu pomiaru czasu na stronie w przeglądarce (Playwright) — opis w `pomiar/README.md` | administrator | tak |
| `test_aktualizacja_przegladarka.py` | samoczynna aktualizacja strony i propozycja powiadomień w Chromium (scenariusze `przegladarka/aktualizacja.cjs`, wolny, tylko z `DANACO_TESTY_PRZEGLADARKA=1`) | administrator | tak |
| `przegladarka/` | scenariusze testu strony w przeglądarce (Playwright), w tym makieta „sprawdź dostęp” `dostep-probny.json` — opis w `przegladarka/README.md` | administrator | tak |
| `e2e/` | test od początku do końca na prawdziwych serwerach (staging) — opis w `e2e/README.md` | administrator | tak |
| `modele_js/` | pliki `*.test.mjs` modeli widoków bez DOM, uruchamiane przez `test_modele_js.py` | administrator | tak |
| `test_akcje.py` | testy: akcje | administrator | tak |
| `test_akcje_zadan.py` | testy: akcje zadan | administrator | tak |
| `test_aktualizacje.py` | testy: aktualizacje | administrator | tak |
| `test_alarmy.py` | testy: alarmy | administrator | tak |
| `test_alarmy_zadan.py` | Cały tor: polecenia systemctl → stan zadań → alarmy; po udanym przebiegu alarm znika sam. | administrator | tak |
| `test_archiwum_zip.py` | testy: archiwum zip | administrator | tak |
| `test_asystent.py` | testy: asystent | administrator | tak |
| `test_asystent_api.py` | Trasy API asystenta: sesja i źródło żądania, strumień zdarzeń, limity rozmiaru, zatrzymanie oraz mowa. | administrator | tak |
| `test_asystent_polecenia.py` | Rozpoznawanie poleceń asystenta: odczyt czy zmiana, serwer docelowy i opisy kroków. | administrator | tak |
| `test_asystent_przegladarka.py` | Asystent AI w prawdziwej przeglądarce: panel, znaczek, strumień odpowiedzi, mowa (mikrofon i synteza z mockami), 400 px i axe-core. | administrator | tak |
| `test_asystent_ustawienia.py` | Ustawienia asystenta: zapis, odczyt, walidacja i uszkodzony plik, lista i usuwanie rozmów z sesją Code CLI i załącznikami, instrukcja z historią wersji. | administrator | tak |
| `test_asystent_ustawienia_api.py` | Trasy API okna „Ustawienia asystenta”: sesja i źródło żądania, odmowy, zapis ustawień, rozmowy, instrukcja i wpisy w dzienniku akcji. | administrator | tak |
| `test_asystent_zalaczniki.py` | Załączniki rozmowy z asystentem: nazwy, typy i rozmiary, zapis, limity, prawa plików i podanie ścieżek w pytaniu. | administrator | tak |
| `test_caddy_odczyt.py` | testy: caddy odczyt | administrator | tak |
| `test_cloudflare_poczta.py` | testy: cloudflare poczta | administrator | tak |
| `test_config_api.py` | Trasy API zakładki Danaco Config: sesja, odczyty (raport, katalog, miejsce, historia, zmiana, wersje), podgląd zmiany i akcje przez okno potwierdzenia. | administrator | tak |
| `test_config_katalog_zmiany.py` | Katalog opcji i opis pól miejsca oraz nakładanie zmian: wybór z list, granice, pola nieedytowalne, zapis plików w układzie repozytorium. | administrator | tak |
| `test_config_kod.py` | Przeszukiwanie kodu projektów: wywołania CLI, SDK i API, treść zaszyta w kodzie, pomijanie katalogów, wyjątki i naruszenia. | administrator | tak |
| `test_config_przechwytywanie.py` | Dziennik uruchomień Claude i przechwytywanie: rozbiór zdarzeń konektora jądra, odczyt procesu z /proc, tryby pracy, deduplikacja, retencja. | administrator | tak |
| `test_config_raport.py` | Raport miejsc serwera: wiersze rejestru i uruchomień spoza rejestru, zgodność, naruszenia, sekcja stanu, alarmy i łączenie raportów serwerów. | administrator | tak |
| `test_config_rejestr.py` | Rejestr miejsc jako dane: pliki miejsc, sekcje treści, konfiguracja złożona z kontrolą skrótów, wyjątki, stan automatu i aktualność złożenia. | administrator | tak |
| `test_config_rozpoznanie.py` | Rozpoznanie uruchomienia Claude z danych procesu: rodzaj binarki i wersja, flagi (także puste wartości), miejsce z rejestru, kategoria, sekrety w środowisku. | administrator | tak |
| `test_config_ustawienia.py` | Ustawienia zakładki Danaco Config (`danaco_config`): wartości domyślne, ścieżki pochodne i odrzucanie niepoprawnych pól. | administrator | tak |
| `test_config_wersje.py` | Wersje Code CLI w zakładce Danaco Config: dane aktualizacji ze stanu automatu, naruszenia do alarmów i akcje „Wróć do poprzedniej” oraz ręczne przypięcie. | administrator | tak |
| `test_config_zapis.py` | Zapis konfiguracji miejsca z panelu: propozycja i podgląd, zapis w git ze złożeniem i próbą, publikacja, cofnięcie, historia i wdrożenie na drugim serwerze. | administrator | tak |
| `test_config_zgodnosc.py` | Porównanie uruchomienia z konfiguracją miejsca: piętnaście elementów profilu, binarka, wyjątki i status uruchomienia. | administrator | tak |
| `test_dns_publiczny.py` | Serwer DNS na UDP (i TCP) w pętli zwrotnej, odpowiadający według funkcji `odpowiedz(zapytanie_udp, przez_tcp)`. | administrator | tak |
| `test_dodawanie_serwerow.py` | Odpowiedzi poleceń według fragmentu wywołania; każde wywołanie trafia na listę. | administrator | tak |
| `test_dostep.py` | testy: dostep | administrator | tak |
| `test_dyski_szczegoly.py` | testy: dyski szczegoly | administrator | tak |
| `test_dziennik_systemowy.py` | testy: dziennik systemowy | administrator | tak |
| `test_eksplorator.py` | Argumenty procesu widać w `ps`, w dzienniku `sudo` (SSH) i w opisie jednostki `systemd-run`, więc treść pliku musi iść stdin. | administrator | tak |
| `test_eksplorator_nazwy.py` | Nazwy plików spoza UTF-8 i bardzo długie nazwy w operacjach eksploratora (usterki wykryte na instancji próbnej 11.10.2026). | administrator | tak |
| `test_harmonogram.py` | testy: harmonogram | administrator | tak |
| `test_historia_sciezki.py` | testy: historia sciezki | administrator | tak |
| `test_http_rejestr.py` | warstwa HTTP (`http/`): rejestr tras i deklaracje `Trasa` (tablica `TRASY` zgodna z modułami tras; każdy zapis ze strony sprawdza źródło strony albo jest na liście wyjątków), dekorator `trasa`, kody błędów scalone z tabel domen, limity, granice warstwy (brak importów domen poza trasami i kodami błędów, moduły do 300 wierszy, jedyne szerokie `except Exception` w `Obsluga`, plik zgodności `serwer.py`), `Zadanie` i strumienie odpowiedzi | administrator | tak |
| `test_instalator_serwer_naprawczy.py` | opcja `--serwer-akcji` instalatora w trybie próbnym (`--korzen`; wymaga programu `rsync`, bez niego pominięty): serwer naprawczy zadany z zewnątrz trafia tylko do nowo tworzonych ustawień | administrator | tak |
| `test_jednostki.py` | odczyt i czekanie na stan jednostek systemd (`wspolne/jednostki_systemd.py`) na atrapie wykonawcy poleceń: nazwa zależna od rodzaju jednostki i odrzucanie nazw będących opcją polecenia, rozbiór bloków właściwości, odczyt pod nazwą główną i aliasem, ponowienie po chwilowym błędzie magistrali, czekanie na stan z limitem (limit zerowy sprawdza raz, odstęp niedodatni jest odrzucany) | administrator | tak |
| `test_kody_logowania.py` | Zgadywanie kodu z e-maila rozłożone na wiele prób oraz kolejność sprawdzeń przy zmianie zapomnianego hasła. | administrator | tak |
| `test_konta_modelu.py` | Widok „Konta modelu”: maskowanie tokenów, odczyt bez tokenów, hasło do odsłonięcia i zapisu, walidacja reguł, atrapa pomocnika roota. | administrator | tak |
| `test_konta_serwera.py` | testy: konta serwera | administrator | tak |
| `test_kontenery.py` | testy: kontenery | administrator | tak |
| `test_kontrole_zewnetrzne.py` | alarmy z plików wyników kontroli zewnętrznych: brak katalogu i plików bez alarmów, błąd kontroli jako alarm krytyczny, wynik nieświeży, plik nieczytelny albo niebezpieczny, pola nieobowiązkowe, dowiązania i obce nazwy pomijane, przycinanie długiego tekstu | administrator | tak |
| `test_kopie.py` | testy: kopie | administrator | tak |
| `test_kopie_punkty_api.py` | testy: kopie punkty api | administrator | tak |
| `test_kopiowanie.py` | Katalogi są otwierane raz; podmiana ich ścieżki na dowiązanie po otwarciu nie może przekierować operacji. | administrator | tak |
| `test_kosz.py` | testy: kosz | administrator | tak |
| `test_kosz_wpisy.py` | Układ danaco-server: kosz zapisuje `/danaco-users/x`, a `/danaco-users` to montowanie wiązane `/danaco-server/danaco-users`, które bywa odmontowane (wtedy jest pustym katalogiem na dysku systemowym). | administrator | tak |
| `test_logowanie.py` | Symulowane urządzenie z kluczem dostępu (jak Windows Hello): klucz EC P-256 i licznik podpisów. | administrator | tak |
| `test_mowa_google.py` | Klient Google Cloud do mowy: głosy, synteza, rozpoznawanie, błędy usługi i ffmpeg (bez sieci: żądania i program podstawione). | administrator | tak |
| `test_oczyszczanie.py` | Sekrety w formach, których nie wyłapywały wcześniejsze wzorce; to samo maskowanie stosuje asystent (`zamaskuj`). | administrator | tak |
| `test_odczyty_zarzadzania.py` | testy: odczyty zarzadzania | administrator | tak |
| `test_odwiedziny_api.py` | testy: odwiedziny api | administrator | tak |
| `test_odwiedziny_automaty.py` | testy: odwiedziny automaty | administrator | tak |
| `test_odwiedziny_godziny.py` | Kubełki godzinowe agregatów odwiedzin w dni zmiany czasu: godzina to zegar czasu polskiego, a nie liczba godzin od północy. | administrator | tak |
| `test_odwiedziny_klasyfikacja.py` | testy: odwiedziny klasyfikacja | administrator | tak |
| `test_odwiedziny_odpornosc.py` | testy: odwiedziny odpornosc | administrator | tak |
| `test_odwiedziny_zapytania.py` | testy: odwiedziny zapytania | administrator | tak |
| `test_odwiedziny_zbieranie.py` | testy: odwiedziny zbieranie | administrator | tak |
| `test_opisy_uslug.py` | testy: opisy uslug | administrator | tak |
| `test_pakiety_na_zadanie.py` | jeden mechanizm pakietów (`GET /api/pakiet`), Danaco Config poza stroną główną, jedna kopia każdego modułu. | administrator | tak |
| `test_pamiec_procesu.py` | zwracanie nieużywanej pamięci systemowi (`pamiec_procesu`: ustawienie progu aren `malloc` i `malloc_trim`): brak biblioteki C nie psuje usługi, wywołania trafiają do podstawionej biblioteki, prawdziwa glibc przyjmuje ustawienie i oddaje pamięć po zwolnieniu dużych bloków | administrator | tak |
| `test_poczta_serwerow.py` | testy: poczta serwerow | administrator | tak |
| `test_pomiar.py` | Skrypt pomiaru czasu na stronie: zobowiązania prywatności sprawdzane na tekście skryptu, bez przeglądarki. | administrator | tak |
| `test_pomiar_przegladarka.py` | Skrypt pomiaru czasu na stronie w prawdziwej przeglądarce: scenariusze Playwright (wolne, więc tylko na życzenie). | administrator | tak |
| `test_porzadek.py` | testy: porzadek | administrator | tak |
| `test_powiadomienia_alarmow.py` | Push idzie tym samym mechanizmem co e-mail, ale niezależnie od niego: błąd jednego kanału nie wstrzymuje drugiego. | administrator | tak |
| `test_powiadomienia_push.py` | Strona odbiorcy: klucze, które przeglądarka wysyła w subskrypcji, i odszyfrowanie tego, co przyszło z usługi push. | administrator | tak |
| `test_procesy.py` | testy: procesy | administrator | tak |
| `test_punkty_kopii.py` | testy: punkty kopii | administrator | tak |
| `test_rownolegle.py` | podział testów przeglądarkowych na procesy (`procesy_przegladarki`: wolny serwer uruchamia grupy według wolnych wątków, obciążony zostaje przy minimum, nigdy więcej procesów niż grup) oraz wykaz `PROCESY_PRZEGLADARKI` (klucze wskazują istniejące pliki, każdy plik ze scenariuszami z kolejki ma wpis, grupy odpowiadają wykazowi) | administrator | tak |
| `test_sasiedzi.py` | Udaje `ssh -N` z gniazdem sterującym: zakłada plik gniazda (chyba że `tworzy_gniazdo` = False — połączenie wciąż się zestawia) i działa do terminate(); ustawienie `kod` udaje samoistne zerwanie połączenia. Zamiast prawdziwego gniazda Unix jest zwykły plik, bo ścieżka katalogu tymczasowego testu … | administrator | tak |
| `test_service_worker.py` | Skrypt service workera aplikacji (push, kliknięcie w powiadomienie, strona braku połączenia) w Node.js, bez przeglądarki. | administrator | tak |
| `test_serwer.py` | serwer HTTP usługi na atrapach monitora stron, sąsiadów i usługi: trasy GET (zdrowie, stan, strona, dziennik akcji, historia napraw), nagłówki CORS i preflight, żądania POST (logowanie, sesje, blokada po pięciu złych hasłach), ruch przez Caddy (adres klienta, trasy między serwerami, klucz dostępu), polecenia wewnętrzne podpisane, proxy, dodawanie serwera, kosz, pliki, kontrola składni, zadania i odczyty zarządzania w API, gniazdo uniksowe dla Caddy oraz pliki aplikacji i powiadomienia | administrator | tak |
| `test_serwer_poczta.py` | testy: serwer poczta | administrator | tak |
| `test_sesje.py` | testy: sesje | administrator | tak |
| `test_siec.py` | sieć serwera: interfejsy z rolami i stanami (pętla zwrotna pomijana, ale nie każdy interfejs), peery WireGuard z nazwami i brak WireGuarda, sąsiedzi z kontekstu oraz opcjonalny monitoring sieci (brak pliku nie jest błędem, plik obok strony) | administrator | tak |
| `test_skladanie_interfejsu.py` | Składanie interfejsu: zwężanie arkuszy komponentów w jednej stronie. | administrator | tak |
| `test_sprawdzenie.py` | samokontrola instalacji (`sprawdzenie`): oceny praw katalogów, dziennika akcji i klucza serwerów (właściciel, prawa, brak klucza przy sąsiedzie), korzeń dysku danych, skrypt pomiaru czytelny dla Caddy; samokontrola asystenta (konto SSH, konto programu i miejsca, programy mowy lokalnie i na sąsiedzie, ffmpeg) oraz nasłuch tylko na adresach z ustawień | administrator | tak |
| `test_strona.py` | generator strony: osadzanie stanu w szablonie (znaki niebezpieczne, polskie znaki, NaN i nieskończoność), polityka bezpieczeństwa ze skrótami skryptu i stylu oraz pakietów edytora i terminala, wersja programu w stronie, zapis pliku strony z prawami i bez plików tymczasowych, własności szablonu (brak zasobów zewnętrznych i niebezpiecznych wywołań, składnia skryptu) | administrator | tak |
| `test_strona_przegladarka.py` | Strona w prawdziwej przeglądarce: scenariusze Playwright na serwerze próbnym API (wolne, więc tylko na życzenie). | administrator | tak |
| `test_strony.py` | Zaprogramowane odpowiedzi sondy: host → kolejne wyniki (ostatni powtarzany); host bez wpisu odpowiada poprawnie. | administrator | tak |
| `test_strony_cele.py` | testy: strony cele | administrator | tak |
| `test_strony_historia.py` | testy: strony historia | administrator | tak |
| `test_strony_sondy.py` | testy: strony sondy | administrator | tak |
| `test_system.py` | stan systemu z fałszywego `/proc`: pamięć i swap, procesor z różnicy liczników, dyski (deduplikacja, filtr, katalog główny serwera zamiast aliasu), błąd jednego źródła nie psuje pozostałych, czas rozruchu | administrator | tak |
| `test_trend_i_stanu.py` | trend zapisywany co minutę z limitem punktów (zapis i odczyt po restarcie, pomijanie niepełnego stanu, stare punkty, uszkodzony plik) oraz stan zbiorczy z sąsiadami (świeży, nieaktualny z powodem, jeszcze nieodpytany, serwer naprawczy pierwszy) | administrator | tak |
| `test_uprawnienia.py` | testy: uprawnienia | administrator | tak |
| `test_uprawnienia_api.py` | testy: uprawnienia api | administrator | tak |
| `test_uprawnienia_bezpieczenstwo.py` | testy: uprawnienia bezpieczenstwo | administrator | tak |
| `test_uprawnienia_uslugi.py` | uprawnienie do zmiany właściciela pliku (`rdzen/uprawnienia_uslugi.py`): root zawsze, konto usługi z `CAP_CHOWN` w zbiorze efektywnym tak, bez niego nie, nieczytelny status to brak uprawnienia, odczyt `/proc/self/status` bez argumentu (podstawiony) | administrator | tak |
| `test_usluga.py` | Dwie usługi na localhost jako danaco-nexus i danaco-server: odpytywanie stanu i polecenia podpisane po HTTP. | administrator | tak |
| `test_usluga_probna.py` | Usługa próbna testu e2e: asystent ma uruchamiać testowany kod, a nie program zainstalowany na produkcji. | administrator | tak |
| `test_uslugi.py` | Usługi z plikiem włączonym lub wyłączonym, których `list-units --all` nie zwraca, bo systemd ich nie trzyma w pamięci. | administrator | tak |
| `test_ustawienia.py` | ustawienia (`danaco_diagnostic.ustawienia`): wartości domyślne i odrzucanie błędnych, sąsiedzi i adresy, strony, poczta, serwery mowy i ffmpeg, pola wycofane przyjmowane bez znaczenia, reeksporty pakietu, katalogi liczone przy wczytaniu, liczby całkowite bez cichego obcinania ułamków, autor zatwierdzeń i zgodność plików startowych z `diagnostic-config/` | administrator | tak |
| `test_uwierzytelnianie.py` | testy: uwierzytelnianie | administrator | tak |
| `test_wireguard.py` | parser odpowiedzi netlink WireGuard (port i peery, klucze prywatne pomijane, peer rozbity na wiele wiadomości, urządzenie bez peerów, brak uprawnień jądra, urwane wiadomości) oraz — tylko jako root — odczyt prawdziwego interfejsu w osobnej przestrzeni sieci | administrator | tak |
| `test_witryny_caddy.py` | Mock systemd i `caddy validate` dla przeładowania i sprawdzenia ustawień Caddy. | administrator | tak |
| `test_wlasciwosci.py` | Wpis katalogu, który wygląda, jakby leżał na innym urządzeniu. | administrator | tak |
| `test_wlasciwosci_api.py` | testy: wlasciwosci api | administrator | tak |
| `test_zadania.py` | testy: zadania | administrator | tak |
| `test_zadania_szczegoly.py` | testy: zadania szczegoly | administrator | tak |
| `test_zakonczenie_grup.py` | Prawdziwe procesy `sleep` z python -c, a ocena (drzewo, cgroup, wiek) z podrobionego /proc o tych samych numerach i czasach startu. | administrator | tak |
| `test_zapora.py` | testy: zapora | administrator | tak |
| `test_zarzadzanie_poczta.py` | testy: zarzadzanie poczta | administrator | tak |
| `test_zarzadzanie_uslugami.py` | testy: zarzadzanie uslugami | administrator | tak |

## Sprzątanie
Testy piszą wyłącznie do katalogów tymczasowych (`tempfile`), usuwanych po zakończeniu testu; procesy próbne są
kończone w sprzątaniu testu.
