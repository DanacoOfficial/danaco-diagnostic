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
Testy plików (`test_kopiowanie`, `test_wyscigi_dowiazan`) przechodzą jako root i jako zwykłe konto, w `/tmp` i w innym `$TMPDIR` na zwykłym dysku: katalog testu
wyścigów zawiera jawnie utworzonego przodka z zapisem dla innych kont (0777 bez sticky), więc wynik nie zależy od uprawnień katalogu tymczasowego. Gdy katalog
tymczasowy leży na tmpfs albo w nakładce (program nie tworzy tam katalogu roboczego kopii), testy kopiowania są pomijane z opisem przyczyny.
Testy są odkrywane po pakietach (`jednostkowe/**`, `kontraktowe/`, `architektura/`, płaskie `test_*.py`), a pliki przeglądarkowe w całym drzewie `testy/`; `--pakiet testy.jednostkowe.domeny.pliki` (albo `--pakiet testy.test_akcje`) ogranicza przebieg do jednego pakietu lub modułu. Wykaz plików niżej jest generowany z pierwszego zdania docstringu każdego modułu: `python3 -m testy.rownolegle --wykaz-readme` sprawdza go, a z `--zapisz` poprawia (pilnuje tego `test_readme_testow`). Moduły Node testów przeglądarkowych: `cd app/testy && npm ci` (szczegóły w `przegladarka/README.md`).

## Wymagania środowiska
Zestaw ma przechodzić na zwykłej maszynie programisty i w kontenerze bez serwera Danaco: nie potrzebuje kont ani plików serwera. Poza biblioteką
standardową Pythona wymaga tego, co w tabeli; test, któremu czegoś brakuje, kończy się pominięciem z powodem (`skipTest`), chyba że zaznaczono inaczej.

| Co | Które testy | Gdy brakuje |
|---|---|---|
| Python 3.13 jako `/usr/bin/python3` | wszystkie (tylko biblioteka standardowa) | nic nie działa |
| Konta `danaco-official`, `danaco-diagnostic-agent`, `danaco-agent` | ustawienia próbne asystenta, uprawnienia, dostępy, pliki, terminal | nie są potrzebne: `PrzypadekZKatalogiem` podstawia `pwd.getpwnam` i `grp.getgrnam` (`pomoce/konta_systemowe.py`) z UID i GID bieżącego procesu; konto istniejące w systemie zostaje prawdziwe, a katalogi domowe atrapy leżą w osobnym katalogu tymczasowym, nie w katalogu testu |
| Root albo konto zwykłe | testy odmów praw, wyścigów z dowiązaniami, zmiany tożsamości procesu | jako root dochodzi `test_wireguard` w przestrzeni sieci i jeden test w `test_katalog_terminala`, a pomijany jest drugi, który wymaga konta zwykłego; łatka „usługa działa jako root” (drogi SSH przez `setpriv`) nie jest globalna: test, który jej potrzebuje, woła `self.enterContext(srodowisko.udawaj_root())` (`pomoce/srodowisko.py`; lista `MODULY_Z_LATKA_ROOT` modułów, które dostają ją na czas modułu, jest pusta); `test_wyscigi_dowiazan` i `test_kopiowanie` zakładają konto zwykłe i prawdziwe montowania maszyny, więc jako root dopóty zgłaszają błędy, dopóki nie zostaną dostosowane — pełny zestaw uruchamiaj z konta zwykłego |
| `rsync` | `test_instalator_uklad`, `test_instalator_serwer_naprawczy` (instalator kopiuje nim program) | pominięte |
| `ssh-keygen` | `test_dostep`, `test_dostep_klucz` (prawdziwy program obok atrapy), `test_dostepy.TestKluczy` | pominięte (w `test_dostepy` błąd środowiska, dopóki testy klucza nie dostaną tego samego warunku) |
| `git` | repozytorium konfiguracji: `test_git_repozytorium`, `test_repozytorium_konfiguracji`, `test_config_zapis` (prawdziwe repozytorium w katalogu testu), `architektura/test_readme_katalogow` | testy repozytorium kończą się błędem; test README pomija się |
| `caddy`, `visudo`, `ruff` | prawdziwa walidacja plików w `test_caddy_walidacja`, jeden test w `test_eksplorator`, `architektura/test_ruff` | pominięte |
| `unshare` i przestrzeń nazw montowań bez roota | `test_ochrona_aliasow`, `test_wyscigi_dowiazan` (prawdziwe montowanie wiązane) | pominięte |
| Pakiet `python3-cryptography` | `test_logowanie`, `test_powiadomienia_push`, `test_search_console`, `test_strony_sondy`, `test_danaco_too` importują go wprost; w `test_witryny_caddy` pomijane są dwa testy | pliki wprost zależne nie wczytują się (błąd); pozostałe pominięte |
| Biblioteka `jsonschema` | jeden test zgodności schematu w `test_config_hooks` | pominięty |
| Node 22 (`node --test` przyjmuje wzorce plików, nie katalogi) | `test_modele_js`, `test_service_worker`, kontrola składni skryptu w `test_strona` i inne testy wołające `node`, testy przeglądarkowe | pominięte |
| Playwright 1.56.1 i `axe-core` z `package.json` (`cd app/testy && npm ci`; zapas: `NODE_PATH`), Chromium w `PLAYWRIGHT_BROWSERS_PATH` | testy `*_przegladarka.py` (wolne; uruchamiane tylko z `DANACO_TESTY_PRZEGLADARKA=1`) | pominięte; bez `axe-core` pomijane są same sprawdzenia dostępności |
| Montowania i ACL maszyny | `test_kopiowanie` (czyta `mountinfo`), `test_uprawnienia`, `test_uprawnienia_bezpieczenstwo` (ACL w katalogu tymczasowym) | ACL: pominięte; montowania: błąd, gdy maszyna ma inny układ niż serwer Danaco |
| Fragmenty serwera Danaco | `test_maszyny` (gniazdo brokera stref), `test_config_code_cli_katalog` (repozytorium `danaco-config`), `test_hooki_adapter_zewnetrzny` (program reguł hooków; korzeń `DANACO_HOOK_RULES_CONFIG_ROOT`) | pominięte |

## Wykaz
<!-- Wiersze poniżej generuje `python3 -m testy.rownolegle --wykaz-readme --zapisz` z pierwszego zdania docstringu każdego modułu; opis zmienia się w docstringu, nie tutaj. -->
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | Testy programu diagnostycznego (uruchomienie: `cd app && /usr/bin/python3 -m unittest discover -s testy -t .`). | administrator | tak |
| `architektura/` | Testy architektury: warstwy, cykle, rozmiary, słownictwo, wyjątki, zapis atomowy, README katalogów, aliasy. | administrator | tak |
| `dane/` | Dane próbne dla testów: szablon strony w uproszczonej postaci, używany przez test usługi zamiast pełnego `app/szablon/index.html`, żeby sprawdzić osadzanie stanu bez renderowania całej strony. | administrator | tak |
| `dane_config.py` | Alias zgodności: moduł przeniesiony do `testy/pomoce/dane_config.py` (etap 1 migracji). | administrator | tak |
| `dokumentacja/` | Testy dokumentacji: podział README korzenia, tabele generowane z kontraktu, odsyłacze między dokumentami. | administrator | tak |
| `e2e/` | Test od początku do końca na prawdziwych serwerach Danaco (staging): sprawdza wersję programu tak, jak użyje jej właściciel. | administrator | tak |
| `integracyjne/` | Testy integracyjne: dwie usługi na localhost, prawdziwy git i PTY, przestrzenie nazw, narzędzia instalacji i wydań. | administrator | tak |
| `jednostkowe/` | Testy jednostkowe: układ katalogów odbija pakiet `danaco_diagnostic` (warstwa albo domena w nazwie katalogu). | administrator | tak |
| `kontraktowe/` | Testy kontraktu zewnętrznego: porównują kod z plikami zamrożonymi w `kontrakt/`. | administrator | tak |
| `mmdb_probny.py` | Alias zgodności: moduł przeniesiony do `testy/pomoce/mmdb_probny.py` (etap 1 migracji). | administrator | tak |
| `mock_stalwart.py` | Alias zgodności: moduł przeniesiony do `pomoce/atrapa_stalwart.py` (etap 1 migracji). | administrator | tak |
| `modele_js/` | pliki `*.test.mjs` modeli widoków bez DOM (`config-model`, `konfiguracja-model`, `roznice-model`, pamięć odczytów), uruchamiane w Node przez `test_modele_js.py` | administrator | tak |
| `odwiedziny_pomoc.py` | Alias zgodności: moduł przeniesiony do `testy/pomoce/odwiedziny.py` (etap 1 migracji). | administrator | tak |
| `package-lock.json` | dokładne wersje modułów Node z `package.json` (zapisuje `npm install`, odtwarza `npm ci`) | administrator | tak |
| `package.json` | zależności Node testów przeglądarkowych (Playwright, axe-core) w przypiętych wersjach; instalacja: `npm ci` w tym katalogu | administrator | tak |
| `podstawa.py` | Alias zgodności: moduł przeniesiony do `pomoce/podstawa.py` (etap 1 migracji). | administrator | tak |
| `pomiar/` | Scenariusze skryptu `app/pomiar/o.js` w Chromium (Playwright, Node.js) na lokalnym serwerze próbnym: wejście i koniec odsłony, czas widoczności karty (ukryta karta nie jest liczona), przewinięcie, nawigacja SPA (`pushState`, `popstate`), pomijanie stron kont, zastępowanie identyfikatorów w ścieżce przez `:id`, brak wysyłki przy GPC, Do Not Track i na hostach spoza listy, brak zapisu w przeglądarce (localStorage, sessionStorage, ciasteczka, IndexedDB, Cache API), odporność na brak odpowiedzi zbierania i na przeglądarkę bez `sendBeacon` albo `fetch`. | administrator | tak |
| `pomoce/` | Pomoce testów: podstawy przypadków, atrapy, dane próbne. | administrator | tak |
| `pomoce_config.py` | Alias zgodności: moduł przeniesiony do `testy/pomoce/konfiguracja_code_cli.py` (etap 1 migracji). | administrator | tak |
| `pomoce_zarzadzania.py` | Alias zgodności: moduł przeniesiony do `testy/pomoce/zarzadzanie.py` (etap 1 migracji). | administrator | tak |
| `przegladarka/` | Scenariusze testu strony w przeglądarce (Playwright, Node.js): sprawdzają `index.html` z osadzonym stanem otwarty z dysku i w trybie na żywo na wszystkich trasach (`#/…`), przejścia między podstronami i „wstecz” (przewinięcie, filtr, liczba wierszy), stopniowe „Pokaż więcej”, brak poziomego przewijania, wystających tabel, przyciętych komórek, ściśniętej kolumny z nazwą i nakładania w nagłówku przy 400, 820, 1366 i 1920 px przy jasnym i ciemnym ustawieniu systemu (strona ma tylko jasny wygląd) oraz przy szerokościach pośrednich 560–1460 px (stan próbny ma długie nazwy kontenerów jak na … | administrator | tak |
| `repozytorium_probne.py` | Alias zgodności: moduł przeniesiony do `pomoce/repozytorium_probne.py` (etap 1 migracji). | administrator | tak |
| `rownolegle.py` | Równoległe uruchamianie testów: każda klasa testów jednostkowych w osobnym procesie, a pliki testów przeglądarkowych w kilku procesach naraz (scenariusze dzielone przez wspólną kolejkę `przegladarka/kolejka.cjs`, każdy proces z własnym portem, katalogiem tymczasowym i serwerem próbnym). | administrator | tak |
| `stan_probny.py` | Alias zgodności: moduł przeniesiony do `pomoce/stan_probny.py` (etap 1 migracji). | administrator | tak |
| `test_agenci.py` | Bez opisu w module; klasy testów: agentow, weryfikacji robotow. | administrator | tak |
| `test_akcje.py` | Jedna reprezentacja opisu akcji (A03-08): moduły zwracają `OpisAkcji`, a odpowiedź dla okna potwierdzenia składa tylko `opis_odpowiedzi`. | administrator | tak |
| `test_akcje_maszyn.py` | Uruchomienie maszyny w strefie (akcja `uruchom-maszyne`) i ostrzeżenia o wynikach przy zatrzymaniu maszyny. | administrator | tak |
| `test_akcje_zadan.py` | Zadania zaplanowane są modułem w protokole `ModulAkcji` (A03-08): opis to `OpisAkcji`, a odpowiedź dla okna składa `Akcje` w jednym miejscu. | administrator | tak |
| `test_aktualizacja_przegladarka.py` | Samoczynna aktualizacja strony w prawdziwej przeglądarce: przeładowanie po nowym wydaniu, czynności bez przerwania, powrót na pierwszy plan, service worker i powiadomienia. | administrator | tak |
| `test_aktualizacje.py` | Bez opisu w module; klasy testów: listy poprawek, historii instalacji, wstrzymanych recznie, pierwszego widzenia, restartu i blokady …. | administrator | tak |
| `test_alarmy.py` | Bez opisu w module; klasy testów: czasu trwania, alarmow. | administrator | tak |
| `test_alarmy_dzialania.py` | Wyciszenia alarmów na czas, historia minionych alarmów i pomijanie wyciszonych alarmów w powiadomieniach. | administrator | tak |
| `test_alarmy_dzialania_przegladarka.py` | Wyciszanie alarmów, szybkie działania na karcie alarmu, historia minionych alarmów i informacje na Pulpicie w prawdziwej przeglądarce. | administrator | tak |
| `test_alarmy_zadan.py` | Cały tor: polecenia systemctl → stan zadań → alarmy; po udanym przebiegu alarm znika sam. | administrator | tak |
| `test_archiwum_zip.py` | Bez opisu w module; klasy testów: pakowania do zip. | administrator | tak |
| `test_asystent.py` | Podstawy testów asystenta (importują je `test_asystent_*`) oraz maskowanie, zapytania, propozycje napraw, tłumacz strumienia Claude Code, ustawienia, szablon strony i jedno źródło stałych. | administrator | tak |
| `test_asystent_api.py` | Trasy API asystenta: sesja i źródło żądania, strumień zdarzeń, limity rozmiaru, zatrzymanie oraz mowa. | administrator | tak |
| `test_asystent_diagnoza.py` | Diagnoza toru rozmowy, konta modelu i mowa asystenta: kolejność i odpoczynek kont, dostępność, widok stanu, rozpoznawanie i czytanie na głos (Google, jednostki lokalne, sąsiad przez SSH). | administrator | tak |
| `test_asystent_polecenia.py` | Rozpoznawanie poleceń asystenta: odczyt czy zmiana, serwer docelowy i opisy kroków. | administrator | tak |
| `test_asystent_proces.py` | Proces asystenta i jednostka systemd: polecenie miejsca Code CLI, katalog roboczy i prawa plików, instrukcja, plik stanu, konto asystenta oraz proces uruchamiany na koncie miejsca. | administrator | tak |
| `test_asystent_przegladarka.py` | Asystent AI w prawdziwej przeglądarce: panel, znaczek, strumień odpowiedzi, mowa (mikrofon i synteza z atrapami), 400 px i axe-core. | administrator | tak |
| `test_asystent_regula_glosu.py` | Bez opisu w module; klasy testów: regula glosowa. | administrator | tak |
| `test_asystent_rozmowy.py` | Rozmowy asystenta: przebieg odpowiedzi, sesja Code CLI i pamięć modelu, załączniki, zatrzymanie i limit czasu, dziennik akcji oraz historia zapisana na serwerze. | administrator | tak |
| `test_asystent_ustawienia.py` | Ustawienia asystenta: zapis, odczyt, walidacja i uszkodzony plik, lista i usuwanie rozmów z sesją Code CLI i załącznikami, instrukcja z historią wersji. | administrator | tak |
| `test_asystent_ustawienia_api.py` | Trasy API okna „Ustawienia asystenta”: sesja i źródło żądania, odmowy, zapis ustawień, rozmowy, instrukcja i wpisy w dzienniku akcji. | administrator | tak |
| `test_asystent_zalaczniki.py` | Załączniki rozmowy z asystentem: nazwy, typy i rozmiary, zapis, limity, prawa plików i podanie ścieżek w pytaniu. | administrator | tak |
| `test_bezpieczenstwo_przegladarka.py` | Zapora (blokada adresu, Fail2ban, porty Dockera), Dostęp (klucze i pliki SSH), Konta (usunięcie i hasło) oraz blokada adresu z karty wizyty w prawdziwej przeglądarce. | administrator | tak |
| `test_bledy.py` | Hierarchia wyjątków programu (`rdzen/bledy.py`): `BladAkcji` zdefiniowany raz, wyjątki domen i `BladPliku` jako jego podklasy z tym samym `kodem` i `komunikatem`, dawne miejsca importu wskazujące tę samą klasę. | administrator | tak |
| `test_caddy_odczyt.py` | Bez opisu w module; klasy testów: odczytu caddy. | administrator | tak |
| `test_caddy_walidacja.py` | Brzmienie komunikatów zmienia się między wersjami Caddy: opis sprawdzany na wyniku zainstalowanego programu. | administrator | tak |
| `test_cloudflare_poczta.py` | Bez opisu w module; klasy testów: cloudflare poczta. | administrator | tak |
| `test_config_api.py` | Trasy API zakładki Danaco Config: sesja, odczyty (raport, katalog, miejsce, historia, zmiana, wersje), podgląd zmiany i akcje przez okno potwierdzenia. | administrator | tak |
| `test_config_code_cli_cofniecie.py` | Cofnięcie zmiany, która UTWORZYŁA plik miejsca w nowym układzie (np. pierwszy zapis `polityka.json`): cofnięcie usuwa taki plik tym samym zapisem przez otwarty katalog miejsca i nowym zatwierdzeniem, a odmawia dla `profile.json`, dawnego układu i pliku zmienionego później. | administrator | tak |
| `test_config_code_cli_katalog.py` | Katalog pozycji Code CLI w Danaco Config: opisy pól `code-cli:<id>`, wartości bieżące i startowe miejsca oraz zmiany pozycji na obrazie dziewięciu plików miejsca z poziomem polityki (typy, blokady, wartości zakazane, narzędzia, hooki, usunięcie kluczy, brak katalogu). | administrator | tak |
| `test_config_code_cli_przegladarka.py` | Sekcja „Code CLI” na stronie miejsca Danaco Config w prawdziwej przeglądarce: grupy, wyszukiwarka, filtr, kontrolki według typu, blokady z powodem, wartość startowa, podgląd zmian `code-cli:<id>` drogą formularza zmiany i zapis przez okno potwierdzenia (scenariusze `przegladarka/config-code-cli.cjs`). | administrator | tak |
| `test_config_code_cli_zapis.py` | Rejestr i zapis miejsc w nowym układzie `danaco-<projekt>-config/<miejsce>/` (dziewięć plików JSON): obraz miejsca z `pliki` i `uklad`, pierwszeństwo nowego układu, zapis kilku plików jedną zmianą tą samą drogą co dotąd (podgląd, akcja, blokada, kandydat, złożenie z próbą, git), wycofanie przy błędzie, znacznik wersji obejmujący wszystkie pliki i odmowa zapisu przez dowiązania. | administrator | tak |
| `test_config_code_cli_zgodnosc.py` | Zgodność uruchomienia i raport miejsca w nowym układzie `danaco-<projekt>-config/<miejsce>/` (dziewięć plików JSON): pola wyliczane z plików (`pola_oceny`), politykę własną daje `izolacja.ukryj_polityke_anthropic` albo niepusty `polityka.json`, instrukcja z `instrukcja.json`, źródła ustawień z `zrodla_ustawien`, `--strict-mcp-config` z `mcp_tylko_z_miejsca`, zmienne usuwane z `zmienne.json`, nakładka na wywołanie aplikacji (flagi wymuszone i plik ustawień) oraz wiersz raportu. | administrator | tak |
| `test_config_git_projekty.py` | Nazwy projektów z katalogów konfiguracji: projekty z przedrostkiem `danaco-` w nazwie (Danaco Official, Danaco Too). | administrator | tak |
| `test_config_hooki_zainstalowane.py` | Zainstalowane hooki według serwera i miejsca (polityka zarządzana, `hooki.json` miejsc) i wywołania hooków z transkryptów 24 godzin. | administrator | tak |
| `test_config_hooks.py` | Edytor reguł hooków: schemat, cele nieblokowalne, różnice, próby na atrapie programu reguł, hasło dla straży krytycznych, wyłącznik awaryjny i autowyłączenie. | administrator | tak |
| `test_config_katalog_zmiany.py` | Katalog opcji i opis pól miejsca oraz nakładanie zmian: wybór z list, granice, pola nieedytowalne, zapis plików w układzie repozytorium. | administrator | tak |
| `test_config_kod.py` | Przeszukiwanie kodu projektów: wywołania CLI, SDK i API, treść zaszyta w kodzie, pomijanie katalogów, wyjątki i naruszenia. | administrator | tak |
| `test_config_nakladka.py` | Nakładka kandydata konfiguracji: dowiązania w katalogu miejsca nie przenoszą zapisu kandydata poza kopię roboczą. | administrator | tak |
| `test_config_przechwytywanie.py` | Dziennik uruchomień Claude i przechwytywanie: rozbiór zdarzeń konektora jądra, odczyt procesu z /proc, tryby pracy, deduplikacja, retencja. | administrator | tak |
| `test_config_raport.py` | Raport miejsc serwera: wiersze rejestru i uruchomień spoza rejestru, zgodność, naruszenia, sekcja stanu, alarmy i łączenie raportów serwerów. | administrator | tak |
| `test_config_rejestr.py` | Rejestr miejsc jako dane: pliki miejsc, sekcje treści, konfiguracja złożona z kontrolą skrótów, wyjątki, stan automatu i aktualność złożenia. | administrator | tak |
| `test_config_rozpoznanie.py` | Rozpoznanie uruchomienia Claude z danych procesu: rodzaj binarki i wersja, flagi (także puste wartości), miejsce z rejestru, kategoria, sekrety w środowisku. | administrator | tak |
| `test_config_uklad_kont.py` | Układ kont (`danaco-users-config/<konto>-config`): indeks miejsc, ścieżki, rozbiór plików historii, rejestr i dozwolone ścieżki zakresu, a na prawdziwym repozytorium — historia zmian i cofnięcie zmiany w katalogu konta. | administrator | tak |
| `test_config_ustawienia.py` | Ustawienia zakładki Danaco Config (`danaco_config`): wartości domyślne, ścieżki pochodne i odrzucanie niepoprawnych pól. | administrator | tak |
| `test_config_wersje.py` | Wersje Code CLI w zakładce Danaco Config: dane aktualizacji ze stanu automatu, naruszenia do alarmów i akcje „Wróć do poprzedniej” oraz ręczne przypięcie. | administrator | tak |
| `test_config_zapis.py` | Zapis konfiguracji miejsca z panelu: propozycja i podgląd, zapis w git ze złożeniem i próbą, publikacja, cofnięcie, historia i wdrożenie na drugim serwerze. | administrator | tak |
| `test_config_zasoby.py` | Czyste funkcje edytorów konfiguracji spoza katalogu miejsca: dozwolone ścieżki, treść z okna, kopia próbna z dowiązaniami, wykaz README, podstawa instrukcji, a na prawdziwym repozytorium — historia zmian zakresów. | administrator | tak |
| `test_config_zgodnosc.py` | Porównanie uruchomienia z konfiguracją miejsca: piętnaście elementów profilu, binarka, wyjątki i status uruchomienia. | administrator | tak |
| `test_config_zmienne_danaco.py` | Edytor zmiennych Danaco: odczyt rejestru i zasad wydań, kontrola typów (przełącznik, zakres, wartości dozwolone, kalendarz), budowa zmiany, ścieżki zakresu, krok zastosowania (apply-variables) uruchamiany sam po zapisie na obu serwerach i alarmy zastosowania. | administrator | tak |
| `test_danaco_code_cli_sessions.py` | Pełny wykaz sesji Claude: zbieranie sesji z katalogów kont i konfiguracji Claude, odrzucanie znaczników szablonu, opis i przebieg, rodzaj procesu sesji, usuwanie do kosza i kończenie procesu sesji (moduł i akcje usługi). | administrator | tak |
| `test_danaco_code_cli_sessions_przegladarka.py` | Sesje Claude w prawdziwej przeglądarce: pełna lista z filtrami, katalog w eksploratorze, usunięcie przez kosz z potwierdzeniem, zakończenie sesji w użyciu, opis i przebieg rozmowy, przejęcie, 400 px i axe-core. | administrator | tak |
| `test_danaco_config_przegladarka.py` | Zakładka Danaco Config w prawdziwej przeglądarce: uruchomienia, alarmy i kod, raport, wersje Code CLI, strona miejsca, historia zmian, zmiana konfiguracji z podglądem i zapisem, stany błędu, telefon i axe-core. | administrator | tak |
| `test_danaco_too.py` | Danaco Too (domeny/danaco_too/danaco_too.py): podpis żądań zgodny z rdzeniem, parowanie, stan, rotacja klucza, rozmowa przez strumień SSE i odłączenie — wobec atrapy rdzenia HTTP (bez prawdziwego rdzenia); trasy `/api/danaco-too/*` (`http/trasy/danaco_too.py`) wobec prawdziwego serwera HTTP z atrapą modułu domeny. | administrator | tak |
| `test_dane_config.py` | Dane próbne widoków Danaco Config i repozytorium konfiguracji: zamiana zmiennych wartości na stałe (skróty rewizji, czasy zatwierdzeń, ścieżki katalogu testu) oraz kształt odpowiedzi liczonych prawdziwym kodem zaplecza. | administrator | tak |
| `test_dns_publiczny.py` | Serwer DNS na UDP (i TCP) w pętli zwrotnej, odpowiadający według funkcji `odpowiedz(zapytanie_udp, przez_tcp)`. | administrator | tak |
| `test_dodawanie_serwerow.py` | Odpowiedzi poleceń według fragmentu wywołania; każde wywołanie trafia na listę. | administrator | tak |
| `test_dostep.py` | Testy przywracania dostępu: klucze SSH, ustawienia sshd, tunel i akcje. | administrator | tak |
| `test_dostep_klucz.py` | Mock `ssh-keygen -l -f`: odcisk liczony z treści klucza w pliku, jak robi to program. | administrator | tak |
| `test_dostepnosc_tras_przegladarka.py` | Audyt dostępności axe-core wszystkich widoków panelu w prawdziwej przeglądarce (jasny i ciemny motyw, komputer i telefon). | administrator | tak |
| `test_dostepy.py` | Ekran „Dostępy”: model z pliku (bez kont w kodzie), klucze wynikające z modelu, skutki w plikach danaco-config, klucze SSH na serwerze źródłowym (prawdziwy ssh-keygen w katalogu testu), zapis z zatwierdzeniem w git i kroki wdrożenia. | administrator | tak |
| `test_dyski_szczegoly.py` | Bez opisu w module; klasy testów: montowan, pomiaru. | administrator | tak |
| `test_dziennik_systemowy.py` | Bez opisu w module; klasy testów: walidacji, polecenia, wynikow. | administrator | tak |
| `test_dzienniki_caddy.py` | Otwarty plik dziennika z zapisem przeskoków (`seek`): przeskok w archiwum `.gz` oznacza rozpakowywanie od początku. | administrator | tak |
| `test_eksplorator.py` | Argumenty procesu widać w `ps`, w dzienniku `sudo` (SSH) i w opisie jednostki `systemd-run`, więc treść pliku musi iść stdin. | administrator | tak |
| `test_eksplorator_nazwy.py` | Nazwy plików spoza UTF-8 i bardzo długie nazwy w operacjach eksploratora. | administrator | tak |
| `test_etapy_code_cli.py` | Etapy wersji Code CLI (`etapy_code_cli`): czyste funkcje nazw etapów, odczyt pod nową i dawną nazwą, dowiązania programów magazynu, nazwy pliku stanu automatu i wartości pola `wersja` miejsca (jedno miejsce nazw dla rejestru, katalogu opcji i tekstów). | administrator | tak |
| `test_fail2ban.py` | Bez opisu w module; klasy testów: rozbioru, odczytu fail2ban, zdejmowania blokady. | administrator | tak |
| `test_git_repozytorium.py` | Bez opisu w module; klasy testów: sciezek i komunikatow, otwierania repozytorium, stanu i rewizji, bezpieczenstwa uruchamiania git, historii pliku …. | administrator | tak |
| `test_harmonogram.py` | Bez opisu w module; klasy testów: opisu kalendarza, opisu monotonicznego, okresu, rozbioru wyjscia systemd. | administrator | tak |
| `test_historia_napraw.py` | Bez opisu w module; klasy testów: wyboru napraw, serii kosza, filtrow, wpisu paczki kosza. | administrator | tak |
| `test_historia_napraw_przegladarka.py` | Historia napraw w prawdziwej przeglądarce: nazwy akcji, cel z przejściem do elementu, seria kosza, filtry, eksport i Pulpit. | administrator | tak |
| `test_historia_sciezki.py` | Bez opisu w module; klasy testów: historii sciezki. | administrator | tak |
| `test_hooki_adapter_zewnetrzny.py` | Test kontraktowy edytora hooków z prawdziwym programem reguł (`hook_rules.py` z `danaco-config`, PB §B1.13 „Kontraktowe”). | administrator | tak |
| `test_http_rejestr.py` | Warstwa HTTP (`danaco_diagnostic/http/`): rejestr tras i deklaracje `Trasa`, scalone kody błędów, limity, `Zadanie` i granice warstwy. | administrator | tak |
| `test_instalator_serwer_naprawczy.py` | Opcja `--serwer-akcji` instalatora w trybie próbnym (`--korzen`): serwer naprawczy (w ustawieniach `serwer_akcji`) zadany z zewnątrz trafia tylko do nowo tworzonych ustawień; pola nowej wersji w sekcji asystenta trafiają do istniejących ustawień. | administrator | tak |
| `test_instalator_uklad.py` | Układ danaco-services w instalatorze (tryb próbny `--korzen`): domyślne wyjście, dziennik akcji w katalogu dzienników, przeniesienie działającej instalacji z danymi (ponawialne, bez nadpisywania, odwracalne tą samą opcją `--wyjscie`), jedna nazwa pliku ustawień z programem (`sciezka_ustawien`, obie nazwy czytane). | administrator | tak |
| `test_jednostki.py` | Bez opisu w module; klasy testów: jednostek. | administrator | tak |
| `test_katalog_terminala.py` | Katalog startowy terminala: operacja eksploratora `katalog-terminala` (istnienie, rodzaj, kosz po obiekcie, dostęp konta) i jej wykonawca. | administrator | tak |
| `test_katalog_terminala_bez_roota.py` | Usługa na koncie bez roota nie zmieni tożsamości: dostęp cudzego konta do katalogu startowego terminala ocenia według praw katalogów. | administrator | tak |
| `test_kody_logowania.py` | Zgadywanie kodu z e-maila rozłożone na wiele prób oraz kolejność sprawdzeń przy zmianie zapomnianego hasła. | administrator | tak |
| `test_konfiguracja_api.py` | Ten sam łańcuch wykonawców co na serwerze (`danaco-diagnostic pliki konfig-… -`), z parametrami na standardowym wejściu. | administrator | tak |
| `test_konta_bezpieczenstwo.py` | Bezpieczeństwo kont serwera: usunięcie konta z katalogiem domowym w koszu, ustawienie hasła bez śladu w odpowiedzi, dzienniku i poleceniu oraz hasło na innym serwerze Danaco. | administrator | tak |
| `test_konta_modelu.py` | Widok „Konta modelu”: maskowanie tokenów, odczyt bez tokenów, hasło do odsłonięcia i zapisu, walidacja reguł, atrapa pomocnika roota. | administrator | tak |
| `test_konta_serwera.py` | Konta serwera w obszarze Konta: odczyt kont i grup z plików systemu, walidacja celów, zakładanie, blokowanie, grupy z opisem skutków i akcje na innym serwerze Danaco. | administrator | tak |
| `test_kontekst.py` | Pole `Kontekst.sekcja_konfiguracji_code_cli`: wstrzyknięcie sekcji stanu `danaco_config` przez kompozycję usługi (jak `sekcja_stron`). | administrator | tak |
| `test_kontenery.py` | Zbieracz kontenerów Docker: stany i nazwy z listy, szczegóły (zdrowie, ponowne uruchomienia, montowania) i pamięć z grup procesów, na atrapie demona Dockera. | administrator | tak |
| `test_kontenery_akcje.py` | Akcje na kontenerach Docker (uruchom, zatrzymaj, restart, wstrzymaj, usuń): opisy skutków i ryzyko, kontenery krytyczne, montowania i dziennik kontenera, na atrapie demona Dockera. | administrator | tak |
| `test_kontenery_maszyny_przegladarka.py` | Grupowanie kontenerów według projektu, usunięcie zatrzymanego kontenera, woluminy kontenerów, uruchomienie maszyny w strefie i pobranie jej wyników w prawdziwej przeglądarce. | administrator | tak |
| `test_konto_probne.py` | Konto próbne panelu (decyzja Danaco Official 28, Q-B11): sesja roli „dowody” — tylko odczyt, 24 h, tylko usługa bez gniazda Caddy i adresu publicznego. | administrator | tak |
| `test_kontrola_skladni.py` | Bez opisu w module; klasy testów: rodzaju kontroli, kontroli skladni. | administrator | tak |
| `test_kontrole_zewnetrzne.py` | Bez opisu w module; klasy testów: kontroli zewnetrznych. | administrator | tak |
| `test_kopie.py` | Bez opisu w module; klasy testów: odczytu kopii, alarmow kopii, kopii innego typu, odczytu sesji na zadanie. | administrator | tak |
| `test_kopie_punkty_api.py` | Bez opisu w module; klasy testów: punktow kopii w api. | administrator | tak |
| `test_kopiowanie.py` | Przenoszenie i kopiowanie plików w eksploratorze: dowiązania, bity specjalne, podmiana katalogu w trakcie operacji, prywatny katalog roboczy, wspólne montowanie i termin operacji. | administrator | tak |
| `test_kosz.py` | Bez opisu w module; klasy testów: kosza. | administrator | tak |
| `test_kosz_kopie_aktualizacje_przegladarka.py` | Opróżnianie kosza, sesje i dzienniki kopii oraz wstrzymanie pakietów i historia instalacji w prawdziwej przeglądarce. | administrator | tak |
| `test_kosz_wpisy.py` | Wpisy kosza: rozbiór nazw, lista, odczyt i przywracanie (także na inny system plików), usuwanie na stałe, opróżnianie, kosz tylko do odczytu i nowe nazwy. | administrator | tak |
| `test_koszty.py` | Koszty i limity: cennik, liczenie z `usage` z deduplikacją po `message.id`, agregacja przyrostowa, konta modelu, limity i alarmy, formularz limitów ze schematu. | administrator | tak |
| `test_logowanie.py` | Logowanie kodem z e-maila i kluczem dostępu (WebAuthn): dekoder CBOR, dodawanie urządzeń, profil, zapomniane hasło i blokada hasła, z symulowanym urządzeniem. | administrator | tak |
| `test_maszyny.py` | Maszyny wirtualne w strefach: stan stref, zatrzymanie i uruchomienie maszyny przez broker, pola przycisków strefy, pobranie wyników i jeden start naraz na strefę. | administrator | tak |
| `test_mmdb.py` | Lokalny serwer HTTP podający pliki `.mmdb.gz` dla adresów w kształcie DB-IP; pozwala zasymulować błędy. | administrator | tak |
| `test_modele_js.py` | Logika widoków Danaco Config i repozytorium konfiguracji bez DOM (moduły `config-model`, `konfiguracja-model`, `roznice-model`): testy w Node (`node --test`). | administrator | tak |
| `test_mowa_google.py` | Klient Google Cloud do mowy: głosy, synteza, rozpoznawanie, błędy usługi i ffmpeg (bez sieci: żądania i program podstawione). | administrator | tak |
| `test_mowa_zdalna.py` | Mowa na sąsiedzie (`domeny/asystent/mowa_zdalna.py`): wybór sąsiada z ustawień, stałe polecenia SSH dla programów mowy, opisy błędów z kodów wyjścia i sprawdzenie plików na sąsiedzie. | administrator | tak |
| `test_narzedzia_napraw_przegladarka.py` | Narzędzia napraw w prawdziwej przeglądarce na serwerze próbnym API: obszar Połączenia (test na żywo, „Napraw wszystkie” przez okno skutków z fokusem na tytule, dziennik kroków, ponowny test, stan błędu, odpowiedź bez komunikatu z tekstem zapasowym okna), Uwierzytelnienia (pomiar kont przez okno skutków), Dostępy (karty z odczytu, podgląd liczony sam, polecenia kont technicznych, przełącznik kont do komputera, jedno okno z hasłem), Automatyzacje (wyłączenie harmonogramu, synchronizacja z planem), paleta poleceń i okno skrótów, widok na telefonie, tryb ciemny i audyt dostępności (axe). | administrator | tak |
| `test_nazwy_akcji.py` | Każda akcja, którą usługa zapisuje w dzienniku akcji, ma czytelną nazwę w historii napraw (`NAZWY_AKCJI` w szablonie strony). | administrator | tak |
| `test_ochrona_aliasow.py` | Rozpoznanie katalogów krytycznych po obiekcie: ten sam katalog pod innym aliasem (montowanie wiązane, dowiązanie) jest krytyczny tak samo. | administrator | tak |
| `test_oczyszczanie.py` | Sekrety w formach, których nie wyłapywały wcześniejsze wzorce; to samo maskowanie stosuje asystent (`zamaskuj`). | administrator | tak |
| `test_odczyty_zarzadzania.py` | Bez opisu w module; klasy testów: odczytu lokalnego, odczytu na innym serwerze, polecenia powloki. | administrator | tak |
| `test_odwiedziny_api.py` | Bez opisu w module; klasy testów: api odwiedzin, obu serwerow, polecenia. | administrator | tak |
| `test_odwiedziny_automaty.py` | Bez opisu w module; klasy testów: sieci automatow, sygnatur aplikacji wlasciciela, zachowania automatu, znacznikow czasu. | administrator | tak |
| `test_odwiedziny_dokladnosc.py` | Dokładność statystyk odwiedzin: wizyty niepewne, odsłony, próby robotów, ochrona historii, źródła kampanii i właściciel. | administrator | tak |
| `test_odwiedziny_domeny.py` | Hierarchia domen w odwiedzinach: grupy hostów, domena nadrzędna, aliasy doliczane do witryny, zakresy i ustawienia. | administrator | tak |
| `test_odwiedziny_godziny.py` | Kubełki godzinowe agregatów odwiedzin w dni zmiany czasu: godzina to zegar czasu polskiego, a nie liczba godzin od północy. | administrator | tak |
| `test_odwiedziny_klasyfikacja.py` | Bez opisu w module; klasy testów: sieci wlasnej, ustalania rodzaju, adresow logowania, klasyfikacji w zbieraczu, ruchu do sprawdzenia …. | administrator | tak |
| `test_odwiedziny_odpornosc.py` | Bez opisu w module; klasy testów: odpornosci na smieci, migracji wersji, wiarygodnosci pomiaru, dowodow przegladarki, skanerow po sciezce …. | administrator | tak |
| `test_odwiedziny_zapytania.py` | Bez opisu w module; klasy testów: normalizacji, zapytan. | administrator | tak |
| `test_odwiedziny_zbieranie.py` | Odwrotny DNS z góry zadanymi odpowiedziami; zapamiętuje, o które adresy pytano. | administrator | tak |
| `test_opisy_uslug.py` | Bez opisu w module; klasy testów: opisow uslug. | administrator | tak |
| `test_pakiety_na_zadanie.py` | Jeden mechanizm pakietów na żądanie (`GET /api/pakiet`): widoki Danaco Config i narzędzi leżą poza stroną główną, żeby strona mieściła się w budżecie bajtów, a każdy moduł ma dokładnie jedną kopię (jeden stan). | administrator | tak |
| `test_pamiec_procesu.py` | Bez opisu w module; klasy testów: pamieci procesu. | administrator | tak |
| `test_pliki.py` | Zapis atomowy plików stanu: plik tymczasowy powstaje pod nową nazwą i nie podąża za dowiązaniem podstawionym w jej miejscu; treść jest zsynchronizowana z dyskiem przed podmianą nazwy, a wpis katalogu po niej. | administrator | tak |
| `test_pliki_serwerow.py` | Adapter plików (`domeny/pliki/serwerow.py`): odwzorowanie operacji eksploratora na podpolecenie `pliki`, parametry i limity oraz zgodność nazw z dawnym modułem. | administrator | tak |
| `test_poczta_serwerow.py` | Adapter poczty to operacje podpolecenia `poczta` na wykonawcy zdalnym (nie podklasa adaptera plików); wykonawca jest tu atrapą. | administrator | tak |
| `test_polaczenia.py` | Prawdziwe uzgodnienie na lokalnym gnieździe: 101 z poprawnym Sec-WebSocket-Accept i pierwsza ramka `auth.challenge`. | administrator | tak |
| `test_pomiar.py` | Skrypt pomiaru czasu na stronie: zobowiązania prywatności sprawdzane na tekście skryptu, bez przeglądarki. | administrator | tak |
| `test_pomiar_przegladarka.py` | Skrypt pomiaru czasu na stronie w prawdziwej przeglądarce: scenariusze Playwright (wolne, więc tylko na życzenie). | administrator | tak |
| `test_porty_dockera.py` | Bez opisu w module; klasy testów: portow dockera, odczytu odcietych interfejsow, zasiegu z zapora, odczytu z gniazda. | administrator | tak |
| `test_porzadek.py` | Bez opisu w module; klasy testów: powiazania z sesja, pozostalosci, zuzycia procesora, stan i szczegoly. | administrator | tak |
| `test_powiadomienia_alarmow.py` | Powiadomienia o alarmach: e-mail i push jako niezależne kanały, grupowanie alarmów, karencja po naprawie i alarmy kontroli zewnętrznych. | administrator | tak |
| `test_powiadomienia_push.py` | Powiadomienia push (Web Push): szyfrowanie według RFC 8291, klucze VAPID, dozwolone adresy usług push, zapis subskrypcji w profilu i wysyłka z usługą na localhost. | administrator | tak |
| `test_procesy.py` | Bez opisu w module; klasy testów: nazw, rozpoznania claude, migawek procesora, tabeli, oceny zakonczenia …. | administrator | tak |
| `test_procesy_dyski_przegladarka.py` | Lista procesów na żądanie, pomiar katalogów w głąb z usuwaniem do kosza oraz macierze RAID i dyski w prawdziwej przeglądarce. | administrator | tak |
| `test_procesy_lista.py` | Proces wybrany z pełnej listy (a nie ze stanu serwera) kończy się tą samą akcją i ocenami co dotąd. | administrator | tak |
| `test_procesy_zywe.py` | Odczyt `procesy-zywe` (`procesy_lista.odczytaj_zywe`): numer i czas startu każdego żywego procesu, z którym strona uzgadnia swoje listy. | administrator | tak |
| `test_punkty_kopii.py` | Punkty przywracania kopii zapasowych: polecenia agenta tylko do odczytu, montowanie i sprzątanie, ochrona punktu, przywracanie plików, porównanie wersji i pętla usługi. | administrator | tak |
| `test_readme_testow.py` | Wykaz plików w README testów i pomocy: każdy moduł ma wiersz z pierwszym zdaniem swojego docstringu, wiersze nie są zapychaczami, a wykaz zgadza się z generatorem (`python3 -m testy.rownolegle --wykaz-readme`). | administrator | tak |
| `test_rejestr_akcji.py` | Rejestr modułów akcji (`akcje/rejestr.py`): każdy moduł domeny spełnia protokół `ModulAkcji`, nazwy akcji się nie powtarzają, a listy specjalne (`AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `TYLKO_LOKALNIE`, `SEKRETY`, `WALIDATORY_CELU`) powstają wyłącznie z modułów rejestru. | administrator | tak |
| `test_repozytorium_konfiguracji.py` | Bez opisu w module; klasy testów: odczytow, sprawdzania zapisu, zapisu, usuwania, testowania i wdrazania przy zapisie …. | administrator | tak |
| `test_repozytorium_konfiguracji_przegladarka.py` | Podgląd i edycja repozytorium konfiguracji w prawdziwej przeglądarce: stan i drzewo plików, plik z różnicami gita, historia i cofanie, edycja z zatwierdzeniem, testami i wdrożeniem, potwierdzenie ryzyka, wdrożenie i testy katalogu, stany błędu, telefon i axe-core. | administrator | tak |
| `test_rownolegle.py` | Równoległe uruchamianie testów: podział testów przeglądarkowych na procesy, wykaz `PROCESY_PRZEGLADARKI` i odkrywanie grup po pakietach (każdy test w dokładnie jednej grupie, stała kolejność, `--pakiet`). | administrator | tak |
| `test_sasiedzi.py` | Udaje `ssh -N` z gniazdem sterującym: zakłada plik gniazda (chyba że `tworzy_gniazdo` = False — połączenie wciąż się zestawia) i działa do terminate(); ustawienie `kod` udaje samoistne zerwanie połączenia. | administrator | tak |
| `test_sciezki_przegladarka.py` | Element ścieżki, parametry adresu, terminal w zadanym katalogu i operacje na wielu zaznaczonych w prawdziwej przeglądarce. | administrator | tak |
| `test_search_console.py` | Bez opisu w module; klasy testów: konta, klienta, pobierania, bez biblioteki cryptography. | administrator | tak |
| `test_service_worker.py` | Skrypt service workera aplikacji (push, kliknięcie w powiadomienie, strona braku połączenia) w Node.js, bez przeglądarki. | administrator | tak |
| `test_serwer.py` | Połączenie HTTP z serwerem nasłuchującym na gnieździe uniksowym (tak do usługi wchodzi Caddy). | administrator | tak |
| `test_serwer_maszyny.py` | Trasy API wyników maszyn: przygotowanie archiwum (sesja, dziennik akcji) i jednorazowe pobranie pliku. | administrator | tak |
| `test_serwer_naprawczy.py` | Serwer naprawczy w plikach startowych i w działaniu: danaco-server przyjmuje hasło, wykonuje własne naprawy lokalnie, zleca naprawy pozostałym serwerom i widzi je wszystkie według tej samej konfiguracji co danaco-nexus. | administrator | tak |
| `test_serwer_poczta.py` | Bez opisu w module; klasy testów: sesji poczty, odczytu poczty, zmian poczty, cloudflare w api. | administrator | tak |
| `test_sesje.py` | Bez opisu w module; klasy testów: sesji. | administrator | tak |
| `test_siec.py` | Bez opisu w module; klasy testów: sieci. | administrator | tak |
| `test_skladanie_interfejsu.py` | Składanie interfejsu: zwężanie arkuszy komponentów, odciski plików interfejsu i pamięć składania (sprawdzana co kilka sekund, pod jedną blokadą). | administrator | tak |
| `test_sprawdzenie.py` | Bez opisu w module; klasy testów: samokontroli, katalogu stanu i gniazda caddy, zaleznosci i konta uslugi, samokontroli asystenta, nasluchu. | administrator | tak |
| `test_srodowisko_testow.py` | Środowisko testów: łatka „usługa jako root” tylko tam, gdzie jest potrzebna, wybór modułów Node dla testów przeglądarkowych, spójność `package.json` z `package-lock.json` i pliki scenariuszy. | administrator | tak |
| `test_strona.py` | Bez opisu w module; klasy testów: osadzania stanu, generowania, zapisu strony, szablonu strony. | administrator | tak |
| `test_strona_przegladarka.py` | Strona w prawdziwej przeglądarce: scenariusze Playwright na serwerze próbnym API (wolne, więc tylko na życzenie). | administrator | tak |
| `test_strony.py` | Zaprogramowane odpowiedzi sondy: host → kolejne wyniki (ostatni powtarzany); host bez wpisu odpowiada poprawnie. | administrator | tak |
| `test_strony_cele.py` | Cele monitoringu stron: oczekiwane stany odpowiedzi (kody, przekierowania, strony za hasłem), domeny nadrzędne i porty poczty z rekordów DNS. | administrator | tak |
| `test_strony_historia.py` | Bez opisu w module; klasy testów: historii. | administrator | tak |
| `test_strony_na_zadanie.py` | Bez opisu w module; klasy testów: sprawdzenia na zadanie. | administrator | tak |
| `test_strony_sondy.py` | Sondy monitoringu stron: sprawdzenie HTTPS z certyfikatem i przekierowaniami, ocena wyniku, sprawdzenie poczty (SMTP, STARTTLS) i rozkładanie połączeń w czasie. | administrator | tak |
| `test_synchronizacja.py` | Bez opisu w module; klasy testów: planu synchronizacji, odczytu i akcji. | administrator | tak |
| `test_system.py` | Bez opisu w module; klasy testów: systemu. | administrator | tak |
| `test_szablon_funkcje.py` | Złożony szablon strony jest jednym skryptem: druga deklaracja funkcji o tej samej nazwie po cichu zastępuje pierwszą w całej stronie. | administrator | tak |
| `test_terminal.py` | Terminal w przeglądarce: prawdziwe PTY z powłoką próbną, limity, wznawianie wyjścia, nadzór sesji, bezczynności i rozłączenia. | administrator | tak |
| `test_terminal_api.py` | Trasy API terminala: sesja i źródło żądania, strumień zdarzeń, wejście, rozmiar, zamknięcie, limity i wylogowanie. | administrator | tak |
| `test_terminal_przegladarka.py` | Terminal w prawdziwej przeglądarce: otwarcie, samouczek, wpisywanie, kolory, schowek, rozmiar, błędy, wznowienie, wylogowanie, 400 px i axe-core. | administrator | tak |
| `test_tokeny_github.py` | Bez opisu w module; klasy testów: tokenow github, kluczy hostow github, przerwania sesji, osieroconej sesji. | administrator | tak |
| `test_trend_i_stanu.py` | Bez opisu w module; klasy testów: trendu, stanu zbiorczego. | administrator | tak |
| `test_uprawnienia.py` | Uprawnienia plików w oknie uprawnień: polityka ostrzeżeń, otwieranie bez dowiązań, obliczanie praw i ACL, operacje na plikach, rekurencja z podglądem i wykonawca poleceń. | administrator | tak |
| `test_uprawnienia_api.py` | Bez opisu w module; klasy testów: uprawnien w api. | administrator | tak |
| `test_uprawnienia_bezpieczenstwo.py` | Bezpieczeństwo zmiany uprawnień: twarde dowiązania, montowania, bity specjalne, jednorazowy token podglądu, dziennik cofania i wyścig z podmianą na dowiązanie. | administrator | tak |
| `test_uprawnienia_uslugi.py` | Konto usługi bez roota z CAP_CHOWN (jednostka danaco-diagnostic na danaco-server) ma przekazywać katalog asystenta kontu miejsca. | administrator | tak |
| `test_usluga.py` | Kompozycja (`usluga/kompozycja.py`) i fasada: wstrzyknięcia do `Kontekst`, rejestracja rodzaju zasobu, sprzątanie prób hooków w wątku okresowym, jawne kroki startu i zatrzymania. | administrator | tak |
| `test_usluga_probna.py` | Usługa próbna testu e2e: asystent ma uruchamiać testowany kod, a nie program zainstalowany na produkcji. | administrator | tak |
| `test_uslugi.py` | Usługi z plikiem włączonym lub wyłączonym, których `list-units --all` nie zwraca, bo systemd ich nie trzyma w pamięci. | administrator | tak |
| `test_uslugi_dzienniki_przegladarka.py` | Usługi niewczytane, dziennik usługi w karcie, przejścia usługa ↔ zadanie i filtr jednostki w adresie Dzienników w prawdziwej przeglądarce. | administrator | tak |
| `test_ustawienia.py` | A01-30: katalog serwera i katalog sekretów liczone w `z_slownika`, nie raz przy imporcie. | administrator | tak |
| `test_ustawienia_zywe.py` | Żywe ustawienia usługi (`usluga/ustawienia_zywe.py`): jedno źródło bieżących `Ustawienia` dla wszystkich współpracowników (projekt architektury B.8). | administrator | tak |
| `test_usuniecie_katalogu.py` | Bez opisu w module; klasy testów: usuniecia katalogu z pomiaru. | administrator | tak |
| `test_uwierzytelnianie.py` | Uwierzytelnianie: sesje, logowanie wstępne hasłem i kodem, moduł hasła, limit prób i blokada, jednorazowe tokeny oraz podpisy poleceń między serwerami. | administrator | tak |
| `test_watki.py` | Pętle i rejestr wątków usługi (`usluga/watki.py`): jedna klasa pętli z jednym miejscem obsługi błędów i zatrzymania, wspólne zdarzenie zatrzymania. | administrator | tak |
| `test_wireguard.py` | Bez opisu w module; klasy testów: rozbioru wire guard, wire guard w przestrzeni nazw. | administrator | tak |
| `test_witryny_caddy.py` | Mock systemd i `caddy validate` dla przeładowania i sprawdzenia ustawień Caddy. | administrator | tak |
| `test_witryny_linki_przegladarka.py` | Przejścia Witryn Caddy, sprawdzenie ustawień Caddy, „Sprawdź teraz” celu strony i przejścia z karty wizyty w prawdziwej przeglądarce. | administrator | tak |
| `test_wlasciwosci.py` | Wpis katalogu, który wygląda, jakby leżał na innym urządzeniu. | administrator | tak |
| `test_wlasciwosci_api.py` | Bez opisu w module; klasy testów: wlasciwosci w api. | administrator | tak |
| `test_wstrzymanie_pakietow.py` | Bez opisu w module; klasy testów: walidacji pakietu, wstrzymania, zdjecia wstrzymania, blokady apt. | administrator | tak |
| `test_wydania.py` | Wydania: stan, kontrola, podgląd, akcje, opakowanie zadania i polecenia `prepare`, `install-version`, `memory-check`, `push` narzędzia wydań. | administrator | tak |
| `test_wydanie_ustawienia.py` | Przycinanie żywych ustawień przed cofnięciem wydania: pola nieznane starszej wersji znikają także z obiektów zagnieżdżonych. | administrator | tak |
| `test_wydanie_walidator.py` | Bramki narzędzia wydań: lint ruff (krok 0) oraz walidator interfejsu — błąd lintera, brak programu `ruff`, naruszenie standardu, brak walidatora i brak rewizji bazowej blokują wydanie. | administrator | tak |
| `test_wydanie_zdalne.py` | Narzędzie wydań na serwerze innym niż serwer testów: testy i staging idą przez SSH na danaco-nexus (tam jest Chromium). | administrator | tak |
| `test_wyniki_maszyn.py` | Pobranie wyników maszyny: archiwum zapisane na chwilę w katalogu danych i oddane jednorazowym linkiem. | administrator | tak |
| `test_wyscigi_dowiazan.py` | Wyścigi z dowiązaniami w operacjach eksploratora i kosza: inne konto podmienia człon ścieżki na dowiązanie między sprawdzeniem a operacją. | administrator | tak |
| `test_zadania.py` | Bez opisu w module; klasy testów: odczytu zadan, nazw timerow, zaleglosci, krytycznosci, pomocniczych …. | administrator | tak |
| `test_zadania_szczegoly.py` | Bez opisu w module; klasy testów: przebiegow, wierszy dziennika, odczytu szczegolow, odczytu na innym serwerze, polecenia powloki. | administrator | tak |
| `test_zakonczenie_grup.py` | Prawdziwe procesy `sleep` z python -c, a ocena (drzewo, cgroup, wiek) z podrobionego /proc o tych samych numerach i czasach startu. | administrator | tak |
| `test_zapora.py` | Bez opisu w module; klasy testów: rozbioru statusu, walidacji reguly, odczytu zapory, dodania reguly, usuniecia reguly. | administrator | tak |
| `test_zapora_blokada.py` | Mock UFW z numeracją i walidacją pozycji jak w prawdziwym ufw: wiersze IPv4 przed IPv6, pozycja liczona wspólnie. | administrator | tak |
| `test_zarzadzanie_poczta.py` | Bez opisu w module; klasy testów: klienta, odczytu, zmian kont, domen, polecenia. | administrator | tak |
| `test_zarzadzanie_uslugami.py` | Tabela jednostek i polecenia systemctl, journalctl, ss i caddy z zapisem wywołań; zmiany stanu są jawne w testach. | administrator | tak |
| `test_zdalne.py` | Wykonawca zdalny (`domeny/serwery/zdalne.py`): polecenia lokalne (`systemd-run`) i zdalne (`ssh … sudo -n`), parametry na wejściu, tłumaczenie kodów wyjścia na `BladAkcji`, ponawianie odczytów, uruchomienie jednorazowe, strumienie oraz operacje jednego podpolecenia z tokenami pobrań. | administrator | tak |
| `test_zdrowie_dyskow.py` | Bez opisu w module; klasy testów: odczytu mdstat, zdrowia dyskow, alarmow zdrowia dyskow. | administrator | tak |
| `test_zlecenia.py` | Centrum zleceń: odczyt na atrapie katalogów stanu agentów (moduł zleceń), nadzór, akcje i ich rejestracja w programie. | administrator | tak |
| `test_zrodla_ruchu.py` | Bez opisu w module; klasy testów: zrodel. | administrator | tak |
| `test_zrzuty_ekranu.py` | Porównanie zrzutów ekranu i lista widoków narzędzia testy.zrzuty_ekranu: PNG bez zależności, próg, tolerancja, różne rozmiary, brakujące pliki. | administrator | tak |
| `test_zrzuty_ekranu_przegladarka.py` | Narzędzie zrzutów ekranu w prawdziwej przeglądarce: dwa przebiegi na tym samym kodzie dają identyczne zrzuty. | administrator | tak |
| `zrzuty_ekranu.py` | Zrzuty ekranu widoków i porównanie piksel po pikselu: wzorzec wyglądu programu przed przebudową interfejsu na komponenty. | administrator | tak |
<!-- koniec wykazu -->

## Sprzątanie
Testy piszą wyłącznie do katalogów tymczasowych (`tempfile`), usuwanych po zakończeniu testu; procesy próbne są
kończone w sprzątaniu testu.
