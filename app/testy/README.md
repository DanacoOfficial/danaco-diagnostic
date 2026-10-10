# app/testy

## Cel
Testy automatyczne programu: zbieracze na fałszywym drzewie `/proc` i na danych próbnych, oczyszczanie poleceń,
ocena i wykonanie akcji (także prawdziwe zakończenie procesu przez `pidfd`), hasło (na kopii skrótu w katalogu
tymczasowym), tokeny, limit prób i podpisy między serwerami, API HTTP, cała usługa i przepływ między dwiema usługami
na localhost, parser WireGuard (z prawdziwym interfejsem w osobnej przestrzeni sieci, gdy test działa jako root), zadania zaplanowane (opis
harmonogramu po polsku, wynik i zaległość, alarmy, akcje, przebiegi z dziennika systemd).

## Kto korzysta
Konto `admin` i weryfikacja przed commitem: `cd <danaco-diagnostic>/app && /usr/bin/python3 -m unittest discover -s testy -t .`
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
| `README.md` | ten opis | admin | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | admin | tak |
| `podstawa.py` | wspólne pomoce: ustawienia próbne, fałszywy `/proc`, fałszywy zegar, moduł hasła z katalogu testu | admin | tak |
| `atrapa_stalwart.py` | atrapa API Stalwarta (JMAP w pamięci) dla testów poczty bez prawdziwego serwera | admin | tak |
| `stan_probny.py` | stan zbiorczy w kształcie kontraktu (z przypadkami brzegowymi) dla testów strony, bez zbierania z systemu | admin | tak |
| `pomoce_zarzadzania.py` | rozpakowanie poleceń poza piaskownicą i podstawa testów obszarów zarządzania z atrapą systemu | admin | tak |
| `rownolegle.py` | równoległe uruchamianie testów (klasy jednostkowe w osobnych procesach, pliki przeglądarkowe w kilku procesach ze wspólną kolejką scenariuszy); używa go `danaco-diagnostic-wydanie` | admin | tak |
| `pomoce_config.py` | pomoce testów zakładki Danaco Config: próbne repozytorium `danaco-config` w git, próbny magazyn Code CLI, atrapa `danaco-code-cli` (zloz, wroc, przypnij, sprawdz), wykonawca poleceń bez `systemd-run`, rekord uruchomienia według konfiguracji złożonej | admin | tak |
| `test_config_*.py` | zakładka Danaco Config: rozpoznanie uruchomień, zdarzenia konektora i przegląd `/proc`, dziennik uruchomień, rejestr, zgodność piętnastu elementów, przeszukanie kodu, katalog opcji i zmiany pól, zapis z gitem (podgląd, zapis, cofnięcie próby, publikacja, cofnięcie zmiany, historia, drugi serwer), wersje Code CLI, raport i alarmy, trasy API, ustawienia | admin | tak |
| `test_*.py` | testy modułów pakietu `danaco_diagnostic` (jeden plik na moduł albo obszar) | admin | tak |
| `odwiedziny_pomoc.py`, `mmdb_probny.py` | pomoce testów odwiedzin: wpisy dziennika Caddy, katalogi, baza lokalizacji próbna (zapis MMDB) | admin | tak |
| `test_akcje_maszyn.py`, `test_wyniki_maszyn.py`, `test_serwer_maszyny.py`, `test_kontenery_maszyny_przegladarka.py` | maszyny wirtualne: uruchomienie w strefie (opis, start w tle, jeden na strefę, wpisy dziennika, ostrzeżenia przy zatrzymaniu), pobranie wyników (archiwum, jednorazowy link, sprzątanie, odmowy dla cudzej maszyny i złych ścieżek), trasy API wyników oraz scenariusze Chromium kontenerów (grupy projektów, usunięcie z wpisaniem nazwy, woluminy z eksploratorem) i maszyn (start, okno wyników przed zatrzymaniem) — `przegladarka/kontenery-maszyny.cjs`; przypadki usunięcia kontenera i montowań są w `test_kontenery_akcje.py`, pola strefy, start i pobranie w `test_maszyny.py` | admin | tak |
| `test_ochrona_aliasow.py` | ochrona katalogów i kosza po obiekcie: aliasy (drugi punkt montowania, dowiązania, prawdziwe montowanie wiązane w przestrzeni `unshare -Urm`), brak wyścigu między sprawdzeniem a operacją | admin | tak |
| `test_wydanie_ustawienia.py` | przycinanie żywych ustawień przed cofnięciem wydania (pola nieznane starszej wersji, także zagnieżdżone) | admin | tak |
| `test_wydanie_straznik.py` | strażnik interfejsu w narzędziu wydań: kod wyjścia, rewizja bazowa z rejestru, brak strażnika i brak wersji produkcji blokują wydanie | admin | tak |
| `test_odwiedziny_dokladnosc.py`, `test_odwiedziny_domeny.py` | dokładność odwiedzin: wizyty niepewne (zagraniczne wejścia bezpośrednie, słaby dowód, wiele odsłon bez dowodu), odsłony bez plików technicznych i żądań `fetch`, próby robotów, zachowanie historii przy zmianie wersji zbierania, kampanie Google Ads, zalogowani w aplikacji; hierarchia domen, aliasy, zakresy, ustawienia i zgodność plików startowych | admin | tak |
| `test_agenci.py`, `test_zrodla_ruchu.py`, `test_mmdb.py`, `test_dzienniki_caddy.py`, `test_odwiedziny_*.py`, `test_search_console.py` | testy statystyk odwiedzin: parser User-Agent, źródła i kampanie reklamowe, MMDB i aktualizacja baz, dzienniki i rotacja, wizyty, roboty, rodzaje ruchu (sieci centrów danych, ruch wewnętrzny, adresy logowania, przeglądarka bez zasobów), czas z pomiaru, czyszczenie 90 dni i skracanie WAL, zapytania (poprzedni okres, witryny, teraz na stronach), API (401 bez sesji), drugi serwer, Search Console | admin | tak |
| `test_sesje_claude.py`, `test_sesje_claude_przegladarka.py` | sesje Claude: zbieranie sesji z atrapy katalogów kont, konfiguracji i procesów, odrzucanie znaczników szablonu, opis i przebieg stronami, rodzaj procesu, usuwanie do kosza i kończenie (także przez API akcji i odczytów, prawdziwy proces próbny) oraz scenariusze Chromium | admin | tak |
| `test_katalog_terminala.py`, `test_sciezki_przegladarka.py` | katalog startowy terminala (istnienie, rodzaj, kosz po obiekcie, dostęp konta, łańcuch `danaco-diagnostic pliki`) i scenariusze Chromium elementu ścieżki, parametrów adresu, terminala w katalogu i operacji na wielu zaznaczonych (`przegladarka/sciezki.cjs`) | admin | tak |
| `test_uslugi_dzienniki_przegladarka.py` | scenariusze Chromium usług niewczytanych (osobna grupa, akcje przez okno potwierdzenia, oba serwery), dziennika usługi w karcie (odczyt z filtrem jednostki, przedział, stany pusty i błędu), przejść usługa ↔ zadanie i filtra `?jednostka=` w Dziennikach, 400 i 1366 px, axe-core (`przegladarka/uslugi-dzienniki.cjs`) | admin | tak |
| `test_procesy_lista.py`, `test_zdrowie_dyskow.py`, `test_usuniecie_katalogu.py`, `test_procesy_dyski_przegladarka.py` | pełna lista procesów na żądanie (wybór, szukanie, limit, wątki jądra, walidacja, zasłanianie sekretów także krótkich i szukanie fragmentu sekretu, zakończenie procesu z listy prawdziwym procesem), `/proc/mdstat` i odczyt dysków (oceny, zapamiętanie, brak `smartctl`, alarmy macierzy i dysków), usunięcie zmierzonego katalogu do kosza (potwierdzenie nazwą, odmowy, dziennik) oraz scenariusze Chromium tej paczki (`przegladarka/procesy-dyski.cjs`) |
| `test_caddy_walidacja.py`, `test_strony_na_zadanie.py`, `test_witryny_linki_przegladarka.py` | opis błędów `caddy validate` (komunikaty próbne i, gdy jest program `caddy`, prawdziwe wyniki walidacji plików próbnych), „Sprawdź teraz” celu strony z atrapą sondy oraz scenariusze Chromium przejść Witryn Caddy, sprawdzenia ustawień, „Sprawdź teraz” i karty wizyty (`przegladarka/witryny-linki.cjs`) | admin | tak |
| `test_zapora_blokada.py`, `test_fail2ban.py`, `test_porty_dockera.py`, `test_konta_bezpieczenstwo.py`, `test_dostep_klucz.py`, `test_szablon_funkcje.py`, `test_bezpieczenstwo_przegladarka.py` | paczka bezpieczeństwa: blokada adresu w zaporze z atrapą ufw (pozycje IPv4 i IPv6) i bezpiecznikami (adres właściciela, serwery Danaco także z nazw domenowych i aliasów SSH, sieć prywatna, pętla zwrotna, wstrzymanie przy nierozwiązanej nazwie), odczyt i zdjęcie blokady Fail2ban, porty Dockera z gniazda próbnego, usunięcie konta (kosz, konta chronione, procesy) i ustawienie hasła (hasło poza dziennikiem, odpowiedzią, `repr` i argumentami polecenia), dodanie klucza SSH z `ssh-keygen` (atrapa i prawdziwy program), unikalność funkcji szablonu strony oraz scenariusze Chromium w `przegladarka/bezpieczenstwo.cjs` | admin | tak |
| `test_historia_napraw.py`, `test_nazwy_akcji.py`, `test_historia_napraw_przegladarka.py` | historia napraw: wybór napraw, łączenie serii kosza (dawne wpisy po jednym elemencie i paczki), filtry, jeden wpis dziennika na paczkę kosza; każda akcja zapisywana przez usługę ma nazwę w `NAZWY_AKCJI` strony; scenariusze Chromium historii napraw (`przegladarka/historia-napraw.cjs`) | admin | tak |
| `test_alarmy_dzialania.py`, `test_alarmy_dzialania_przegladarka.py` | wyciszanie alarmów (czas końca i limit doby, plik, akcje z oknem potwierdzenia i dziennikiem, dwa serwery ze wspólnym stanem zbiorczym, powiadomienia pomijają wyciszone), historia minionych alarmów oraz scenariusze Chromium (`przegladarka/alarmy-dzialania.cjs`) | admin | tak |
| `zrzuty_ekranu.py`, `test_zrzuty_ekranu.py`, `test_zrzuty_ekranu_przegladarka.py` | narzędzie zrzutów ekranu widoków i stanów (jasny, ciemny, telefon) oraz porównania piksel po pikselu (`python3 -m testy.zrzuty_ekranu zrob|porownaj|powtarzalnosc`), jego testy jednostkowe (PNG, próg, tolerancja, rozmiary, katalogi) i test powtarzalności w Chromium | admin | tak |
| `test_terminal.py`, `test_terminal_api.py`, `test_terminal_przegladarka.py` | terminal: prawdziwe PTY z powłoką próbną (wejście, wyjście, rozmiar, wznawianie, limity, wylogowanie, bezczynność, rozłączenie, sprzątanie procesów), trasy API i scenariusze Chromium | admin | tak |
| `test_wstrzymanie_pakietow.py`, `test_kosz_kopie_aktualizacje_przegladarka.py` | wstrzymanie pakietów (walidacja, opis, wykonanie z kontrolą stanu, blokada apt) oraz scenariusze Chromium opróżniania kosza, starszych sesji i dziennika kopii, wstrzymania pakietów i historii instalacji (`przegladarka/kosz-kopie-aktualizacje.cjs`; odczyty z prawdziwego kodu w pliku `kopie-aktualizacje.json`) | admin | tak |
| `test_pliki.py` | zapis atomowy plików stanu: losowy plik tymczasowy bez podążania za dowiązaniem | admin | tak |
| `test_config_nakladka.py` | nakładka kandydata konfiguracji: dowiązania w katalogu miejsca nie przenoszą zapisu poza kopię | admin | tak |
| `test_wyscigi_dowiazan.py` | wyścigi z dowiązaniami (człon ścieżki podmieniony między sprawdzeniem a operacją): operacje eksploratora i kosza, opróżnianie kosza, usunięcie zmierzonego katalogu do kosza, katalog domowy usuwanego konta, dopisanie klucza SSH; wspólne funkcje względem deskryptora katalogu | admin | tak |
| `repozytorium_probne.py` | pomoc testów repozytorium konfiguracji: prawdziwy git w katalogu testu z katalogiem narzędzi (wykaz wdrożenia, skrypty wdrożenia i testów) i wykonanie operacji `konfig-*` | admin | tak |
| `test_git_repozytorium.py`, `test_kontrola_skladni.py`, `test_repozytorium_konfiguracji.py`, `test_konfiguracja_api.py` | podgląd i edycja repozytorium konfiguracji: git na prawdziwym repozytorium (historia ze zmianą nazwy i scaleniem poddrzewa, różnice, zatwierdzenie jednego pliku, cofnięcie i konflikt, haki i monitor z konfiguracji repozytorium nieuruchamiane, wzorce w ścieżkach dosłowne, blokada), kontrola składni, operacje `konfig-*` (zapis z kontrolą wersji, ryzyka i potwierdzenia, testy i wdrożenie z narzędziami próbnymi, przywrócenie treści, wyścig z podmianą katalogu na dowiązanie), trasy `/api/konfiguracja/*` (sesja, pola, dziennik akcji, czasy), łańcuch `danaco-diagnostic pliki konfig-… -` i ustawienia `konfiguracja_git` | admin | tak |
| `dane/` | dane próbne (szablon strony używany w testach usługi) — opis w `dane/README.md` | admin | tak |
| `pomiar/` | scenariusze skryptu pomiaru czasu na stronie w przeglądarce (Playwright) — opis w `pomiar/README.md` | admin | tak |
| `test_aktualizacja_przegladarka.py` | samoczynna aktualizacja strony i propozycja powiadomień w Chromium (scenariusze `przegladarka/aktualizacja.cjs`, wolny, tylko z `DANACO_TESTY_PRZEGLADARKA=1`) | admin | tak |
| `przegladarka/` | scenariusze testu strony w przeglądarce (Playwright), w tym makieta „sprawdź dostęp” `dostep-probny.json` — opis w `przegladarka/README.md` | admin | tak |
| `e2e/` | test od początku do końca na prawdziwych serwerach (przedsionek) — opis w `e2e/README.md` | admin | tak |

## Sprzątanie
Testy piszą wyłącznie do katalogów tymczasowych (`tempfile`), usuwanych po zakończeniu testu; procesy próbne są
kończone w sprzątaniu testu.
