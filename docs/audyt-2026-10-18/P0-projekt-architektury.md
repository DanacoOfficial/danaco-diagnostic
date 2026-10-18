# P0 — Projekt docelowej architektury programu danaco-diagnostic

| Pole | Wartość |
|---|---|
| Stan wyjściowy | commit `240fe30` (gałąź `danaco_worktree/cool-bell-27z0bm`), 18.10.2026 |
| Źródła | `docs/audyt-2026-10-18/00-rozpoznanie.md`, `01-testy-bazowe.md`, pełne odczyty `README.md`, `app/README.md`, `app/szablon/*/README.md`, `app/testy/README.md`, `__main__.py`, `usluga.py`, `serwer.py`, `stan.py`, `kontekst.py`, `ustawienia.py`, `akcje.py`, `skladanie_interfejsu.py`, `strona.py`, `index.html`, `wspolne/{rejestr-obszarow,trasy,uruchomienie,stale,widoki,pakiet-na-zadanie}.js`, nagłówki 182 modułów, graf importów (AST), instalator, narzędzie wydań |
| Autor | projektant architektury (sesja audytu 18.10.2026) |
| Odbiorcy | właściciel (rozdział H), planista naprawy (F, G), dziesięciu wykonawców W1–W10 (C, D, E, G) |
| Twarde ograniczenia | Python wyłącznie z biblioteki standardowej (`/usr/bin/python3`, 3.13); bez bundlera JS; strona składana przez Pythona do jednego pliku; CSP bez źródeł zewnętrznych; kontrakt zewnętrzny bez zmian (ścieżki `/api/...`, `GET /api/stan`, lista akcji, podpolecenia, `ustawienia.json`, pliki w katalogu sekretów i danych, jednostki systemd, polecenia instalatora i narzędzia wydań); wszystko po polsku; każdy katalog z `README.md` (Cel / Kto korzysta / Wykaz / Sprzątanie); testy zielone po każdym etapie; `ruff check app` czysty jako bramka |

Słowa zakazane z decyzji właściciela z 17.10.2026 nie pojawiają się w tym dokumencie (także jako cytaty identyfikatorów); identyfikatory
z zakazanymi słowami są opisane jako „identyfikatory z zakazanym słowem” i wykrywane poleceniem z załącznika Z.3.

## 0. Streszczenie

1. Program jest poprawny funkcjonalnie, ale nie ma architektury: 182 moduły w jednym płaskim pakiecie, warstwy istnieją tylko w głowach autorów sesji, a granice domen widać wyłącznie po przedrostkach nazw.
2. Trzy moduły spajają wszystko: `kontekst.py` (95 modułów-klientów), `uwierzytelnianie.py` (82, z czego 74 wyłącznie po wyjątek `BladAkcji`) i `ustawienia.py` (82); zbieracze stanu zależą od modułu haseł, a `stan.py` od zaplecza Danaco Config.
3. `serwer.py` (1 952 wiersze, jedna klasa, ~190 tras budowanych przy każdym żądaniu, 144 kody błędów wszystkich domen) i `usluga.py` (25 współpracowników, 13 lambd `lambda: self.ustawienia`, 6 pętli wątków) są centrami, które każda zmiana musi dotknąć.
4. Docelowo pakiet ma 8 warstw w podpakietach: `rdzen` → `ustawienia` → `wspolne`/`interfejs` → `zbieracze` → `domeny/<17 domen>` → `akcje` → `http` → `usluga`/`polecenia`, z regułą „import tylko w dół, między domenami tylko przez `__init__`”, pilnowaną testem architektury.
5. `serwer.py` rozpada się na `http/` (rejestr tras deklarowanych przy module, jeden mechanizm sesji, źródła, limitów i błędów oraz 19 modułów tras po domenach), `usluga.py` na `usluga/` (kompozycja współpracowników, żywe ustawienia, pętle wątków, próbka, watchdog), a akcje i odczyty zdalne dostają po jednym protokole i jednym wykonawcy lokalnie/SSH.
6. Danaco Config zostaje w tym repozytorium jako domena `domeny/konfiguracja_code_cli/` z pięcioma podpakietami i publicznym API w `__init__`; narzędzia (koszty, zlecenia, wydania, konta modelu, dostępy, Danaco Too) stają się osobnymi domenami o polskich nazwach.
7. Interfejs: 126 komponentów trafia do 14 katalogów grupowych bez zmiany nazw komponentów (poza 6 narzędziami z angielskimi nazwami), kolejność arkuszy i modułów przechodzi z ręcznego `index.html` do jawnego manifestu `szablon/manifest.json` (nazwy, nie ścieżki), z którego generator tworzy `index.html` i który test porównuje z plikiem; kolejność kaskady staje się jawna i testowalna.
8. Testy odbijają strukturę pakietu (`jednostkowe/`, `integracyjne/`, `kontraktowe/`, `architektura/`, `przegladarkowe/`), a kontrakt zewnętrzny zamraża zestaw plików JSON porównywanych z kodem (trasy z wymaganiami sesji, akcje, podpolecenia, pola ustawień, kody błędów, kształt stanu, pliki danych, jednostki systemd).
9. README (258 KB) dzieli się na 14 dokumentów w `dokumentacja/`, a `docs/` wchodzi do `dokumentacja/audyty/`; `pyproject.toml` niesie tylko metadane i reguły ruff (bez zależności).
10. Migracja ma 6 etapów z zielonymi testami po każdym (bramki → podpakiety z aliasami tożsamościowymi → rozbicie HTTP i usługi → interfejs → testy i dokumentacja → usunięcie aliasów) i jest podzielona na 10 rozłącznych pakietów prac W1–W10 (łącznie ok. 52–62 osobodni, ok. 7 dni kalendarzowych równolegle plus 2–3 dni scalania), z jawnie wskazanymi plikami styku i jednym właścicielem każdego z nich.

## A. Diagnoza architektoniczna z dowodami

| Nr | Co jest nie tak | Dowód (plik:wiersz, liczby) | Dlaczego szkodzi |
|---|---|---|---|
| A1 | Brak warstw: jeden płaski pakiet, granice domen tylko po przedrostkach | 182 moduły w `app/danaco_diagnostic/`; przedrostki `config_` (32 moduły, 9 999 wierszy), `odwiedziny_` (6), `asystent_` (8), `dostepy_` (4), `strony_` (5), `orders`/`releases`/`costs`; brak jednego `__init__.py` podpakietu | Nowy wykonawca nie wie, co wolno importować; każdy moduł może sięgnąć do każdego, więc sprzężenia rosną bez oporu |
| A2 | Sprzężenie przez wyjątek: `BladAkcji` leży w module haseł i sesji | `uwierzytelnianie.py:68 class BladAkcji`; 82 moduły importują `uwierzytelnianie`, 74 z nich wyłącznie `BladAkcji` (załącznik Z.1); zbieracz `procesy.py:20` zależy od modułu haseł | Zbieracze i domeny zależą od warstwy logowania; nie da się testować ani przenosić modułów bez ciągnięcia całej autoryzacji |
| A3 | `kontekst.py` jako worek narzędzi | 95 modułów-klientów; importowane nazwy: `Kontekst` 73, `iso` 44, `BladZrodla` 41, `SRODOWISKO_POLECEN` 20, `unix_z_iso` 16, `czas_trwania` 12, `czas_lokalny` 9, `bajty_tekst` 5, `liczba_z_nazwa` 5 (Z.1); w jednym pliku: kontekst próbki (`:65`), uruchamianie poleceń (`:36`), czas (`:107`), polskie formy gramatyczne (`:133`) | Zmiana formatowania tekstu dotyka modułu kontekstu próbki; `Kontekst` ma pola domenowe (`sekcja_stron`, `czy_sesja_aktywna`, `polecenie_sasiada`), więc rdzeń zna domeny |
| A4 | `serwer.py` — jedna klasa na wszystko | 1 952 wiersze; `class Obsluga` (`:302`) z ~170 metodami; `_trasy()` (`:1661–1800`) buduje słownik ~190 wpisów przy każdym żądaniu (`_obsluz`, `:1824`); `STATUSY_BLEDOW` (`:89–234`) 144 kody wszystkich domen (`stalwart-*`, `terminal-*`, `git-*`, `cloudflare-*`); limity rozmiaru z komentarzami o Caddy (`:35–60`); `_config_odczyt` (`:1306–1366`) to drabinka 25 `elif`; jedyny rejestr domenowy to `**danaco_too.trasy(self)` (`:1787`); każda trasa sama woła `_wymagaj_sesji` | Każdy pakiet prac musi edytować ten sam plik (konflikty scalania); wymaganie sesji i limit treści są rozproszone po 170 metodach i nieweryfikowalne hurtem; kody błędów domen są w HTTP, więc domena nie da się użyć bez HTTP |
| A5 | `usluga.py` — bóg-obiekt i ręczny cykl życia | `class Usluga` (`:73`): 25 współpracowników w `__init__` (`:74–114`), 13× `lambda: self.ustawienia` (gorące przeładowanie przez lambdę), a `zmien_ustawienia` (`:343–348`) ręcznie podmienia tylko 5 obiektów; 6 pętli wątków (`:234–311`) z powtórzonym szablonem `while not self._zatrzymaj…`; logika domen w cyklu życia (`_katalog_terminala`, `po_zmianie_kosza`, `_sprzatnij_punkty_kopii`) | Dodanie współpracownika = edycja pliku styku; dwa sposoby na żywe ustawienia (lambda i podmiana) to źródło błędów po „Dodaj serwer”; wątki nie mają wspólnej obsługi błędów, odstępu i nazwy |
| A6 | Cykle importów (5 silnie spójnych składowych) | `eksplorator`↔`kosz_wpisy` (`eksplorator.py:1239` import w funkcji); `adresy_wlasciciela`↔`odwiedziny_klasyfikacja` (`adresy_wlasciciela.py:32`); `uslugi`→`zarzadzanie_uslugami`→`zadania_szczegoly`→`zadania`→`uslugi` (`zarzadzanie_uslugami.py:318,333` importy leniwe); `config_katalog`↔`config_zmiany` (`config_katalog.py:578`); `config_zasoby`↔`dostepy_akcje` (`config_zasoby.py:68`) | Cykle wymuszają importy w funkcjach, uniemożliwiają podział na pakiety i mylą kolejność inicjalizacji |
| A7 | Odwrócone zależności: zbieracze stanu zależą od akcji i domen | `uslugi.py:9,52,157` importuje `zarzadzanie_uslugami` (akcje); `alarmy.py:11,668` importuje `wyciszenia_alarmow` (akcja); `stan.py:62` woła `config_raport.sekcja_stanu` (Danaco Config); `system.py:12` importuje `eksplorator` po stałą `WZORZEC_KORZENIA_DANACO`; `asystent.py:31` importuje `akcje.AKCJE, WALIDATORY_CELU` | Polecenie `danaco-diagnostic stan` ciągnie zaplecze Danaco Config i akcje; nie da się zbudować „lekkiego” zbieracza ani testować go osobno |
| A8 | Duplikaty zamiast wspólnego rdzenia | `NAKLADKA` w `pliki_serwerow.py:27` i `zadania_szczegoly.py:31`; `ARGUMENT_PARAMETROW` w `pliki_serwerow.py:29` i `odczyty_zarzadzania.py:50`; `teraz_iso` w `costs.py:63`, `orders.py:89`, `releases.py:116`; `zapisz_json_atomowo` w `orders.py:107` i `releases.py:132` obok `pliki.zapisz_atomowo`; `_czytaj_json` w `costs.py:67` i `releases.py:125`; `SRODOWISKO_POLECEN` w `kontekst.py:16` i `kosz_wpisy.py:66`; cztery osobne implementacje „wykonaj lokalnie przez `systemd-run` albo zdalnie przez `ssh`+`sudo`” (`pliki_serwerow`, `odczyty_zarzadzania`, `zadania_szczegoly`, `poczta_serwerow`) | Poprawka bezpieczeństwa (np. ponowienie przy kodzie 255, wykrycie starszej wersji programu) musi być zrobiona w czterech miejscach |
| A9 | Dwa protokoły akcji | Rdzeń akcji jako metody `Akcje._przygotuj_*`/`_wykonaj_*` (`akcje.py:628–1208`, 1 254 wiersze) obok protokołu modułowego `waliduj_cel`/`przygotuj`/`wykonaj` z `akcje_zarzadzania.MODULY` (`akcje_zarzadzania.py:12–38`) | Dodanie akcji wymaga znajomości dwóch konwencji; `akcje.py` jest plikiem styku dla procesów, maszyn, pamięci, restartu, dostępu, aktualizacji i połączeń |
| A10 | Nazwy angielskie wbrew regule „wszystko po polsku” | moduły `costs`, `orders`, `orders_actions`, `orders_supervision`, `releases`, `releases_actions`, `hook_engine`, `config_hooks`, `config_accounts*`, `config_limits`, `danaco_code_cli_sessions`; funkcje `evaluate`, `validate`, `build_hooks`, `read_document`, `runtime_state`, `set_kill_switch`, `resume_rule`, `make_engine`, `background_agents`, `mask_text`, `read_accounts`, `validate_rules`; stałe `REVEAL`, `SET`, `CHECK`, `KILL_SWITCH`, `RESUME`; klasy `RuleEngine`, `FakeHookEngine`, `CliHookEngine`; 119 wystąpień zakazanego słowa nr 1 w identyfikatorach i komentarzach kodu (Z.3) | Niespójne słownictwo w kodzie, testach i dokumentacji; teksty z zakazanymi słowami mogą przeciec do interfejsu |
| A11 | `ustawienia.py` jako plik wszystkich domen | 1 166 wierszy, 17 klas i 37 funkcji walidacji; stałe domen w rdzeniu (`WITRYNY_DOMYSLNE`, `ALIASY_DOMYSLNE`, `ETAPY_NEXUSA_1_0`, `KLUCZ_GOOGLE_DOMYSLNY`, `KATALOG_PROGRAMOW`); konflikty scalania w tym pliku są udokumentowane (`docs/zaleglosci.md`, gałąź `naprawy-2026-10-p5a`) | Każda domena zmienia jeden plik; walidacja odwiedzin leży obok walidacji mowy asystenta |
| A12 | Interfejs: punkt montowania jako ukryta zależność | `index.html`: 112 `<link rel="stylesheet">`, 81 `<script type="module">`, 25 kontenerów wpisanych ręcznie; kolejność arkuszy znacząca (`szablon/README.md`: „odtwarza kolejność reguł dawnego, jednoplikowego arkusza”); wszystkie 110 arkuszy komponentów w jednej warstwie `@layer aplikacja`; 4 pakiety na żądanie wpisane ścieżkami w Pythonie (`skladanie_interfejsu.py:28–48`) | Przesunięcie jednego wpisu zmienia wygląd bez ostrzeżenia; brak testu kolejności; dodanie komponentu wymaga edycji trzech miejsc (katalog, `index.html`, Python) |
| A13 | Interfejs: moduły wspólne znają komponenty, a komponenty-szkielet znają wszystkie domeny | 18 z 30 modułów `wspolne/` importuje komponenty (`rysowanie-widoku.js` 24 komponenty, `widoki.js` 16, `trasy.js:3` → `komponenty/odwiedziny/odwiedziny-adresy.js`); `naglowek` → asystent, odwiedziny, poczta, strony, szukaj; `okno-naprawy` → dostep, kontenery, maszyny, procesy, sesje-claude, uslugi; `szczegoly` → 16 komponentów; `historia-napraw` → 19 komponentów (Z.2) | Każdy nowy widok dotyka `wspolne/widoki.js`, `trasy.js` i `rysowanie-widoku.js`; pakiety na żądanie muszą „pożyczać” symbole z programu głównego (`SYMBOLE_PAKIETOW`) |
| A14 | Interfejs: płaskie 126 katalogów, braki w spójności | 10 komponentów bez `.js` (same style), 10 bez `.css`; `komponenty/uwierzytelnienia/` bez `README.md`; nazwy angielskie `config-costs`, `config-orders`, `config-releases`, `config-accounts`, `config-hooks` dla widoków spoza Danaco Config; duplikat funkcji `kluczSzkicu`/`zapiszSzkic` w programie głównym i pakiecie (`01-testy-bazowe.md`) | Czytelnik nie odróżnia elementu podstawowego od widoku domeny; walidator klas po przedrostku działa, ale struktura nie pomaga |
| A15 | Testy: 204 pliki płasko, pomoce zmieszane z testami, zależności między testami | `testy/`: 211 wpisów; 10 modułów pomocy obok `test_*`; `test_serwer.py` importuje `test_akcje.FalszywiSasiedzi`, `test_powiadomienia_push`, `test_uwierzytelnianie`; `testy/__init__.py` globalnie podmienia `sasiedzi._dziala_jako_root`; 46 testów zakłada konto systemowe `admin`; README testów ma wiersze „testy: xyz” bez treści | Nie ma podziału jednostkowe/integracyjne/kontraktowe; test kontraktu API nie istnieje (jest tylko `test_nazwy_akcji.py` jako przykład dobrego testu kontraktowego) |
| A16 | Dokumentacja: README jako specyfikacja, kontrakt, instrukcja i dziennik naraz | `README.md` 258 KB, rozdziały: „Akcje” 68 KB, „Zarządzanie serwerem” 24 KB, „Danaco Config” 20 KB, „API HTTP” 14 KB; dwa katalogi dokumentów (`docs/` po angielsku i `dokumentacja/`); `dokumentacja/rozbudowa.md` 1 249 wierszy dziennika | Właściciel nie znajdzie kontraktu bez przewijania 1 700 wierszy; decyzje właściciela są rozsiane po README i dzienniku |
| A17 | Bramki i narzędzia | `ruff check app`: 12 błędów na `main`, linter poza wydaniem; brak `pyproject.toml`; `except Exception`/`BaseException` 65 razy, `noqa` 40; walidator interfejsu poza repozytorium (`danaco-diagnostic-wydanie:106`); `rownolegle.py:97` zakłada płaski katalog `test_*_przegladarka.py` | Jakość zależy od dyscypliny sesji, nie od bramki |
| A18 | Wyjątki bez wspólnej podstawy i mapowanie po tekstach | 10 klas wyjątków (`BladAkcji`, `BladZrodla`, `BladPolecenia`, `BladLimituCzasu`, `BladUstawien`, `BladPliku`, `BladKosztow`, `BladZlecen`, `BladWydania`, `BladToo`, `BladDostepu`) bez wspólnej klasy bazowej; HTTP mapuje kod tekstowy → status w jednym słowniku (`serwer.py:89`) | Domena nie może zadeklarować własnego kodu bez edycji `serwer.py`; brak gwarancji, że każdy kod ma status |

Co jest dobre i zostaje: `Kontekst` z `wykonawca` (polecenia bez powłoki, podmieniane w testach), `bezpiecznie()` jako granica błędu zbieracza, zapis atomowy w `pliki.py`, protokół modułu akcji z `OpisAkcji`, rejestr obszarów po stronie przeglądarki (`rejestr-obszarow.js`), składanie strony przez Pythona z pamięcią odcisków, pakiety na żądanie, `test_nazwy_akcji.py` jako wzór testu kontraktowego, README w każdym katalogu, `danaco_too.trasy()` jako zarodek rejestru tras po domenach.

## B. Zasady docelowe

### B.1 Warstwy i reguły zależności

| Warstwa | Pakiet | Zawartość | Może importować |
|---|---|---|---|
| 0 | `rdzen/` | błędy, dziennik, zapis atomowy, kontekst próbki, czas, teksty polskie, uruchamianie poleceń, maskowanie sekretów, uprawnienia procesu, pamięć procesu, opis akcji, adresy IP, wersja | tylko `rdzen` i bibliotekę standardową |
| 1 | `ustawienia/` | model ustawień, wartości domyślne, walidacja po domenach, wczytanie | warstwa 0 |
| 2 | `wspolne/`, `interfejs/` | dostęp do systemu bez wiedzy o domenach (systemd, Caddy, DNS, WireGuard, ACL, git, SMTP, bezpieczne ścieżki, zasady kosza) i wiedza o Danaco (obiekty krytyczne, opisy usług, harmonogramy, konta tokenów); składanie strony | warstwy 0–1 i własna |
| 3 | `zbieracze/` | sekcje stanu serwera, trend, alarmy, złożenie stanu | warstwy 0–2 i własna |
| 4 | `domeny/<domena>/` | logika jednej domeny: odczyty na żądanie, akcje, wątki domeny, pliki danych domeny | warstwy 0–3, własna domena bez ograniczeń; inne domeny **wyłącznie** przez `domeny/<inna>/__init__.py` (publiczne API) |
| 5 | `akcje/` | rejestr akcji i odczytów, orkiestracja (`Akcje`), polecenia podpisane, historia napraw | warstwy 0–4 |
| 6 | `http/` | serwery HTTP, obsługa żądania, rejestr tras, błędy i limity, trasy po domenach | warstwy 0–5 |
| 7 | `usluga/`, `polecenia/` | kompozycja współpracowników, cykl życia wątków, polecenia CLI | wszystko |

Reguły:
1. Import tylko „w dół” (do warstwy o niższym albo równym numerze); w warstwie 4 między domenami tylko przez `__init__.py` domeny docelowej; brak cykli na poziomie modułów. Pilnuje test `testy/architektura/test_warstwy.py` (graf importów z AST, macierz dozwolonych kierunków, lista domen) i `test_cykle.py` (Tarjan; dopuszczalny zbiór cykli pusty).
2. Zależność „w górę” jest dozwolona tylko przez wstrzyknięcie wywołania do `Kontekst` albo przez konstruktor współpracownika w `usluga/kompozycja.py`. Istniejące wstrzyknięcia: `Kontekst.sekcja_stron`, `czy_sesja_aktywna`, `polecenie_sasiada`, `postep`. Nowe: `Kontekst.sekcja_konfiguracji_code_cli` (zastępuje `stan.py:62`), `Asystent(akcje_dostepne=…, waliduj_cel=…)` (zastępuje `asystent.py:31`), rejestr rodzajów zasobów w `konfiguracja_code_cli.zasoby.rejestr_rodzajow` (zastępuje `config_zasoby.py:68`).
3. Każdy podpakiet ma `__init__.py` z docstringiem (jedno zdanie: co to za warstwa) i — w domenach — jawną listą `__all__` publicznego API. Nazwy prywatne modułu (`_odmowa`) nie są importowane z innego pakietu (dziś `odczyty_zarzadzania.py` importuje `zadania_szczegoly._odmowa`).
4. Moduł zna tylko swoją domenę danych: pliki w `data/<domena>/` i w katalogu sekretów zapisuje wyłącznie moduł domeny (nie HTTP, nie usługa). Nazwy plików danych są stałymi modułu domeny i są spisane w kontrakcie (`testy/kontraktowe/kontrakt/pliki-danych.json`).

### B.2 Granice domen

| Domena (`domeny/…`) | Odpowiada za | Kontrakt zewnętrzny, którego pilnuje |
|---|---|---|
| `wlasciciel` | hasło, sesje strony, tokeny akcji, podpisy między serwerami, logowanie dwuetapowe, klucze dostępu WebAuthn, profil, subskrypcje push, adresy logowań | `/api/sesja/*`, `/api/profil/*`, pliki `wlasciciel.json`, `blokada-hasla.json`, `nonce`, `sesje.json`, `vapid.key`, `adresy-wlasciciela.json` |
| `serwery` | sąsiedzi (stan, polecenia podpisane, SSH), wspólny wykonawca lokalnie/SSH, dodawanie i usuwanie serwerów, test i naprawa połączeń, tunel | `/api/serwery/*`, `/api/wewnetrzne/akcja`, `/api/polaczenia/testuj`, `servers-key`, `ssh-<konto>/<serwer>` |
| `pliki` | eksplorator, kosz w eksploratorze, kopiowanie, pakowanie, właściwości, uprawnienia, punkty kopii, katalog terminala, historia ścieżki, łańcuch wykonawcy operacji | `/api/pliki/*`, `/api/kosz/*`, `/api/kopie/punkt/*`, podpolecenie `pliki`, operacje `lista … konfig-*` |
| `zarzadzanie` | konta serwera, zapora, Fail2ban, porty Dockera, kontenery, witryny Caddy, dziennik systemowy, dyski na żądanie, lista procesów, usługi systemd (akcje), zadania (szczegóły i akcje), klucze SSH i dostęp, akcje na procesach, maszynach, pamięci i restarcie, sesje Code CLI, tokeny GitHub | `/api/zarzadzanie/odczyt`, `/api/zadania/szczegoly`, `/api/procesy/porzadek`, `/api/dostep/sprawdz`, `/api/maszyny/wyniki*`, podpolecenia `zarzadzanie-odczyt`, `zadania-szczegoly`, `code-cli-sessions-dry-run`, większość listy akcji |
| `aktualizacje` | zadanie instalacji (`aktualizuj`), akcje aktualizacji, wstrzymanie pakietów | podpolecenie `aktualizuj`, akcje `sprawdz-aktualizacje`, `aktualizuj-*`, `wstrzymaj-pakiet`… |
| `alarmy` | wyciszenia (akcje), powiadomienia e-mail i push o alarmach | akcje `wycisz-alarm`, `zdejmij-wyciszenie-alarmu`, plik `wyciszenia-alarmow.json`, `powiadomienia-alarmow.json` |
| `strony` | sprawdzanie stron i usług firmy, cele, sondy, historia dostępności, „Sprawdź teraz” | `/api/strony/szczegoly*`, odczyt `strona-sprawdzenie`, `data/strony/` |
| `odwiedziny` | zbieranie z dzienników Caddy, baza SQLite, klasyfikacja ruchu, geolokalizacja, Search Console, zapytania | `/api/odwiedziny/*`, podpolecenie `odwiedziny`, `data/odwiedziny/` |
| `poczta` | klient Stalwart, operacje na poczcie, przekazywanie Cloudflare, wykonanie na serwerze poczty | `/api/poczta/*`, podpolecenie `poczta` |
| `asystent` | proces Code CLI na koncie właściciela, rozmowy, załączniki, ustawienia, mowa | `/api/asystent/*`, podpolecenie `asystent`, `data/asystent/` |
| `terminal` | PTY, konsole z modelu dostępów, wznawianie | `/api/terminal/*`, `/terminal.js` |
| `repozytorium_konfiguracji` | podgląd, historia, edycja, cofanie i wdrożenie plików `/<serwer>/danaco-config` | `/api/konfiguracja/*`, operacje `konfig-*` |
| `konfiguracja_code_cli` | zaplecze zakładki Danaco Config: miejsca, zasoby, uruchomienia i zgodność, hooki, wersje Code CLI, synchronizacja, publikacja | `/api/danaco-config/*`, akcje `zapisz-konfiguracje-miejsca`…, `data/danaco-config/` |
| `konta_modelu` | konta modelu Danaco Official, tokeny, reguły przełączania, logowanie OAuth | `/api/model-accounts`, akcje kont modelu |
| `koszty` | agregacja kosztów, cennik, limity ze schematu, alarmy 80 %/100 % | `/api/costs/*`, podpolecenie `koszty`, jednostka `danaco-diagnostic-costs.*`, `data/costs/`, `data/kontrole/koszty.json` |
| `zlecenia` | Centrum zleceń: odczyt stanu agentów, akcje, nadzór | `/api/orders/*`, `data/kontrole/zlecenia.json` |
| `wydania` | wydania z panelu: stan, kontrola, podgląd, postęp, zadania `systemd-run` | `/api/releases/*`, `releases/rollback/zadania/` |
| `dostepy` | model dostępów, klucze, skutki w danaco-config, ProxyCommand do komputera | `/api/dostepy`, podpolecenie `dostep-komputera`, akcje `dostepy-*` |
| `danaco_too` | stan rdzenia Too, akcje, rozmowa | `/api/danaco-too/*` |

Nazwy ścieżek API i pól JSON pozostają angielskie tam, gdzie są dziś (`/api/model-accounts`, `/api/releases/state`, `/api/orders/list`, `/api/costs/usage`, pola `engine` w odpowiedzi rozpoznawania mowy itp.) — to kontrakt zewnętrzny; polskie są nazwy pakietów, modułów, funkcji i klas, które je obsługują.

### B.3 Słownik nazw (angielskie → polskie)

Zasada: angielskie zostają tylko nazwy własne i cudze API (Code CLI, Caddy, systemd, WebAuthn, OAuth, GitHub, Stalwart, Cloudflare, pola cudzych formatów JSON, zmienne środowiskowe). „Hook” jest pojęciem Code CLI i zostaje w formie spolszczonej „hook/hooki” (jak dziś w interfejsie i README). Przedrostek komponentów `config-` pochodzi od nazwy własnej zakładki „Danaco Config” i w tej iteracji zostaje (decyzja H1); angielskie nazwy widoków spoza Danaco Config są zmieniane.

| Dziś | Docelowo | Uwaga |
|---|---|---|
| `config_*` (moduły) | `domeny/konfiguracja_code_cli/<podpakiet>/<nazwa>.py` bez przedrostka | ścieżki `/api/danaco-config/*` i `data/danaco-config/` zostają |
| `costs` | `domeny/koszty/koszty.py` | `/api/costs/*` zostaje; nazwy kart w adresie `#/koszty` już polskie |
| `config_limits` | `domeny/koszty/limity.py` | plik `limits.json` i `limits.schema.json` to cudzy format (część A) |
| `orders`, `orders_actions`, `orders_supervision` | `domeny/zlecenia/{zlecenia,akcje,nadzor}.py` | akcje `run-order`… zostają jako teksty kontraktu; stałe Pythona już polskie (`URUCHOM`, `WSTRZYMAJ`) |
| `releases`, `releases_actions` | `domeny/wydania/{wydania,akcje}.py` | akcje `release-prepare`… zostają |
| `config_accounts`, `_akcje`, `_oauth` | `domeny/konta_modelu/{konta,akcje,oauth}.py` | stałe `REVEAL`→`ODSLON`, `SET`→`USTAW`, `CHECK`→`SPRAWDZ`, `OAUTH_START`→`OAUTH_POCZATEK`, `OAUTH_FINISH`→`OAUTH_KONIEC`; wartości tekstowe akcji bez zmian |
| `config_hooks`, `config_hooks_akcje`, `hook_engine`, `config_hooki_zainstalowane` | `domeny/konfiguracja_code_cli/hooki/{reguly,akcje,adapter,zainstalowane}.py` | `RuleEngine`→`AdapterRegul`, `CliHookEngine`→`AdapterRegulCli`, `FakeHookEngine`→`AtrapaRegul`; `evaluate`→`ocen`, `validate`→`sprawdz`, `validate_schema`→`sprawdz_schemat`, `normalize_rule`→`znormalizuj_regule`, `build_hooks`→`zbuduj_zmiane`, `read_document`→`wczytaj_dokument`, `read_hooks`→`wczytaj_hooki`, `runtime_state`→`stan_wykonania`, `risk`→`ryzyko`, `needs`→`potrzeby`, `rule_differences`→`roznice_regul`, `text_diff`→`roznice_tekstu`, `requires_password`→`wymaga_hasla`, `make_engine`→`utworz_adapter`, `apply_operations`→`zastosuj_operacje`, `scope`→`zasieg`, `journal`→`dziennik_wykonan`, `notifications`→`powiadomienia`, `trial`→`proba`, `set_kill_switch`→`wlacz_wylacznik_awaryjny`, `resume_rule`→`wznow_regule`, `events`→`zdarzenia`, `schema`→`schemat`, `registrations`→`rejestracje`, `protected_targets`→`cele_chronione`; `KILL_SWITCH`→`WYLACZNIK_AWARYJNY`, `RESUME`→`WZNOW`; pole odpowiedzi `engine` zostaje (kontrakt) |
| `danaco_code_cli_sessions` | `domeny/zarzadzanie/sesje_code_cli.py` | podpolecenie `code-cli-sessions-dry-run` zostaje |
| `costs.background_agents` | `agenci_w_tle` | |
| `config_accounts.helper/mask/mask_text/read_documents/read_accounts/validate_rules/build_accounts/validate_token_secret` | `pomocnik/zamaskuj/zamaskuj_tekst/wczytaj_dokumenty/wczytaj_konta/sprawdz_reguly/zbuduj_zmiane_kont/sprawdz_sekret_tokenu` | |
| identyfikatory z zakazanym słowem nr 1: w `orders.py` funkcja zwracająca program zespołu i jego polecenie, w `config_hooks.py` fabryka adaptera i nazwa hooka, w `akcje_zarzadzania.py` komentarz | `program_zespolu`, `polecenie_programu_zespolu`; w hookach `adapter_cli`, `FABRYKA_ADAPTERA`, `POLECENIE_HOOKA` | pełna lista: polecenie z Z.3; cudze nazwy (`hook_rules.py`, moduł rozpoznawania mowy) zostają |
| `system.py` | `zbieracze/zasoby.py` | unika kolizji z nazwą pakietu systemowego i z pojęciem „system” w stanie |
| `poczta.py` (SMTP) | `wspolne/email_smtp.py`; `wiadomosci.py` → `wspolne/wiadomosci_email.py` | zwalnia nazwę `poczta` dla domeny zarządzania pocztą |
| `jednostki.py` | `wspolne/jednostki_systemd.py` | |
| komponenty `config-costs`, `config-orders`, `config-releases`, `config-accounts`, `config-dostepy`, `config-hooks` | `koszty`, `zlecenia`, `wydania`, `konta-modelu`, `dostepy`, `hooki` | zmiana przedrostka klas CSS i selektorów testów (etap 3c, W8) |
| `docs/` | `dokumentacja/audyty/` | decyzja H2 |

### B.4 Rozmiar i kształt modułu

| Reguła | Wartość | Jak pilnowana |
|---|---|---|
| Długość modułu | cel ≤ 600 wierszy, granica 800 (wyjątki wymienione w `testy/architektura/test_rozmiary.py` z terminem podziału) | test architektury (etap 5 bramka) |
| Długość funkcji | ≤ 60 wierszy treści, złożoność McCabe ≤ 12 | ruff `C901` (`mccabe.max-complexity = 12`), `PLR0915` (`max-statements = 60`) — w etapie 0 jako ostrzeżenie w raporcie, od etapu 5 bramka |
| Klasa | ≤ 25 metod publicznych; klasa HTTP nie ma metod tras | test architektury |
| Moduł trasy HTTP | ≤ 300 wierszy; jedna trasa = jedna funkcja ≤ 30 wierszy | przegląd + `PLR0915` |
| Importy | `from . import x` tylko wewnątrz pakietu; między pakietami importy jawne nazw lub modułów (`from ..rdzen.bledy import BladAkcji`); bez importów w funkcjach (wyjątek: polecenia CLI ładujące domenę na żądanie, oznaczone komentarzem) | ruff `I` (porządek), test cykli |
| Nazewnictwo | moduły i funkcje `snake_case` po polsku bez znaków diakrytycznych, klasy `PascalCase`, stałe `WIELKIE`; komponenty `kebab-case` | ruff `N` (wybrane), `test_slownictwo.py` (lista angielskich słów zakazanych w identyfikatorach publicznych: `get, set, read, write, build, validate, state, engine, check, run, list, config` jako całe wyrazy; lista wyjątków z uzasadnieniem) |

### B.5 Obsługa błędów

1. Jedna hierarchia w `rdzen/bledy.py`: `BladProgramu(Exception)` z polami `kod`, `komunikat`, `dodatkowe`; podklasy `BladAkcji` (odmowa dla klienta; nazwa zostaje, bo występuje w 80 plikach testów), `BladZrodla`, `BladPolecenia(BladZrodla)`, `BladLimituCzasu(BladPolecenia)`, `BladUstawien`, `BladPliku(BladAkcji)` (kod + komunikat jak dziś). Wyjątki domen (`BladKosztow`, `BladZlecen`, `BladWydania`, `BladToo`, `BladDostepu`) dziedziczą z `BladAkcji`, więc HTTP mapuje je bez `try/except` w każdej trasie (dziś `serwer.py:1395` tłumaczy `BladWydania` ręcznie).
2. Kody błędów należą do domen: każda domena deklaruje `KODY_BLEDOW: dict[str, HTTPStatus]` w `__init__.py`; `http/bledy.py` scala je i test kontraktowy sprawdza, że scalona tabela równa się zamrożonej (`kody-bledow.json`, 144 pozycje) i że żaden kod nie ma dwóch statusów.
3. `except Exception` tylko na granicach: pętla wątku (`usluga/watki.py`), `bezpiecznie()` zbieracza, `http/obsluga.py` (jedno miejsce), `polecenia/__init__.py` (CLI), pętle domen (odwiedziny, przechwytywanie, nadzór). Lista dozwolonych miejsc w `testy/architektura/test_wyjatki.py` (dziś 65 wystąpień → cel ≤ 15, każde z `# noqa: BLE001 — powód`).
4. Komunikat wyjątku jest po polsku i nadaje się dla właściciela; szczegóły techniczne idą do dziennika przez `dziennik.blad_zrodla(zrodlo, blad)`, nigdy do odpowiedzi HTTP.

### B.6 Dziennik

`rdzen/dziennik.py` zostaje jednym obiektem `dziennik`. Reguły: wpisy `dziennik.akcja(...)` (dziennik akcji `akcje-RRRR-MM.jsonl`) wolno pisać tylko z warstwy `akcje/` i z modułów akcji domen — nie z HTTP (dziś `serwer.py` pisze w `_dziennik_poczty`, `_dziennik_asystenta`, `_pliki_zmiana`, `_config_hooki_zapis`; te wpisy przechodzą do serwisów domen, a trasa tylko woła serwis). Identyfikator źródła w `blad_zrodla` to `<warstwa>:<domena>:<moduł>` (np. `http:pliki:wyslij`). Test `test_nazwy_akcji.py` zostaje i przenosi się do `testy/kontraktowe/`.

### B.7 Zapis atomowy i pliki danych

Każdy zapis pliku stanu, danych lub sekretów idzie przez `rdzen/pliki.zapisz_atomowo` albo `zapisz_atomowo_w_katalogu` (względem deskryptora katalogu, bez podążania za dowiązaniem). Lokalne kopie (`orders.zapisz_json_atomowo`, `releases.zapisz_json_atomowo`) znikają. Test `testy/architektura/test_zapis_atomowy.py` szuka `write_text(`, `write_bytes(`, `open(..., "w")` poza `rdzen/pliki.py` i poza listą wyjątków (katalogi tymczasowe testów, pliki tekstowe repozytorium zapisywane przez `git`).

### B.8 Żywe ustawienia

`usluga/ustawienia_zywe.py` wprowadza `UstawieniaZywe` z metodami `aktualne() -> Ustawienia` i `podmien(nowe)`; współpracownicy dostają ten obiekt zamiast `lambda: self.ustawienia` (13 miejsc) i zamiast pola `ustawienia` podmienianego ręcznie w `zmien_ustawienia` (5 miejsc). Jedna droga, jeden test (`test_ustawienia_zywe.py`: po `podmien` każdy współpracownik widzi nowe ustawienia).

## C. Docelowa struktura pakietu Pythona

### C.1 Drzewo podpakietów

```
app/danaco_diagnostic/
├── __init__.py                 WERSJA_KONTRAKTU, NAZWA_USLUGI, wersja_programu (reeksport z rdzen/wersja.py; kontrakt instalatora i narzędzia wydań)
├── __main__.py                 20 wierszy: `from .polecenia import main`
├── rdzen/                      0: bledy, dziennik, pliki, kontekst, czas, teksty, polecenia, oczyszczanie, uprawnienia_uslugi, pamiec_procesu, opis_akcji, adresy_ip, wersja
├── ustawienia/                 1: __init__, model, domyslne, wartosci, podstawa, strony, odwiedziny, asystent, konfiguracja_code_cli, poczta, wczytanie
├── wspolne/                    2: jednostki_systemd, poza_sandbox, wireguard, caddy_odczyt, caddy_walidacja, dns_publiczny, acl_posix, git_repozytorium,
│                                  kontrola_skladni, email_smtp, wiadomosci_email, krytyczne, opisy_uslug, harmonogram, tokeny_kont, sciezki, zasady_kosza
├── interfejs/                  2: skladanie, strona, manifest, katalog_komponentow, aplikacja
├── zbieracze/                  3: __init__ (SEKCJE), stan, trend, zasoby, procesy, uslugi, kontenery, maszyny, siec, sesje, kosz, kopie, zadania, aktualizacje,
│                                  zdrowie_dyskow, kontrole_zewnetrzne, porzadek, alarmy, historia_alarmow, wyciszenia_alarmow
├── domeny/                     4: 19 domen (B.2), każda z __init__.py (publiczne API, KODY_BLEDOW) i README.md
│   ├── wlasciciel/  serwery/  pliki/  zarzadzanie/  aktualizacje/  alarmy/  strony/  odwiedziny/  poczta/  asystent/  terminal/
│   ├── repozytorium_konfiguracji/  konta_modelu/  koszty/  zlecenia/  wydania/  dostepy/  danaco_too/
│   └── konfiguracja_code_cli/  (serwis, akcje, synchronizacja, git_zapis, etapy; podpakiety miejsca/, zasoby/, uruchomienia/, hooki/)
├── akcje/                      5: rejestr, cele, wykonanie, zdalnie, odczyty, historia_napraw
├── http/                       6: serwer, obsluga, zadanie, bledy, limity, rejestr_tras, trasy/ (19 modułów po domenach)
├── usluga/                     7: __init__ (Usluga), kompozycja, ustawienia_zywe, watki, probka, watchdog
└── polecenia/                  7: __init__ (parser, POLECENIA, main), 15 modułów podpoleceń, sprawdzenie
```

Każdy katalog ma `README.md` (Cel / Kto korzysta / Wykaz / Sprzątanie); wykaz podpakietu wymienia moduły i warstwę. Nazwy pakietów są rzeczownikami w liczbie mnogiej tam, gdzie pakiet zbiera jednorodne rzeczy (`zbieracze`, `domeny`, `akcje`, `polecenia`), a w liczbie pojedynczej dla jednej rzeczy (`rdzen`, `usluga`, `interfejs`).

### C.2 Pełna tabela mapowania modułów (182 → nowe ścieżki)

Rodzaj: **P** przeniesienie (treść bez zmian poza importami), **Z** zmiana nazwy, **D** podział, **S** scalenie, **N** nowy moduł. Ścieżki względem `app/danaco_diagnostic/`. Aliasy tożsamościowe w starych ścieżkach żyją od etapu 1 do etapu 5 (F).

#### Warstwa 0 — `rdzen/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `__init__.py` | `__init__.py` + `rdzen/wersja.py` | D | `WERSJA_KONTRAKTU`, `NAZWA_USLUGI`, `wersja_programu` liczone w `rdzen/wersja.py` (plik `app/WERSJA` nadal dwa poziomy wyżej); `__init__` reeksportuje, bo instalator i `danaco-diagnostic-wydanie` nic o tym nie wiedzą, a `dziennik.py` i `procesy.py` importują `NAZWA_USLUGI` |
| `dziennik.py` | `rdzen/dziennik.py` | P | singleton `dziennik` bez zmian |
| `pliki.py` | `rdzen/pliki.py` | P | jedyne miejsce zapisu atomowego (B.7) |
| `kontekst.py` | `rdzen/kontekst.py` (`Kontekst`, `bezpiecznie`, `niedostepne`, `sesja_uznana_za_aktywna`) + `rdzen/czas.py` (`iso`, `czas_lokalny`, `unix_z_iso`, `STREFA_WYSWIETLANIA`) + `rdzen/teksty.py` (`liczba_z_nazwa`, `czas_trwania`, `zakoncz_zdanie`, `bajty_tekst`, `zaokraglij`) + `rdzen/polecenia.py` (`SRODOWISKO_POLECEN`, `polecenie_systemowe`, `polecenie_systemowe_z_bledami`) | D | A3; `Ustawienia` tylko jako typ (`TYPE_CHECKING`); nowe pole `sekcja_konfiguracji_code_cli` (A7); `rdzen/kontekst.py` reeksportuje przeniesione nazwy do etapu 5 |
| `oczyszczanie.py` | `rdzen/oczyszczanie.py` | P | 18 klientów, bez zależności |
| `uprawnienia_uslugi.py` | `rdzen/uprawnienia_uslugi.py` | P | |
| `pamiec_procesu.py` | `rdzen/pamiec_procesu.py` | P | |
| `opis_akcji.py` | `rdzen/opis_akcji.py` | P | typ protokołu akcji musi być poniżej domen (B.1) |
| — | `rdzen/bledy.py` | N | `BladProgramu`; `BladAkcji` ← `uwierzytelnianie.py:68`; `BladZrodla`, `BladPolecenia`, `BladLimituCzasu` ← `kontekst.py`; `BladUstawien` ← `ustawienia.py:140`; `BladPliku` ← `eksplorator.py:174` (B.5) |
| — | `rdzen/adresy_ip.py` | N | `znormalizuj_adres` ← `odwiedziny_klasyfikacja.adres` (zrywa cykl A6 nr 2) |

#### Warstwa 1 — `ustawienia/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `ustawienia.py` | `ustawienia/__init__.py` (reeksport: `Ustawienia`, `wczytaj`, `z_slownika`, `BladUstawien`, `SCIEZKA_USTAWIEN`, `KATALOG_SEKRETOW`, stałe używane przez inne pakiety) · `model.py` (17 klas) · `domyslne.py` (stałe `*_DOMYSLNE`, `POLA_*`) · `wartosci.py` (`_tekst`, `_liczba`, `_sciezka`, `_adres_url`, `_adres_ip`, `_lista_tekstow`…) · `podstawa.py` (`_siec`, `_zapomniane`, `_konfiguracja_git`, `_progi`, `_co_ile`, `_sasiedzi`, `_poczta`) · `strony.py` (`_strony`, `_nadpisanie_celu`, `_cel_dodatkowy`, `_grupy_stron`, `_porty_poczty`) · `odwiedziny.py` (`_odwiedziny`, `_search_console`, `_aliasy`, `_zmiany_zrodla`, `_slownik_hostow`) · `asystent.py` (`_asystent`, `_mowa`) · `konfiguracja_code_cli.py` (`_danaco_config`, `_publikacja`) · `poczta.py` (`_zarzadzanie_poczta*`) · `wczytanie.py` (`z_slownika`, `wczytaj`) | D | A11; pole `danaco_config` w pliku ustawień zostaje (kontrakt), zmienia się tylko moduł walidujący; test kontraktowy `ustawienia-pola.json` zamraża `POLA_NAJWYZSZEGO_POZIOMU` i pola sekcji |

#### Warstwa 2 — `wspolne/` i `interfejs/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `jednostki.py` | `wspolne/jednostki_systemd.py` | Z | nazwa mówi o systemd |
| `poza_sandbox.py` | `wspolne/poza_sandbox.py` | P | `POLECENIE_POZA_SANDBOX` staje się jedynym źródłem także dla `serwery/zdalne.py` |
| `wireguard.py` | `wspolne/wireguard.py` | P | |
| `caddy_odczyt.py` | `wspolne/caddy_odczyt.py` | P | |
| `caddy_walidacja.py` | `wspolne/caddy_walidacja.py` | P | |
| `dns_publiczny.py` | `wspolne/dns_publiczny.py` | P | |
| `acl_posix.py` | `wspolne/acl_posix.py` | P | |
| `git_repozytorium.py` | `wspolne/git_repozytorium.py` | P | importuje `wspolne/sciezki` zamiast `eksplorator` |
| `kontrola_skladni.py` | `wspolne/kontrola_skladni.py` | P | |
| `poczta.py` | `wspolne/email_smtp.py` | Z | zwalnia nazwę `poczta` dla domeny (B.3) |
| `wiadomosci.py` | `wspolne/wiadomosci_email.py` | Z | treści e-maili |
| `krytyczne.py` | `wspolne/krytyczne.py` | P | wiedza o obiektach krytycznych Danaco |
| `opisy_uslug.py` | `wspolne/opisy_uslug.py` | P | |
| `harmonogram.py` | `wspolne/harmonogram.py` | P | |
| `tokeny_kont.py` | `wspolne/tokeny_kont.py` | P | używany przez asystenta, Danaco Config i `sprawdz` |
| — | `wspolne/sciezki.py` | N | ← `eksplorator.py` prymitywy: `BladPliku` (reeksport z `rdzen.bledy`), `Tozsamosc`, `Katalog`, `otworz_katalog`, `przodkowie`, `w_poddrzewie*`, `sciezka`, `nazwa_pliku`, `czytelny_tekst`, `oczysc_dla_json`, `zakoduj_json`, `nazwa_tymczasowa`, `ZbiorKrytycznych`, `obiekt_krytyczny`, `sciezka_krytyczna*`, `WZORZEC_KORZENIA_DANACO`, `_zapisz_obok`, `przemianuj_bez_nadpisania` (22 klientów eksploratora potrzebuje tych prymitywów, nie operacji) |
| — | `wspolne/zasady_kosza.py` | N | ← `eksplorator.ZasadyKosza` (`z_nakladki`, `sciezka_na_dysku`, `do_kosza`) |
| `skladanie_interfejsu.py` | `interfejs/skladanie.py` | Z | `PAKIETY_NA_ZADANIE` czytane z manifestu (D.3) |
| `strona.py` | `interfejs/strona.py` | P | |
| `aplikacja.py` | `interfejs/aplikacja.py` | P | pliki PWA (`PLIKI`, `Aplikacja`) |
| — | `interfejs/manifest.py`, `interfejs/katalog_komponentow.py` | N | D.3 |

#### Warstwa 3 — `zbieracze/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `stan.py` | `zbieracze/stan.py` | P | `zbierz_serwer` iteruje `SEKCJE` (C.5); `StanSasiada` ← `sasiedzi.py` (typ stanu sąsiada należy do stanu, nie do SSH); sekcja `danaco_config` przez `k.sekcja_konfiguracji_code_cli` |
| `trend.py` | `zbieracze/trend.py` | P | |
| `system.py` | `zbieracze/zasoby.py` | Z | procesor, pamięć, dyski; `WZORZEC_KORZENIA_DANACO` z `wspolne/sciezki` |
| `procesy.py` | `zbieracze/procesy.py` | P | `BladAkcji` z `rdzen.bledy` |
| `uslugi.py` | `zbieracze/uslugi.py` | P | `restart_dozwolony`, `ocen_akcje` (czysta logika stanu jednostki) przechodzą tu z `zarzadzanie_uslugami.py:52,157`; akcje zostają w domenie (A7) |
| `kontenery.py` | `zbieracze/kontenery.py` | P | |
| `maszyny.py` | `zbieracze/maszyny.py` | P | zatrzymanie gniazda (`zatrzymaj`) zostaje tu jako czysty odczyt/polecenie brokera; akcja w `zarzadzanie/maszyny_akcje.py` |
| `siec.py` | `zbieracze/siec.py` | P | |
| `sesje.py` | `zbieracze/sesje.py` | P | |
| `kosz.py` | `zbieracze/kosz.py` | P | |
| `kopie.py` | `zbieracze/kopie.py` | P | `odczytaj_sesje`, `odczytaj_dziennik_sesji` zostają (odczyty rejestru odczytów importują zbieracze) |
| `zadania.py` | `zbieracze/zadania.py` | P | |
| `aktualizacje.py` | `zbieracze/aktualizacje.py` (`zbierz`, `odczytaj_historie`, `AKCJE_ZADAN` jako nazwy) + `domeny/aktualizacje/zadanie.py` (`wykonaj_zadanie`, `RODZAJE_ZADAN`) | D | 605 wierszy łączy zbieranie z wykonaniem zadania `systemd-run` |
| `zdrowie_dyskow.py` | `zbieracze/zdrowie_dyskow.py` | P | |
| `kontrole_zewnetrzne.py` | `zbieracze/kontrole_zewnetrzne.py` | P | |
| `porzadek.py` | `zbieracze/porzadek.py` | P | |
| `alarmy.py` | `zbieracze/alarmy.py` | P | 690 wierszy, podział na `alarmy.py` + `alarmy_reguly.py` dopuszczalny w W2 |
| `historia_alarmow.py` | `zbieracze/historia_alarmow.py` | P | |
| `wyciszenia_alarmow.py` | `zbieracze/wyciszenia_alarmow.py` (model `OstatnieAlarmy`, `KLUCZ_PAMIECI`, odczyt pliku, `koniec_wyciszenia`) + `domeny/alarmy/wyciszenia_akcje.py` (`AKCJE`, `waliduj_cel`, `przygotuj`, `wykonaj`, zapis) | D | A7 (zbieracz alarmów importował akcję) |
| — | `zbieracze/__init__.py` | N | tablica `SEKCJE` (C.5) |

#### Warstwa 4 — `domeny/wlasciciel/`, `domeny/serwery/`, `domeny/pliki/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `uwierzytelnianie.py` | `domeny/wlasciciel/uwierzytelnianie.py` | P | bez `BladAkcji` (reeksport do etapu 5); 743 wiersze — podział na `haslo.py` (hasło, blokada, bilet) i `sesje.py` (sesje, tokeny, nonce, podpisy) dopuszczalny |
| `logowanie.py` | `domeny/wlasciciel/logowanie.py` | P | |
| `klucze_dostepu.py` | `domeny/wlasciciel/klucze_dostepu.py` | P | |
| `cbor.py` | `domeny/wlasciciel/cbor.py` | P | jedyny klient: `klucze_dostepu` |
| `profil.py` | `domeny/wlasciciel/profil.py` | P | |
| `powiadomienia_push.py` | `domeny/wlasciciel/powiadomienia_push.py` | P | subskrypcje są w profilu |
| `adresy_wlasciciela.py` | `domeny/wlasciciel/adresy_wlasciciela.py` | P | bez importu `odwiedziny_klasyfikacja` (A6) |
| `sasiedzi.py` | `domeny/serwery/sasiedzi.py` | P | `StanSasiada` do `zbieracze/stan`; `ssh_do`, `jako_konto` zostają |
| `dodawanie_serwerow.py` | `domeny/serwery/dodawanie_serwerow.py` | P | |
| `polaczenia.py` | `domeny/serwery/polaczenia.py` | P | test i naprawa połączeń (dziś akcje `testuj-polaczenia`, `napraw-polaczenia` obsługiwane w `akcje.py:389–497`) przechodzą tu jako moduł akcji w protokole (C.6) |
| `dostep_tunel.py` | `domeny/serwery/dostep_tunel.py` | P | |
| — | `domeny/serwery/zdalne.py` | N | `WykonawcaZdalny` (C.7) ← części wspólne `pliki_serwerow.py`, `odczyty_zarzadzania.OdczytySerwerow`, `zadania_szczegoly.ZadaniaSerwerow`, `poczta_serwerow.py` |
| `eksplorator.py` | `domeny/pliki/eksplorator.py` (operacje `lista`, `tekst`, `zapisz`, `katalog`, `zmien_nazwe`, `usun`, `pobierz`, `wyslij`, `szukaj`, `main`, zapis krytycznych z walidatorami) | D | reszta w `wspolne/sciezki.py` i `wspolne/zasady_kosza.py`; cel: ≤ 700 wierszy; cykl z `kosz_wpisy` znika (A6 nr 1) |
| `kosz_wpisy.py` | `domeny/pliki/kosz_wpisy.py` (korzenie, wpisy, lista, rozmiary, montowania) + `domeny/pliki/kosz_operacje.py` (przywracanie, usuwanie, opróżnianie, `wykonaj`) | D | 1 097 wierszy |
| `kopiowanie.py` | `domeny/pliki/kopiowanie.py` | P | |
| `archiwum_zip.py` | `domeny/pliki/archiwum_zip.py` | P | |
| `wlasciwosci.py` | `domeny/pliki/wlasciwosci.py` | P | |
| `uprawnienia.py` | `domeny/pliki/uprawnienia.py` | P | 888 wierszy — podział na `uprawnienia.py` + `uprawnienia_acl.py` dopuszczalny |
| `punkty_kopii.py` | `domeny/pliki/punkty_kopii.py` | P | |
| `katalog_terminala.py` | `domeny/pliki/katalog_terminala.py` | P | operacja łańcucha `pliki` |
| `historia_sciezki.py` | `domeny/pliki/historia_sciezki.py` | P | |
| `podglady_uprawnien.py` | `domeny/pliki/podglady_uprawnien.py` | P | |
| `pliki_serwerow.py` | `domeny/pliki/serwerow.py` | Z | adapter nad `serwery.zdalne` (pobrania, wysyłanie strumieniem, tokeny pobrań) |
| — | `domeny/pliki/lancuch.py` | N | `zbuduj_wykonawce(ustawienia)` ← `__main__.py:112–121` (łańcuch dekoratorów `wykonawca`), żeby `polecenia/pliki.py` miało 10 wierszy |

#### Warstwa 4 — `domeny/zarzadzanie/`, `aktualizacje/`, `alarmy/`, `strony/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `konta_serwera.py` | `domeny/zarzadzanie/konta_serwera.py` | P | |
| `konta_bezpieczenstwo.py` | `domeny/zarzadzanie/konta_bezpieczenstwo.py` | P | |
| `zapora.py` | `domeny/zarzadzanie/zapora.py` | P | |
| `fail2ban.py` | `domeny/zarzadzanie/fail2ban.py` | P | |
| `porty_dockera.py` | `domeny/zarzadzanie/porty_dockera.py` | P | |
| `ochrona_adresow.py` | `domeny/zarzadzanie/ochrona_adresow.py` | P | adresy właściciela przez publiczne API `wlasciciel` |
| `kontenery_akcje.py` | `domeny/zarzadzanie/kontenery_akcje.py` | P | |
| `witryny_caddy.py` | `domeny/zarzadzanie/witryny_caddy.py` | P | |
| `dziennik_systemowy.py` | `domeny/zarzadzanie/dziennik_systemowy.py` | P | |
| `dyski_szczegoly.py` | `domeny/zarzadzanie/dyski_szczegoly.py` | P | `sprzatnij_okresowo` wołane z `usluga/probka.py` przez publiczne API |
| `procesy_lista.py` | `domeny/zarzadzanie/procesy_lista.py` | P | |
| `zarzadzanie_uslugami.py` | `domeny/zarzadzanie/uslugi_akcje.py` | Z | bez `restart_dozwolony`/`ocen_akcje` (do zbieraczy); `NAKLADKA` z `serwery.zdalne`; importy leniwe (`:318,333`) znikają (A6 nr 3) |
| `zadania_szczegoly.py` | `domeny/zarzadzanie/zadania_szczegoly.py` | P | `ZadaniaSerwerow` staje się cienkim adapterem nad `serwery.zdalne`; `_odmowa`, `NAKLADKA`, `KOD_ODMOWY` do `zdalne` |
| `akcje_zadan.py` | `domeny/zarzadzanie/zadania_akcje.py` | Z | nazwa w konwencji `<obszar>_akcje` |
| `klucze_ssh.py` | `domeny/zarzadzanie/klucze_ssh.py` | P | |
| `dostep.py` | `domeny/zarzadzanie/dostep.py` (stan kluczy, sshd, tunel, sesje) + `domeny/zarzadzanie/dostep_wzorzec.py` (wzorzec, różnice, zapamiętanie) | D | 969 wierszy; granicę ustala W6 (≤ 600 w. na moduł) |
| `zakonczenie_grup.py` | `domeny/zarzadzanie/zakonczenie_grup.py` | P | |
| `wyniki_maszyn.py` | `domeny/zarzadzanie/wyniki_maszyn.py` | P | |
| `danaco_code_cli_sessions.py` | `domeny/zarzadzanie/sesje_code_cli.py` (wykaz, ochrona, usuwanie, akcje) + `domeny/zarzadzanie/sesje_code_cli_przebieg.py` (opis, przebieg stronami, maskowanie) | D, Z | 1 050 wierszy; nazwa polska (B.3) |
| `tokeny_github.py` | `domeny/zarzadzanie/tokeny_github.py` | P | |
| — | `domeny/zarzadzanie/procesy_akcje.py` | N | ← `akcje.py:610–760` (`_znajdz_proces`, `_przygotuj_proces`, `_zakoncz_proces`, `_wyslij_opoznione`, pozostałości, `porzadek_procesow`) w protokole modułu akcji |
| — | `domeny/zarzadzanie/maszyny_akcje.py` | N | ← `akcje.py:829–947` (`zatrzymaj-maszyne`, `uruchom-maszyne`, start w tle) |
| — | `domeny/zarzadzanie/serwer_akcje.py` | N | ← `akcje.py:782–828` (`zwolnij-pamiec-podreczna`) i `:1036–1100` (`restart-serwera`, `JEDNOSTKA_RESTARTU`) |
| — | `domeny/zarzadzanie/dostep_akcje.py` | N | ← `akcje.py:1101–1208` (`sprawdz-dostep`, `zapamietaj-wzorzec-dostepu`, `przywroc-dostep`, `przywroc-klucze-ssh`, `uruchom-ponownie-tunel`, `dodaj-klucz-ssh`, `usun-obcy-klucz`) |
| `wstrzymanie_pakietow.py` | `domeny/aktualizacje/wstrzymanie_pakietow.py` | P | |
| — | `domeny/aktualizacje/zadanie.py` | N | ← `aktualizacje.wykonaj_zadanie` (podpolecenie `aktualizuj`) |
| — | `domeny/aktualizacje/akcje.py` | N | ← `akcje.py:968–1035` (`_mozna_zaczac_aktualizacje`, `_przygotuj_aktualizacje`, `_rozpocznij_aktualizacje`) |
| `powiadomienia_alarmow.py` | `domeny/alarmy/powiadomienia.py` | Z | e-mail i push o alarmach |
| — | `domeny/alarmy/wyciszenia_akcje.py` | N | ← część akcyjna `wyciszenia_alarmow.py` |
| `strony.py` | `domeny/strony/monitor.py` | Z | `MonitorStron`, `SekcjeSasiadow`; dostarcza `Kontekst.sekcja_stron` |
| `strony_cele.py` | `domeny/strony/cele.py` | Z | |
| `strony_historia.py` | `domeny/strony/historia.py` | Z | |
| `strony_sondy.py` | `domeny/strony/sondy.py` | Z | |
| `strony_na_zadanie.py` | `domeny/strony/na_zadanie.py` | Z | odczyt `strona-sprawdzenie` |

#### Warstwa 4 — `domeny/odwiedziny/`, `poczta/`, `asystent/`, `terminal/`, `repozytorium_konfiguracji/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `odwiedziny.py` | `domeny/odwiedziny/usluga.py` | Z | klasa `Odwiedziny` (wątek + zapytania obu serwerów); zapytania do sąsiada przez `serwery.zdalne` |
| `odwiedziny_baza.py` | `domeny/odwiedziny/baza.py` | Z | |
| `odwiedziny_domeny.py` | `domeny/odwiedziny/hierarchia_domen.py` | Z | unika kolizji nazwy z pakietem `domeny` |
| `odwiedziny_klasyfikacja.py` | `domeny/odwiedziny/klasyfikacja.py` | Z | `adres` → `rdzen/adresy_ip.py` |
| `odwiedziny_zapytania.py` | `domeny/odwiedziny/zapytania.py` | Z | |
| `odwiedziny_zbieranie.py` | `domeny/odwiedziny/zbieranie.py` (czytanie przyrostowe dzienników, stan plików, agregaty) + `domeny/odwiedziny/wizyty.py` (składanie wizyt z odsłon, roboty, dowody przeglądarki) | D | 1 148 wierszy |
| `agenci.py` | `domeny/odwiedziny/agenci.py` | P | rozpoznanie User-Agent |
| `zrodla_ruchu.py` | `domeny/odwiedziny/zrodla_ruchu.py` | P | |
| `sieci_centrow_danych.py` | `domeny/odwiedziny/sieci_centrow_danych.py` | P | |
| `weryfikacja_robotow.py` | `domeny/odwiedziny/weryfikacja_robotow.py` | P | |
| `geolokalizacja.py` | `domeny/odwiedziny/geolokalizacja.py` | P | |
| `mmdb.py` | `domeny/odwiedziny/mmdb.py` | P | jedyny klient: `geolokalizacja` |
| `kraje.py` | `domeny/odwiedziny/kraje.py` | P | |
| `dzienniki_caddy.py` | `domeny/odwiedziny/dzienniki_caddy.py` | P | |
| `search_console.py` | `domeny/odwiedziny/search_console.py` | P | |
| `stalwart.py` | `domeny/poczta/stalwart.py` | P | |
| `zarzadzanie_poczta.py` | `domeny/poczta/zarzadzanie.py` | Z | operacje na serwerze pocztowym, `main` podpolecenia |
| `poczta_serwerow.py` | `domeny/poczta/serwerow.py` | Z | adapter nad `serwery.zdalne` |
| `cloudflare_poczta.py` | `domeny/poczta/cloudflare.py` | Z | |
| `asystent.py` | `domeny/asystent/usluga.py` (klasa `Asystent`: cykl rozmowy, jednostka, zatrzymanie) + `domeny/asystent/konta.py` (konta modelu, limity, odpoczynek) + `domeny/asystent/strumien.py` (zdarzenia SSE, propozycje napraw, `przygotuj_zapytanie`) | D | 1 207 wierszy; `akcje.AKCJE`/`WALIDATORY_CELU` wstrzyknięte przez konstruktor (A7) |
| `asystent_miejsce.py` | `domeny/asystent/miejsce.py` | Z | |
| `asystent_mowa.py` | `domeny/asystent/mowa.py` | Z | |
| `asystent_polecenia.py` | `domeny/asystent/polecenia.py` | Z | klasyfikacja poleceń |
| `asystent_proces.py` | `domeny/asystent/proces.py` | Z | proces na koncie miejsca; nadal bez importów reszty programu |
| `asystent_rozmowy.py` | `domeny/asystent/rozmowy.py` | Z | |
| `asystent_ustawienia.py` | `domeny/asystent/ustawienia.py` | Z | |
| `asystent_zalaczniki.py` | `domeny/asystent/zalaczniki.py` | Z | |
| `mowa_google.py` | `domeny/asystent/mowa_google.py` | P | |
| `mowa_rozpoznawanie.py` | `domeny/asystent/mowa_rozpoznawanie.py` | P | uruchamiany w obcym środowisku Pythona; bez importów pakietu (jak dziś) |
| `mowa_zdalna.py` | `domeny/asystent/mowa_zdalna.py` | P | przez `serwery.zdalne` |
| `terminal.py` | `domeny/terminal/terminal.py` | P | 678 wierszy; podział `terminal.py` (rejestr `Terminale`) + `pty.py` (jeden terminal, PTY, bufor) dopuszczalny |
| `repozytorium_konfiguracji.py` | `domeny/repozytorium_konfiguracji/operacje.py` | Z | operacje `konfig-*`, `wykonawca` łańcucha |
| `wdrozenie_konfiguracji.py` | `domeny/repozytorium_konfiguracji/wdrozenie.py` | Z | |

#### Warstwa 4 — `domeny/konfiguracja_code_cli/` (Danaco Config)

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `config_usluga.py` | `domeny/konfiguracja_code_cli/serwis.py` | Z | `DanacoConfigUslugi` → `SerwisKonfiguracji`; odczyt z sąsiada wstrzyknięty jako wywołanie `serwery.zdalne` |
| `config_akcje.py` | `domeny/konfiguracja_code_cli/akcje.py` | Z | |
| `synchronizacja.py` | `domeny/konfiguracja_code_cli/synchronizacja.py` | P | synchronizacja danaco-config i złożenie miejsc |
| `config_git.py` | `domeny/konfiguracja_code_cli/git_zapis.py` | Z | blokada zapisu, kontrola stanu, polecenia git panelu |
| `etapy_code_cli.py` | `domeny/konfiguracja_code_cli/etapy.py` | Z | 8 klientów, wszystkie w tej domenie |
| `config_rejestr.py` | `…/miejsca/rejestr.py` | Z | |
| `config_katalog.py` | `…/miejsca/katalog.py` | Z | import leniwy `config_zmiany` (`:578`) znika: wspólna część do `miejsca/wartosci.py` (A6 nr 4) |
| `config_zmiany.py` | `…/miejsca/zmiany.py` | Z | |
| `config_nakladka.py` | `…/miejsca/nakladka.py` | Z | |
| `config_zapis.py` | `…/miejsca/zapis.py` | Z | 724 wiersze; podział na `zapis.py` + `propozycje.py` dopuszczalny |
| `config_historia.py` | `…/miejsca/historia.py` | Z | |
| `config_nowe_miejsce.py` | `…/miejsca/nowe_miejsce.py` | Z | |
| — | `…/miejsca/wartosci.py` | N | sprawdzanie wartości wobec katalogu wspólne dla `katalog` i `zmiany` |
| `config_zasoby.py` | `…/zasoby/potok.py` | Z | potok zapisu zmian spoza katalogu miejsca; rodzaj `dostepy` przez `rejestr_rodzajow` (A6 nr 5) |
| `config_zakres.py` | `…/zasoby/zakres.py` | Z | |
| `config_proba.py` | `…/zasoby/proba.py` | Z | |
| `config_instrukcje.py` | `…/zasoby/instrukcje.py` | Z | |
| `config_mcp.py` | `…/zasoby/mcp.py` | Z | |
| `config_polityka.py` | `…/zasoby/polityka.py` | Z | |
| `config_podagenci.py` | `…/zasoby/podagenci.py` | Z | |
| `config_zmienne_danaco.py` | `…/zasoby/zmienne_danaco.py` | Z | |
| — | `…/zasoby/rejestr_rodzajow.py` | N | `zarejestruj(rodzaj, modul)`; `dostepy` rejestruje się z `usluga/kompozycja.py` |
| `config_przechwytywanie.py` | `…/uruchomienia/przechwytywanie.py` | Z | |
| `config_rozpoznanie.py` | `…/uruchomienia/rozpoznanie.py` | Z | |
| `config_uruchomienia.py` | `…/uruchomienia/dziennik_uruchomien.py` | Z | unika nazwy równej pakietowi |
| `config_zgodnosc.py` | `…/uruchomienia/zgodnosc.py` | Z | |
| `config_kod.py` | `…/uruchomienia/kod.py` | Z | |
| `config_raport.py` | `…/uruchomienia/raport.py` | Z | `sekcja_stanu` dostarczana do `Kontekst.sekcja_konfiguracji_code_cli` przez serwis |
| `config_wersje.py` | `…/uruchomienia/wersje.py` | Z | |
| `config_hooks.py` | `…/hooki/reguly.py` | Z | 760 wierszy; identyfikatory z B.3 |
| `config_hooks_akcje.py` | `…/hooki/akcje.py` | Z | |
| `hook_engine.py` | `…/hooki/adapter.py` | Z | `AdapterRegul`, `AdapterRegulCli`, `AtrapaRegul` |
| `config_hooki_zainstalowane.py` | `…/hooki/zainstalowane.py` | Z | |

#### Warstwa 4 — narzędzia: `konta_modelu/`, `koszty/`, `zlecenia/`, `wydania/`, `dostepy/`, `danaco_too/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `config_accounts.py` | `domeny/konta_modelu/konta.py` | Z | nazwy funkcji z B.3 |
| `config_accounts_akcje.py` | `domeny/konta_modelu/akcje.py` | Z | |
| `config_accounts_oauth.py` | `domeny/konta_modelu/oauth.py` | Z | OAuth to nazwa własna |
| `costs.py` | `domeny/koszty/koszty.py` | Z | `teraz_iso`, `_czytaj_json` → `rdzen/czas`, `rdzen/pliki` (A8) |
| `config_limits.py` | `domeny/koszty/limity.py` | Z | |
| `orders.py` | `domeny/zlecenia/zlecenia.py` | Z | `zapisz_json_atomowo` → `rdzen/pliki`; identyfikatory z zakazanym słowem → `program_zespolu` |
| `orders_actions.py` | `domeny/zlecenia/akcje.py` | Z | |
| `orders_supervision.py` | `domeny/zlecenia/nadzor.py` | Z | pętla nadzoru przez `usluga/watki.Petla` |
| `releases.py` | `domeny/wydania/wydania.py` | Z | `strona.wygeneruj` z `interfejs.strona` |
| `releases_actions.py` | `domeny/wydania/akcje.py` | Z | |
| `dostepy.py` | `domeny/dostepy/model.py` | Z | |
| `dostepy_akcje.py` | `domeny/dostepy/akcje.py` | Z | rejestruje rodzaj zasobu w `konfiguracja_code_cli.zasoby.rejestr_rodzajow` |
| `dostepy_klucze.py` | `domeny/dostepy/klucze.py` | Z | |
| `dostepy_skutki.py` | `domeny/dostepy/skutki.py` | Z | |
| `danaco_too.py` | `domeny/danaco_too/danaco_too.py` | P | funkcja `trasy()` przechodzi do `http/trasy/danaco_too.py` |

#### Warstwa 5 — `akcje/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `akcje.py` | `akcje/wykonanie.py` (klasa `Akcje`: `przygotuj`, `wykonaj`, `wykonaj_podpisane`, `wyloguj`, tokeny, dziennik, `_odswiez_stan_po_akcji`, `odswiez_kosz`) + `akcje/cele.py` (`_cel_*`, `dane_zadania`, `_do_dziennika`) + `akcje/zdalnie.py` (`_przygotuj_zdalnie`, `_wykonaj_zdalnie`, `_wynik_zdalny`, limity) + `akcje/rejestr.py` (`AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `WALIDATORY_CELU`, `MODULY`) oraz moduły domen wymienione wyżej | D | 1 254 wiersze; po podziale `wykonanie.py` ≤ 400 wierszy (C.6) |
| `akcje_zarzadzania.py` | `akcje/rejestr.py` | S | `MODULY`, `SEKRETY`, `TYLKO_LOKALNIE`, `wymaga_hasla` |
| `odczyty_zarzadzania.py` | `akcje/odczyty.py` (`ODCZYTY`, `odczytaj`, `LIMIT_ZDALNY_S`) + `domeny/serwery/zdalne.py` (`OdczytySerwerow` → `WykonawcaZdalny.odczyt`) | D | rejestr odczytów obejmuje 9 domen, więc leży nad nimi |
| `historia_napraw.py` | `akcje/historia_napraw.py` | P | odczyt dziennika akcji |

#### Warstwa 6 — `http/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `serwer.py` | `http/serwer.py` (`SerwerHTTP`, `SerwerHTTPGniazdo`, `IP_FREEBIND`, limity połączeń) · `http/obsluga.py` (`Obsluga`: CORS, źródło, sesja, odbiór treści, odpowiedź, `_obsluz`, `do_*`) · `http/zadanie.py` (`Zadanie`, `Odpowiedz`, `Strumien`) · `http/bledy.py` (scalone `KODY_BLEDOW` domen, `blad_json`) · `http/limity.py` (`MAKS_*`, `LIMIT_*` z komentarzami o Caddy) · `http/rejestr_tras.py` (`Trasa`, `trasa()`, `TRASY`, `trasa_dla_dowodow`, `PRZEDROSTKI_DOWODOW`) · `http/trasy/{podstawowe,sesja,profil,akcje,serwery,zarzadzanie,pliki,kosz,kopie,uprawnienia,konfiguracja,poczta,odwiedziny,asystent,terminal,konfiguracja_code_cli,narzedzia,danaco_too,maszyny}.py` | D | C.3 |

#### Warstwa 7 — `usluga/`, `polecenia/`

| Dziś | Docelowo | Rodzaj | Uzasadnienie / uwagi |
|---|---|---|---|
| `usluga.py` | `usluga/__init__.py` (`Usluga` — fasada z atrybutami używanymi przez HTTP) · `kompozycja.py` (`Wspolpracownicy`, `zbuduj`) · `ustawienia_zywe.py` · `watki.py` (`Petla`, `Watki`) · `probka.py` (`Probkowanie`: próbka, pamięć podręczna JSON i HTML, odświeżenie po akcji) · `watchdog.py` (`powiadom_systemd`, pętla główna) | D | C.4; ścieżka `danaco_diagnostic.usluga.Usluga` zostaje (importuje ją `testy/e2e/usluga_probna.py`) |
| `__main__.py` | `__main__.py` (cienki) + `polecenia/__init__.py` (`zbuduj_parser`, `POLECENIA`, `main`, `KOD_BLEDU_USTAWIEN`) + `polecenia/{usluga,stan,strona,wykonaj_podpisane,pliki,poczta,zadania_szczegoly,zarzadzanie_odczyt,aktualizuj,odwiedziny,koszty,dostep_komputera,asystent,sesje_code_cli_proba}.py` | D | 333 wiersze z 15 poleceniami; podpolecenia i ich argumenty bez zmian (kontrakt `podpolecenia.json`) |
| `sprawdzenie.py` | `polecenia/sprawdzenie.py` | P | samokontrola instalacji |

Razem: 182 moduły wejściowe (wszystkie wymienione), 29 modułów nowych lub wydzielonych (`N`), 6 cykli i 5 odwróconych zależności usuniętych.

### C.3 Rozbicie `serwer.py` → `http/`

Cel: żadna domena nie edytuje wspólnego pliku, żeby dodać trasę; wymaganie sesji, źródła żądania, limit treści i dostęp konta próbnego są **deklaracją** trasy, nie wywołaniami rozsianymi po 170 metodach; tablica tras powstaje raz przy imporcie.

```python
# http/rejestr_tras.py
@dataclass(frozen=True)
class Trasa:
    metoda: str                      # GET | POST
    sciezka: str                     # kontrakt, np. "/api/pliki/lista"
    obsluga: Callable[[Zadanie], Odpowiedz | None]
    sesja: Sesja                     # BRAK | WYMAGANA | WYMAGANA_BEZ_PRZEDLUZENIA | TYLKO_NARZEDZIA_LOKALNE (dzisiejsze `_zalogowany(False)`)
    zrodlo_strony: bool = False      # dzisiejsze `_sprawdz_zrodlo_post()`
    maks_tresci_b: int | None = None # limit odbioru JSON; None = trasa czyta treść sama (strumienie, pliki)
    dowody: bool = False             # dostęp konta próbnego (dzisiejsze TRASY_DOWODOW)
    tylko_z_sasiada: bool = False    # /api/wewnetrzne/akcja

TRASY: dict[tuple[str, str], Trasa] = {}

def trasa(metoda, sciezka, *, sesja=Sesja.BRAK, zrodlo_strony=False, maks_tresci_b=None, dowody=False, tylko_z_sasiada=False):
    """Dekorator rejestrujący funkcję trasy przy imporcie modułu; druga rejestracja tej samej pary (metoda, ścieżka) to błąd importu."""
```

```python
# http/trasy/pliki.py (wycinek)
@trasa("POST", "/api/pliki/lista", sesja=Sesja.WYMAGANA_BEZ_PRZEDLUZENIA, zrodlo_strony=True, maks_tresci_b=limity.MAKS_TRESC_B)
def lista(z: Zadanie) -> Odpowiedz:
    zadanie = z.tresc_json()
    return odpowiedz_json(z.usluga.pliki.json(zadanie["serwer"], "lista", zadanie, czas_s=limity.LIMIT_OPERACJI_S))
```

Elementy:

| Moduł | Zawartość | Rozmiar docelowy |
|---|---|---|
| `http/zadanie.py` | `Zadanie` (metoda, ścieżka, parametry adresu, nagłówki, `zrodlo`, `przez_caddy`, `usluga`, `tresc_json(maks_b)`, `tresc_bajty(maks_b)`, `odrzuc_tresc()`, `strumien(typ)` dla SSE i pobrań), `Odpowiedz` (status, treść, typ, nagłówki dodatkowe, `cors`), pomocnicze `odpowiedz_json`, `odpowiedz_plik` | ≤ 200 |
| `http/obsluga.py` | `Obsluga(BaseHTTPRequestHandler)`: `log_*`, CORS (`_naglowki_cors`, `dozwolone_zrodla`, `adresy_sasiadow`), odmowa proxy, odmowa konta próbnego (`Trasa.dowody`), wyszukanie trasy w `TRASY`, kontrola sesji i źródła według deklaracji, wywołanie obsługi, mapowanie `BladAkcji` → `http.bledy`, jedyne `except Exception` w HTTP, `do_GET/POST/OPTIONS` | ≤ 300 |
| `http/bledy.py` | `KODY_BLEDOW = scal(domeny.*.KODY_BLEDOW, KODY_HTTP)`; `KODY_HTTP` = kody warstwy (`zle-zadanie`, `nie-ma`, `zla-metoda`, `zrodlo-niedozwolone`, `sesja-wygasla`, `stan-niegotowy`, `blad-wykonania`); `blad_json(kod, komunikat, **dodatkowe)`; import czasu sprawdza brak kolizji | ≤ 120 |
| `http/limity.py` | wszystkie `MAKS_*` i `LIMIT_*` z `serwer.py:35–60` z komentarzami o Caddy; test kontraktowy zamraża wartości | ≤ 80 |
| `http/serwer.py` | `SerwerHTTP`, `SerwerHTTPGniazdo`, `MAKS_POLACZEN`, `LIMIT_CZASU_POLACZENIA_S`, `IP_FREEBIND` | ≤ 120 |
| `http/rejestr_tras.py` | `Trasa`, `Sesja`, `trasa`, `TRASY`, `trasa_dla_dowodow`, `PRZEDROSTKI_DOWODOW`, `zbuduj()` importujący `http.trasy.*` | ≤ 120 |
| `http/trasy/__init__.py` | lista modułów tras (jedno miejsce, które wie o wszystkich domenach) | ≤ 40 |
| `http/trasy/podstawowe.py` | `/api/zdrowie`, `/api/stan`, `/api/stan/lokalny`, `/`, pliki aplikacji, `/edytor.js`, `/terminal.js`, licencje, `/api/pakiet` | ≤ 200 |
| `http/trasy/sesja.py`, `profil.py` | `/api/sesja/*`, `/api/profil/*` (w tym powiadomienia) | ≤ 200 każdy |
| `http/trasy/akcje.py` | `/api/akcje/przygotuj`, `/api/akcje/wykonaj`, `/api/akcje/dziennik`, `/api/wewnetrzne/akcja` | ≤ 150 |
| `http/trasy/serwery.py`, `zarzadzanie.py`, `maszyny.py` | `/api/serwery/*`, `/api/zadania/szczegoly`, `/api/zarzadzanie/odczyt`, `/api/procesy/porzadek`, `/api/dostep/sprawdz`, `/api/polaczenia/testuj`, `/api/maszyny/wyniki*` | ≤ 200 |
| `http/trasy/pliki.py`, `kosz.py`, `kopie.py`, `uprawnienia.py` | `/api/pliki/*` (odczyty, zmiany, pobieranie, wysyłanie strumieniem), `/api/kosz/*`, `/api/kopie/punkt/*`, `/api/pliki/uprawnienia/*` | ≤ 300 każdy |
| `http/trasy/konfiguracja.py` | `/api/konfiguracja/*` | ≤ 200 |
| `http/trasy/poczta.py` | `/api/poczta/*`, Cloudflare | ≤ 200 |
| `http/trasy/odwiedziny.py` | `/api/odwiedziny/*` | ≤ 60 |
| `http/trasy/asystent.py` | `/api/asystent/*` ze strumieniem SSE | ≤ 300 |
| `http/trasy/terminal.py` | `/api/terminal/*` ze strumieniem | ≤ 150 |
| `http/trasy/konfiguracja_code_cli.py` | `/api/danaco-config/*`: zamiast drabinki `elif` słownik `ODCZYTY = {"raport": serwis.raport, "miejsce": …}` z deklaracją parametrów adresu | ≤ 200 |
| `http/trasy/narzedzia.py` | `/api/releases/*`, `/api/orders/*`, `/api/costs/*`, `/api/model-accounts`, `/api/dostepy` | ≤ 150 |
| `http/trasy/danaco_too.py` | ← `danaco_too.trasy()` | ≤ 60 |

Wpisy dziennika akcji z HTTP (`_dziennik_poczty`, `_dziennik_asystenta`, `_pliki_zmiana`, `_config_hooki_zapis`) przechodzą do serwisów domen (B.6). Kolejność w etapie 2: (2a) mechaniczne przeniesienie metod do modułów tras z zachowaniem treści (`self._wymagaj_sesji` → `z.wymagaj_sesji`), test kontraktowy tras i test `test_serwer.py` zielone; (2b) zamiana wywołań na deklaracje `Trasa.sesja`/`zrodlo_strony`/`maks_tresci_b` z porównaniem do zamrożonego kontraktu `trasy-api.json`, który zapisuje dla każdej trasy dzisiejsze zachowanie (wyczytane w etapie 0 z kodu: `aktywnosc=True/False`, `_sprawdz_zrodlo_post`, limit).

### C.4 Rozbicie `usluga.py` → `usluga/`

| Moduł | Zawartość |
|---|---|
| `usluga/ustawienia_zywe.py` | `UstawieniaZywe(ustawienia)`: `aktualne()`, `podmien(nowe)`, `sciezka` pliku ustawień; jedyne źródło żywych ustawień dla współpracowników (B.8) |
| `usluga/kompozycja.py` | `@dataclass Wspolpracownicy` (uwierzytelnianie, sasiedzi, zdalne, akcje, logowanie, strona, pliki, odwiedziny, asystent, podglady_uprawnien, terminale, poczta_serwerow, zadania_serwerow, odczyty, wyniki_maszyn, konfiguracja_code_cli, aplikacja, push, powiadomienia_alarmow, dodawanie, monitor_stron, nadzor_zlecen); `zbuduj(ustawienia_zywe, plik_ustawien) -> Wspolpracownicy` — jedyne miejsce, które wie, jak powstają obiekty; tu też rejestracja rodzaju zasobu `dostepy` i wstrzyknięcia do `Kontekst` (`sekcja_stron`, `sekcja_konfiguracji_code_cli`) |
| `usluga/watki.py` | `Petla(nazwa, co_ile_s: Callable[[], float], krok: Callable[[], None], zrodlo_bledu: str, minimum_s)` — jeden szablon pętli (dziś 6 kopii `while not self._zatrzymaj…`), `Watki` (`uruchom`, `zatrzymaj(limit_s)`, `join`), zdarzenie `zatrzymaj` |
| `usluga/probka.py` | `Probkowanie`: `probka()` (dawne `_probka`), pamięć podręczna `stan_lokalny_json`, `stan_zbiorczy_json`, `strona_html`, `po_zmianie(serwer)`, `po_zmianie_kosza`, `wiek_bez_postepu`, `zglos_postep` |
| `usluga/watchdog.py` | `powiadom_systemd`, pętla główna z `select` i gniazdem budzika (dawne `uruchom`), `MAKS_WIEK_PROBKI_DLA_WATCHDOGA_S` |
| `usluga/__init__.py` | `Usluga`: fasada łącząca `Wspolpracownicy`, `Probkowanie`, `Watki`; `start()` i `zatrzymaj()` jako jawne listy kroków (kolejność z dzisiejszego `start`: dziennik → push → terminale → serwery HTTP → pętle (zbieranie, sąsiedzi, punkty kopii, nadzór zleceń, strony) → odwiedziny → Danaco Config → pierwsza próbka → strona; zatrzymanie odwrotnie plus zapis sesji i odmontowanie punktu kopii); atrybuty wymagane przez HTTP opisane protokołem `http.zadanie.UslugaDlaHttp` (`typing.Protocol`), z którego korzysta też `FalszywaUsluga` w testach |

Logika domen opuszcza usługę: `_katalog_terminala` → `domeny/terminal` (dostaje `pliki.json` przez konstruktor), `_sprzatnij_punkty_kopii`/`_odmontuj_punkt_kopii`/`_zapisz_odmontowanie` → `domeny/pliki/punkty_kopii.Opiekun` (pętla przez `Petla`), `_petla_nadzoru_zlecen` → `domeny/zlecenia/nadzor.Nadzor.krok` zarejestrowany jako `Petla` w kompozycji.

### C.5 Ujednolicenie zbieraczy (`zbieracze/`)

```python
# zbieracze/__init__.py
@dataclass(frozen=True)
class Sekcja:
    nazwa: str                                  # klucz w stanie serwera (kontrakt 4.2)
    zbierz: Callable[[Kontekst], dict[str, Any]]
    powod_niedostepnosci: str                   # tekst sekcji `niedostepne`
    po: tuple[str, ...] = ()                    # sekcje, które muszą być gotowe wcześniej (np. "procesy" przed "zasoby")
    z_lista: bool = False

SEKCJE: tuple[Sekcja, ...] = (
    Sekcja("kontenery", kontenery.zbierz, "Nie udało się odczytać kontenerów."),
    Sekcja("procesy", procesy.zbierz, "Nie udało się odczytać listy procesów (/proc)."),
    Sekcja("uslugi", uslugi.zbierz, "…"),
    Sekcja("zasoby", zasoby.zbierz, "…", po=("procesy", "kontenery")),   # procesor, pamięć, dyski
    …
    Sekcja("strony", z_kontekstu("sekcja_stron"), "Sprawdzanie stron i usług nie jest uruchomione."),
    Sekcja("danaco_config", z_kontekstu("sekcja_konfiguracji_code_cli"), "Nie udało się ustalić stanu konfiguracji Code CLI."),
)
```

`stan.zbierz_serwer` iteruje `SEKCJE` w kolejności topologicznej, każdą przez `bezpiecznie()` i z `k.postep()`; składanie pól pochodnych (`procesor.najwiecej`, `pamiec.grupy`, `kosz.dysk`, `porzadek.dolacz`, `alarmy`, `trend`) zostaje w `stan.py` jako jawnie nazwane kroki po pętli, żeby kształt wyniku był identyczny z dzisiejszym (test kontraktowy `stan-ksztalt.json` porównuje klucze sekcji i pól pierwszego poziomu na `stan_probny`). Zbieracz: funkcja `zbierz(k: Kontekst) -> dict`, bez `Ustawienia` w sygnaturze (ma je w `k.ustawienia`), bez importów z domen i akcji, pamięć między próbkami tylko przez `k.pamiec(klucz, fabryka)`.

### C.6 Ujednolicenie akcji (`akcje/` + moduły akcji domen)

Jeden protokół modułu akcji (dziś już używany przez 18 modułów w `akcje_zarzadzania.MODULY`), rozszerzony o to, co rdzeń `Akcje` trzymał jako metody:

```python
class ModulAkcji(Protocol):            # akcje/rejestr.py (opis protokołu, sprawdzany testem na każdym module z REJESTR)
    AKCJE: tuple[str, ...]
    def waliduj_cel(self, akcja: str, cel: Any) -> dict[str, Any]: ...
    def przygotuj(self, k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji: ...
    def wykonaj(self, k: Kontekst, u: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]: ...
    # opcjonalne: ODCZYTU (bez okna i dziennika), POJEDYNCZO (jedna naraz), LOKALNE (hasło tylko na serwerze strony),
    # SEKRETY: dict[akcja, waliduj_sekret], wymaga_hasla(u, akcja, cel)
```

`akcje/rejestr.py` składa `REJESTR: dict[str, ModulAkcji]` z jawnej listy modułów (`zarzadzanie.procesy_akcje`, `…maszyny_akcje`, `…serwer_akcje`, `…dostep_akcje`, `…uslugi_akcje`, `…zadania_akcje`, `…kontenery_akcje`, `…konta_serwera`, `…konta_bezpieczenstwo`, `…zapora`, `…fail2ban`, `…witryny_caddy`, `…dyski_szczegoly`, `…sesje_code_cli`, `aktualizacje.akcje`, `aktualizacje.wstrzymanie_pakietow`, `alarmy.wyciszenia_akcje`, `serwery.polaczenia`, `konfiguracja_code_cli.akcje`, `…uruchomienia.wersje`, `…hooki.akcje`, `…synchronizacja`, `konta_modelu.akcje`, `zlecenia.akcje`, `wydania.akcje`, `dostepy.akcje`) i wyprowadza `AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `WALIDATORY_CELU`, `SEKRETY`, `TYLKO_LOKALNIE`. Test kontraktowy `akcje.json` zamraża pełną listę nazw akcji i przynależność do list specjalnych. `akcje/wykonanie.py` zostaje klasą `Akcje` o jednym zadaniu: token → walidacja → hasło/sesja → wykonanie lokalne albo zdalne (`akcje/zdalnie.py`) → wpis dziennika → odświeżenie stanu (`po_zmianie`). Akcja `odswiez-stan-kosza` (serwer–serwer) zostaje w `wykonanie.py` jako jedyna wewnętrzna.

### C.7 Jeden wykonawca lokalnie/SSH (`domeny/serwery/zdalne.py`)

```python
class WykonawcaZdalny:
    """`danaco-diagnostic <polecenie> …` na tym serwerze (systemd-run --pipe poza sandboxem) albo na sąsiedzie (ssh -F … sudo -n …), parametry na stdin."""
    def __init__(self, ustawienia: UstawieniaZywe, sasiedzi: Sasiedzi): ...
    def uruchom(self, serwer, polecenie, argumenty, wejscie: bytes | IO, czas_s, *, tylko_odczyt: bool, limit_jednostki: bool = False, strumien_wyjscia: IO | None = None) -> Wynik   # kod, stdout, stderr
    def json(self, serwer, polecenie, argumenty, parametry: dict, czas_s, *, tylko_odczyt) -> dict   # odmowa (kod 2, JSON na stderr) → BladAkcji; 255 → ponowienie raz dla odczytów; „invalid choice” → program-przestarzaly
```

Stałe w jednym miejscu: `NAKLADKA`, `ARGUMENT_PARAMETROW`, `KOD_ODMOWY`, `URUCHOM_POZA_SANDBOX`, `MAKS_BLAD_B`, `ZNACZNIK_NIEZNANEJ_OPERACJI`. Adaptery (cienkie, ≤ 120 wierszy): `pliki/serwerow.PlikiSerwerow` (dodaje tokeny pobrań, strumienie, `OPERACJE_Z_LIMITEM_JEDNOSTKI`), `poczta/serwerow.PocztaSerwerow`, `zarzadzanie/zadania_szczegoly.ZadaniaSerwerow`, `akcje/odczyty.OdczytySerwerow` (rejestr + wykonawca), `odwiedziny/usluga` (zestawienia z sąsiada), `asystent/mowa_zdalna`. `Sasiedzi` zostaje właścicielem stanu sąsiadów i poleceń podpisanych (HTTP przez tunel z zapasową drogą SSH).

## D. Docelowa struktura interfejsu (`app/szablon/`)

### D.1 Układ katalogów

```
app/szablon/
├── index.html                  punkt montowania: metadane, kontenery data-komponent (ręcznie) + dwa bloki generowane z manifestu (arkusze, moduły)
├── manifest.json               źródło prawdy kolejności: arkusze, moduły, pakiety na żądanie, kontenery → nazwy komponentów (nie ścieżki)
├── style/                      motyw, podstawa, uklad (bez zmian)
├── wspolne/
│   ├── podstawa/               czyste moduły bez importów komponentów: stale, drzewo-dom, uzgadnianie, formatowanie, oceny, opisy, trasy, historia-przegladarki
│   └── program/                kompozycja strony (wolno importować komponenty): komunikacja, rysowanie-widoku, widoki, rejestr-obszarow, rejestry-zarzadzania,
│                               serwery, dla-obszarow, zarzadzanie, pakiet-na-zadanie, uruchomienie
├── komponenty/
│   ├── podstawa/   (25)        elementy wielokrotnego użytku bez wiedzy o domenie
│   ├── szkielet/   (22)        ramy strony: nagłówek, nawigacja, pulpit, strony serwera i obszaru, okna wspólne, aplikacja na telefon
│   ├── wlasciciel/ (2)         logowanie, profil
│   ├── serwery/    (1)         dodawanie serwerów
│   ├── obszary/    (29)        26 obszarów serwera z `rejestr-obszarow.js` oraz alarm, alarmy-dzialania, formularz-zarzadzania
│   ├── pliki/      (7)         eksplorator, edytor, okna właściwości, uprawnień, przywracania, element ścieżki, tabela plików
│   ├── terminal/   (2)         terminal, samouczek
│   ├── asystent/   (4)         panel, pasek na wierzchu, ustawienia, pole plików
│   ├── poczta/     (1)         poczta
│   ├── strony/     (1)         strony i usługi firmy
│   ├── odwiedziny/ (1)         odwiedziny
│   ├── repozytorium-konfiguracji/ (6)   widok repozytorium i karty pliku
│   ├── konfiguracja-code-cli/ (20)      zakładka Danaco Config i jej okna
│   └── narzedzia/  (5)         wydania, koszty, zlecenia, konta modelu, dostępy
├── aplikacja/, edytor/, terminal/, zasoby/   bez zmian (pakiety zewnętrzne, PWA, kroje)
```

Nazwa komponentu (ostatni człon ścieżki) jest **jedyną** tożsamością komponentu: klasy CSS z przedrostkiem `<nazwa>-`, kontener `data-komponent="<nazwa>"`, fragment `<nazwa>.html`, wpisy w manifeście. Grupa katalogu niczego nie zmienia w nazwach klas, więc walidator klas po przedrostku, selektory testów Playwright i zrzuty ekranu nie wymagają zmian przy samym przeniesieniu. Nazwy komponentów są unikalne w całym drzewie (test). Logika domeny bez DOM (dziś `wspolne/config-*.js`, `konfiguracja-*.js`, `roznice-model.js`, `asystent-stale.js`) wędruje do katalogu komponentu-gospodarza jako drugi plik (`*-model.js`, `*-dane.js`, `*-akcje.js`, `*-stale.js`), tak jak dziś `*-ladowanie.js` i `odwiedziny-adresy.js`; testy `modele_js/*.test.mjs` idą za nimi.

### D.2 Zasady modułów wspólnych i importów

| Reguła | Dziś | Docelowo | Pilnuje |
|---|---|---|---|
| `wspolne/podstawa/*` nie importuje komponentów | `trasy.js` → odwiedziny; `historia-przegladarki.js` → dymek, edytor, panel-nawigacji | `trasy.js` dostaje rejestr rozbiorów tras (`zarejestrujRozbior("odwiedziny", fn)` z `program/uruchomienie.js`); `historia-przegladarki.js` dostaje wywołania zwrotne (`ustawPrzedZmianaAdresu(fn)`) | `testy/architektura/test_importy_interfejsu.py` |
| `wspolne/program/*` może importować komponenty | tak | tak — to kompozycja strony; `widoki.js`, `rysowanie-widoku.js`, `komunikacja.js`, `rejestr-obszarow.js` są plikami styku (G) | — |
| `komponenty/podstawa/*` importuje tylko `wspolne/podstawa` i `komponenty/podstawa` | spełnione (tabela, przycisk, lista-stopniowa, blok, roznice, zaznaczanie-hurtowe) | bez zmian | test importów |
| `komponenty/szkielet/*` nie importuje grup domenowych wprost | `naglowek` → asystent, odwiedziny, poczta, strony; `szukaj` → polaczenia, uwierzytelnienia; `okno-naprawy` → dostep, kontenery, maszyny, procesy, sesje-claude, uslugi; `szczegoly` → 16 komponentów | lista dozwolonych importów międzygrupowych zamrożona w `testy/architektura/importy-interfejsu.json`; nowy import wymaga wpisu; zmniejszanie listy przez rejestry (`rejestr-obszarow`, `rejestry-zarzadzania`, nowy `rejestr-okien-potwierdzen` dla `okno-naprawy`, `rejestr-szczegolow` dla `szczegoly`) to osobna, późniejsza praca | test importów (zapadka: liczba wpisów nie rośnie) |
| Komponenty domenowe importują `podstawa`, `szkielet`, `wspolne` i własną grupę bez ograniczeń; inne grupy — tylko wpisy z listy zamrożonej | 60 komponentów z importami międzygrupowymi (Z.2) | jak wyżej | test importów |
| Zmiana wyglądu cudzego elementu tylko przez zmienne CSS | reguła z `szablon/README.md` | bez zmian; walidator zewnętrzny | walidator |
| Każdy komponent ma `README.md` z sekcją „Kto korzysta” generowaną z grafu importów | 125/126; listy ręczne | `narzedzia/interfejs/readme_komponentow.py` generuje blok „Moduły importujące” i „Publiczny interfejs” (test porównuje) | `test_readme_komponentow.py` |

### D.3 Manifest zamiast ręcznej listy w `index.html`

```json
{
  "wersja": 1,
  "arkusze": ["style/motyw.css", "style/podstawa.css", "style/uklad.css",
              "komponent:pomin-do-tresci", "komponent:naglowek", "komponent:stan-polaczenia", "komponent:przycisk", "…109 nazw w dzisiejszej kolejności…"],
  "moduly":  ["komponent:dymek", "komponent:tabela", "…80 nazw…", "wspolne/program/uruchomienie.js"],
  "kontenery": ["pomin-do-tresci", "symbole-ikon", "naglowek", "logowanie", "baner", "tresc", "stopka", "okno-naprawy", "szukaj", "zaznaczanie-hurtowe", "kosz", "maszyny", "edytor", "wlasciwosci", "przywracanie-kopii", "ustawienia-asystenta", "asystent", "asystent-plik-wejscie", "dymek", "powiadomienie", "komunikat-aplikacji", "ogloszenie", "bez-javascriptu"],
  "pakiety_na_zadanie": {
    "narzedzia": ["wydania", "koszty", "zlecenia", "konta-modelu", "dostepy", "odwiedziny"],
    "hooki": ["hooki"],
    "obszary": ["danaco-too", "centrum-napraw", "polaczenia", "uwierzytelnienia", "automatyzacje"],
    "config": ["zakladka-config", "config-miejsce", "…"]
  },
  "zaleznosci_kaskady": [["kosz", "tabela-plikow"], ["poczta", "tabela-plikow"], ["config-edycja", "zakladka-config"]]
}
```

Mechanizm:
1. `interfejs/katalog_komponentow.py` skanuje `komponenty/*/*/` i buduje słownik nazwa → katalog (błąd przy dwóch katalogach o tej samej nazwie i przy katalogu bez `README.md`).
2. `interfejs/manifest.py` czyta manifest, rozwiązuje `komponent:<nazwa>` na `komponenty/<grupa>/<nazwa>/<nazwa>.css` (pomijając komponenty bez arkusza) i `.js`, zwraca listy ścieżek w kolejności oraz pakiety na żądanie jako ścieżki — `interfejs/skladanie.py` korzysta z nich zamiast wyrażeń regularnych na `index.html` i stałej `PAKIETY_NA_ZADANIE`.
3. `narzedzia/interfejs/generuj_index.py` wpisuje między znaczniki `<!-- arkusze: generowane z manifest.json -->` … `<!-- /arkusze -->` i `<!-- moduly … -->` … `<!-- /moduly -->` gotowe wiersze `<link>`/`<script>`; wygenerowany `index.html` jest **zatwierdzany w repozytorium**, więc walidator zewnętrzny, przeglądarka otwierająca szablon wprost i narzędzie zrzutów widzą zwykły plik. Test `testy/kontraktowe/test_index_z_manifestu.py` sprawdza, że `index.html` równa się wynikowi generatora (brak ręcznych wpisów), a kontenery `data-komponent` w treści `index.html` równają się liście `kontenery`.
4. Kolejność kaskady staje się jawna i testowalna: `test_kolejnosc_kaskady.py` sprawdza (a) że arkusze w manifeście mają dokładnie kolejność zamrożoną w `testy/kontraktowe/kontrakt/kaskada.json` (zmiana kolejności = świadoma zmiana pliku kontraktu w tym samym commicie), (b) że każda para z `zaleznosci_kaskady` (komponent rozszerzający po rozszerzanym) jest zachowana, (c) że złożony `<style>` ma te same reguły w tej samej kolejności co złożenie z `index.html` sprzed zmiany (test migracyjny etapu 3, usuwany w etapie 5), (d) `testy/zrzuty_ekranu.py porownaj` daje identyczne zrzuty widoków i stanów (jasny, ciemny, telefon).
5. Docelowe uporządkowanie kaskady (decyzja H6): podwarstwy `@layer aplikacja.podstawa, aplikacja.szkielet, aplikacja.obszary, aplikacja.widoki, aplikacja.okna` deklarowane raz w `style/warstwy.css`, a każdy arkusz komponentu w swojej podwarstwie (`@layer aplikacja.obszary { … }`); wtedy o wygranej decyduje deklaracja warstw, nie kolejność plików, a wewnątrz grupy kolejność z manifestu. Wprowadzane po etapie 3 z porównaniem zrzutów; do tego czasu kolejność z `kaskada.json` jest jedynym mechanizmem.

### D.4 Walidator interfejsu i generator

- Walidator `danaco-straznik-interfejsu` (poza repozytorium, wołany przez `danaco-diagnostic-wydanie:106`) sprawdza klasy z przedrostkiem nazwy komponentu i punkt montowania. Etap 0 zawiera próbę walidatora na drzewie z zagnieżdżonymi katalogami (decyzja H5); jeśli walidator zakłada `komponenty/<nazwa>/`, zmiana jest w walidatorze (jeden argument „korzeń komponentów rekurencyjnie”), a do tego czasu grupy istnieją tylko w manifeście (pole `grupa` przy każdym komponencie) i w `komponenty/README.md`.
- Generator `interfejs/skladanie.py` zachowuje dzisiejsze zasady (jeden `<style>`, jeden `<script id="program">`, pakiety jako funkcje `S => ({…})`, `SYMBOLE_PAKIETOW`), czyta kolejność z manifestu i sprawdza, że żaden moduł nie trafia do dwóch pakietów ani do pakietu i programu głównego (dziś łamane przez `kluczSzkicu`/`zapiszSzkic` — do naprawy w etapie 0).
- Dwa narzędzia deweloperskie w `narzedzia/interfejs/` (katalog główny repozytorium, nieinstalowany): `przenies_komponent.py <nazwa> <grupa>` (przenosi katalog, przepisuje importy względne we wszystkich modułach ES i w testach `.cjs`/`.py`, aktualizuje README) i `generuj_index.py`. Przeniesienia wykonuje się hurtem jednym commitem (F, etap 3a).

### D.5 Pełna tabela mapowania komponentów (126)

Rodzaj: **P** przeniesienie bez zmiany nazwy, **Z** zmiana nazwy (nowy przedrostek klas), **+** dodatkowe pliki wchodzące do katalogu. Ścieżki względem `app/szablon/komponenty/`.

| Dziś | Docelowo | Rodzaj | Uwagi |
|---|---|---|---|
| `blok` | `podstawa/blok` | P | |
| `dymek` | `podstawa/dymek` | P | |
| `dziennik-zadania` | `podstawa/dziennik-zadania` | P | tylko arkusz |
| `fakty-wiersze` | `podstawa/fakty-wiersze` | P | tylko arkusz |
| `filtry` | `podstawa/filtry` | P | |
| `kafelek` | `podstawa/kafelek` | P | tylko arkusz |
| `komunikat` | `podstawa/komunikat` | P | 77 klientów |
| `ladowanie` | `podstawa/ladowanie` | P | tylko arkusz |
| `link-akcji` | `podstawa/link-akcji` | P | tylko arkusz |
| `link-strzalka` | `podstawa/link-strzalka` | P | |
| `lista-stopniowa` | `podstawa/lista-stopniowa` | P | |
| `miernik` | `podstawa/miernik` | P | |
| `okno` | `podstawa/okno` | P | tylko arkusz |
| `plakietka` | `podstawa/plakietka` | P | |
| `pole` | `podstawa/pole` | P | tylko arkusz |
| `powiadomienie` | `podstawa/powiadomienie` | P | |
| `przegladanie-opisow` | `podstawa/przegladanie-opisow` | P | tylko moduł |
| `przycisk` | `podstawa/przycisk` | P | |
| `roznice` | `podstawa/roznice` | P, + | dochodzi `roznice-model.js` ← `wspolne/roznice-model.js` i jego test z `modele_js/` |
| `rozwijany-blok` | `podstawa/rozwijany-blok` | P | |
| `statystyki` | `podstawa/statystyki` | P | |
| `symbole-ikon` | `podstawa/symbole-ikon` | P | tylko fragment HTML |
| `tabela` | `podstawa/tabela` | P | |
| `wstega` | `podstawa/wstega` | P | |
| `zaznaczanie-hurtowe` | `podstawa/zaznaczanie-hurtowe` | P | |
| `pomin-do-tresci` | `szkielet/pomin-do-tresci` | P | |
| `naglowek` | `szkielet/naglowek` | P | import domen do zamrożonej listy (D.2) |
| `naglowek-strony` | `szkielet/naglowek-strony` | P | |
| `panel-nawigacji` | `szkielet/panel-nawigacji` | P | |
| `stopka` | `szkielet/stopka` | P | |
| `baner` | `szkielet/baner` | P | |
| `stan-polaczenia` | `szkielet/stan-polaczenia` | P | |
| `tresc` | `szkielet/tresc` | P | tylko fragment HTML |
| `bez-javascriptu` | `szkielet/bez-javascriptu` | P | |
| `komunikat-aplikacji` | `szkielet/komunikat-aplikacji` | P | |
| `nowa-wersja` | `szkielet/nowa-wersja` | P | tylko moduł |
| `propozycja-powiadomien` | `szkielet/propozycja-powiadomien` | P | tylko moduł |
| `telefon` | `szkielet/telefon` | P | |
| `szukaj` | `szkielet/szukaj` | P | |
| `pomoc` | `szkielet/pomoc` | P | |
| `pulpit` | `szkielet/pulpit` | P | tylko moduł |
| `strona-serwera` | `szkielet/strona-serwera` | P | tylko moduł |
| `strona-obszaru` | `szkielet/strona-obszaru` | P | tylko moduł |
| `obszary` | `szkielet/obszary` | P | panel listy obszarów |
| `szczegoly` | `szkielet/szczegoly` | P | strony szczegółów (proces, usługa, kontener, maszyna, sesja, alarm, grupa) |
| `okno-naprawy` | `szkielet/okno-naprawy` | P | okno potwierdzenia wspólne wszystkich napraw |
| `panel-akcji` | `szkielet/panel-akcji` | P | |
| `logowanie` | `wlasciciel/logowanie` | P | |
| `profil` | `wlasciciel/profil` | P | |
| `serwery-dodawanie` | `serwery/serwery-dodawanie` | P | |
| `alarmy` | `obszary/alarmy` | P | |
| `alarm` | `obszary/alarm` | P | karta alarmu |
| `alarmy-dzialania` | `obszary/alarmy-dzialania` | P | |
| `procesor` | `obszary/procesor` | P | tylko moduł |
| `pamiec` | `obszary/pamiec` | P | |
| `dyski` | `obszary/dyski` | P | |
| `uslugi` | `obszary/uslugi` | P | tylko moduł |
| `zadania` | `obszary/zadania` | P | tylko moduł |
| `automatyzacje` | `obszary/automatyzacje` | P | ładowany na żądanie (pakiet `obszary`) |
| `kontenery` | `obszary/kontenery` | P | |
| `procesy` | `obszary/procesy` | P | |
| `maszyny` | `obszary/maszyny` | P | także okno wyników |
| `siec` | `obszary/siec` | P | tylko moduł |
| `polaczenia` | `obszary/polaczenia` | P | pakiet `obszary` |
| `sesje-claude` | `obszary/sesje-claude` | P | |
| `kosz` | `obszary/kosz` | P | obszar i okno kosza |
| `kopie` | `obszary/kopie` | P | |
| `aktualizacje` | `obszary/aktualizacje` | P | |
| `dostep` | `obszary/dostep` | P | |
| `uwierzytelnienia` | `obszary/uwierzytelnienia` | P | brak `README.md` — do uzupełnienia |
| `konta` | `obszary/konta` | P | |
| `zapora` | `obszary/zapora` | P | tylko moduł |
| `dzienniki` | `obszary/dzienniki` | P | |
| `witryny` | `obszary/witryny` | P | |
| `danaco-too` | `obszary/danaco-too` | P | pakiet `obszary` |
| `wykres` | `obszary/wykres` | P | obszar „Ostatnia godzina” (`ocenaObszaruTrend`) |
| `centrum-napraw` | `obszary/centrum-napraw` | P | pakiet `obszary` |
| `historia-napraw` | `obszary/historia-napraw` | P | obszar „Naprawy” |
| `formularz-zarzadzania` | `obszary/formularz-zarzadzania` | P | tylko arkusz; wspólny dla obszarów zarządzania |
| `eksplorator` | `pliki/eksplorator` | P | |
| `edytor` | `pliki/edytor` | P | |
| `element-sciezki` | `pliki/element-sciezki` | P | |
| `wlasciwosci` | `pliki/wlasciwosci` | P | |
| `uprawnienia` | `pliki/uprawnienia` | P | |
| `przywracanie-kopii` | `pliki/przywracanie-kopii` | P | |
| `tabela-plikow` | `pliki/tabela-plikow` | P | tylko arkusz; rozszerzany przez `kosz` i `poczta` (zależność kaskady) |
| `terminal` | `terminal/terminal` | P | |
| `samouczek` | `terminal/samouczek` | P | |
| `asystent` | `asystent/asystent` | P, + | dochodzi `asystent-stale.js` ← `wspolne/asystent-stale.js` |
| `asystent-plik-wejscie` | `asystent/asystent-plik-wejscie` | P | tylko fragment HTML |
| `pasek-wierzch` | `asystent/pasek-wierzch` | P | |
| `ustawienia-asystenta` | `asystent/ustawienia-asystenta` | P | |
| `poczta` | `poczta/poczta` | P | |
| `strony` | `strony/strony` | P | tylko moduł |
| `odwiedziny` | `odwiedziny/odwiedziny` | P | pakiet `narzedzia`; `odwiedziny-adresy.js` zostaje, rozbiór trasy rejestrowany w `trasy.js` |
| `repozytorium-konfiguracji` | `repozytorium-konfiguracji/repozytorium-konfiguracji` | P, + | dochodzą `konfiguracja-model.js`, `konfiguracja-dane.js` ← `wspolne/` |
| `konfiguracja-drzewo` | `repozytorium-konfiguracji/konfiguracja-drzewo` | P | |
| `konfiguracja-plik` | `repozytorium-konfiguracji/konfiguracja-plik` | P | |
| `konfiguracja-historia` | `repozytorium-konfiguracji/konfiguracja-historia` | P | |
| `konfiguracja-edycja` | `repozytorium-konfiguracji/konfiguracja-edycja` | P | |
| `konfiguracja-wdrozenie` | `repozytorium-konfiguracji/konfiguracja-wdrozenie` | P | |
| `zakladka-config` | `konfiguracja-code-cli/zakladka-config` | P, + | dochodzą `config-model.js`, `config-dane.js`, `config-akcje.js`, `elementy-config.js` ← `wspolne/` (nazwy plików zostają) |
| `config-uruchomienia` | `konfiguracja-code-cli/config-uruchomienia` | P | |
| `config-alarmy` | `konfiguracja-code-cli/config-alarmy` | P | |
| `config-raport` | `konfiguracja-code-cli/config-raport` | P | tylko moduł |
| `config-wersje` | `konfiguracja-code-cli/config-wersje` | P | |
| `config-miejsce` | `konfiguracja-code-cli/config-miejsce` | P | |
| `config-edycja` | `konfiguracja-code-cli/config-edycja` | P | zależność kaskady po `zakladka-config` |
| `config-code-cli` | `konfiguracja-code-cli/config-code-cli` | P | |
| `config-zmiany` | `konfiguracja-code-cli/config-zmiany` | P | |
| `config-zasoby` | `konfiguracja-code-cli/config-zasoby` | P, + | dochodzą `config-zasoby-dane.js`, `config-zasoby-akcje.js` ← `wspolne/` |
| `config-podglad-zasobu` | `konfiguracja-code-cli/config-podglad-zasobu` | P | |
| `config-instrukcja` | `konfiguracja-code-cli/config-instrukcja` | P | |
| `config-mcp` | `konfiguracja-code-cli/config-mcp` | P | |
| `config-podagenci` | `konfiguracja-code-cli/config-podagenci` | P | |
| `config-polityka` | `konfiguracja-code-cli/config-polityka` | P | |
| `config-nowe-miejsce` | `konfiguracja-code-cli/config-nowe-miejsce` | P | |
| `config-historia-zasobow` | `konfiguracja-code-cli/config-historia-zasobow` | P | |
| `config-publikacja` | `konfiguracja-code-cli/config-publikacja` | P | |
| `config-zmienne-danaco` | `konfiguracja-code-cli/config-zmienne-danaco` | P | |
| `config-hooks` | `konfiguracja-code-cli/hooki` | Z, + | klasy `config-hooks-*` → `hooki-*`; pakiet `hooki`; dochodzi `hooki-dane.js` ← `wspolne/config-hooks-data.js` |
| `config-releases` | `narzedzia/wydania` | Z | klasy `config-releases-*` → `wydania-*`; trasa `#/wydania` bez zmian |
| `config-costs` | `narzedzia/koszty` | Z | klasy → `koszty-*`; `#/koszty` |
| `config-orders` | `narzedzia/zlecenia` | Z | klasy → `zlecenia-*`; `#/zlecenia` |
| `config-accounts` | `narzedzia/konta-modelu` | Z | klasy → `konta-modelu-*`; `#/konta-modelu` |
| `config-dostepy` | `narzedzia/dostepy` | Z | klasy → `dostepy-*`; `#/dostepy` |

Moduły `wspolne/` (30): `stale`, `drzewo-dom`, `uzgadnianie`, `formatowanie`, `oceny`, `opisy`, `trasy`, `historia-przegladarki` → `wspolne/podstawa/`; `komunikacja`, `rysowanie-widoku`, `widoki`, `rejestr-obszarow`, `rejestry-zarzadzania`, `serwery`, `dla-obszarow`, `zarzadzanie`, `pakiet-na-zadanie`, `uruchomienie` → `wspolne/program/`; `config-model`, `config-dane`, `config-akcje`, `elementy-config` → `komponenty/konfiguracja-code-cli/zakladka-config/`; `config-zasoby-dane`, `config-zasoby-akcje` → `…/config-zasoby/`; `config-hooks-data` → `…/hooki/hooki-dane.js`; `konfiguracja-model`, `konfiguracja-dane` → `komponenty/repozytorium-konfiguracji/repozytorium-konfiguracji/`; `roznice-model` → `komponenty/podstawa/roznice/`; `asystent-stale` → `komponenty/asystent/asystent/`.

## E. Testy, dokumentacja, konfiguracja narzędzi

### E.1 Struktura testów (`app/testy/`)

```
app/testy/
├── __init__.py                 tylko docstring; podstawienia globalne (dziennik, `_dziala_jako_root`) przechodzą do pomoce/srodowisko.py, importowanego przez __init__ każdego podpakietu
├── pomoce/                     podstawa, srodowisko, konfiguracja_code_cli (← pomoce_config), zarzadzanie (← pomoce_zarzadzania), odwiedziny (← odwiedziny_pomoc), mmdb_probny,
│                               atrapa_stalwart (← mock_stalwart), repozytorium_probne, stan_probny, dane_config, zrzuty_ekranu (narzędzie), konta_systemowe (atrapa `pwd.getpwnam` dla konta `admin`)
├── jednostkowe/                odbicie pakietu: rdzen/ ustawienia/ wspolne/ interfejs/ zbieracze/ domeny/<domena>/ akcje/ http/ usluga/ polecenia/ pomiar/
├── integracyjne/               dwie usługi na localhost, prawdziwe PTY, prawdziwy git, przestrzenie nazw (`unshare`), narzędzia (instalator, wydania), programy zewnętrzne
├── kontraktowe/                kontrakt zewnętrzny zamrożony w kontrakt/*.json + test_nazwy_akcji
├── architektura/               warstwy, cykle, rozmiary, słownictwo, wyjątki, zapis atomowy, README katalogów, importy interfejsu, aliasy (do etapu 5)
├── przegladarkowe/             test_*_przegladarka.py + przegladarka/ (scenariusze .cjs, atrapy stub-*.cjs, kolejka) + modele_js/ (node --test)
├── e2e/, pomiar/ (scenariusze), dane/   bez zmian
└── rownolegle.py               odkrywanie po pakietach (`testy.przegladarkowe.*`), `PROCESY_PRZEGLADARKI` po nazwie modułu bez ścieżki
```

Zasady: test jednostkowy importuje tylko moduł testowany i `pomoce`; testy nie importują się nawzajem (dziś `test_serwer` ← `test_akcje`, `test_powiadomienia_push`, `test_uwierzytelnianie`; wspólne atrapy `FalszywiSasiedzi`, `UrzadzenieProbne`, `PodstawaUwierzytelniania` idą do `pomoce/`); test, który potrzebuje roota, konta systemowego, programu zewnętrznego albo sieci, jest w `integracyjne/` i sam się pomija z czytelnym powodem (`skipTest`), nigdy nie kończy błędem środowiska; każda klasa testów nadal jest osobną grupą `rownolegle.py`. `unittest discover -s testy -t .` działa bez zmian (pakiety z `__init__.py`), więc polecenie z `app/README.md` zostaje.

Mapowanie 192 plików `test_*.py` (pozostałe 12 modułów katalogu to pomoce, zmapowane wyżej do `pomoce/`; nazwy bez zmian poza czterema wskazanymi; każdy pakiet prac przenosi testy swoich modułów, W1 przenosi `pomoce/` i zakłada katalogi):

| Katalog docelowy | Pliki |
|---|---|
| `jednostkowe/rdzen/` | `test_pliki`, `test_oczyszczanie`, `test_pamiec_procesu`, `test_uprawnienia_uslugi` |
| `jednostkowe/ustawienia/` | `test_ustawienia`, `test_config_ustawienia` |
| `jednostkowe/wspolne/` | `test_jednostki`, `test_caddy_odczyt`, `test_caddy_walidacja`, `test_dns_publiczny`, `test_harmonogram`, `test_opisy_uslug`, `test_kontrola_skladni`, `test_wireguard` (część z przestrzenią sieci → `integracyjne/`) |
| `jednostkowe/interfejs/` | `test_skladanie_interfejsu`, `test_strona`, `test_szablon_funkcje`, `test_pakiety_na_zadanie`, `test_service_worker`, `test_modele_js`, `test_zrzuty_ekranu` |
| `jednostkowe/zbieracze/` | `test_system`, `test_procesy`, `test_uslugi`, `test_kontenery`, `test_maszyny`, `test_siec`, `test_sesje`, `test_kosz`, `test_kopie`, `test_zadania`, `test_aktualizacje`, `test_zdrowie_dyskow`, `test_kontrole_zewnetrzne`, `test_porzadek`, `test_alarmy`, `test_alarmy_zadan`, `test_trend_i_stanu` |
| `jednostkowe/domeny/wlasciciel/` | `test_uwierzytelnianie`, `test_logowanie`, `test_kody_logowania`, `test_powiadomienia_push` |
| `jednostkowe/domeny/serwery/` | `test_sasiedzi`, `test_dodawanie_serwerow`, `test_polaczenia` |
| `jednostkowe/domeny/pliki/` | `test_eksplorator`, `test_eksplorator_nazwy`, `test_archiwum_zip`, `test_kopiowanie`, `test_kosz_wpisy`, `test_wlasciwosci`, `test_uprawnienia`, `test_uprawnienia_bezpieczenstwo`, `test_punkty_kopii`, `test_katalog_terminala`, `test_historia_sciezki`, `test_konto_wejdzie_bez_roota`, `test_usuniecie_katalogu` |
| `jednostkowe/domeny/zarzadzanie/` | `test_konta_serwera`, `test_konta_bezpieczenstwo`, `test_zapora`, `test_zapora_blokada`, `test_fail2ban`, `test_porty_dockera`, `test_kontenery_akcje`, `test_witryny_caddy`, `test_dziennik_systemowy`, `test_dyski_szczegoly`, `test_procesy_lista`, `test_zarzadzanie_uslugami`, `test_zadania_szczegoly`, `test_akcje_zadan`, `test_dostep`, `test_dostep_klucz`, `test_zakonczenie_grup`, `test_akcje_maszyn`, `test_wyniki_maszyn`, `test_danaco_code_cli_sessions`, `test_tokeny_github` |
| `jednostkowe/domeny/aktualizacje/` | `test_wstrzymanie_pakietow` |
| `jednostkowe/domeny/alarmy/` | `test_alarmy_dzialania`, `test_powiadomienia_alarmow` |
| `jednostkowe/domeny/strony/` | `test_strony`, `test_strony_cele`, `test_strony_historia`, `test_strony_sondy`, `test_strony_na_zadanie` |
| `jednostkowe/domeny/odwiedziny/` | `test_agenci`, `test_zrodla_ruchu`, `test_mmdb`, `test_dzienniki_caddy`, `test_odwiedziny_automaty`, `test_odwiedziny_dokladnosc`, `test_odwiedziny_domeny`, `test_odwiedziny_godziny`, `test_odwiedziny_klasyfikacja`, `test_odwiedziny_odpornosc`, `test_odwiedziny_zapytania`, `test_odwiedziny_zbieranie`, `test_search_console` |
| `jednostkowe/domeny/poczta/` | `test_zarzadzanie_poczta`, `test_cloudflare_poczta`, `test_poczta_serwerow` |
| `jednostkowe/domeny/asystent/` | `test_asystent`, `test_asystent_polecenia`, `test_asystent_regula_glosu`, `test_asystent_ustawienia`, `test_asystent_zalaczniki`, `test_mowa_google` |
| `jednostkowe/domeny/repozytorium_konfiguracji/` | `test_repozytorium_konfiguracji` |
| `jednostkowe/domeny/konfiguracja_code_cli/` | `test_config_code_cli_cofniecie`, `test_config_code_cli_katalog`, `test_config_code_cli_zapis`, `test_config_code_cli_zgodnosc`, `test_config_git_projekty`, `test_config_hooki_zainstalowane`, `test_config_hooks`, `test_config_katalog_zmiany`, `test_config_kod`, `test_config_nakladka`, `test_config_przechwytywanie`, `test_config_raport`, `test_config_rejestr`, `test_config_rozpoznanie`, `test_config_uklad_kont`, `test_config_wersje`, `test_config_zapis`, `test_config_zasoby`, `test_config_zgodnosc`, `test_config_zmienne_danaco`, `test_synchronizacja` |
| `jednostkowe/domeny/konta_modelu/` | `test_konta_modelu` |
| `jednostkowe/domeny/koszty/` | `test_costs` → `test_koszty` |
| `jednostkowe/domeny/zlecenia/` | `test_orders` → `test_zlecenia` |
| `jednostkowe/domeny/wydania/` | `test_releases` → `test_wydania` |
| `jednostkowe/domeny/dostepy/` | `test_dostepy` |
| `jednostkowe/domeny/danaco_too/` | `test_danaco_too` |
| `jednostkowe/akcje/` | `test_akcje`, `test_historia_napraw`, `test_odczyty_zarzadzania` |
| `jednostkowe/http/` | `test_serwer`, `test_serwer_maszyny`, `test_serwer_poczta`, `test_asystent_api`, `test_asystent_ustawienia_api`, `test_terminal_api`, `test_konfiguracja_api`, `test_kopie_punkty_api`, `test_wlasciwosci_api`, `test_uprawnienia_api`, `test_odwiedziny_api`, `test_config_api`, `test_konto_probne` |
| `jednostkowe/usluga/` | `test_usluga_probna` |
| `jednostkowe/polecenia/` | `test_sprawdzenie` |
| `jednostkowe/pomiar/` | `test_pomiar` |
| `integracyjne/` | `test_usluga`, `test_serwer_naprawczy`, `test_terminal`, `test_git_repozytorium`, `test_dane_config`, test kontraktowy adaptera hooków z programem `hook_rules.py` (dzisiejsza nazwa pliku zawiera zakazane słowo nr 1, Z.3) → `test_hooki_adapter_zewnetrzny`, `test_ochrona_aliasow`, `test_wyscigi_dowiazan`, `test_instalator_uklad`, `test_instalator_serwer_akcji`, `test_wydanie_ustawienia`, `test_wydanie_walidator`, `test_wydanie_zdalne`, `test_rownolegle` |
| `kontraktowe/` | `test_nazwy_akcji` + nowe: `test_trasy_api`, `test_lista_akcji`, `test_podpolecenia`, `test_ustawienia_pola`, `test_kody_bledow`, `test_stan_ksztalt`, `test_pliki_danych`, `test_jednostki_systemd`, `test_index_z_manifestu`, `test_kolejnosc_kaskady` |
| `architektura/` | nowe: `test_warstwy`, `test_cykle`, `test_rozmiary`, `test_slownictwo`, `test_wyjatki`, `test_zapis_atomowy`, `test_readme_katalogow`, `test_importy_interfejsu`, `test_readme_komponentow`, `test_aliasy` (etapy 1–4) |
| `przegladarkowe/` | `test_strona_przegladarka`, `test_aktualizacja_przegladarka`, `test_alarmy_dzialania_przegladarka`, `test_asystent_przegladarka`, `test_bezpieczenstwo_przegladarka`, `test_config_code_cli_przegladarka`, `test_danaco_code_cli_sessions_przegladarka`, `test_danaco_config_przegladarka`, `test_dostepnosc_tras_przegladarka`, `test_historia_napraw_przegladarka`, `test_kontenery_maszyny_przegladarka`, `test_kosz_kopie_aktualizacje_przegladarka`, `test_narzedzia_napraw_przegladarka`, `test_procesy_dyski_przegladarka`, `test_repozytorium_konfiguracji_przegladarka`, `test_sciezki_przegladarka`, `test_terminal_przegladarka`, `test_uslugi_dzienniki_przegladarka`, `test_witryny_linki_przegladarka`, `test_zrzuty_ekranu_przegladarka`, `test_pomiar_przegladarka` |

Test kontraktowy — zamrożone pliki w `testy/kontraktowe/kontrakt/`:

| Plik | Treść | Źródło porównania w kodzie |
|---|---|---|
| `trasy-api.json` | każda trasa: metoda, ścieżka, `sesja`, `zrodlo_strony`, `maks_tresci_b`, `dowody`, `tylko_z_sasiada` (ok. 190 wpisów, wyczytane z `serwer.py` w etapie 0) | `http.rejestr_tras.TRASY` |
| `akcje.json` | lista `AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `TYLKO_LOKALNIE`, akcje z sekretem | `akcje.rejestr` |
| `podpolecenia.json` | podpolecenia `danaco-diagnostic` z argumentami i wyborami (`pliki` operacje, `poczta` operacje, `odwiedziny` zestawienia, `aktualizuj` rodzaje) | `polecenia.zbuduj_parser()` |
| `ustawienia-pola.json` | `POLA_NAJWYZSZEGO_POZIOMU` i pola sekcji (`strony`, `odwiedziny`, `asystent`, `mowa`, `danaco_config`, `publikacja`, `search_console`, `konfiguracja_git`) | `ustawienia.domyslne` |
| `kody-bledow.json` | 144 kody → status HTTP | `http.bledy.KODY_BLEDOW` |
| `stan-ksztalt.json` | klucze stanu zbiorczego i każdej sekcji stanu serwera z `stan_probny` | `zbieracze.stan.zbiorczy(...)` na `pomoce.stan_probny` |
| `pliki-danych.json` | nazwy plików w katalogu sekretów, stanu (`/run/danaco-diagnostic`), danych (`data/*`) i dziennika akcji | stałe `NAZWA_PLIKU*` modułów domen (zebrane funkcją `pliki_danych()` każdej domeny) |
| `jednostki-systemd.json` | nazwy szablonów w `app/systemd/`, `ExecStart`, `SyslogIdentifier`, `WatchdogSec`, `TimeoutStopSec`, `MemoryMax` | pliki `app/systemd/*.szablon` |
| `kaskada.json` | kolejność arkuszy i modułów (nazwy komponentów) | `szablon/manifest.json` |
| `narzedzia.json` | podpolecenia `danaco-diagnostic-wydanie` (`wydaj`, `cofnij`, `lista`, `prepare`, `install-version`, `memory-check`, `push`, `preview`) i opcje instalatora (`--wyjscie`, `--serwer`, `--korzen`, `--wersja`, `--serwer-akcji`, `--odinstaluj`…) | `argparse` narzędzia wydań, sekcja pomocy instalatora |

Zmiana kontraktu jest możliwa tylko razem ze zmianą pliku `kontrakt/*.json` w tym samym commicie i wpisem w `dokumentacja/kontrakt-api.md` — test wymusza, żeby zmiana była świadoma i widoczna w przeglądzie.

### E.2 Dokumentacja

| Dziś | Docelowo | Treść |
|---|---|---|
| `README.md` (258 KB) | `README.md` (≤ 10 KB) | Cel, Kto korzysta, Wykaz (z odsyłaczami do dokumentów niżej), Sprzątanie, skrót „jak uruchomić i gdzie szukać” |
| „Obsługa strony”, „Co widać”, „Naprawy: ryzyko i cofnięcie”, „Historia napraw”, „Sesje Claude”, „Opis usług i porządek procesów”, „Zarządzanie usługami” | `dokumentacja/obsluga-strony.md` | obsługa dla właściciela |
| „Zarządzanie serwerem” (24 KB) | `dokumentacja/zarzadzanie-serwerem.md` | konta, zapora, dzienniki, kontenery, maszyny, witryny, procesy, dyski |
| „Stan i API”: „Usługa i pliki”, „Stan serwera”, „API HTTP”, „Kody błędów”, „Repozytorium konfiguracji” (API) | `dokumentacja/kontrakt-api.md` | kontrakt zewnętrzny; tabela tras generowana z `kontrakt/trasy-api.json` (`narzedzia/dokumentacja/tabela_tras.py`) |
| „Akcje (zamknięta lista)” (68 KB) | `dokumentacja/akcje.md` | tabela akcji po domenach; nagłówki sekcji = domeny z B.2 |
| „Ustawienia (`ustawienia.json`)” + `diagnostic-config/README.md` | `dokumentacja/ustawienia.md` | pola po sekcjach, wartości domyślne, pliki startowe |
| „Instalacja i aktualizacja” + opis `danaco-diagnostic-wydanie` z `app/README.md` | `dokumentacja/instalacja-i-wydania.md` | instalator, jednostki, wydania, cofnięcie, staging |
| „Danaco Config (zaplecze zakładki)” | `dokumentacja/danaco-config.md` | zaplecze i interfejs zakładki; `dokumentacja/danaco-code-cli-config/` bez zmian |
| „Asystent AI” | `dokumentacja/asystent.md` | |
| „Terminal w przeglądarce” | `dokumentacja/terminal.md` | |
| „Odwiedziny” | `dokumentacja/odwiedziny.md` | |
| „Poczta” | `dokumentacja/poczta.md` | |
| „Kontrole aplikacji i powiadomienia push”, „Pomiar czasu na stronie witryn” | `dokumentacja/kontrole-i-powiadomienia.md` | |
| „Bezpieczeństwo i ryzyka”, konto próbne, CSP, sandbox | `dokumentacja/bezpieczenstwo.md` | |
| „Rozwiązywanie problemów” | `dokumentacja/rozwiazywanie-problemow.md` | |
| decyzje właściciela rozsiane po README i `rozbudowa.md` | `dokumentacja/decyzje-wlasciciela.md` | rejestr z datą, treścią, źródłem (jedno miejsce; zakazane słowa, R-08, decyzja 28, 07.10, 11.10, 17.10…) |
| — | `dokumentacja/architektura.md` | ten projekt po wdrożeniu: warstwy, reguły, słownik nazw, jak dodać domenę/trasę/akcję/komponent (lista kroków) |
| `dokumentacja/rozbudowa.md` | `dokumentacja/dziennik-rozbudowy.md` (zamrożony) + `dokumentacja/zaleglosci.md` (← `docs/zaleglosci.md`) | dziennik historyczny osobno od zaległości |
| `docs/` | `dokumentacja/audyty/2026-10-11/`, `dokumentacja/audyty/2026-10-18/`, `dokumentacja/audyty/zmiana-nazw-e1.md` | decyzja H2 |
| `dokumentacja/README.md` | wykaz wszystkich dokumentów (Cel / Kto korzysta / Wykaz / Sprzątanie) | właściciel pliku: W4 |

Każdy nowy katalog kodu dostaje `README.md` w obowiązującym układzie; `testy/architektura/test_readme_katalogow.py` sprawdza obecność pliku i czterech nagłówków we wszystkich katalogach repozytorium poza `__pycache__`, `zrodlo/` pakietów zewnętrznych i `.git`.

### E.3 Konfiguracja narzędzi

| Plik | Treść | Uwagi |
|---|---|---|
| `pyproject.toml` (korzeń) | `[project] name = "danaco-diagnostic"`, `requires-python = ">=3.13"`, `dependencies = []`; `[tool.ruff]` (treść dzisiejszego `ruff.toml`: `line-length = 130`, `select` + `I`, `UP`, `C901`, `PLR0915`, `N` wybrane; `[tool.ruff.lint.mccabe] max-complexity = 12`; `[tool.ruff.lint.pylint] max-statements = 60`; `per-file-ignores` dla testów) | bez zależności; `ruff.toml` usunięty (ruff czyta `pyproject.toml`); instalator go nie kopiuje (jak dziś `ruff.toml`) |
| `danaco-diagnostic-wydanie` | krok 0 przed walidatorem interfejsu: `ruff check app` (brak programu `ruff` na serwerze testów = błąd wydania, nie pominięcie) | bramka |
| `testy/architektura/test_ruff.py` | uruchamia `ruff check app`, gdy `ruff` jest w `PATH`; inaczej `skipTest` z komunikatem | druga bramka (lokalna) |
| `narzedzia/` (korzeń, nieinstalowany) | `przenies_modul.py` (przenosi moduł Pythona, zakłada alias tożsamościowy, przepisuje importy w pakiecie i testach), `interfejs/przenies_komponent.py`, `interfejs/generuj_index.py`, `interfejs/readme_komponentow.py`, `dokumentacja/tabela_tras.py`, `architektura/graf_importow.py` (wypis fan-in/fan-out i cykli jak w Z.1) | README katalogu |
| `.gitignore` | bez zmian | |
| `app/danaco-diagnostic-zainstaluj` | bez zmian funkcjonalnych; `rsync` nadal kopiuje całe `app/` (podpakiety są w nim) | kontrakt |

## F. Strategia migracji (testy zielone po każdym etapie)

Definicja „zielone”: wynik `cd app && /usr/bin/python3 -m testy.rownolegle jednostkowe` bez nieudanych grup poza listą środowiskową z `01-testy-bazowe.md` (konto `admin`, `rsync`, root, inny system plików), `ruff check app` bez błędów, a na serwerze testów (danaco-nexus) także `testy.rownolegle przegladarkowe` i `testy/zrzuty_ekranu.py porownaj` bez różnic. Każdy etap kończy się scaleniem do `main` i — dla etapów 2, 3 i 5 — wydaniem na staging przez `danaco-diagnostic-wydanie prepare`.

### Mechanizm aliasów tożsamościowych (etapy 1–4)

Moduł w starej ścieżce staje się aliasem tego samego obiektu modułu, więc `mock.patch("danaco_diagnostic.sasiedzi._dziala_jako_root")` w testach, `from . import kosz_wpisy` w nieprzeniesionych modułach i `import danaco_diagnostic.releases` w `danaco-diagnostic-wydanie` działają bez zmian:

```python
# app/danaco_diagnostic/sasiedzi.py (alias zgodności, usuwany w etapie 5)
"""Alias zgodności: moduł przeniesiony do `domeny/serwery/sasiedzi.py` (etap 1 migracji)."""
import sys as _sys
from .domeny.serwery import sasiedzi as _modul
_sys.modules[__name__] = _modul
```

`testy/architektura/test_aliasy.py` sprawdza dla każdego aliasu, że `danaco_diagnostic.<stary> is danaco_diagnostic.<nowa ścieżka>`, a lista aliasów (`narzedzia/aliasy.json`, tworzona przez `przenies_modul.py`) jest jedynym źródłem; test zapadki pilnuje, żeby żaden nowy moduł nie powstał w korzeniu pakietu poza `__init__.py` i `__main__.py`. To samo dla testów: `testy/podstawa.py` → alias `testy.pomoce.podstawa`.

| Etap | Zakres (pliki) | Kto | Ryzyka | Jak sprawdzić |
|---|---|---|---|---|
| **0. Bramki i narzędzia** (1–2 dni) | `pyproject.toml` (z `ruff.toml`), naprawa 12 błędów ruff, krok `ruff` w `danaco-diagnostic-wydanie`; `testy/kontraktowe/kontrakt/*.json` wyczytane z dzisiejszego kodu + testy kontraktowe (trasy z `serwer.py`, akcje, podpolecenia, pola ustawień, kody błędów, kształt stanu, pliki danych, jednostki, narzędzia); `testy/architektura/` z zapadkami (`test_cykle` z zamrożoną listą 5 cykli, `test_warstwy` z listą dzisiejszych naruszeń, `test_wyjatki` z liczbą 65, `test_slownictwo` z listą wyjątków); `szablon/manifest.json` wygenerowany z `index.html` + `generuj_index.py` + `test_index_z_manifestu`, `test_kolejnosc_kaskady` (`kaskada.json`); `narzedzia/przenies_modul.py`, `przenies_komponent.py`, `aliasy.json`; naprawa znanych usterek testów (Node 22 w `test_modele_js`, duplikat `kluczSzkicu`/`zapiszSzkic`, próg pamięci) i atrapa konta `admin` w `pomoce/konta_systemowe.py`; próba walidatora interfejsu na drzewie z zagnieżdżonymi katalogami (H5) | W1 (bramki, aliasy, ruff), W3 (kontrakt API, manifest, generator) | Zamrożone kontrakty wyczytane błędnie (np. zła wartość `sesja` trasy) — dlatego pliki kontraktu powstają skryptem z kodu, nie ręcznie, a wynik przegląda W3 i W4 | zielone + nowe testy kontraktowe przechodzą na niezmienionym kodzie; `ruff check app` = 0; `git diff --stat` ogranicza się do plików z zakresu |
| **1. Podpakiety z aliasami** (2–3 dni, równolegle W1–W10) | każdy pakiet prac przenosi swoje moduły do `rdzen/ ustawienia/ wspolne/ zbieracze/ domeny/… akcje/ http/ usluga/ polecenia/ interfejs/` narzędziem `przenies_modul.py` (alias w starej ścieżce), wykonuje podziały `D` z C.2 i usuwa cykle; `BladAkcji` i wyjątki do `rdzen/bledy.py` (W1 pierwszego dnia; `uwierzytelnianie` reeksportuje); testy jednostkowe przenoszone razem z modułami do `testy/jednostkowe/…`; każdy nowy katalog z `README.md` | wszyscy; W1 najpierw (`rdzen`, `bledy`, `pomoce/`), reszta po jego scaleniu (dzień 1) | Dwa pakiety przenoszą ten sam moduł — niemożliwe przy rozłącznym podziale z G; import prywatnej nazwy z innego modułu (`_odmowa`) — test aliasów i uruchomienie całości wykrywają; `type(test).__module__` w `rownolegle.py` dla przeniesionych testów — `rownolegle` liczy grupy z odkrycia, więc działa | po każdym scaleniu: zielone, `test_aliasy`, zapadki architektury tylko maleją (`test_cykle` lista pusta po etapie) |
| **2. Rozbicie `serwer.py` i `usluga.py`, jeden protokół akcji i jeden wykonawca zdalny** (2–3 dni) | 2a (W3): mechaniczny podział `serwer.py` na `http/*` i `http/trasy/*` ze starymi nazwami modułów domen (aliasy), `rejestr_tras` z dekoratorem, `test_trasy_api` zielony; 2b (W3): deklaratywne `Trasa.sesja/zrodlo_strony/maks_tresci_b/dowody` zgodnie z `trasy-api.json`, wpisy dziennika z HTTP do serwisów domen; 2c (W4): `usluga/*`, `UstawieniaZywe`, `Petla`, `kompozycja`, `akcje/rejestr`, `akcje/wykonanie`, `akcje/cele`, `akcje/zdalnie`, `akcje/odczyty`, `serwery/zdalne` i adaptery (`pliki/serwerow`, `poczta/serwerow`, `zadania_szczegoly`, `OdczytySerwerow`); 2d (W6, W2 po scaleniu 2c): moduły akcji wydzielone z `akcje.py` (procesy, maszyny, serwer, dostęp, aktualizacje, połączenia) w protokole modułu | W3, W4, potem W2 i W6 | Subtelne różnice zachowania sesji (kolejność: odbiór treści przed sprawdzeniem sesji w niektórych trasach) — chroni `trasy-api.json` i `test_serwer.py`; wydajność budowy tablicy tras (poprawa, nie ryzyko); zmiana kolejności startu wątków — lista kroków `start()` przeniesiona 1:1 i test `test_usluga` | zielone; `test_trasy_api`, `test_lista_akcji`, `test_nazwy_akcji`; staging `danaco-diagnostic-wydanie prepare` na danaco-nexus (e2e) |
| **3. Interfejs** (2 dni) | 3a (W3, jeden commit o ustalonej godzinie po scaleniu wszystkich gałęzi etapu 2): `przenies_komponent.py` dla 126 komponentów i 30 modułów wspólnych według D.5, przepisanie importów, `index.html` wygenerowany z manifestu (nazwy), `PAKIETY_NA_ZADANIE` z manifestu, `katalog_komponentow`; 3b (W3): `test_importy_interfejsu` z zamrożoną listą, rejestracja rozbioru tras odwiedzin i wywołań zwrotnych historii; 3c (W8): zmiana nazw 6 komponentów narzędzi (klasy, selektory `.cjs`, zrzuty), `README.md` dla `uwierzytelnienia`; 3d (W3, po decyzji H6): podwarstwy kaskady | W3, W8 | Walidator zewnętrzny nie zna zagnieżdżenia (H5) — sprawdzone w etapie 0, inaczej 3a odkładane, a grupy zostają w manifeście; przepisanie importów przez narzędzie gubi import z aliasem `as` (dziś zakazane w pakietach, `skladanie_interfejsu._importy_nazwane`) — test składania wykrywa; zrzuty ekranu różne po 3c (nowe nazwy klas) — porównanie po zmianie nazw w selektorach, nie w wyglądzie | zielone; `zrzuty_ekranu porownaj` bez różnic po 3a i 3b; `test_index_z_manifestu`, `test_kolejnosc_kaskady`; przeglądarkowe na danaco-nexus; walidator interfejsu przez `danaco-diagnostic-wydanie prepare` |
| **4. Testy i dokumentacja** (2 dni) | `testy/integracyjne/`, `przegladarkowe/` (przeniesienia, `rownolegle.py` po pakietach, `PROCESY_PRZEGLADARKI`), `pomoce/` bez aliasów w testach, usunięcie importów między testami (atrapy do `pomoce/`); podział `README.md` na dokumenty z E.2, `dokumentacja/README.md`, `decyzje-wlasciciela.md`, `architektura.md`; README każdego katalogu; `docs/` → `dokumentacja/audyty/` (H2) | wszyscy (własne testy i dokumenty), W4 (README korzenia, wykaz dokumentacji), W1 (`rownolegle`, `pomoce`) | Zgubienie treści przy podziale README — podział skryptem po nagłówkach (`narzedzia/dokumentacja/podziel_readme.py`) z testem sumy bajtów treści (bez nagłówków) przed i po; odsyłacze do `README.md#rozdzial` w kodzie i w `dokumentacja/` — `grep` i test odsyłaczy (`test_odsylacze_dokumentacji.py`, tylko pliki lokalne) | zielone; `test_readme_katalogow`; `rownolegle.py wszystkie` na danaco-nexus liczy tyle samo testów co przed etapem (4 235 ± nowe) |
| **5. Usunięcie aliasów i zaostrzenie bramek** (1 dzień) | usunięcie modułów-aliasów z korzenia pakietu i z `testy/`, reeksportów w `rdzen/kontekst.py` i `uwierzytelnianie.py`, `narzedzia/aliasy.json` pusty; `test_warstwy` z docelową macierzą bez listy wyjątków; `test_rozmiary` i reguły `C901`/`PLR0915` jako bramka; `test_wyjatki` z docelową listą; usunięcie testu migracyjnego porównania `<style>`; wydanie produkcyjne | W1 | Zewnętrzne odwołania do starych ścieżek: `danaco-diagnostic-wydanie:640` (`danaco_diagnostic.releases` → `domeny.wydania`) i `:647` (`danaco_diagnostic.ustawienia` — bez zmian, pakiet), `testy/e2e/usluga_probna.py` (`danaco_diagnostic.usluga.Usluga` — bez zmian) | zielone; `grep -rn "danaco_diagnostic\.[a-z_]*" app/danaco-diagnostic-wydanie testy/e2e` tylko nowe ścieżki; `danaco-diagnostic-wydanie wydaj` |

Kolejność scalania w etapie 1: W1 → (W2, W5, W6, W9, W10 równolegle) → W4 → (W7, W8) → W3; w etapie 2: W3 (2a) → W4 (2c) → W3 (2b) → W2/W6 (2d). Gałąź każdego pakietu prac powstaje z `main` po scaleniu etapu 0; scalenie do `main` wymaga zielonego przebiegu równoległego na serwerze testów (robi go orkiestrator), a konflikty w plikach styku rozstrzyga ich właściciel (G).

## G. Podział na 10 równoległych pakietów prac (W1–W10)

Zasady wspólne: każdy pakiet pracuje w osobnym drzewie roboczym na gałęzi `arch/W<n>-<nazwa>` założonej z `main` po scaleniu etapu 0; dotyka wyłącznie plików ze swojej listy (każdy plik repozytorium należy do dokładnie jednego pakietu) oraz plików styku przez **zgłoszenie** (dokładne wiersze do dodania, w dziennym raporcie pakietu); właściciel pliku styku wprowadza zgłoszenia tego samego dnia i scala; każdy pakiet codziennie przebazowuje się na `main`; przeniesienia plików JS wykonuje wyłącznie W3 w jednym commicie (etap 3a) po scaleniu gałęzi etapu 2; nikt nie zmienia nazw modułów spoza swojej listy. Ścieżki plików w listach to stan dzisiejszy (przed przeniesieniem). Nakład w osobodniach pracy wykonawcy (sesja z testami).

| Pakiet | Zakres i pliki (dziś) | Tworzy (nowe) | Nakład |
|---|---|---|---|
| **W1 Rdzeń, ustawienia, wspólne, bramki** | Python: `__init__`, `dziennik`, `pliki`, `kontekst`, `oczyszczanie`, `uprawnienia_uslugi`, `pamiec_procesu`, `opis_akcji`, `ustawienia`, `jednostki`, `poza_sandbox`, `wireguard`, `caddy_odczyt`, `caddy_walidacja`, `dns_publiczny`, `acl_posix`, `git_repozytorium`, `kontrola_skladni`, `poczta` (SMTP), `wiadomosci`, `krytyczne`, `opisy_uslug`, `harmonogram`, `tokeny_kont`; narzędzia: `danaco-diagnostic-zainstaluj`, `-wydanie`, `-release-job` (krok ruff, ścieżki w etapie 5), `ruff.toml`, `app/systemd/*`; testy: `testy/__init__.py`, `podstawa.py`, `pomoce_zarzadzania.py`, `rownolegle.py`, `test_rownolegle`, `test_pliki`, `test_oczyszczanie`, `test_pamiec_procesu`, `test_uprawnienia_uslugi`, `test_ustawienia`, `test_config_ustawienia`, `test_jednostki`, `test_caddy_odczyt`, `test_caddy_walidacja`, `test_dns_publiczny`, `test_harmonogram`, `test_opisy_uslug`, `test_kontrola_skladni`, `test_wireguard`, `test_git_repozytorium`, `test_instalator_*`, `test_wydanie_*`; dokumenty: `dokumentacja/architektura.md`, `dokumentacja/ustawienia.md`, README pakietów `rdzen/`, `ustawienia/`, `wspolne/`, `app/danaco_diagnostic/README.md`, `testy/README.md` | `pyproject.toml`; `rdzen/{bledy,czas,teksty,polecenia,adresy_ip,wersja}.py`; `ustawienia/*`; `narzedzia/{przenies_modul.py,aliasy.json,architektura/graf_importow.py}`; `testy/pomoce/{srodowisko,konta_systemowe}.py`; `testy/architektura/{test_warstwy,test_cykle,test_rozmiary,test_slownictwo,test_wyjatki,test_zapis_atomowy,test_readme_katalogow,test_aliasy,test_ruff}.py`; kontrakt: `ustawienia-pola.json`, `pliki-danych.json` | 5–6 |
| **W2 Zbieracze, alarmy, aktualizacje** | Python: `stan`, `trend`, `system`, `procesy`, `uslugi`, `kontenery`, `maszyny`, `siec`, `sesje`, `kosz`, `kopie`, `zadania`, `aktualizacje`, `zdrowie_dyskow`, `kontrole_zewnetrzne`, `porzadek`, `alarmy`, `historia_alarmow`, `wyciszenia_alarmow`, `powiadomienia_alarmow`, `wstrzymanie_pakietow`; JS: `alarmy`, `alarm`, `alarmy-dzialania`, `procesor`, `pamiec`, `dyski`, `uslugi`, `zadania`, `kosz`, `kopie`, `aktualizacje`, `wykres`; testy: `stan_probny.py`, 17 testów zbieraczy (E.1), `test_alarmy_dzialania`, `test_powiadomienia_alarmow`, `test_wstrzymanie_pakietow`, `test_kosz_kopie_aktualizacje_przegladarka`, `test_alarmy_dzialania_przegladarka`, `przegladarka/{kosz-kopie-aktualizacje,alarmy-dzialania,stub-kosz-kopie-aktualizacje}.cjs`; dokument: `dokumentacja/kontrole-i-powiadomienia.md`, README `zbieracze/`, `domeny/alarmy/`, `domeny/aktualizacje/` | `zbieracze/__init__.py` (SEKCJE); `domeny/aktualizacje/{zadanie,akcje}.py`; `domeny/alarmy/wyciszenia_akcje.py`; kontrakt `stan-ksztalt.json` | 5–6 |
| **W3 HTTP, składanie strony, kontrakt API, manifest, szkielet interfejsu** | Python: `serwer`, `skladanie_interfejsu`, `strona`, `aplikacja`; JS: `index.html`, `style/*`, `wspolne/{stale,drzewo-dom,uzgadnianie,formatowanie,oceny,opisy,trasy,historia-przegladarki,komunikacja,rysowanie-widoku,widoki,rejestr-obszarow,rejestry-zarzadzania,serwery,dla-obszarow,zarzadzanie,pakiet-na-zadanie,uruchomienie}.js`, komponenty `podstawa/` (25) i `szkielet/` (22) z D.5 poza `okno-naprawy`, `panel-akcji` (W4) i `logowanie`, `profil` (W5); `aplikacja/` (PWA); testy: `test_serwer`, `test_konto_probne`, `test_skladanie_interfejsu`, `test_strona`, `test_szablon_funkcje`, `test_pakiety_na_zadanie`, `test_service_worker`, `test_modele_js` (opakowanie), `zrzuty_ekranu.py`, `test_zrzuty_ekranu*`, `test_strona_przegladarka`, `test_dostepnosc_tras_przegladarka`, `test_aktualizacja_przegladarka`, `przegladarka/{scenariusze,stub-api,kolejka,pomoce-filtrow,zrzuty,zrzuty-czas,zrzuty-stany,aktualizacja,dostepnosc-tras,service-worker}.cjs`, `testy/dane/`; dokumenty: `dokumentacja/kontrakt-api.md`, `dokumentacja/bezpieczenstwo.md`, `szablon/README.md`, `komponenty/README.md`, `wspolne/README.md`, README `http/`, `interfejs/` | `http/*` (C.3); `interfejs/{manifest,katalog_komponentow}.py`; `szablon/manifest.json`; `narzedzia/interfejs/{przenies_komponent,generuj_index,readme_komponentow}.py`, `narzedzia/dokumentacja/tabela_tras.py`; `testy/kontraktowe/{test_trasy_api,test_kody_bledow,test_index_z_manifestu,test_kolejnosc_kaskady}.py` i pliki `trasy-api.json`, `kody-bledow.json`, `kaskada.json`; `testy/architektura/{test_importy_interfejsu,test_readme_komponentow}.py` | 6–7 |
| **W4 Usługa, polecenia, akcje, serwery, dostępy** | Python: `usluga`, `__main__`, `akcje`, `akcje_zarzadzania`, `odczyty_zarzadzania`, `historia_napraw`, `sprawdzenie`, `sasiedzi`, `dodawanie_serwerow`, `polaczenia`, `dostep_tunel`, `pliki_serwerow`, `poczta_serwerow`, `zadania_szczegoly`, `dostepy`, `dostepy_akcje`, `dostepy_klucze`, `dostepy_skutki`; JS: `okno-naprawy`, `panel-akcji`, `historia-napraw`, `centrum-napraw`, `polaczenia`, `serwery-dodawanie`, `config-dostepy`; testy: `test_usluga`, `test_usluga_probna`, `test_serwer_naprawczy`, `test_akcje`, `test_historia_napraw`, `test_nazwy_akcji`, `test_odczyty_zarzadzania`, `test_sprawdzenie`, `test_sasiedzi`, `test_dodawanie_serwerow`, `test_polaczenia`, `test_dostepy`, `test_zadania_szczegoly`, `test_poczta_serwerow`, `test_historia_napraw_przegladarka`, `test_narzedzia_napraw_przegladarka`, `przegladarka/{historia-napraw,narzedzia-napraw}.cjs`, `testy/e2e/*`; dokumenty: `README.md` (korzeń), `dokumentacja/README.md`, `obsluga-strony.md`, `akcje.md`, `instalacja-i-wydania.md`, `decyzje-wlasciciela.md`, `rozwiazywanie-problemow.md`, `dziennik-rozbudowy.md`, `zaleglosci.md`, przeniesienie `docs/` → `dokumentacja/audyty/`, README `usluga/`, `polecenia/`, `akcje/`, `domeny/serwery/`, `domeny/dostepy/` | `usluga/*` (C.4); `polecenia/*`; `akcje/{rejestr,cele,wykonanie,zdalnie,odczyty}.py` (+ przejściowy `akcje/_rdzen_do_podzialu.py` z metodami akcji procesów, maszyn, pamięci, restartu, dostępu i aktualizacji, który w 2d przejmują W6 i W2); `domeny/serwery/zdalne.py`; `domeny/pliki/lancuch.py`; kontrakt `akcje.json`, `podpolecenia.json`, `narzedzia.json`, `jednostki-systemd.json` i testy `test_lista_akcji`, `test_podpolecenia`, `test_jednostki_systemd`, `test_pliki_danych` (plik W1) | 6–7 |
| **W5 Pliki, terminal, właściciel** | Python: `eksplorator`, `kosz_wpisy`, `kopiowanie`, `archiwum_zip`, `wlasciwosci`, `uprawnienia`, `punkty_kopii`, `katalog_terminala`, `historia_sciezki`, `podglady_uprawnien`, `terminal`, `uwierzytelnianie`, `logowanie`, `klucze_dostepu`, `cbor`, `profil`, `powiadomienia_push`, `adresy_wlasciciela`; JS: `eksplorator`, `edytor`, `element-sciezki`, `wlasciwosci`, `uprawnienia`, `przywracanie-kopii`, `tabela-plikow`, `terminal`, `samouczek`, `logowanie`, `profil`; testy: 13 testów `pliki` (E.1), `test_terminal`, `test_terminal_api`, `test_uwierzytelnianie`, `test_logowanie`, `test_kody_logowania`, `test_powiadomienia_push`, `test_ochrona_aliasow`, `test_wyscigi_dowiazan`, `test_kopie_punkty_api`, `test_wlasciwosci_api`, `test_uprawnienia_api`, `test_sciezki_przegladarka`, `test_terminal_przegladarka`, `przegladarka/{sciezki,terminal,stub-terminal}.cjs`; dokumenty: `dokumentacja/terminal.md`, `dokumentacja/pliki-i-kosz.md`, README `domeny/pliki/`, `domeny/terminal/`, `domeny/wlasciciel/` | `wspolne/{sciezki,zasady_kosza}.py`; `domeny/pliki/kosz_operacje.py`; `domeny/wlasciciel/__init__.py` z `KODY_BLEDOW` | 6–7 |
| **W6 Zarządzanie serwerem** | Python: `konta_serwera`, `konta_bezpieczenstwo`, `zapora`, `fail2ban`, `porty_dockera`, `ochrona_adresow`, `kontenery_akcje`, `witryny_caddy`, `dziennik_systemowy`, `dyski_szczegoly`, `procesy_lista`, `zarzadzanie_uslugami`, `akcje_zadan`, `klucze_ssh`, `dostep`, `zakonczenie_grup`, `wyniki_maszyn`, `danaco_code_cli_sessions`, `tokeny_github`; JS: `kontenery`, `procesy`, `maszyny`, `siec`, `konta`, `zapora`, `dzienniki`, `witryny`, `dostep`, `uwierzytelnienia`, `sesje-claude`, `formularz-zarzadzania`; testy: 21 testów `zarzadzanie` (E.1), `test_usuniecie_katalogu`, `test_serwer_maszyny`, `test_danaco_code_cli_sessions_przegladarka`, `test_kontenery_maszyny_przegladarka`, `test_uslugi_dzienniki_przegladarka`, `test_witryny_linki_przegladarka`, `test_procesy_dyski_przegladarka`, `test_bezpieczenstwo_przegladarka`, `przegladarka/{sesje-claude,stub-sesje,kontenery-maszyny,stub-maszyny,uslugi-dzienniki,witryny-linki,procesy-dyski,bezpieczenstwo}.cjs`; dokument: `dokumentacja/zarzadzanie-serwerem.md`, README `domeny/zarzadzanie/` | `domeny/zarzadzanie/{procesy_akcje,maszyny_akcje,serwer_akcje,dostep_akcje,dostep_wzorzec,sesje_code_cli_przebieg}.py` (z `akcje/_rdzen_do_podzialu.py` i podziałów) | 6–7 |
| **W7 Danaco Config: miejsca, zasoby, git, akcje, serwis, synchronizacja, hooki** | Python: `config_usluga`, `config_akcje`, `config_git`, `config_rejestr`, `config_katalog`, `config_zmiany`, `config_nakladka`, `config_zapis`, `config_historia`, `config_nowe_miejsce`, `config_zasoby`, `config_zakres`, `config_proba`, `config_instrukcje`, `config_mcp`, `config_polityka`, `config_podagenci`, `config_zmienne_danaco`, `synchronizacja`, `etapy_code_cli`, `config_hooks`, `config_hooks_akcje`, `hook_engine`, `config_hooki_zainstalowane`; JS: `zakladka-config`, `config-miejsce`, `config-edycja`, `config-code-cli`, `config-zmiany`, `config-zasoby`, `config-podglad-zasobu`, `config-instrukcja`, `config-mcp`, `config-podagenci`, `config-polityka`, `config-nowe-miejsce`, `config-historia-zasobow`, `config-publikacja`, `config-zmienne-danaco`, `config-hooks`, `automatyzacje`, `wspolne/{config-model,config-dane,config-akcje,elementy-config,config-zasoby-dane,config-zasoby-akcje,config-hooks-data}.js`, `modele_js/{config-model,config-dane}.test.mjs`; testy: `pomoce_config.py`, `dane_config.py`, `test_dane_config`, 15 testów `config_*` z E.1 bez `przechwytywanie`, `rozpoznanie`, `raport`, `zgodnosc`, `code_cli_zgodnosc`, `kod`, `wersje`, `uklad_kont`, `test_config_hooks`, test kontraktowy adaptera hooków (Z.3), `test_config_hooki_zainstalowane`, `test_synchronizacja`, `test_config_api`, `test_danaco_config_przegladarka`, `test_config_code_cli_przegladarka`, `przegladarka/{danaco-config,config-code-cli,pomoce-config,stub-config}.cjs`; dokument: `dokumentacja/danaco-config.md`, README `domeny/konfiguracja_code_cli/` i podpakietów | `…/miejsca/wartosci.py`, `…/zasoby/rejestr_rodzajow.py`, `…/__init__.py` (publiczne API, `KODY_BLEDOW`) | 6–7 |
| **W8 Danaco Config: uruchomienia i zgodność; narzędzia** | Python: `config_przechwytywanie`, `config_rozpoznanie`, `config_uruchomienia`, `config_zgodnosc`, `config_kod`, `config_raport`, `config_wersje`, `config_accounts`, `config_accounts_akcje`, `config_accounts_oauth`, `costs`, `config_limits`, `orders`, `orders_actions`, `orders_supervision`, `releases`, `releases_actions`, `danaco_too`; JS: `config-uruchomienia`, `config-alarmy`, `config-raport`, `config-wersje`, `config-releases`, `config-costs`, `config-orders`, `config-accounts`, `danaco-too` (zmiany nazw 3c); testy: `test_config_przechwytywanie`, `test_config_rozpoznanie`, `test_config_raport`, `test_config_zgodnosc`, `test_config_code_cli_zgodnosc`, `test_config_kod`, `test_config_wersje`, `test_config_uklad_kont`, `test_konta_modelu`, `test_costs`, `test_orders`, `test_releases`, `test_danaco_too`, `przegladarka/stub-narzedzia.cjs`; dokument: `dokumentacja/narzedzia.md`, README `domeny/{konta_modelu,koszty,zlecenia,wydania,danaco_too}/`, `…/uruchomienia/` | `domeny/{konta_modelu,koszty,zlecenia,wydania,danaco_too}/__init__.py`; `komponenty/uwierzytelnienia/README.md` → nie, ten plik należy do W6 | 5–6 |
| **W9 Odwiedziny, strony, pomiar** | Python: `odwiedziny`, `odwiedziny_baza`, `odwiedziny_domeny`, `odwiedziny_klasyfikacja`, `odwiedziny_zapytania`, `odwiedziny_zbieranie`, `agenci`, `zrodla_ruchu`, `sieci_centrow_danych`, `weryfikacja_robotow`, `geolokalizacja`, `mmdb`, `kraje`, `dzienniki_caddy`, `search_console`, `strony`, `strony_cele`, `strony_historia`, `strony_sondy`, `strony_na_zadanie`; JS: `odwiedziny`, `strony`; `app/pomiar/o.js`; testy: `odwiedziny_pomoc.py`, `mmdb_probny.py`, 13 testów `odwiedziny` (E.1), `test_odwiedziny_api`, 5 testów `strony`, `test_pomiar`, `test_pomiar_przegladarka`, `testy/pomiar/`; dokumenty: `dokumentacja/odwiedziny.md`, `dokumentacja/strony.md`, README `domeny/odwiedziny/`, `domeny/strony/` | `domeny/odwiedziny/wizyty.py` (podział), `__init__.py` obu domen | 4–5 |
| **W10 Poczta, repozytorium konfiguracji, asystent** | Python: `stalwart`, `zarzadzanie_poczta`, `cloudflare_poczta`, `repozytorium_konfiguracji`, `wdrozenie_konfiguracji`, `asystent`, `asystent_miejsce`, `asystent_mowa`, `asystent_polecenia`, `asystent_proces`, `asystent_rozmowy`, `asystent_ustawienia`, `asystent_zalaczniki`, `mowa_google`, `mowa_rozpoznawanie`, `mowa_zdalna`; JS: `poczta`, `repozytorium-konfiguracji`, `konfiguracja-drzewo`, `konfiguracja-plik`, `konfiguracja-historia`, `konfiguracja-edycja`, `konfiguracja-wdrozenie`, `asystent`, `asystent-plik-wejscie`, `pasek-wierzch`, `ustawienia-asystenta`, `wspolne/{konfiguracja-model,konfiguracja-dane,roznice-model,asystent-stale}.js`, `modele_js/{konfiguracja-model,roznice-model}.test.mjs`; testy: `mock_stalwart.py`, `repozytorium_probne.py`, `test_zarzadzanie_poczta`, `test_cloudflare_poczta`, `test_serwer_poczta`, `test_repozytorium_konfiguracji`, `test_konfiguracja_api`, `test_repozytorium_konfiguracji_przegladarka`, 6 testów `asystent` (E.1), `test_asystent_api`, `test_asystent_ustawienia_api`, `test_asystent_przegladarka`, `przegladarka/{repozytorium-konfiguracji,asystent,asystent-glos,asystent-pasek-wierzch,asystent-pomoce,asystent-ustawienia,stub-asystent}.cjs`; dokumenty: `dokumentacja/asystent.md`, `poczta.md`, `repozytorium-konfiguracji.md`, README `domeny/{poczta,asystent,repozytorium_konfiguracji}/` | `domeny/asystent/{konta,strumien}.py` (podział), `__init__.py` trzech domen | 5–6 |

Razem 52–62 osobodni; przy dziesięciu równoległych wykonawcach ok. 7 dni kalendarzowych pracy plus 2–3 dni scalania, pełnych przebiegów na serwerze testów i wydania (etap 5). Komponenty `nowa-wersja`, `telefon`, `propozycja-powiadomien`, `komunikat-aplikacji` należą do W3 (szkielet); `aplikacja/` (PWA) do W3; `danaco-too` do W8; `uwierzytelnienia` (w tym brakujący `README.md`) do W6.

### G.1 Pliki styku i ich właściciele

| Plik styku | Właściciel | Jak inni wprowadzają zmiany |
|---|---|---|
| `app/danaco_diagnostic/__init__.py`, `rdzen/*`, `ustawienia/*` (poza plikami domen po etapie 1), `wspolne/*` (poza `sciezki`, `zasady_kosza`), `pyproject.toml`, `danaco-diagnostic-zainstaluj`, `-wydanie`, `-release-job`, `app/systemd/*`, `testy/__init__.py`, `testy/pomoce/{podstawa,srodowisko,konta_systemowe}.py`, `testy/rownolegle.py`, `narzedzia/aliasy.json` | W1 | zgłoszenie w raporcie (dokładny wiersz, powód); W1 wprowadza tego samego dnia; `ustawienia/<domena>.py` po etapie 1 edytuje właściciel domeny, ale tylko walidację własnych pól |
| `zbieracze/__init__.py` (SEKCJE), `zbieracze/stan.py`, `rdzen/kontekst.py` pola wstrzyknięć | W2 (stan), W1 (kontekst) | zgłoszenie; w tej iteracji nie dodaje się sekcji stanu (kontrakt) |
| `serwer.py` do końca etapu 2a, potem `http/{obsluga,zadanie,bledy,limity,rejestr_tras,serwer}.py`, `http/trasy/__init__.py`; `index.html`, `manifest.json`, `wspolne/program/*.js`, `wspolne/podstawa/*.js`, `komponenty/podstawa/*`, `komponenty/szkielet/*` (poza W4 i W5), `szablon/README.md`, `komponenty/README.md`, `wspolne/README.md` | W3 | do 2a nikt nie edytuje `serwer.py`; po 2a domena edytuje tylko `http/trasy/<domena>.py`; kody błędów domena deklaruje u siebie (`KODY_BLEDOW`); wpisy do manifestu i rejestrów JS przez zgłoszenie; przeniesienia JS tylko w 3a |
| `usluga.py` → `usluga/kompozycja.py`, `usluga/__init__.py`, `__main__.py`, `polecenia/__init__.py`, `akcje/rejestr.py`, `akcje/odczyty.py`, `akcje/_rdzen_do_podzialu.py` (do 2d), `README.md`, `dokumentacja/README.md`, `dokumentacja/decyzje-wlasciciela.md` | W4 | zgłoszenie: jedna linia konstruktora współpracownika, jeden wpis modułu w rejestrze akcji/odczytów, jeden wiersz w wykazie dokumentacji; W4 wprowadza tego samego dnia; nowe podpolecenia zakazane (kontrakt) |
| `domeny/<x>/__init__.py` | właściciel domeny | inne pakiety importują tylko to, co w `__all__`; brakującą nazwę zgłaszają właścicielowi |
| `wspolne/sciezki.py`, `wspolne/zasady_kosza.py` | W5 | powstają w etapie 1 z `eksplorator.py`; inni (W1 `git_repozytorium`, W2 `system`, W7 `config_*`) przełączają importy po scaleniu W5 |
| `testy/kontraktowe/kontrakt/*.json` | W3 (`trasy-api`, `kody-bledow`, `kaskada`), W4 (`akcje`, `podpolecenia`, `narzedzia`, `jednostki-systemd`), W1 (`ustawienia-pola`, `pliki-danych`), W2 (`stan-ksztalt`) | zmiana tylko razem ze świadomą zmianą kontraktu (w tej iteracji: brak) |
| `diagnostic-config/*`, `data/`, `logs/`, `.gitignore` | nikt (kontrakt) | — |

### G.2 Porządek dnia pakietu

1. Przebazowanie na `main`, uruchomienie `ruff check app` i `testy.rownolegle jednostkowe` dla własnych grup (`--procesy 3`), pełny przebieg równoległy robi orkiestrator po scaleniu.
2. Praca wyłącznie na plikach z listy; każda zmiana w pliku spoza listy = zgłoszenie do właściciela.
3. Commity po polsku w stylu „Obszar: co zmieniono (powód)”, jeden commit na przeniesienie modułu (narzędzie), osobne na podział i na zmianę nazw.
4. Raport dzienny: zrobione, zgłoszenia do plików styku (gotowe wiersze), ryzyka, co jutro; na końcu pakietu — raport końcowy z listą plików, liczbą testów i wynikiem przebiegu.

## H. Decyzje dla właściciela (z rekomendacją)

| Nr | Decyzja | Warianty | Rekomendacja |
|---|---|---|---|
| H1 | Nazwy komponentów `config-*` i `zakladka-config` zakładki Danaco Config | (a) zostają w tej iteracji jako pochodne nazwy własnej „Danaco Config”; (b) zmiana na `konfiguracja-*` z przepisaniem klas CSS, selektorów testów i zrzutów (ok. 6 500 wierszy JS/CSS, 2 dni) | (a) teraz; (b) jako osobna praca po migracji, gdy manifest i testy importów już działają; 6 komponentów narzędzi o angielskich nazwach zmieniamy teraz (D.5) |
| H2 | Katalog `docs/` | (a) przeniesienie do `dokumentacja/audyty/` (jeden katalog dokumentacji, polska nazwa); (b) zostawić | (a) po zakończeniu bieżącego audytu, bo raporty audytu odwołują się do `docs/audyt-2026-10-18/` |
| H3 | Słowo „hook/hooki” w nazwach modułów, komponentów i interfejsu | (a) zostaje jako pojęcie Code CLI (cudze API); (b) zamiana na „skrypty kontrolne” | (a): to pojęcie Code CLI, a inna nazwa myliłaby wobec dokumentacji Code CLI i plików `hooki.json`, `hook-rules.json` |
| H4 | Angielskie ścieżki API (`/api/model-accounts`, `/api/releases/*`, `/api/orders/*`, `/api/costs/*`, `hooki/scope|journal|notifications|trial`) i angielskie nazwy akcji (`release-run`, `run-order`…) | (a) bez zmian (kontrakt tej iteracji); (b) w następnej iteracji polskie aliasy z okresem podwójnej obsługi i wycofaniem angielskich | (a) teraz, (b) jako osobna decyzja po migracji; dokument `kontrakt-api.md` oznacza je jako „do spolszczenia” |
| H5 | Zagnieżdżone katalogi komponentów a walidator `danaco-straznik-interfejsu` (poza repozytorium) | (a) walidator przyjmuje `komponenty/<grupa>/<nazwa>/` (sprawdzone w etapie 0); (b) zmiana walidatora w jego repozytorium (argument „rekurencyjnie”); (c) grupy tylko w manifeście i README, katalog płaski | (a)/(b): próba w etapie 0 rozstrzyga; (c) tylko jako plan awaryjny, bo nie porządkuje drzewa |
| H6 | Podwarstwy kaskady `@layer aplikacja.<grupa>` zamiast kolejności plików | (a) wprowadzić po etapie 3 z porównaniem zrzutów (możliwe różnice pikselowe do akceptacji); (b) zostać przy jawnej kolejności z `kaskada.json` | (a): kolejność plików przestaje być znacząca, a różnice zrzutów pokaże `zrzuty_ekranu porownaj`; do decyzji akceptacja ewentualnych różnic |
| H7 | Konto systemowe `admin` w 46 testach | (a) atrapa `pwd.getpwnam` w `pomoce/konta_systemowe.py`; (b) wymaganie konta na maszynie testów | (a): testy mają być niezależne od środowiska (reguła `testy/README.md`) |
| H8 | Limity rozmiaru modułu (600/800 wierszy) i funkcji (60 wierszy, złożoność 12) jako bramka | (a) ostrzeżenie w etapie 0, bramka od etapu 5 z listą wyjątków z terminem; (b) tylko ostrzeżenie | (a) |
| H9 | Identyfikatory z zakazanym słowem nr 1 w kodzie (119 wystąpień) | (a) zmiana nazw wszędzie poza cudzymi nazwami (`hook_rules.py`, moduł rozpoznawania mowy); (b) tylko teksty dla właściciela | (a): jedna zasada dla kodu i tekstów, test `test_slownictwo` pilnuje; nazwa pliku testu kontraktowego adaptera hooków też do zmiany (Z.3) |
| H10 | Danaco Config jako osobny produkt | (a) domena w tym repozytorium z twardą granicą (`domeny/konfiguracja_code_cli/__init__.py`, własny pakiet tras, własny pakiet na żądanie `config`); (b) wydzielenie do osobnego repozytorium i usługi (osobna jednostka systemd, przedrostek API, powłoka interfejsu) | (a) teraz; (b) rozważyć po migracji na podstawie pomiaru sprzężeń (test warstw pokaże, czy granica się trzyma) |

## Z. Załączniki

### Z.1 Polecenia, którymi policzono graf importów (powtarzalne; wejdą do `narzedzia/architektura/graf_importow.py`)

```sh
cd app/danaco_diagnostic && python3 - <<'PY'
import ast, os, collections
mody = {f[:-3] for f in os.listdir('.') if f.endswith('.py')}
imp = {}
for m in sorted(mody):
    drzewo = ast.parse(open(m + '.py', encoding='utf-8').read()); s = set()
    for w in ast.walk(drzewo):
        if isinstance(w, ast.ImportFrom) and w.level == 1:
            if w.module: s.add(w.module.split('.')[0])
            else: s.update(a.name for a in w.names if a.name in mody)
    s.discard(m); imp[m] = s
fanin = collections.Counter(d for s in imp.values() for d in s)
print(fanin.most_common(10))            # kontekst 95, uwierzytelnianie 82, ustawienia 82, dziennik 39, eksplorator 22, opis_akcji 19, oczyszczanie 18, config_git 17, pliki 16, sasiedzi 14
print(sorted(imp, key=lambda m: -len(imp[m]))[:8])   # usluga 34, __main__ 30, serwer 26, odczyty_zarzadzania 23, config_usluga 22, akcje_zarzadzania 21, config_zasoby 21, akcje 20
PY
grep -l '^from \.uwierzytelnianie import BladAkcji$' *.py | wc -l   # 74 z 82
grep -ho 'from \.kontekst import [^#]*' *.py | sed 's/from \.kontekst import //' | tr ',' '\n' | sed 's/^ *//;s/ *$//' | sort | uniq -c | sort -rn
```

Cykle (Tarjan na tym grafie): `eksplorator`↔`kosz_wpisy`; `adresy_wlasciciela`↔`odwiedziny_klasyfikacja`; `uslugi`→`zarzadzanie_uslugami`→`zadania_szczegoly`→`zadania`→`uslugi`; `config_katalog`↔`config_zmiany`; `config_zasoby`↔`dostepy_akcje`.

### Z.2 Importy międzygrupowe w interfejsie (stan dzisiejszy, do zamrożenia w `importy-interfejsu.json`)

Najwięcej zależności przychodzących: `wspolne/drzewo-dom.js` 121, `formatowanie.js` 105, `stale.js` 77, `komponenty/komunikat` 77, `trasy.js` 69, `plakietka` 64, `blok` 64, `rysowanie-widoku.js` 64, `okno-naprawy` 53, `opisy.js` 48. Komponenty z najszerszym importem innych komponentów: `historia-napraw` (19), `szczegoly` (16), `sesje-claude` (17), `pulpit` (17), `zadania` (16), `centrum-napraw` (13), `dyski` (13), `procesy` (13). Moduły wspólne importujące komponenty: 18 z 30 (`rysowanie-widoku` 24, `rejestr-obszarow` 26, `widoki` 16, `uruchomienie` 10, `komunikacja` 7, `historia-przegladarki` 3, `trasy` 1, `zarzadzanie` 3, `serwery` 3, `elementy-config` 2, `dla-obszarow` 1, `pakiet-na-zadanie` 1, `config-*`/`konfiguracja-dane` po 1–2). Polecenie: skrypt z grafu importów ES (`^import … from "…"`) — w `narzedzia/interfejs/readme_komponentow.py`.

### Z.3 Słowa zakazane

Wykrywanie w kodzie, testach, dokumentach i interfejsie (bez cudzych nazw Code CLI i rozpoznawania mowy): `grep -rniE 's[i]lnik|\bbr[a]m[aąęy]\b|po[śs]rednik' app dokumentacja README.md --include=*.py --include=*.js --include=*.css --include=*.html --include=*.md --include=*.cjs | grep -viE 'hook_rules|rozpoznawan'` — dziś 119 trafień w `app/danaco_diagnostic/*.py` (głównie `config_hooks.py`, `orders.py`, `orders_actions.py`, komentarze w `akcje_zarzadzania.py`), kilkanaście w testach (w tym nazwa jednego pliku testu: `ls app/testy | grep -iE 's[i]lnik'`) i w dokumentach historycznych (`docs/zmiana-nazw-e1.md`, `dokumentacja/code-cli-panel-kontrakt.md` — nazwa gałęzi). Test `testy/architektura/test_slownictwo.py` ma listę wyjątków dla cudzych nazw i dokumentów historycznych.

### Z.4 Lista kontrolna sprawdzenia etapu

1. `cd app && ruff check .` → 0 błędów.
2. `cd app && /usr/bin/python3 -m testy.rownolegle jednostkowe --procesy 3` → nieudane grupy tylko ze listy środowiskowej `01-testy-bazowe.md`.
3. `cd app && /usr/bin/python3 -m unittest testy.kontraktowe testy.architektura` → zielone (test zapadki: liczniki nie rosną).
4. Na danaco-nexus: `testy.rownolegle przegladarkowe`, `python3 -m testy.zrzuty_ekranu porownaj` → bez różnic (poza etapem 3c, gdzie zmieniają się selektory, a nie wygląd).
5. Etapy 2, 3, 5: `danaco-diagnostic-wydanie prepare` (walidator interfejsu, testy, staging e2e) → gotowa wersja; etap 5: `wydaj`.
6. `git diff --stat main...HEAD` pakietu zawiera tylko pliki z listy pakietu i zgłoszone wiersze w plikach styku.
