# Rozbudowa danaco-diagnostic — plan i stan prac

Plik prowadzi sesja wykonująca rozbudowę. Po urwaniu sesji następna czyta ten plik i `git log`, a pracę
podejmuje od sekcji „Następny krok”. Każdy krok kończy się commitem.

## Decyzje właściciela (06.10.2026)
- Strona dostępna z internetu pod `https://diagnostyka.danaco-group.pl`, z każdego urządzenia właściciela.
  Tunel danaco-vrack służy agentowi do komputera właściciela, nie diagnostyce.
- Logowanie: hasło i Windows Hello (na komputerze rozpoznanie twarzy, na telefonie odcisk palca). Drugi
  krok obowiązkowy zawsze.
- Bez terminala w przeglądarce. Ratunek: przywracanie serwerów i plików z kopii (agent kopii OVH/Veeam).
- Eksplorator plików: przeglądanie, pobieranie, wysyłanie, zmiana nazw, tworzenie katalogów, edycja plików
  tekstowych, usuwanie do kosza.
- Wszystkie serwery: dołączyć danaco-system, danaco-web, danaco-data; przycisk „Dodaj serwer”.
- Profil właściciela: zmiana hasła (obowiązuje też w sesjach Claude, moduł `haslo.py`), adres e-mail do
  resetu (dziś dnaharnowicz@danaco-group.pl, zmienialny w profilu), reset zapomnianego hasła przez e-mail,
  urządzenia Windows Hello, zalogowane urządzenia.
- Wykonuje jedna sesja, etap po etapie, z zapisem stanu na bieżąco.
- Kod w repozytorium `DanacoGroup/danaco-diagnostic` (prywatne, GitHub tylko jako repozytorium).
- Poczta: wysyłka z `noreply@danaco-group.pl` przez pocztę firmową (`mail.danaco-group.pl:587`). Stan 14.10.2026: serwer
  poczty Stalwart działa na danaco-server (usługa `danaco-mail-server`, porty 25, 465, 587, API zarządzania na 127.0.0.1:2580);
  wysyła wyłącznie serwer naprawczy (danaco-server), a hasło nadawcy leży w pliku 0600 w katalogu sekretów (`poczta.haslo`).
  Poczty Nexusa na danaco-nexus nie używać.
  Danaco Console też wysyła z tego konta; przy powrocie do tamtego projektu przepnie się na własną domenę.

## Etapy
| Nr | Etap | Stan |
|---|---|---|
| 0 | Logowanie hasłem przed wejściem, sesja 1 h bez aktywności (`2fdf79f`) | gotowe |
| 1 | Adres `diagnostyka.danaco-group.pl` (HTTPS), logowanie hasło + Windows Hello, e-mail o nowym urządzeniu | gotowe, sprawdzone przez właściciela |
| 2 | Profil właściciela: hasło, e-mail, reset przez e-mail, urządzenia | gotowe, wdrożone (`f691d00`) |
| 3 | Serwery danaco-system, danaco-web, danaco-data i „Dodaj serwer” | gotowe; produkcja na danaco-nexus i danaco-server (VPS wyłączone) |
| 4 | Eksplorator plików | gotowe; produkcja na danaco-nexus i danaco-server |
| 5 | Kopie zapasowe i przywracanie | stan kopii i alarm gotowe; lista punktów, podgląd kopii i przywracanie plików zbudowane (gałąź `funkcja-przywracanie-kopii`, 09.10.2026), montowanie sprawdzone na prawdziwym punkcie na danaco-nexus 09.10 (libfuse 3.16.2 dla agenta Veeam); w `main` od 09.10 (`d43ff41`, `94a984c`) i na produkcji (trasy `/api/kopie/punkt/*`); pokrycie testami i brakujący scenariusz staging: `zamkniecie-zaleglosci-2026-10.md` (przywracanie plików z kopii) |

## Dziennik
- 06.10.2026 ok. 19:20 UTC: repozytorium wysłane na GitHub (`main`, tag `danaco-diagnostic-v1.0.0`);
  plan zaakceptowany; start etapu 1.

- 06.10.2026 ok. 19:30 UTC: rekord DNS `diagnostyka.danaco-group.pl A 5.39.69.152` (strefa OVH, skrypt
  `ustaw-dns.py` z repozytorium Nexusa uruchomiony z kopii w `$TMPDIR` z plikiem strefy danaco-group.pl);
  hasło `noreply@danaco-group.pl` skopiowane z danaco-system (`/etc/danaco/danaco-hotmail/noreply.haslo`) do
  `/etc/danaco/danaco-diagnostic/poczta.haslo` (root 0600); logowanie SMTP z danaco-nexus na
  `mail.danaco-group.pl:587` sprawdzone.

## Projekt etapu 1
- Usługa: dodatkowy nasłuch tylko dla Caddy (do 07.10.2026 `127.0.0.1:9182`, potem gniazdo `/run/danaco-diagnostic/caddy.sock`); adres klienta z `X-Forwarded-For`, bez
  wyjątku dla narzędzi lokalnych, wymagany nagłówek `Origin`.
- Logowanie: hasło → logowanie wstępne (5 min) → Windows Hello (WebAuthn, tylko pod adresem publicznym) albo
  kod z e-maila (6 cyfr, 10 min, 5 prób) → sesja. Po logowaniu kodem strona proponuje dodanie urządzenia.
  E-mail do właściciela przy logowaniu kodem i przy dodaniu urządzenia.
- Profil właściciela: `/etc/danaco/danaco-diagnostic/wlasciciel.json` (e-mail, urządzenia WebAuthn), root 0600.
- Caddy: `/etc/caddy/witryny/diagnostyka.caddy` → od 07.10.2026 `unix//run/danaco-diagnostic/caddy.sock`
  (wcześniej `127.0.0.1:9182`); wystawienie dopiero po działającym drugim kroku.

- 06.10.2026, przed wdrożeniem etapu 1: kod etapu 1 na gałęzi `rozbudowa-etap-1` (commit `018bf9c`, wysłana na GitHub).
  Wdrożona produkcja nadal na `main` (`83d3f0b`): logowanie samym hasłem, bez wejścia przez Caddy.

- 06.10.2026 ok. 19:50 UTC: etap 1 scalony do `main` (`b164ce3`) i wdrożony na oba serwery; żywe ustawienia
  danaco-nexus uzupełnione (nasłuch dla Caddy 9182, adres publiczny, poczta, e-mail); witryna Caddy
  `/etc/caddy/witryny/diagnostyka.caddy` dodana i przeładowana; certyfikat Let's Encrypt wystawiony; strona pod
  `https://diagnostyka.danaco-group.pl` pokazuje logowanie, API bez sesji odmawia. Poprawka `5ded293`: pod HTTPS strona
  łączy się tylko z własnym adresem.

## Stan kodu etapu 1 (gałąź `rozbudowa-etap-1`) — historia, etap 1 ukończony 06.10.2026
Gotowe (w `app/danaco_diagnostic/`):
- `cbor.py` — dekoder CBOR dla WebAuthn.
- `klucze_dostepu.py` — opcje rejestracji i logowania, weryfikacja odpowiedzi (ES256, RS256, atestacja `none`,
  wymagana weryfikacja użytkownika, kontrola pochodzenia, rpId i licznika).
- `profil.py` — profil właściciela (e-mail, urządzenia), plik 0600, `maska_email`.
- `poczta.py` — wysyłka SMTP STARTTLS z logowaniem (hasło z pliku).
- `logowanie.py` — klasa `Logowanie`: `zaloguj` (hasło → `{"krok":"drugi","logowanie":token,"klucz_dostepu":opcje|null,
  "kod_email":bool,"email":maska}`), `zaloguj_kluczem`, `wyslij_kod`, `zaloguj_kodem`, `opcje_urzadzenia`,
  `dodaj_urzadzenie`; powiadomienia e-mail przy logowaniu kodem i dodaniu urządzenia.
- `uwierzytelnianie.py` — `rozpocznij_logowanie`, `wyzwanie_logowania`, `odbierz_wyzwanie_logowania`, `nowy_kod`,
  `sprawdz_kod`, `zakoncz_logowanie`, `wyzwanie_rejestracji`,
  `odbierz_wyzwanie_rejestracji`; dawne `zaloguj` usunięte.
- `serwer.py` — trasy `POST /api/sesja/zaloguj|klucz|kod/wyslij|kod`, `POST /api/profil/urzadzenie/opcje`,
  `POST /api/profil/urzadzenie`; tryb wejścia przez Caddy (`SerwerHTTP(..., przez_caddy=True)`): źródło z `X-Forwarded-For`, wymagany
  `Origin`, bez wyjątku dla narzędzi lokalnych, `/api/stan/lokalny` i `/api/wewnetrzne/akcja` zamknięte.
- `usluga.py` — tworzy `Logowanie` (z `Profil` i `Poczta`), nasłuch dla Caddy (od 07.10.2026 gniazdo `gniazdo_caddy`; `port_caddy` wycofany).
- `ustawienia.py` — nowe pola: `port_caddy`, `adres_publiczny`, `email_wlasciciela`, `poczta`
  (`serwer`, `port`, `nadawca`, `plik_hasla`), `profil`; właściwość `rp_id`.
- `akcje.py` — usunięte `zaloguj` (jest w `logowanie.py`); `wykonaj(..., zalogowany=True)` bez hasła.
Testy: `test_uwierzytelnianie.py` i `test_akcje.py` przechodzą (nowe: `TestLogowaniaWstepnego`).

Do zrobienia w etapie 1, po kolei:
1. [gotowe `1fb8caa`] `testy/test_serwer.py`: `FalszywaUsluga` potrzebuje `logowanie` (Profil w katalogu testu, Poczta z
   `wyslij_smtp` zapisującym wiadomości) i `uwierzytelnianie`; pomocnik `zaloguj()` = `POST /api/sesja/zaloguj`
   → `POST /api/sesja/kod/wyslij` → kod z przechwyconej wiadomości → `POST /api/sesja/kod`. Dopisać testy wejścia przez Caddy
   (źródło z `X-Forwarded-For`, brak `Origin` → 403, `/api/stan` bez sesji → 401 nawet z 127.0.0.1,
   `/api/stan/lokalny` → 403). Obecnie padają: `test_zrodlo_zadania`, `test_logowanie_otwiera_podglad…`,
   `test_odswiezanie_stanu…`, `test_stan_lokalny…`.
2. [gotowe] Nowy `testy/test_logowanie.py`: symulowany uwierzytelniacz (klucz EC z `cryptography`, mały koder CBOR w teście)
   — rejestracja, logowanie kluczem, zły podpis, inne pochodzenie, cofnięty licznik; logowanie kodem z
   powiadomieniem; brak poczty.
3. [gotowe `d5b89b5`, scenariusz kodu `0b…`] Strona (`app/szablon/index.html`, sekcja „Logowanie”): po haśle ekran drugiego kroku — przycisk „Użyj Windows
   Hello / odcisku palca” (`navigator.credentials.get` z opcjami `klucz_dostepu`, pola base64url ↔ ArrayBuffer)
   albo „Wyślij kod na e-mail” i pole kodu; po logowaniu kodem pod adresem publicznym propozycja „Dodaj to
   urządzenie” (`navigator.credentials.create`). Ekran bez akapitów objaśnień (pamięć: interfejs-bez-objasnien).
   Scenariusze Playwright i atrapa `stub-api.cjs`: nowe trasy; Windows Hello przez wirtualny uwierzytelniacz CDP
   (`WebAuthn.enable`, `WebAuthn.addVirtualAuthenticator`) albo test samego przepływu kodu.
4. [gotowe `7a30a2b`; jednostka: `ReadWritePaths=-/etc/danaco/danaco-diagnostic`, bo `ProtectSystem=full` blokuje zapis profilu] README programu (logowanie dwuetapowe, wejście przez Caddy, poczta, profil) i `diagnostic-config/ustawienia-danaco-nexus.json`:
   `"port_caddy": 9182` (od 07.10.2026 `"gniazdo_caddy"`), `"adres_publiczny": "https://diagnostyka.danaco-group.pl"`,
   `"email_wlasciciela": "dnaharnowicz@danaco-group.pl"`, `"poczta": {"serwer": "mail.danaco-group.pl", "port": 587,
   "nadawca": "noreply@danaco-group.pl", "plik_hasla": "/etc/danaco/danaco-diagnostic/poczta.haslo"}`. Uwaga: żywe
   ustawienia to `/etc/danaco/danaco-diagnostic/ustawienia.json` (dowiązanie do katalogu wyjścia) — instalator
   sprawdzić, czy nadpisuje je wartościami startowymi.
5. [gotowe `b164ce3`] Pełne testy (`PYTHONPYCACHEPREFIX=$TMPDIR/pycache /usr/bin/python3 -m unittest discover -s app/testy -t app`
   i z `DANACO_TESTY_PRZEGLADARKA=1 … -p test_strona_przegladarka.py`), scalenie do `main`, wdrożenie
   `app/danaco-diagnostic-zainstaluj --zdalnie danaco-server`, próba logowania kodem na żywo (wiadomość przyjdzie
   na dnaharnowicz@danaco-group.pl — uprzedzić właściciela).
6. [gotowe `5ded293`] Caddy: `/etc/caddy/witryny/diagnostyka.caddy` (wzór: inne pliki w tym katalogu; `reverse_proxy 127.0.0.1:9182`, od 07.10.2026 `reverse_proxy unix//run/danaco-diagnostic/caddy.sock`,
   nagłówki bezpieczeństwa, HSTS), `caddy validate`, przeładowanie przez gniazdo `unix//run/caddy/admin.sock`,
   sprawdzenie `https://diagnostyka.danaco-group.pl` z zewnątrz, potem pierwsze dodanie urządzenia przez
   właściciela (komputer: twarz, telefon: odcisk palca).

## Jak przejąć tę pracę na innym koncie
1. Spis sesji do przejęcia: `danaco-przejmij-sesje --lista`. Sesja źródłowa rozbudowy to `65b14cfa` (konto `admin`, 06.10.2026); katalog sesji
   znika (do kosza) po 48 h bez aktywności, więc stan pracy jest w tym pliku i w `git log`, nie w katalogu sesji.
2. Na koncie przejmującym: `danaco-przejmij-sesje <id lub fragment nazwy>`, potem `claude --resume <id>` w katalogu, który poda polecenie.
   Gdy wznowienie się nie da: nowa sesja w katalogu repozytorium i polecenie „przejmij sesję 65b14cfa i kontynuuj rozbudowę diagnostyki”.
3. Kontynuujący czyta ten plik i
   `git -C /danaco-server/danaco-projects/danaco-diagnostic/repositories/danaco-diagnostic log --oneline -5` (gałąź `main`) i zaczyna od sekcji „Następny krok”.
4. Zasady właściciela, których trzymać się bezwzględnie: odpowiedzi krótkie i prostym językiem; tylko jasny
   motyw; ekrany bez akapitów objaśnień; poczta Nexusa (danaco-nexus) nie do tych celów — tylko
   `noreply@danaco-group.pl` na poczcie firmowej; zapis stanu w tym pliku po każdym kroku; commit po każdym kroku.
5. Push na GitHub: `GIT_TERMINAL_PROMPT=0 git -c credential.helper= -c credential.helper='!gh auth git-credential' push`.

- 06.10.2026 19:50 UTC: właściciel zalogował się na żywo kodem z e-maila i dodał urządzenie „Komputer z Windows”
  (etap 1 sprawdzony przez właściciela).

- 06.10.2026 ok. 20:06 UTC (czas serwera): etap 3, część 1 (`51df51a`): usługa zainstalowana na danaco-system,
  danaco-web i danaco-data (ustawienia `diagnostic-config/ustawienia-<serwer>.json`, bez sieci prywatnej, stan i
  naprawy przez SSH z danaco-nexus); sąsiedzi dopisani w ustawieniach danaco-nexus (repozytorium i żywy plik);
  instalator przyjmuje `--zdalnie` wielokrotnie. Wdrożenie:
  `sudo app/danaco-diagnostic-zainstaluj --zdalnie danaco-server --zdalnie danaco-system --zdalnie danaco-web --zdalnie danaco-data`.
- `c517306`: strona dla pięciu serwerów (nawigacja przechodzi do menu, gdy nazwy się nie mieszczą; linki
  „Wszystkie alarmy <serwer>” dla każdego serwera z problemami). Testy 331 OK z przeglądarkowym. Jeszcze niewdrożone.
- Obserwacja: na danaco-data 9 usług `danaco-lex-*`, `danaco-mcp`, `danaco-instytucje-api` jest włączonych, ale
  zatrzymanych 02.10 06:20 UTC (SIGTERM) — do decyzji właściciela (wyłączyć albo uruchomić).

- Etap 3, część 2 (`6c3a022` … `5192528`, wdrożone na 5 serwerów, testy 342 OK z przeglądarkowym):
  sesje logowania przechodzą przez restart usługi (wdrożenie już nie wylogowuje); „Dodaj serwer” (`#/dodaj-serwer`,
  API `/api/serwery/dodaj|dodawanie|usun`, instalator `--tylko-zdalnie --zdalnie nazwa=konto@adres`, ustawienia
  `ustawienia-nowy-serwer.json`), „Usuń z listy” na stronie serwera. Sprawdzone na żywo: droga instalacji z kopii
  zainstalowanej (`--tylko-zdalnie --zdalnie danaco-web=admin@137.74.41.149`), sprawdzenie SSH/sudo/Pythona, trasa
  bez sesji → 401. Pełnego dodania przez stronę nie sprawdzono (wymaga zalogowania właściciela).
- Uwaga: nowy serwer musi mieć w `authorized_keys` klucz `~/.ssh/id_ed25519` konta admin z danaco-nexus (strona go
  pokazuje); aliasy w `~/.ssh/config` nie są potrzebne (sąsiad ma `ssh: konto@adres`).

- `6dfebc1` (na życzenie właściciela): pasek nazw serwerów w nagłówku przesuwany kółkiem myszy i przeciągnięciem
  zamiast zwijania do menu.
- Etap 4 (`e42bf1d`, `bbaa766`, wdrożone na 5 serwerów, testy 356 OK + scenariusz przeglądarkowy eksploratora):
  eksplorator plików (lista, edycja tekstu, nowy katalog i plik, zmiana nazwy, usuwanie do kosza przez nakładkę rm
  serwera, wysyłanie z postępem i przeciąganiem, pobieranie przez jednorazowy link). Nowe pole ustawień `rm_kosz`
  (dopisane w żywych ustawieniach 5 serwerów). Caddy: `request_body` 4 GB dla `/api/pliki/wyslij`, 12 MB dla
  `/api/pliki/zapisz`. Sprawdzone na żywo bez strony: lista, katalog, zapis, odczyt, usunięcie na nexus (także z
  piaskownicy jak w usłudze, zapis w /etc), wysłanie, pobranie, zmiana nazwy i usunięcie do kosza na danaco-web.
- Uwaga: nakładka rm na danaco-server kasuje od razu pliki spoza swojego zakresu (/danaco-projects,
  /danaco-config/repositories, /danaco-users, /danaco-cloud) — to zasada tamtego serwera.

- 06.10 ok. 22:50 UTC, decyzja właściciela: trzy VPS zostają (przywrócone: revert `c113e6e`, ponowna instalacja,
  sąsiedzi w ustawieniach nexus); „Usuń serwer” na stronie odinstalowuje program z serwera i zdejmuje go z listy
  (przy nieudanym odinstalowaniu przycisk „Usuń tylko z listy”). Sprawdzone na żywo na danaco-data (odinstalowanie,
  potem ponowna instalacja).

- 06.10 ok. 23:25 UTC, polecenie właściciela: repozytorium w nowym układzie katalogów —
  `/danaco-projects/danaco-diagnostic/repozytorium` (wcześniej `/danaco/projekty/danaco-server-config`),
  na GitHubie przemianowane na DanacoGroup/danaco-diagnostic, program w korzeniu repozytorium (bez podkatalogu
  `danaco-diagnostic/`). Działający program bez zmian w `/danaco-diagnostic`; wdrożenie z nowego miejsca sprawdzone
  (5 serwerów, wersja `334eb16`).

- 06.10 ok. 23:50 UTC: sesja „Przeprowadzka” wyłącza tej nocy danaco-system, danaco-web i danaco-data (polecenie
  właściciela, usługi przeniesione na danaco-server). Nowy stan sąsiada `wylaczony` (ustawienie `"wylaczony": true`,
  API `POST /api/serwery/wylacz`, przyciski „Oznacz jako wyłączony” / „Włącz kontrolę”): bez odpytywania, bez alarmów,
  kafelek „Wyłączony”. Trzy VPS oznaczone jako wyłączone w żywych ustawieniach danaco-nexus (`761a201`); usunąć je
  może właściciel przyciskiem „Usuń … z listy”.

- 07.10 ok. 01:56 (czas serwera): test od początku do końca na prawdziwych serwerach (`app/testy/e2e/uruchom.sh`,
  usługa próbna z wdrożonego programu na porcie 9195, hasło próbne, kod e-mail do pliku): logowanie, eksplorator na
  danaco-nexus i danaco-server (katalog, nowy plik, zapis, ponowny zapis, zmiana nazwy, wysłanie i pobranie 3 MiB,
  usunięcie, odczyt /etc/hostname), dodawanie serwera bez dostępu SSH, wylogowanie — wszystko OK. Test wykrył błąd:
  czas zmiany pliku w nanosekundach tracił dokładność w przeglądarce (drugi zapis odrzucany jako „plik zmienił się”);
  poprawione (`zmieniono_ns` jako tekst), wdrożone `de026b9`.

- 07.10 ok. 02:30 (czas serwera), wdrożone `25c47a4` na danaco-nexus i danaco-server (VPS wyłączone):
  repozytorium GitHub przemianowane na DanacoGroup/danaco-diagnostic, katalog `/danaco-projects/danaco-diagnostic`;
  obszar „Kopie zapasowe” (veeamconfig przez systemd-run, bo usługa ma PrivateTmp i nie widzi gniazda
  /var/tmp/veeam), alarm krytyczny przy braku udanej kopii > 36 h; e-mail do właściciela przy alarmie krytycznym albo
  braku łączności (`powiadomienia_alarmow.py`, stan `/etc/danaco/danaco-diagnostic/powiadomienia-alarmow.json`, 3 min
  karencji, przypomnienie co 24 h); eksplorator: szukanie, zaznaczanie kilku plików, podgląd obrazów (data:) i PDF
  (nowa karta), numery wierszy. Pliki na innych serwerach idą osobnym połączeniem SSH (trwałe połączenie bywało
  zamykane w trakcie operacji). Test E2E: 28/28 OK dwa razy z rzędu.
- Kopie Veeam 06.10 22:00 nieudane na obu serwerach („Snapshot overflow”) — alarm krytyczny i e-mail do właściciela.

- 07.10.2026, polecenie właściciela (standard każdego projektu): `wersje/` (wydania przyrostowe z twardymi
  dowiązaniami), `przedsionek/` (próbna usługa i test E2E przed produkcją), `przywracanie/wydania.json`; narzędzie
  `app/danaco-diagnostic-wydanie` (wydaj, cofnij, lista). Przedsionek wykonuje operacje na plikach tego serwera
  testowaną wersją (`PlikiSerwerow.program_lokalny`); na pozostałych serwerach — wersją tam zainstalowaną.

- 07.10.2026: pierwsze wydanie przez nowy proces — `54802d8` (testy 379 OK z przeglądarką, przedsionek 28/28 OK,
  produkcja danaco-nexus i danaco-server).

- 07.10.2026: wydania `54802d8`, `591d0a1` przez przedsionek (28/28), próba cofnięcia i powrotu.
- 07.10.2026: weryfikacja niezależnym agentem (raport: `/danaco/wymiana/admin/raport-weryfikacji-diagnostyki.md`)
  i poprawki: trasy profilu, serwerów i plików wymagają sesji także od narzędzi lokalnych (wcześniej proces na
  danaco-nexus mógł m.in. przez „Dodaj serwer” wysłać klucz serwerów pod obcy adres — klucz wymieniony); poczta o
  alarmie nie powtarza się po restarcie; przerwane wysyłanie pliku nie zawiesza wątku; brak łącznej blokady logowania
  (obcy nie odetnie właściciela), reset hasła z limitem na adres; usuwanie poza koszem tylko po „Usuń na stałe”
  (`kosz_zakres`, `kosz_wyjatki`), szersza ochrona katalogów; drobne (katalogi wersji tylko do odczytu, bity
  wykonania po instalacji, limit 4 GB, kopie tylko typu Backup, opisy katalogów, sprzątanie testu przez kosz).
  Wtedy zostało: nasłuch dla Caddy na 127.0.0.1:9182 ufał X-Forwarded-For od procesów lokalnych — rozwiązane wpisem niżej (gniazdo).

- 07.10.2026 ok. 02:20 UTC, incydent: nowe pola ustawień (`kosz_zakres`, `kosz_wyjatki`) dopisane do żywych ustawień
  PRZED wydaniem wersji, która je zna; nieudany przedsionek i cofnięcie do `591d0a1` uruchomiły starą wersję z nowymi
  polami → usługa na danaco-nexus nie wstała przez ok. 2 min (status 78 CONFIG). Przywrócone usunięciem pól. Zmiany:
  instalator sam dopisuje brakujące pola z pliku startowego serwera (nowych pól nie dopisuje się ręcznie), a
  `cofnij` usuwa pola nieznane starszej wersji przed jej instalacją.
- Przedsionek uruchamia testowaną wersję także na danaco-server (kopia w /tmp z ustawieniami uzupełnionymi o nowe
  pola), więc test sprawdza nowy kod na obu serwerach (wcześniej drugi serwer działał w teście na wersji produkcji).

- 07.10.2026 ok. 02:30 UTC: wydanie `4010f17` z poprawkami po weryfikacji (przedsionek 28/28 na obu serwerach);
  klucz serwerów wymieniony (ten sam na danaco-nexus i danaco-server), nowe pola kosza dopisane przez instalator;
  `/api/profil` i `/api/serwery/dodawanie` bez sesji z 127.0.0.1 → 401.

- 07.10.2026: ostatni punkt weryfikacji — wejście Caddy przez gniazdo uniksowe `/run/danaco-diagnostic/caddy.sock`
  (0660, grupa caddy) zamiast 127.0.0.1:9182; Caddy `reverse_proxy unix//…`; przedsionek bez Caddy.

- 07.10.2026 ok. 03:12 UTC: wydanie `0ec3892` (Caddy przez gniazdo, port 9182 zamknięty).
- 07.10.2026: druga weryfikacja agentem (`/danaco/wymiana/admin/raport-weryfikacji-diagnostyki-2.md`) i poprawki:
  reguły kosza czytane z samej nakładki rm (`ZasadyKosza.z_nakladki`; pola `kosz_zakres`/`kosz_wyjatki` wycofane,
  instalator je usuwa), ochrona katalogów także przez dowiązania, sprzątanie przedsionka bez ukrywania błędów (także
  katalog próbny po przerwanym teście), ostatnia udana kopia liczona przed przycięciem listy, spowolnienie (bez blokady)
  przy zgadywaniu hasła z wielu adresów, opisy.
  Wydanie `f6e836b` (przedsionek 28/28).
- 07.10.2026: trzecia weryfikacja agentem (`/danaco/wymiana/admin/raport-weryfikacji-diagnostyki-3.md`): B1–B6
  zrobione, bez regresji. Poprawki: ścieżka dysku technicznego danaco-server zamieniana na ścieżkę widoku przed
  sprawdzeniem wyjątków kosza (jak w nakładce), sprzątanie E2E bez przerywania przy błędzie, opis sprzątania E2E.
  Wydanie `4ccf148` (przedsionek 28/28).
- 07.10.2026: decyzja właściciela — po 5 nieudanych próbach blokada i e-mail z resetem hasła, logowanie dopiero po
  zmianie hasła. Zamiast blokad adresów i spowolnienia: 5 błędnych haseł z rzędu (dowolne adresy) blokuje logowanie
  hasłem do zmiany hasła (stan w `blokada-hasla.json`, przechodzi przez restart), e-mail z jednorazowym linkiem
  `/?reset=` (24 h) do nowego hasła bez kodu (z twarzą lub odciskiem, gdy profil ma urządzenia). Przy okazji: logowanie
  wstępne zmiany hasła nie daje już sesji samym kodem z e-maila ani kluczem dostępu (wcześniej dawało). Zmiana nazwy
  plików systemowych w eksploratorze bez zmian (decyzja właściciela). Wydanie `5a69e96` (przedsionek 28/28).
- 07.10.2026, przegląd po przejęciu sesji (sesja `b584392c`): produkcja obu serwerów zgodna z `wersje/5a69e96`,
  GitHub zgodny, kontrola porządku bez uwag. Poprawione pozostałości: strona usuwała już niewysyłany kod
  `za-duzo-prob` (okno „Naprawy są zablokowane”, odliczanie blokady logowania) — usunięte razem z atrapą i scenariuszem;
  dymki i opisy napraw mówiły „wymaga hasła”, choć po zalogowaniu naprawy wymagają tylko potwierdzenia; przerwane
  wysyłanie pliku zamyka potoki procesu od razu. Wydanie `a47dff1` (przedsionek 28/28).
- 07.10.2026, decyzja właściciela: `/danaco-projects/danaco-diagnostic` to katalog projektu, a działająca usługa serwera
  leży w `/danaco-services/danaco-diagnostic` (wcześniej osobny katalog `/danaco-diagnostic` podpięty w `/etc/fstab`).
  Instalator i pliki startowe mają nową ścieżkę domyślną; przeniesienie przez `danaco-diagnostic-wydanie wydaj --wyjscie`;
  katalog usługi chroniony w eksploratorze. Dziennik napraw przeniesiony razem z usługą. Wydanie `b19d229` (przedsionek
  28/28); stary `/danaco-diagnostic` i jego wpisy w `/etc/fstab` usunięte na obu serwerach (zawartość w koszu).
- 07.10.2026, decyzja właściciela: odczyt stanu i dziennika napraw bez logowania z samego danaco-nexus
  (`127.0.0.1:9180`, `GET /api/stan`, `GET /api/akcje/dziennik`) zostaje otwarty — agenci sprawdzają nim działanie
  serwerów. Zmiany nadal wymagają logowania.
- 07.10.2026: czwarta weryfikacja (4 niezależnych agentów: jakość kodu, działanie na serwerach, użyteczność strony,
  kompletność; przedsionek 28/28, testy 394 OK, wszystkie zlecone funkcje poza etapem 5 są). Poprawione: fałszywe alarmy
  „kontener nie przechodzi kontroli” dla zatrzymanych kontenerów; kod z e-maila z cyframi spoza ASCII (500 → `kod-zly`);
  maskowanie haseł doklejonych do opcji (`-pX`, `-uU:P`, `-aX`); potoki zamykane także przy pobieraniu; rozmiar pobrania
  z otwartego pliku; prawa zapisywanego pliku na deskryptorze; `port_caddy` wycofany; Origin `null` odrzucany przy wejściu przez Caddy;
  wersje: zachowywanych 10 wydań produkcji (bez nieudanych testów); teksty: pomoc o logowaniu i blokadzie, kosz bez
  zaszytej godziny, obszary bez akapitów wstępnych, rady alarmów bez poleceń terminala, błąd kopii po polsku, podpowiedź
  w polu szukania, „Dane nieaktualne” zamiast sprzecznego „Na żywo”; README uzupełniony (kopie, e-maile, serwer
  wyłączony, eksplorator, wejście przez https).
- 07.10.2026, dokończenie poprawek z czwartej weryfikacji: na serwerze bez nakładki kosza (dodanym przyciskiem „Dodaj
  serwer”) eksplorator usuwa tylko trwale, po osobnym „Usuń na stałe” (wcześniej nie usuwał wcale, kod
  `kosz-niedostepny` wycofany); kolumna eksploratora „Właściciel” zamiast praw w zapisie `drwxr-xr-x` (prawa w dymku);
  karta serwera na pulpicie pokazuje ocenę raz; stopka skrócona do godziny stanu (źródło i wersje w dymku);
  `ruff.toml` z regułami, do których odwołują się komentarze `noqa` (ruff i shellcheck bez uwag).
- 07.10.2026, weryfikacja poprawek (agent): 20 z 24 punktów w całości, reszta dokończona: kontenery zatrzymane przez
  Dockera (kod 137/143 bez braku pamięci) nie dają już alarmu; błąd kopii po polsku także w treści alarmu i e-maila;
  strona bez „kod wyjścia”, „poleceniem rm” i „docker start” w opisach; maskowanie `sshpass -pX` nie zasłania opcji
  polecenia uruchamianego dalej; opis jednostki systemd bez „naprawy z hasłem”; komunikat usuwania kilku plików poza
  koszem; testy dla `potwierdz_email`, `kopie._wiersz`, `zamknij_wyjscia`; kopie `*.przed-audytu-20261007` (z innej
  sesji) usunięte z repozytorium, katalogu usługi i wersji `61b387b`.
- Do omówienia z właścicielem przy propozycjach rozbudowy: e-mail od danaco-server, gdy pada danaco-nexus (skrzynka
  właściciela jest na danaco-server, więc awarii samego danaco-server e-mail nie zgłosi — tylko powiadomienie na telefon).

- 07.10.2026, funkcja 7 „Aktualizacje systemu” na gałęzi `funkcja-aktualizacje` (obszar `#/serwer/<serwer>/aktualizacje`, moduł
  `aktualizacje.py`, akcje `sprawdz-aktualizacje`, `aktualizuj-bezpieczenstwa`, `aktualizuj-wszystkie`; restart to istniejąca akcja
  `restart-serwera` z podwójnym potwierdzeniem, teraz z odmową w trakcie instalacji). Decyzje:
  - lista z symulacji `apt-get -s upgrade --with-new-pkgs` (wiersze `Inst`), nie z `apt list` (niestabilny format) i nie z python3-apt
    (nowa zależność, ciężki import w usłudze z limitem 512 MB); przez `systemd-run`, bo pod `ProtectSystem`/`PrivateTmp` apt wyłącza
    etapowe wydawanie (sprawdzone: 23 pakiety zamiast 17 na danaco-nexus);
  - `--with-new-pkgs`, bo bez niego `linux-generic` nie dostaje nowego `linux-image-*`; nie `dist-upgrade`/`full-upgrade`, bo te mogą
    usuwać pakiety; poprawki bezpieczeństwa przez `unattended-upgrade` (te same źródła i reguły co nocny przebieg);
  - `NEEDRESTART_MODE=l`: instalacja nie restartuje usług w ciągu dnia; o restarcie serwera mówi `/var/run/reboot-required`;
  - progi alarmów (tylko ostrzeżenie): poprawki bezpieczeństwa czekające ponad 3 dni, restart czekający ponad 7 dni; czas czekania
    poprawek liczony od pierwszego zobaczenia (`/etc/danaco/danaco-diagnostic/aktualizacje-widziane.json`), bo apt nie zna daty
    publikacji — po wdrożeniu licznik startuje od zera, więc pierwszy alarm może pojawić się najwcześniej po 3 dobach;
  - nowe pola ustawień nie powstały (progi są stałymi w kodzie); jednostka systemd bez zmian;
  - po restarcie serwera sesje logowania znikają (leżą w `/run`), więc po restarcie danaco-nexus strona wraca na ekran logowania.
  Sprawdzone na żywo tylko odczytem (lista pakietów na obu serwerach, symulacja z sandboxem usługi); nie instalowano i nie restartowano.
- 07.10.2026, funkcja 10 „Aplikacja na telefon” (gałąź `funkcja-telefon`): manifest, ikony (własny rysunek: puls na granatowym tle,
  `resvg` z SVG), service worker tylko dla push, kliknięcia w powiadomienie i strony „Brak połączenia” (bez pamięci podręcznej),
  Web Push na bibliotece `cryptography` (szyfrowanie aes128gcm z RFC 8291, wektor z dodatku A w testach; VAPID z RFC 8292) i
  push przy alarmach krytycznych tym samym mechanizmem co e-mail (osobny stan wysyłek każdego kanału). Klucz VAPID
  `/etc/danaco/danaco-diagnostic/vapid.key` (0600) powstaje przy pierwszym uruchomieniu usługi na danaco-nexus; subskrypcje
  w profilu. Polityka treści w `<meta>` strony (generator) dostała `manifest-src 'self'`, `worker-src 'self'` i `img-src 'self'`;
  Caddy bez zmian (nie ustawia CSP). Adres subskrypcji musi należeć do usługi push Google, Mozilli, Apple albo Microsoft
  (żądanie wychodzi z serwera właściciela); po rozwiązaniu nazwy połączenie powstaje tylko z publicznym adresem IP
  (ochrona przed rekordem DNS wskazującym sieć wewnętrzną), przekierowania i zmienne proxy są pomijane. Nie sprawdzono: dostarczenia na prawdziwy telefon (brak subskrypcji właściciela) ani
  logowania odciskiem w zainstalowanej aplikacji (pierwsza próba po wydaniu).

## Nowe funkcje — plan zatwierdzony przez właściciela 07.10.2026
Sposób pracy (polecenie właściciela): każdą funkcję buduje osobny agent Sonnet 5.5 na własnej gałęzi `funkcja-<nazwa>`,
potem weryfikuje ją osobny agent Opus 5.5; sesja główna scala do `main` i wydaje przez `danaco-diagnostic-wydanie`
(testy → przedsionek → produkcja). Kolejność:

| Nr | Funkcja | Stan |
|---|---|---|
| A | Statystyki odwiedzin: dzienniki Caddy obu serwerów (wszystkie witryny i usługi klienckie, testowe osobno), lokalizacja DB-IP Lite (miasto, firma; odświeżanie co miesiąc), Search Console (konto usługi; weryfikacja danaco-lex.pl przez DNS), pełne IP 90 dni, potem tylko miasto i kraj, zbiorcze bezterminowo | na produkcji od 08.10 (`7fd6668`); weryfikacja Opus: zawyżona liczba ludzi (centra danych, ruch własny), Google Ads nierozpoznawany, tokeny w ścieżkach — poprawione w pięciu rundach i wydane 08.10 (gałąź `funkcja-odwiedziny-poprawki`): parametry przez stdin, ruch właściciela z logowań, aplikacji i udanego `/api/auth/me` poza ludźmi, kolejne sieci automatów, rotacja przeglądarek i masowe pobieranie; po przebudowie z prawdziwych dzienników nexus 47 → 27 ludzi, danaco-server 242 → 218, najczęstsze miasta z Polski. Zostaje: pojedyncze wejścia spoza UE są liczone i oznaczane „do sprawdzenia”; Search Console: 5 właściwości (doszły danaco-group.pl i danacogroup.com.pl) |
| B | Pomiar czasu na stronie: skrypt bez ciasteczek i bez zapisu w przeglądarce na danaco-group.pl, e-kancelaria.app, danaco-lex.pl, danaco-nexus.pl, nexus.danaco-nexus.pl; zdanie w polityce prywatności | wdrożone 08.10: skrypt w wydaniu, fragment Caddy `(danaco-pomiar)` na witrynach nexusa, danaco-group.pl i danaco-lex.pl (repozytorium konfiguracji `d6cb45c`), witryny danaco-group.pl i danaco-lex.pl wysyłają `/_o`; e-kancelaria.app ma własny pomiar po zgodzie; wydania nexus-home i nexus z pomiarem czekają (przedsionek Nexus Mail, testy katalogu programów) |
| 7 | Aktualizacje systemu: lista poprawek, instalacja przyciskiem, informacja i przycisk restartu (podwójne potwierdzenie) | wdrożone 3802298 (07.10.2026) |
| 9 | Strony i usługi firmy z zewnątrz (krzyżowo nexus ↔ server), alarm i e-mail; bez e-maila z danaco-server o awarii nexus (decyzja: nie teraz) | wydane 08.10 (`ea1e27e`) |
| 10 | Aplikacja na telefon (PWA): ikona, odcisk, powiadomienia push o alarmach | wdrożone 3802298 (07.10.2026) |
| 3 | Usługi: zatrzymaj, uruchom, restart, włącz/wyłącz przy starcie; chronione SSH, Caddy, diagnostyka | wdrożone 952167e (07.10.2026) |
| 5 | Zadania zaplanowane (timery): ostatnie i następne uruchomienie, wynik, „uruchom teraz” | wdrożone 952167e (07.10.2026) |
| 6 | Kosz w eksploratorze: przeglądanie i przywracanie | wdrożone 3802298 (07.10.2026) |
| C | Edycja plików z poziomu aplikacji (zgłoszenie właściciela 07.10 19:32: „nie ma edytora”): przycisk „Edytuj”, pełny edytor kodu (kolorowanie, szukaj i zamień, Ctrl+S, ostrzeżenie o niezapisanych) | wydane 08.10 (`3502961`) |
| D | Poczta moich kont: danaco-group.pl, danacogroup.com.pl, danaco-core.pl, naharnowicz.com.pl, e-kancelaria.app i inne; pełne zarządzanie (konta, tworzenie, usuwanie, hasła, aliasy, domeny, podgląd skrzynek) — Stalwart `danaco-hotmail` na danaco-server, e-kancelaria.app przez Cloudflare Email Routing | wydane 08.10 (`eb02cc4`) |
| E | Uprawnienia plików i katalogów w eksploratorze (właściciel, grupa, prawa, ACL, rekurencyjnie), tylko pliki i katalogi niesystemowe | wydane 08.10 (`a1eeeb5`) |
| F | Więcej opcji zarządzania (zatwierdzone 07.10): konta i klucze SSH, zapora UFW, dzienniki systemowe, kontenery, certyfikaty i witryny Caddy, dyski; bez procesów | wydane 08.10 (gałąź `funkcja-zarzadzanie`, trzy weryfikacje Opus; ochrona kontenerów po nazwie kanonicznej) |
| G | Opis i porządek usług oraz procesów (zgłoszenie 07.10 ok. 22:40): do czego służy, którego projektu dotyczy, jak ważna; grupowanie powtórzeń (np. dziesiątki procesów Chrome z sesji Claude jako jedna pozycja), oznaczanie pozostałości po zamkniętych sesjach z „Zakończ pozostałości” | wydane 08.10 (gałąź `funkcja-procesy-sesji`, trzy weryfikacje Opus; zakończenie tylko przy dowodzie końca sesji) |
| L | Logowanie twarzą: rejestracja kluczem tego urządzenia (Windows Hello) zamiast menedżera haseł, pochodzenie klucza w profilu; decyzja właściciela 07.10: wymóg potwierdzenia tożsamości zostaje, właściciel usuwa stary klucz i dodaje urządzenie ponownie | na produkcji od 08.10 (`7fd6668`); właściciel usuwa stary klucz i dodaje urządzenie ponownie |
| W | Właściwości plików i katalogów w eksploratorze (zgłoszenie właściciela 08.10: „funkcja ustawienia dla każdego katalogu/pliku z właściwościami i innymi opcjami zarządzania”): okno z zakładkami Ogólne (dane pliku, rozmiar katalogu i suma SHA-256 na żądanie), Uprawnienia (funkcja E), Operacje (nazwa, przeniesienie, kopiowanie, ZIP, kosz) i Historia | zbudowane w gałęzi `funkcja-wlasciwosci`, scalone do `main` i na produkcji |
| H | Asystent Claude w diagnostyce (zgłoszenie właściciela 08.10): Claude Code na kontach właściciela, widzi to, co właściciel na ekranie (trasa, widok, zaznaczenie, skrót stanu), dwa tryby z jednym przełącznikiem: boczny panel rozmowy tekstowej oraz tryb głosowy z pływającym oknem kontekstu, zwijanym do znaczka bez tła (mikrofon → mowa na tekst, odpowiedź głosem po polsku, jak w Nexusie; wpis z 09.10 niżej); domyślnie tylko odczyt, naprawy jako zwykłe akcje z potwierdzeniem | zbudowane i scalone do `main` (`6f725ef`); przebudowa (pełne uprawnienia, mowa Google, jedna forma) scalona do `main` i na produkcji |
| 1 | Przywracanie dostępu jednym przyciskiem: klucze SSH ze wzorca, tunel danaco-vrack i dyski sieciowe, odblokowanie Claude | na produkcji (w `4b4b4a5`), poprawki po weryfikacji naniesione; „odblokuj Claude” celowo niezbudowane (hasło tylko z czatu); ponowne uruchomienie dysków sieciowych celowo niezbudowane (tylko diagnoza, patrz dziennik); po wydaniu właściciel zapamiętuje wzorzec na każdym serwerze |

- 07.10.2026, funkcja 3 (gałąź `funkcja-uslugi`): zarządzanie usługami systemd ze strony (`zarzadzanie_uslugami.py`; akcje
  `zatrzymaj-usluge`, `uruchom-usluge`, `wlacz-usluge-przy-starcie`, `wylacz-usluge-przy-starcie` i dotychczasowe
  `restart-uslugi`). Decyzje: ochrona dwupoziomowa (pełna `uslugi_chronione`; bez zatrzymania `uslugi_bez_zatrzymania`:
  Caddy, diagnostyka, cron, unbound; po weryfikacji także zapora, fail2ban, konsola awaryjna, Veeam) z minimum w kodzie; `uslugi_restart` zostaje tylko jako wzorzec usług własnych na liście
  (restart dozwolony dla każdej usługi poza w pełni chronionymi); SSH bez restartu i bez `reload` (błąd ustawień odciąłby
  dostęp); restart Caddy z wpisaniem nazwy, sprawdzeniem `caddy validate` na koncie usługi (nie roota, żeby nie zmienić
  właściciela dziennika) i przez `systemd-run` za 2 s; lista usług w stanie zawiera też usługi „dodatkowe” (zatrzymane z
  ustawieniem startu, własne zatrzymane, zamaskowane) bez alarmów i liczników; stan nexusa rośnie o ok. 80 KB, server o ok. 60 KB.
  Sprawdzone na żywo (odczyt: listy, stany, zależności, dziennik na obu serwerach; akcje tylko na jednostce próbnej
  `danaco-diagnostic-proba-uslugi` i tymczasowej w `/run/systemd/system`, po teście usunięte).

- 07.10.2026, funkcja 5 „Zadania zaplanowane” (gałąź `funkcja-zadania`): nowy obszar `#/serwer/<serwer>/zadania` i szczegóły
  `zadania/<timer>`; sekcja stanu `zadania` (timery systemowe, także wyłączone), opis harmonogramu po polsku z `OnCalendar` i
  `On…USec` (`harmonogram.py`), historia 10 przebiegów i dziennik ostatniego z `journalctl` (`zadania_szczegoly.py`, na drugim serwerze
  przez SSH `danaco-diagnostic zadania-szczegoly`), alarmy (błąd = ostrzeżenie, kopia = krytyczny; zaległość > 2 okresy; timer
  `failed`), akcje `uruchom-zadanie-teraz`, `wlacz-zadanie`, `wylacz-zadanie` (`akcje_zadan.py`) z ustawieniem `zadania_chronione`.
  Decyzje: chronione przed wyłączeniem są kosz, kopie, certyfikaty, rotacja dzienników, aktualizacje i sprzątanie systemu, kontrole i
  strażnicy Danaco oraz diagnostyka (uruchomić można je wszystkie, poza zadaniami restartu serwera); alarm usługi uruchamianej przez
  timer jest pomijany na rzecz alarmu zadania (bez powtórzeń). Miejsca styku z funkcją usług: `AKCJE`, `WALIDATORY_CELU` i słowniki
  `przygotuj_lokalnie` i `wykonaj_lokalnie` w `akcje.py`, `zbierz_serwer` w `stan.py`, `uslugi()` w `alarmy.py`, `ID_OBSZAROW`,
  `OBSZARY` i `zbudujWidok` w `index.html`; wspólne elementy (`uslugi.OPISY_WYNIKU`) tylko czytane.
- 07.10.2026, weryfikacja funkcji 5: nazwa timera nie może zaczynać się myślnikiem (`-Hhost.timer` było opcją `systemctl`);
  `dpkg-db-backup.timer` poza regułą alarmu krytycznego kopii; `list-unit-files '*.timer'` zamiast `--type=timer` (0,42 s CPU
  procesu 1 na próbkę co 10 s na danaco-nexus → ok. 15 razy mniej); maskowanie wolnego tekstu dziennika (flagi, nagłówki, JSON,
  klucze PEM, `mysql -p`); opis „1 minutę/godzinę po uruchomieniu serwera”. Po scaleniu z `funkcja-uslugi`: jedna funkcja
  maskowania wierszy dziennika (`oczysc_tekst`), jeden odczyt `systemctl show`, jedna walidacja nazw jednostek,
  `zadania_chronione` przez `_z_minimum` jak listy ochrony usług.
- 07.10.2026, scalenie funkcji 3 i 5 (gałąź `scalanie-uslugi-zadania`): wspólny moduł `jednostki.py` (nazwa jednostki z rodzajem,
  parser `systemctl show`, odczyt właściwości, czekanie na stan) zamiast trzech parserów i czterech wzorców nazw; jedna
  `oczysc_tekst` z wzorcami obu wersji (usunięto `oczysc_wiersz_dziennika`); `uslugi.opis_wyniku` z rodzajem jednostki zamiast
  podmiany słowa w `zadania.opis_bledu`; `zadania_chronione` rozszerza listę domyślną jak listy ochrony usług.
- 07.10.2026, funkcja 6 (gałąź `funkcja-kosz`): kosz w eksploratorze (`kosz_wpisy.py`, blok „Usunięte wpisy” w obszarze Kosz, trasy
  `/api/kosz/*`, kosz tylko do odczytu w zwykłych operacjach eksploratora, opis w README programu). Pułapki: na danaco-server
  `/danaco-trash` i `/danaco-projects` to różne montowania jednego dysku (przemianowanie między nimi daje EXDEV), więc przywracanie
  szuka wspólnego montowania w /proc/self/mountinfo; wiek wpisu liczy czyszczenie od czasu zmiany i-węzła, nie od znacznika w
  nazwie; na `nexus` kosze `.danaco-kosz` na innych dyskach dziś nie istnieją, ale są obsłużone. `usun` z `trwale: true` nadal
  przenosi do kosza, jeśli nakładka obejmuje ścieżkę (sprzątanie testu E2E najpierw usuwa katalogi, potem wpisy kosza).
  Sprawdzone na żywo: odczyt koszy obu serwerów (nexus 1980 wpisów, server 106) i pełna próba przywrócenia na własnych plikach
  próbnych (nexus przez usługę próbną i stronę, server przez polecenie z kopii w /tmp).
- 07.10.2026, weryfikacja funkcji 6: odtwarzane katalogi nadrzędne należą do właściciela wpisu (wcześniej root pod
  `/danaco/projekty` i prawa 2755 — konto traciło zapis), testy kopii niezależne od wolnego miejsca na dysku, wiele
  zaznaczonych wpisów wysyłane paczkami (limit serwera: 100 wpisów i 16 KiB treści). Na żywo na własnych plikach na obu
  serwerach (bez strony): lista, rozmiar, przywrócenie bez kopiowania, konflikt, nowa nazwa, „Zamień”, odtworzenie katalogów,
  usunięcie z kosza na stałe — 13/13. Do decyzji: dodatkowe potwierdzenie przy przywracaniu do miejsc systemowych.
- 07.10.2026, gałąź `funkcja-logowanie-klucz` (sesja `bb3adc22`): właściciel zgłosił, że logowanie hasłem z twarzą nie działa. Dziennik
  usługi: hasło przyjęte, a klucz z Windows Hello odrzucony dwukrotnie (18:48 i 19:22 UTC) przez kontrolę potwierdzenia tożsamości
  (flagi uwierzytelniacza bez „użytkownik zweryfikowany”); po odrzuceniu zostaje kod z e-maila, po nim propozycja „Dodaj to urządzenie” kończyła się
  błędem. Drugi błąd to skutek pierwszego: urządzenie ma już klucz z profilu, więc przeglądarka odrzuca ponowną rejestrację
  (`InvalidStateError` przy `excludeCredentials`) — strona traktuje to teraz jako „urządzenie już dodane”; scenariusz przeglądarkowy z
  wirtualnym uwierzytelniaczem pilnuje obu dodań (pierwsze i powtórne) i na starej stronie przerywa się na drugim. Przyczyny
  odrzucenia klucza przy logowaniu nie ustalono: dziennik zapisuje teraz flagi uwierzytelniacza i jego rodzaj (`platform` albo
  `cross-platform`, wartość z przeglądarki ograniczona do dwóch słów), żeby po następnej próbie było widać, co urządzenie przekazało.
  Wymóg potwierdzenia tożsamości zostaje bez zmian (zmiana należy do właściciela). Ikona aplikacji wymieniona na znak Danaco Group
  (`aplikacja/ikony/znak-zrodlo.png`, opis w README katalogu); zainstalowana aplikacja odświeża ikonę po jakimś czasie albo po ponownej instalacji.

## Funkcja W: właściwości plików i katalogów (gałąź `funkcja-wlasciwosci`)
- Stan 08.10.2026 (agent Sonnet 5.5, start z `main` `fdab0a9`): nowe moduły `wlasciwosci.py`, `kopiowanie.py`, `archiwum_zip.py`,
  `historia_sciezki.py`; okno `#okno-wlasciwosci` zastąpiło `#okno-uprawnien` (logika uprawnień bez zmian, tylko osadzona w zakładce i
  rysowana przez `rysujWlasciwosci`). Opis w README, rozdział eksploratora („Właściwości plików i katalogów”).
- Decyzje agenta: ZIP powstaje obok źródła albo w wybranym katalogu jako nowy plik, a pobranie to zwykłe „Pobierz” tego pliku (bez
  strumieniowania archiwum do przeglądarki, bo token pobrania zakłada znany rozmiar); przeniesienie i kopiowanie tylko na tym samym
  serwerze; konflikt nazw jak w koszu (`zapytaj`, `nowa-nazwa`, `zamien`), z `kosz_wpisy.nowa_nazwa` (nowy parametr `slowo`),
  `skopiuj_obok` i `zastap_obecny` (wydzielone z przywracania, bez zmiany jego działania); historia z dziennika akcji usługi
  (zmiany z terminala niewidoczne); kopiowanie z `--one-file-system`; limity ZIP: 2 GiB, 100 000 wpisów, 15 min; suma SHA-256 do 4 GiB;
  rozmiar katalogu 30 s i 2 000 000 wpisów.
- Pułapki: `PodstawaSerwera` w testach daje `Dziennik` bez katalogu akcji (historię testuje się po `ustaw_katalog_akcji`); atrapa
  przeglądarkowa musi przesuwać potomków przy zmianie nazwy katalogu, inaczej okno właściwości nie znajdzie plików; `innerText` zamienia
  etykiety przycisków na wielkie litery, więc wyrażenia w scenariuszach na teksty przycisków są bez rozróżniania wielkości.
- Poprawki po weryfikacji Opus (08.10.2026): archiwum ZIP zawsze 0600 (wcześniej dziedziczyło prawa źródła i właściciela katalogu, co
  ujawniało pliki 0600 roota); operacje przenoszenia, kopiowania i pakowania przez deskryptory katalogów (TOCTOU); jeden termin operacji i
  `RuntimeMaxSec`; kopie bez SUID i SGID; odmowa przeniesienia punktu montowania; komunikat o starszej wersji programu; pasek zakładek w
  telefonie i nazwa w przycisku konfliktu. Do osobnej poprawki zostają istniejące operacje oparte na ścieżkach: `zmien_nazwe`, `wyslij`,
  `usun` (nakładka rm dostaje ścieżkę), `zapisz`, `katalog` i przywracanie z kosza (`_przywroc_wpis`, `_utworz_katalogi`), a także
  przypadek zamiany w kopiowaniu (rm i tak rozwiązuje ścieżkę nazwaną; zostaje wąskie okno po sprawdzeniu zgodności).
- Druga weryfikacja (08.10.2026): kopia `cp -a` do katalogu tymczasowego w katalogu docelowym dawała rootowi zapis dokądkolwiek (konto z
  zapisem w celu podmieniało katalog tymczasowy na dowiązanie; dowód na starym kodzie: pliki roota w katalogu ofiary, poprawione:
  kopia w prywatnym katalogu roboczym 0700 na montowaniu celu, wspólne `skopiuj_obok` także dla przywracania z kosza); błędy zdejmowania
  SUID/SGID przerywają operację; przywrócone przemianowanie przez wspólne montowanie dla montowań wiązanych jednego dysku (na
  deskryptorach). Próby na żywo jako root na własnych plikach i własnych montowaniach `bind` w `$TMPDIR`, po próbach posprzątane.
- Trzecia weryfikacja (09.10.2026): katalog roboczy kopii powstaje tylko w korzeniu systemu plików (nie w montowaniu wiązanym, nie na `/`
  ani tmpfs, nie w korzeniu zapisywalnym dla innych), jest usuwany po operacji, gdy pusty, a przemianowanie kopii do celu na innym montowaniu
  idzie przez wspólne montowanie (`przemianuj_z_obejsciem_exdev`). Bez katalogu roboczego kopia wprost do celu tylko przy celu i
  przodkach niezapisywalnych dla innych (inaczej `katalog-niebezpieczny`).
- Przedsionek 09.10.2026 (kosz na danaco-server, „przywrócenie pod nową nazwą”, `#okno-kosza[open]` nie pojawiło się): przyczyna to nie
  kod Właściwości. Montowanie wiązane `/danaco-users` → `/danaco-server/danaco-users` (fstab `bind,nofail`) było nieaktywne od 08.10 03:39
  UTC (`danaco-users.mount` „Deactivated”); `/danaco-users` było zwykłym katalogiem na `/`, więc przywrócenie wpisu zapisanego jako
  `/danaco-users/x` nie widziało konfliktu (`lexists` fałszywe), bez pytania odtworzyło katalog na dysku systemowym, a test czekał na okno,
  które się nie otworzyło. Zainstalowana wersja produkcyjna zachowuje się tak samo. Poprawka: `ZasadyKosza.sciezka_na_dysku` zamienia
  widok na ścieżkę na dysku (z `ZAKRES` `widok|dysk`), gdy widok nie jest tym samym katalogiem co dysk.
- Miejsce na „Otwórz terminal tutaj” (osobna gałąź): zakładka Operacje składa się z listy funkcji sekcji (`SEKCJE_OPERACJI_WL`), więc nowa
  sekcja to jedna funkcja dopisana do listy; przycisku nie ma, dopóki terminal nie istnieje.

## Funkcja B: pomiar czasu na stronie (gałąź `funkcja-pomiar`)
- Stan 07.10.2026 (faza 1, bez wdrożenia): `app/pomiar/o.js` (format `/_o?v=1&e=<w|k>&i&s&r&c&p&w&h`), testy statyczne
  `test_pomiar.py` i przeglądarkowe `test_pomiar_przegladarka.py` (scenariusze w `app/testy/pomiar/`), kontrola pliku w
  samokontroli instalacji. Instalator nie wymagał zmiany: `app/pomiar/` jedzie razem z `app/` (0755/0644).
- Decyzje właściciela: bez ciasteczek i bez zapisu w przeglądarce, bez identyfikatorów między odsłonami, jedno zdanie w
  polityce prywatności każdej witryny, `globalPrivacyControl` i `doNotTrack` wyłączają wysyłkę, `app.danaco-nexus.pl` poza
  pomiarem.
- Pułapki: Caddy musi podawać `/_o.js` i odpowiadać 204 na `/_o` w każdej witrynie przed ogólnym `handle` lub
  proxy (łatki poza repozytorium programu); `app.danaco-nexus.pl` ładuje ten sam `index.html` co `nexus.`, więc bez trasy
  `/_o.js` dostałby odpowiedź aplikacji zamiast skryptu; program odczyta dane z dzienników dopiero po scaleniu funkcji A.
- Weryfikacja 07.10.2026: strony logowania, kont i paneli (danaco-nexus.pl, e-kancelaria.app, danaco-lex.pl) wyłączone z
  pomiaru w skrypcie (`STRONY_POMIJANE`), a segmenty ścieżki wyglądające na identyfikator (UUID, ciąg szesnastkowy, token)
  wysyłane jako `:id` (np. `/wynik/<uuid>` e-kancelarii jest odsyłaczem do wyniku analizy). Statystyki funkcji A powinny
  tak samo maskować ścieżki z dzienników dostępu stron, bo tam zostają pełne.
- Do zrobienia po scaleniu: faza 2 (wydanie programu, Caddy na obu serwerach, wydania witryn) i odczyt parametrów `/_o`
  w statystykach funkcji A.

- 07.10.2026, funkcja A „Odwiedziny” (gałąź `funkcja-odwiedziny`, agent Sonnet 5.5): zakładka `#/odwiedziny` (przegląd, wizyty z kartą, Google).
  Każdy serwer czyta swoje dzienniki Caddy przyrostowo do `dane/odwiedziny/odwiedziny.sqlite` (poza `app/`, katalog 0700 root); drugi serwer
  odpowiada przez SSH (`danaco-diagnostic odwiedziny …`), bez nowego portu. Lokalizacja: DB-IP Lite przez własny czytnik MMDB, pobieranie raz
  w miesiącu. Pełne IP 90 dni, potem dzienne agregaty. Roboty osobno (User-Agent, skanery, sieci centrów danych, odwrotny DNS dla robotów
  wyszukiwarek). Search Console kontem usługi (klucz `/etc/danaco/secrets/api/google-search-console.json`, odczyt tylko root i grupa); danaco-lex.pl
  zweryfikowana rekordem TXT w OVH i dodana do Search Console. Decyzje agenta: ruch z hostingów i VPN liczony jako roboty (bez tego ok. 80%
  „ludzi” to centra danych); ścieżki bez zapytania, identyfikatory jako `:id`; goście starsi niż 90 dni jako suma dzienna; `/var/log/caddy`
  na danaco-server (stare kopie) pominięty. Limit pamięci usługi podniesiony do 768M. Szczegóły: README rozdział „Odwiedziny”.
- 07.10.2026, funkcja A, scalenie z aktualnym kodem (gałąź `funkcja-odwiedziny-scalenie`, agent Sonnet 5.5): poprawki po weryfikacji dokończone
  i opatrzone testami. Czytnik dziennika zachowuje strumień między porcjami (`.gz` nie jest rozpakowywany od początku przy każdej porcji), rozmiar
  `.gz` liczy się z rozpakowanego strumienia (ISIZE zaniża go powyżej 4 GiB), całe pobieranie baz DB-IP ma limit 15 minut i ograniczone
  rozpakowanie, pobieranie działa w osobnym wątku, wzorce nazw hostingów są węższe (`colo`, `virtua`, `ttk`). Błąd odczytu pliku trafia do
  dziennika i plik wraca w następnym przebiegu; błąd przy obróbce wizyt wycofuje porcję. Decyzja agenta: przeglądarka z sieci hostingu, która
  pobrała też pliki CSS i JS strony, ma rodzaj „możliwy człowiek przez VPN” (nadal liczona jako robot, ale oznaczona osobno; kolumna `zasoby`
  tabeli `wizyty`, starsza baza dostaje ją przy otwarciu). Scalone z `funkcja-logowanie-klucz` (13 plików z konfliktami, rozwiązane przez
  zsumowanie obu stron); testy 1090 OK (2 pominięte z powodu środowiska), `ruff`, `shellcheck` i `node --check` czyste.

## Projekt etapu 5 (rozpoznanie 06.10 ok. 20:55 UTC)
- danaco-nexus i danaco-server: agent Veeam działa (zarządzany z portalu OVH, tryb tylko do odczytu), zadania
  `vspc-tenant-cc1-878952-danaco-nexus-14d_retention` i `…-danaco-server-30d_retention`, codziennie o 22:00,
  repozytorium OVH SBG dostępne. Kopii i sesji jeszcze nie ma (pierwsza 06.10 o 22:00).
- danaco-system, danaco-web, danaco-data: brak agenta kopii; ewentualne kopie tylko po stronie OVH (VPS: kopia
  automatyczna albo migawka) — do decyzji właściciela.
- Plan: (1) sekcja „Kopie zapasowe” w stanie serwera (zadanie, harmonogram, ostatnie sesje, punkty przywracania,
  alarm przy błędzie albo braku udanej kopii > 36 h; `veeamconfig` co 10 min); (2) przywracanie plików: zamontowanie
  punktu (`veeamconfig point mount`) tylko do odczytu, przeglądanie w eksploratorze, „Przywróć” kopiuje plik na
  miejsce (stary do kosza); (3) przywrócenie całego VPS przez API OVH po decyzji właściciela; przywrócenie całego
  serwera dedykowanego z Veeam wymaga nośnika odzyskiwania — poza stroną.
- Formaty wyjścia `veeamconfig session list` i `point list` sprawdzić po pierwszej kopii (po 22:00 UTC).

## Przywracanie z kopii (etap 5, punkt 2), 09.10.2026
Gałąź `funkcja-przywracanie-kopii` (start z `79286a6`), nie wdrożona. Opis działania: README, rozdział „Przywracanie plików z kopii”.
- Rozpoznanie 09.10: `point list --backupId` podaje kolumny `Job name`, `OIB ID` (to jest `--id` dla `point mount`), `Type`, `Created at`, `Is corrupt`,
  `Retention` (pusta); rozmiaru punktu agent nie podaje. Retencja (`Max days: 14`) jest w `job info`. `veeamconfig` nie ma `point unmount`: punkt
  odmontowuje się zwykłym `umount`. Agent montuje punkt przez usługę `veeamworker` (nie przez klienta), z `readonly=false` (zapisy idą do pamięci
  podręcznej, nie do kopii), więc tylko odczyt wymusza strona.
- FUSE (rozwiązane 09.10 decyzją właściciela): `point mount` kończył się „FUSE version mismatch: got 318, expected 316” (libfuse3 3.18.2
  z Ubuntu 26.04). Koordynator wgrał na obu serwerach libfuse 3.16.2 jako zwykły plik `/opt/veeam/transport/libfuse3.so` (dowiązanie
  wskazujące poza `/opt/veeam` agent odrzuca: „Directory […] is not allowed”).
- Układ punktu (rozpoznany 09.10): agent montuje całe drzewo systemu jak `/` wprost na katalogu montażu (ext4 z `/dev/loopN`),
  z podmontowaniami `boot`, `boot/efi`, `danaco` (ext4/vfat, wszystkie `rw`) i `nvme0n1p6` (iso9660, `ro`); dane trzyma FUSE
  `/tmp/veeamflr/{…}` z urządzeniami pętli. Ścieżka w kopii = `<montaż>/<ścieżka bezwzględna>`; dysk danych jest w kopii pod `danaco`,
  a `danaco-nexus` to pusty katalog. Samo `umount -R` nie kończy sesji Mount (stan Running, pętle i FUSE zostają); `session stop --id`
  sesji Mount zwalnia je i kończy sesję stanem Success.
- Dawne miejsce pliku: ta sama ścieżka bezwzględna; gdy żywy system plików jest zamontowany pod kilkoma nazwami (`/danaco`
  i `/danaco-nexus` na md5), wybierana jest dłuższa, o ile w tym miejscu nie przesłania jej inne montowanie. Gdy się nie da, strona prosi
  o katalog docelowy. Przywrócić nie można korzenia punktu, katalogów najwyższego poziomu ani korzeni podmontowań (`caly-wolumin`).
- Weryfikacja 09.10 (po scaleniu `main` c41aad5): (1) plik krytyczny wymaga potwierdzenia także przy „Zachowaj obie” (nowa nazwa
  w `sudoers.d` albo `sshd_config.d/*.conf` jest wczytywana jak stara), a katalog zawierający plik krytyczny (np. `/etc/systemd/system`,
  `/etc/ssh/sshd_config.d`) tak samo jak sam plik; (2) ochrona punktu rozpoznaje też ścieżki prowadzące do niego przez dowiązanie spoza
  punktu albo `/proc/self/root` (agent montuje punkt z `readonly=false`, więc zapis inną nazwą by przeszedł); (3) zatrzymanie usługi
  odmontowuje punkt (wpis w dzienniku akcji z powodem „przy zatrzymaniu usługi”). Limit rozmiaru strony w teście podniesiony z 1,5 do
  1,55 MB: po scaleniu przebudowanego asystenta z przywracaniem strona ma 1 522 392 B (każda z gałęzi osobno ok. 1 491 000 B); zmniejszenie
  przewiduje planowana przebudowa interfejsu na komponenty.
- Po rozpoznaniu układu (09.10, weryfikacja): każde montowanie punktu jest przemontowywane `remount,bind,ro` i sprawdzane w mountinfo
  przed udostępnieniem (stan rejestru `montowanie` → `zamontowany`; w stanie `montowanie` operacje są odrzucane); `session stop`
  dopuszczone w białej liście tylko jako `session stop --id <id>` sesji typu Mount (typ z `session list` tuż przed wywołaniem); sesja
  z odpowiedzi `point mount` („Session ID: […]”) zapisana w rejestrze i zamykana przy każdym odmontowaniu; rejestr znika dopiero po
  zamknięciu sesji (nieudane zamknięcie ponawia sprzątanie).
- Próba na żywo 09.10 ok. 20:32 UTC (danaco-nexus, kod z gałęzi jako root, katalog danych i cel w `$TMPDIR`, punkt z 08.10 22:03 UTC,
  poza oknem kopii nocnej): montowanie 23,8 s (z listą punktów i sesji 24,7 s; ręcznie wcześniej 33 s); wszystkie 5 montowań punktu `ro`,
  osłona `rw`, alias `/danaco/…` pusty; bezpośredni `touch` w punkcie → „Read-only file system”; lista korzenia punktu 1,3 s; odczyt
  `etc/hostname` 0,13 s; podgląd przywrócenia `README.md` repozytorium 3,1 s (dawne miejsce `/danaco-nexus/danaco-projects/…`, nie
  `/danaco/…`); porównanie z obecną 0,7 s (bez różnic); przywrócenie 44 KB do katalogu próbnego < 0,01 s (właściciel i prawa jak
  w kopii: `admin:admin 664`), „Zachowaj obie” z nową nazwą, „Zastąp” poza zasięgiem kosza odrzucone (`bez-kosza`), wolumin `danaco`
  odrzucony (`caly-wolumin`); odmontowanie z zamknięciem sesji 2,2 s, sesja Mount w stanie Success, bez montowań, FUSE `veeamflr`
  i urządzeń pętli. Próba na danaco-server nie była wykonywana (program nie jest tam wdrożony).

## Historia napraw (paczka historii napraw, gałąź `funkcja-historia-napraw`), 10.10.2026
- Zakres (audyt zarządzania, poz. 3): czytelne nazwy wszystkich akcji dziennika (dopisane m.in. `asystent-polecenie`, `sprawdz-dostep`,
  `porzadek-procesow`, `uruchom-usluge`, akcje usług przy starcie, asystenta, poczty i plików z paczki ścieżek); test `test_nazwy_akcji.py` zbiera
  nazwy z kodu usługi i wymaga nazwy na stronie dla każdej; akcja nieznana stronie to „Inne działanie”, bez identyfikatora.
- Usługa: `historia_napraw.py` i filtry `GET /api/akcje/dziennik?akcja=&serwer=&wynik=&limit=` (zamiast 30 ostatnich wpisów filtrowanych
  w przeglądarce); `kosz_wpisy.wpis_dziennika_paczki` — jeden wpis dziennika na paczkę przywracania albo usuwania z kosza (zapis w
  `serwer._kosz_zmiana`, bo moduł kosza działa jako root w procesie eksploratora bez dziennika); dawne wpisy po jednym elemencie
  i kolejne paczki jednej operacji łączy odczyt (ten sam serwer i źródło, przerwy do 120 s). `historia_sciezki.py` czyta element paczki.
- Strona: cel z przejściem do elementu (element ścieżki z paczki ścieżek dla plików o znanym rodzaju, `adresPlikow` z `?plik=` dla pozostałych,
  strony usług, zadań, kontenerów, maszyn, obszary serwera), „Cel” dla `pliki-usun` (ścieżka, katalog, kosz), filtry akcji, serwera
  i wyniku, eksport CSV, odnośnik „Historia napraw” na Pulpicie do serwera wpisów (przy kilku — do każdego), stany ładowania, pusty, błędu.
- Decyzje: filtr trzymany w stanie filtrów widoku (`filtrListy`, wraca z „Wstecz”), nie w `PARAMETRY_ADRESU`, żeby nie zmieniać
  wspólnego rejestru parametrów paczki ścieżek (gałęzie paczek usług i dzienników oraz witryn i odnośników mogą go zmieniać); łączenie serii tylko dla `kosz-usun` i `kosz-przywroc`
  (`pliki-usun` to osobne decyzje właściciela, każdy wpis zostaje); odpowiedź niesie do 50 elementów serii bez ścieżki wewnątrz kosza
  (pełna lista w pliku dziennika). Paczka opróżniania kosza powinna zapisywać dziennik przez `wpis_dziennika_paczki` i wejść po paczce historii napraw.
- Rozmiar strony: zmiana dodaje ok. 23 KB; strona z pełnym stanem próbnym ma 1 724 794 B, limit `test_strona.py` (1 750 000 B) bez zmian.
- Punkty styku do etapu 16 (komponenty): moduł „historia-napraw” = blok JS „Naprawy całego serwera i historia napraw” (`NAZWY_AKCJI`,
  `NAZWA_AKCJI_NIEZNANEJ`, `HISTORIA_NAPRAW`, `WYNIKI_HISTORII_NAPRAW`, `OPISY_ODMOW_NAPRAW`, `RODZAJE_SCIEZEK_AKCJI`, `OBSZARY_AKCJI`,
  `nazwaAkcji`, `opisCelu`, `sciezkaCeluNaprawy`, `przejsciaNaprawy`, `celNaprawy`, `celPaczkiNaprawy`, `filtryHistoriiNapraw`,
  `historiaNapraw`, `tabelaNapraw`, `wierszeCsvNapraw`, `trescNaprawy`) oraz `serweryOstatnichNapraw`, `ostatnieNaprawyPulpitu` (Pulpit)
  i `pobierzDziennikGdyPotrzebny` (pobieranie); reguły `.historia-napraw-*` na końcu arkusza. Zależności wspólne: `elementSciezki`,
  `adresPlikow`, `adresObszaru`, `adresUslugi`, `adresZadania`, `adresKontenera`, `adresMaszyny`, `adresTerminala`, `adresPoczty`,
  `obszarPoId`, `kolejnoscSerwerow`, `moznaZmieniacSerwery`, `filtrListy`, `poleWyboru`, `przyciskCsv`, `zapiszPlikCsv`, `tabela`,
  `tabelaStopniowa`, `plakietka`, `blok`, `linkStrzalka`, `zadanieJson`, `KOMUNIKATY_BLEDOW`, `OPISY` (wpis `historiaNapraw`).
  `wynikNaprawy` i `nazwaAkcji` służą też innym widokom (statystyka „Ostatnia naprawa”). Nowych klas poza `.historia-napraw-*` nie ma;
  pola wyboru i przyciski używają klas wspólnych (`pole`, `przycisk`, `link-strzalka`, `druga-linia`).

## Naprawy funkcji (gałąź `naprawy-funkcji`, od `3232556`), 11.10.2026
Zakres: błędy z dzienników usługi na obu serwerach z 3 dni, fałszywe alarmy i niepoprawne dane na stronie; sprawdzane na usłudze próbnej na
danaco-nexus (kod gałęzi, kopia danych produkcji) i prawdziwym systemem. Bez wydania i bez zmian na produkcji.
- Pamięć usługi (produkcja nexus dochodziła do limitu 768 MB zaraz po starcie, zbieranie trwało ponad 139 s przez pamięć zapasową). Przyczyny
  zmierzone na kopii danych produkcji: `list(os.scandir())` płaskiego kosza (571 tys. wpisów po ok. 1,1 KB: ponad 600 MB) w `kosz.py` i `kosz_wpisy.py`;
  raport Danaco Config parsujący co minutę dzienniki uruchomień obu dób w całości (66 MB JSON, ok. 500 MB szczytu) — teraz odczyt przyrostowy
  i współdzielony (`config_raport.czytnik_uruchomien`, `config_uruchomienia.StanPliku`); areny malloc po wątku na żądanie HTTP (`pamiec_procesu.py`).
  Zasób procesu 30 s po starcie na tych samych danych: 881 MB przed, ok. 100 MB po (123 MB po 3,5 min).
- Dziennik uruchomień Claude: `rg`, `ugrep` i `bfs` (Code CLI uruchamia sam siebie pod tymi nazwami) to 70% wpisów, a nie uruchomienia Claude
  (`config_rozpoznanie.narzedzie_wbudowane`; stare wpisy pomijane przy odczycie).
- Danaco Config, `config:inaczej:*`: porównanie nie znało trybu nakładki (flagi wymuszone, `--settings`, zmienne niewidoczne w rekordzie lub zamaskowane,
  katalog konta bez zmiany, kopia ustawień asystenta); z 12 miejsc „działa inaczej” na danaco-nexus zostało 0. Na danaco-server różnice są prawdziwe:
  sesje z aplikacji używają pliku `ccd-cli/<wersja>-<skrót>` zamiast nakładki.
- Alarmy i dane: „wiszący proces” dopiero po minucie w stanie D bez postępu odczytu i zapisu, bez wątków jądra; timer z `ExecCondition` (wynik
  `exec-condition`) nie jest błędem; dysk kosza to najbliższy punkt montowania, nie `/`; ostatni udany pomiar kosza zostaje po przekroczeniu czasu;
  `systemctl show` ponawiany raz; strażnik systemd reaguje na brak postępu zbierania, a nie na samą długość próbki.
- Strona: wyłączony serwer nie wywołuje odczytów zarządzania ani sprawdzenia dostępu (scenariusz `scenariuszWylaczonegoSerwera`).
- Nie zmieniono (fałszywe tropy lub poza zakresem): 404 kontenera między listą a odczytem (naprawione wcześniej w gałęzi, `c4138bc`), błędy `FfmpegZdalny`
  (kod gałęzi poprawny, zdarzyło się na starszym wydaniu), `haslo-modul … claude-code/straze/haslo.py` (ustawienia startowe i odwołania do `claude-code`
  prowadzi gałąź `naprawy-testy`), sieroty ssh/sudo (prawdziwe pozostałości po zakończonych sesjach).

- 11.10.2026, gałąź `debug-czesc-1` (od `e2dfc41`, niewydana; debugowanie części 1: rdzeń, zbieranie stanu, alarmy, zarządzanie systemem). Przeczytane od pierwszej do ostatniej linii wszystkie moduły zaplecza z listy (57 plików Pythona, ok. 18,5 tys. linii), `danaco-diagnostic-wydanie`, `danaco-diagnostic-zainstaluj`, `systemd/`, `index.html`, `aplikacja/` i wspólne pliki interfejsu (komunikacja, trasy, uzgadnianie, formatowanie, rysowanie widoku i pokrewne) oraz komponenty `naglowek`, `naglowek-strony`, `pulpit`, `alarm`, `alarmy`, `alarmy-dzialania`, `procesy`; pozostałe komponenty interfejsu sprawdzone w działaniu (przeglądarka, axe), bez czytania linia po linii. Naprawy (małe commity): odziedziczony `b8ecbd8` (zaległość zadań liczona także od ostatniego startu usługi, sieć bez `lo`, średnia procesora z okna 10 min, plik ustawień nie-UTF-8); `opisy_uslug` rozpoznają katalog projektu na każdym serwerze Danaco (`/danaco-<serwer>/danaco-projects`); `alarmy` — reguła kosza nie pada na dysku z `uzycie_proc` równym null; jednostka usługi `TimeoutStopSec=90` (zatrzymanie odmontowuje punkt kopii do 30 s, a limit wynosił 20 s); porządek procesów rozpoznaje serwer po adresach interfejsów sąsiada (połączenia SSH idą po vRack 10.10.0.x, widok pokazywał „Pomocnik sesji z serwera 10.10.0.1”); zapełnienie w tabeli Montowania liczone jak `df` (było 78% przy 82–83% na liście dysków). Instancja próbna na danaco-nexus (kod gałęzi, kopia ustawień produkcji, port 9341, kod kopiowany na danaco-server dla operacji drugiego serwera): 34 widoki obu serwerów zgodne z `free`, `df`, `ps`, `docker`, `systemctl`; w Chromium wykonane akcje na własnych obiektach (usługa: zatrzymaj, uruchom, restart, włącz przy starcie; zadanie: uruchom teraz, wyłącz, włącz; kontener: zatrzymaj, uruchom, restart, usuń; proces: zakończ z wyszukiwarki; alarm: wycisz i zdejmij wyciszenie) i sprawdzone w systemie; axe-core bez naruszeń poza regułą `region` dla dymka, brak przepełnienia poziomego na szerokości telefonu. Uwagi: produkcja danaco-server (`366f9bf`) jest starsza od gałęzi, więc widoki drugiego serwera z nowego kodu dostają od niego 400 (`procesy-zywe`) do czasu wydania na oba serwery naraz; lista usług po zatrzymaniu świeżo utworzonego pliku jednostki znika na ok. minutę (pamięć podręczna `list-unit-files`, 60 s).

## Następny krok
Stan 14.10.2026: na produkcji (`app/WERSJA`) jest `7f59f82`; `main` ma dalej scalenia: ustawienia startowe serwerów dla odwiedzin i pole „Tożsamość modelu” w formularzu miejsca, oraz naprawy i zaległości z `dokumentacja/zamkniecie-zaleglosci-2026-10.md`. Wszystkie
zmiany opisane niżej jako „niewydana” albo „do wydania” (asystent, terminal, paczki audytu zarządzania: ścieżki, historia napraw, usługi i dzienniki, procesy i dyski, kontenery i maszyny, bezpieczeństwo, witryny i odnośniki, opróżnianie kosza, alarmy i działania, układ danaco-services, panel Danaco Config
z Code CLI, naprawy z `docs/audyt/e1–e6-c2.md`) weszły do `main` i zostały wydane; określenia „niewydana” w datowanych wpisach opisują stan z dnia wpisu.
Katalog programu na każdym serwerze to `/<serwer>/danaco-services/danaco-diagnostic` (`app/`, `data/`, `index.html`, `README.md`); projekt (repozytorium,
drzewa robocze, wydania, staging) jest tylko na danaco-server w `/danaco-server/danaco-projects/danaco-diagnostic`. Zmiana nazw według
`docs/plan-zmiany-nazw.md`: pierwszy etap (nazwy w programie, pola ścieżek terytorium i listy wyboru skilli w panelu Danaco Config) jest w `main`
(gałąź `nazwy-code-cli-config` scalona, plik postępu `docs/zmiana-nazw-e1.md`). Gałąź `konta-danaco-nazwy` jest scalona w `main`. Do osobnej decyzji pozostają: niestabilne scenariusze
„konto poczty: wyłączenie” i „strony: … trwającą przerwę” oraz montowanie `/danaco-users` na danaco-server (decyzja właściciela: uruchomić albo usunąć wpis
z `/etc/fstab`); pomiar `/_o.js` nie jest dołączony na stronach witryn (repozytoria witryn). Operacje eksploratora oparte na ścieżkach zostały poprawione
(sekcje o wyścigach z dowiązaniami niżej).

10.10.2026, gałąź `funkcja-eksplorator-wyscigi` (do wydania): wyścig z dowiązaniami w operacjach eksploratora i kosza usunięty.
`eksplorator.otworz_katalog` rozwiązuje dowiązania z żądania raz, a katalog otwiera od korzenia `openat` z `O_NOFOLLOW` (dowiązanie
podstawione w międzyczasie: odmowa `plik-zmieniony`; tryb `rozwin_dowiazania=False`: każde dowiązanie to odmowa `dowiazanie`).
Zapis i wysyłanie biorą wersję, prawa wzoru i rozpoznanie pliku krytycznego z otwartego katalogu; zmiana nazwy przez `renameat2`
z `RENAME_NOREPLACE`; usuwanie (`usun_wpis`) daje nakładce rm ścieżkę tylko wtedy, gdy członów nie zmieni nikt poza rootem, a inaczej
przenosi do kosza pusty katalog-próbkę i wpis idzie przez deskryptory tam, gdzie nakładka położyła próbkę; trwałe usuwanie i usuwanie
z kosza to `rm` w otwartym katalogu z samą nazwą (`usun_trwale`); przywracanie otwiera katalog wpisu w koszu i katalog docelowy raz
(brakujące katalogi przez `mkdirat`, i tylko na dysku kosza, z którego pochodzi wpis — inaczej odmowa `inny-dysk`, bo brak katalogu
zwykle znaczy odmontowany dysk albo widok, jak 10.10 na danaco-server). Testy: `app/testy/test_wyscigi_dowiazan.py`.

10.10.2026, gałąź `poprawka-wyscigi-nowe-operacje` (do wydania): ten sam mechanizm w operacjach paczek procesów i dysków, bezpieczeństwa oraz opróżniania kosza. Opróżnianie kosza
usuwa wpisy jednego katalogu kosza jednym `rm` w tym katalogu otwartym i sprawdzonym raz (`kosz_wpisy._otworz_katalog_wpisu`,
`eksplorator.usun_trwale` z listą nazw); „Usuń do kosza” z pomiaru i katalog domowy usuwanego konta sprawdzane i przenoszone
(`eksplorator.usun_wpis`) w jednym otwartym katalogu nadrzędnym (katalog domowy otwierany bez dowiązań), z regułami kosza razem
z koszami (`kosz_wpisy.zasady_serwera`); katalog `.ssh` konta otwierany przez `eksplorator.otworz_katalog` bez rozwijania dowiązań
(wcześniej `O_NOFOLLOW` tylko na ostatnim członie ścieżki domu). Testy wyścigów w `app/testy/test_wyscigi_dowiazan.py`.

Etap 5, punkt (2) z projektu wyżej (przywracanie plików z punktu kopii) zbudowany 09.10.2026 w gałęzi `funkcja-przywracanie-kopii` (sekcja
„Przywracanie z kopii” wyżej); montowanie sprawdzone na prawdziwym punkcie 09.10 po dostarczeniu libfuse 3.16.2; do wydania. Kopie VPS i usługi na danaco-data są poza zakresem tej pracy (decyzja właściciela).

- 07.10.2026, funkcja 9 (gałąź `funkcja-strony`): sprawdzanie stron i usług firmy z zewnątrz. Opis w README (sekcja „Strony i usługi
  firmy”). Pułapki: Stalwart odrzuca nazwę EHLO bez kropki (ustawienie `strony.nazwa_ehlo`) i dławi więcej niż 5 połączeń na sekundę
  z jednego adresu (stąd odstęp `odstep_poczty_s`); biblioteka http.client zamyka połączenie przy odpowiedzi bez treści, więc
  certyfikat czytamy przed odpowiedzią; heredoc Caddy może mieć argumenty po znaczniku (`HTML 401`). Nowe pole ustawień `strony`
  dopisuje instalator z plików startowych; nowy katalog `dane/` tworzy instalator.
- 07.10.2026, funkcja 9, poprawka wydajności po weryfikacji: (1) wykres i przerwy poza `/api/stan` — sekcja `strony` niesie tylko
  zwięzły stan, a szereg i przerwy dają `GET /api/strony/szczegoly?cel=` (sesja jak przy stanie; drugi serwer dopytywany tylko
  na żądanie przez `/api/strony/szczegoly/lokalne`), strona pobiera je przy wejściu w widok celu; (2) historia zapisywana co 10 min
  i od razu po zmianie stanu celu oraz przy zatrzymaniu usługi (wcześniej co cykl, ok. 1,4 GB na dobę); (3) własne cele sprawdzane
  lokalnie tylko wtedy, gdy drugi serwer nie ma ich świeżych wyników z zewnątrz. Pułapka: gdy drugi serwer przestaje odpowiadać,
  sprawdzanie lokalne rusza po utracie świeżości (3 cykle), a alarm po `potwierdzenia` kolejnych cyklach — alarm o własnej stronie
  przy awarii drugiego serwera przychodzi więc kilka minut później niż wcześniej.
- 07.10.2026, funkcja 1 (gałąź `funkcja-dostep`): obszar „Dostęp”. Rozpoznanie: tunel do komputera to WireGuard `danaco-vrack` (systemd-networkd,
  komputer 10.77.0.10 sam inicjuje połączenie; stary tunel zwrotny 2222 wyłączony), więc serwer sprawdza uzgodnienia i port SSH komputera,
  a restart to `networkctl reload` (bez restartu networkd). Jednostka SSH to `ssh.socket` (ssh.service wyłączona). Na danaco-nexus brak połączeń
  roota po SFTP od 01.10 23:46 UTC (dysk K), na danaco-server są dzisiejsze. W pliku kluczy admina są dwa wiersze klucza `x5E6…` (jeden z `from=`,
  drugi bez) i klucz „eadmin” bez ograniczeń — wejdą do wzorca, jeśli właściciel go zapamięta; podgląd je pokazuje. Skrótu
  `DANACO-PRZYWROC-DYSKI.bat` nie znaleziono na komputerze (pulpit, dokumenty, .ssh, menu Start), więc strona nie podaje takiej wskazówki.
- 07.10.2026, funkcja 1, poprawki po weryfikacji: usługa działa jako root, więc pliki kont (katalog domowy, `.ssh`, `authorized_keys`) są otwierane
  bez podążania za dowiązaniami (`O_NOFOLLOW`, `O_DIRECTORY`, operacje względem deskryptora katalogu), a dowiązanie kończy się odmową; usunięcie
  obcego klucza ma własne słowo „usuń klucz”, odmawia też dla klucza z ostatniego logowania roota i gdy nie zostałby żaden klucz ze wzorca;
  po `ip link del` drugie przeładowanie sieci jest ponawiane raz, a dalszy błąd mówi wprost, że interfejs został usunięty; cofnięcie zmian sshd
  przywraca właściciela i prawa plików i ponownie sprawdza `sshd -t`; wzorzec odrzuca znaki sterujące w wierszach kluczy.
  Ponowne uruchomienie dysków sieciowych komputera (dysk K i pozostałe) celowo nie powstało, jest tylko diagnoza (ostatnie połączenie roota po SFTP
  z dziennika sshd): dyski montuje sam komputer właściciela, a serwer widzi tylko ślad w dzienniku; naprawa wymagałaby zdalnego wykonania poleceń
  na komputerze przez SSH w tunelu, a skrótu przywracającego dyski na komputerze nie znaleziono, więc nie ma sprawdzonego polecenia do wykonania.

- 07.10.2026 ok. 22:20 UTC, sesja `3010488f` (przegląd i plan zatwierdzony przez właściciela): `main` przesunięty do `ff172de`
  (produkcja); migracja ścieżek po przeprowadzce w `main` (`969e0b8`): instalator ustala katalog usługi pod katalogiem
  głównym każdego serwera — wydanie `ff172de` zainstalowało usługę na danaco-server w `/danaco-nexus/danaco-services/...`
  na dysku systemowym, bo wdrożenie zdalne przekazywało katalog z danaco-nexus; następne wydanie przeniesie ją do
  `/danaco-server/danaco-services/danaco-diagnostic` (ustawienia różnią się tylko polem `wyjscie`), potem stary katalog do kosza.
  Eksplorator chroni katalogi w katalogu głównym serwera i katalogi usług (wcześniej `/danaco-nexus/danaco-services` dało się
  usunąć). Niezatwierdzone podmiany ścieżek z sesji przeprowadzki (błędne dla danaco-server) odłożone do katalogu sesji.
  Windows Hello: dziennik po wydaniu `ff172de` pokazał flagi `0x19` (obecność, klucz synchronizowany, bez potwierdzenia
  tożsamości) — klucz z menedżera haseł; poprawka na gałęzi `funkcja-logowanie-twarz`.
  Kopie Veeam i przywracanie z kopii (etap 5) — decyzja właściciela: od 08.10.

- 08.10.2026 ok. 01:40 UTC, sesja `3010488f`: wydanie `7fd6668` (odwiedziny, Search Console, logowanie twarzą) na obu serwerach,
  przedsionek 42/42. Wydanie z `--bez-przegladarki`, bo testy przeglądarkowe przy równoległych testach kilku agentów przekraczały
  czas (`HeadersTimeoutError` atrapy API); ten sam commit przeszedł je osobno. Poprawione testy zależne od otoczenia: kosz w
  przeglądarce liczy „dziś/wczoraj” w czasie polskim, przedsionek przyjmuje `/danaco-users` jako tę samą ścieżkę co
  `/danaco-server/danaco-users`. Archiwum dzienników danaco-nexus.pl z 19–28.09 przeniesione z danaco-server na nexus
  (`*.access-z-serwera-przed-2026-09-29.log.gz`) i wczytane. Token Cloudflare Email Routing dla funkcji D wystawiony
  (`/etc/danaco/danaco-diagnostic/cloudflare-poczta.token`).

- 08.10.2026 rano UTC, sesja `3010488f`: wydania na obu serwerach (każde przez przedsionek 42/42, z `--bez-przegladarki`;
  testy przeglądarkowe przechodziły osobno): `ea1e27e` funkcja 9 (strony i usługi), `eb02cc4` D (poczta: Stalwart przez
  JMAP na danaco-server, przekazywanie Cloudflare z tokenem `/etc/danaco/danaco-diagnostic/cloudflare-poczta.token`;
  parametry wszystkich operacji `pliki`/`poczta` tylko przez standardowe wejście, bez argumentów polecenia),
  `3502961` C (edytor CodeMirror, walidacja plików krytycznych przed zapisem), `a1eeeb5` E (uprawnienia i ACL po dwóch
  weryfikacjach Opus: twarde dowiązania, `mnt_id`, lista dozwolona w katalogach kont, token podglądu, plik cofania).
  Przedsionek: kopia na drugim serwerze ma własną bazę odwiedzin. O 23:52 UTC timer `danaco-przeprowadzka-koniec`
  odłączył stare ścieżki — odnośniki git naprawione `git worktree repair`.
  Veeam: kopie 06.10 i 07.10 nieudane („Snapshot overflow” — porcje magazynu migawki 1 GiB; server 07.10 —
  „connection quota exceeded” tenanta przy jednoczesnym starcie); na obu serwerach `[blksnap] diffStorageMinimum = 20971520`
  w `/etc/veeam/veeam.ini`, moduł przeładowany. Do zrobienia w portalu OVH: rozsunąć harmonogramy, włączyć ponowienia.
  W toku: poprawki odwiedzin (druga runda), G (ponowna weryfikacja), F (poprawki po weryfikacji), pomiar B (czeka na `/haslo`).
- 07.10.2026, funkcja A, poprawki po weryfikacji statystyk (gałąź `funkcja-odwiedziny-poprawki`): centra danych rozpoznawane po numerach
  ASN z bazy DB-IP Lite ASN (`sieci_centrow_danych.py`, lista uzupełniona o sieci widoczne w prawdziwych danych) zamiast wzorca nazwy firmy;
  jedna funkcja `odwiedziny_klasyfikacja.ustal_robota` rozstrzyga rodzaj ruchu: ruch wewnętrzny (zakresy niepubliczne, ustawienie
  `odwiedziny.adresy_wewnetrzne` z adresami serwerów Danaco, adresy udanych logowań właściciela, opcja `pomijaj_adresy_logowania`), skaner, robot z
  nagłówka (sam `Mozilla/5.0` to robot), centrum danych, prawdopodobny automat (jedna odsłona bez plików CSS i JS). Zapisane wizyty są raz
  przeklasyfikowane po zmianie reguł lub ustawień. Kampanie `gclid`/`gbraid`/`wbraid` (Google Ads), `fbclid`, `msclkid` i odsyłacz aplikacji Google z
  Androida; maskowanie tokenów w ścieżkach (ciąg szesnastkowy po przedrostku, długi base64url) w zbieraczu i w `o.js`; `/` i `/index.html` scalone;
  zestawienia stron i błędów sortowane po odsłonach; `incremental_vacuum` dokończone; skracanie WAL ponawiane do skutku bez czekania na czytnika;
  pamięć agentów czyszczona po retencji; czas na stronie z żądań `/_o`. Zakładka: „Teraz na stronach”, zestawienie witryn, zmiana względem
  poprzedniego okresu i jego przebieg na wykresie, eksport CSV listy wizyt i zestawień, informacja „brak dziennika dla tej witryny”. Decyzje agenta:
  „prawdopodobny automat” wynika z samej liczby odsłon i plików (gość z pełną pamięcią podręczną przeglądarki bez żadnego zapytania o pliki też tak
  wypadnie, o ile witryna nie ładuje `/_o.js`); „brak dziennika” oznacza, że witryna nie pojawiła się nigdy w dziennikach Caddy; agregaty dni starszych niż
  90 dni nie są zmieniane, bo nie mają już adresów IP. Przy okazji naprawiono wykres odwiedzin: po odświeżeniu widoku dymek przestawał działać, bo
  funkcje wykresu trzymały odwołanie do nieobecnego w dokumencie elementu.
- 08.10.2026, funkcja A, druga runda poprawek po weryfikacji (gałąź `funkcja-odwiedziny-poprawki`): pomiar `/_o` czytany przez `re.fullmatch` na cyfrach
  ASCII (wejście `c=%C2%B2` zatrzymywało zbieranie na zawsze), wyjątek przy jednym wpisie pomija wpis i nie wycofuje porcji; pomiar
  przyjmowany tylko wiarygodny wobec wizyty, a `e=w&c=0` nie jest dowodem przeglądarki. Dowodem przeglądarki są też obraz, font, manifest,
  304 i nagłówki `Sec-Fetch`; automat to wizyta z najwyżej trzema odsłonami bez dowodu; skaner po ścieżce także przy 200. Maskowanie
  tokenów Nextcloud, ciągów mieszanych od 12 znaków i JWT z prefiksem `eyJ`. Adresy pełnych logowań w `adresy-wlasciciela.json` przekazywane drugiemu
  serwerowi, import historii dzienników akcji, okno ±1 dzień dla sieci komórkowych, adresy IPv4 danaco-system, danaco-web i danaco-data z
  `~/.ssh/config` (ich IPv6 nie udało się odczytać: SSH do danaco-web przekroczył czas). Pierwsze uruchomienie nowej wersji zbiera bazę od zera.
  Indeks `wizyty(koniec)`, zestawienie witryn jednym zapytaniem, karta „Najważniejsze w tym okresie”, wyliczenie, kogo liczymy jako ludzi,
  zwijane filtry na telefonie, zestawienie „Ruch do sprawdzenia”. Brak obsługi `/_o` w Caddy zapisany w README pomiaru.
- 08.10.2026, funkcja A, trzecia runda poprawek (gałąź `funkcja-odwiedziny-poprawki`): parametry zapytania do drugiego serwera idą pierwszym
  wierszem standardowego wejścia (`odwiedziny <zestawienie> -`), nie argumentem polecenia, bo argumenty trafiają do dziennika sudo i na listę
  procesów (adresy właściciela, filtry `ip` i `q`). Adresy właściciela mają listę czasów logowań (do 30 na adres), okno ±1 dzień dla sieci
  komórkowych liczone wokół każdego z nich, a adres z logowaniami w odstępie 3 dni jest stały (Orange ma też łącza stacjonarne). Aplikacja
  właściciela (`NexusDesktop/`, `Claude/`, `/api/auth/me` na `danaco-nexus.pl`) to ruch własny. Do sieci centrów danych dopisano GTT, Level 3,
  Solid Systems, aurologic, Quintex, Internet Archive, AviationAI, Charles River, Miteflux oraz centra danych i łącza zagraniczne China Unicom i
  China Telecom (numery ASN sprawdzone w bazie DB-IP Lite ASN; całych krajowych sieci Chinanet i China169 nie dopisano). Adres z więcej niż 6
  przeglądarkami w godzinę oraz wizyta z 150 odsłonami (albo 40 w tempie ponad 10 na minutę) to automat. Pomiar `/_o` dla wizyty jednej strony
  może wyprzedzić jej żądanie najwyżej o 5 minut. Wpisy dziennika z czasem nieskończonym, z przyszłości (ponad godzinę) i sprzed 2000 roku są
  pomijane. Wersja zbierania 3: baza zbierana od zera przy pierwszym uruchomieniu.
- 08.10.2026 ok. 01:01 UTC, sesja `3c30ede6` (e-kancelaria): wydanie `e042a68` (gałąź `funkcja-alarmy-zewnetrzne`) na obu
  serwerach przez przedsionek (42/42, `--bez-przegladarki`): kontrole aplikacji z `dane/kontrole/*.json` (alarmy obszaru
  `kontrola`), push od razu dla alarmów stron i kontroli, powiadomienie „wraca do normy”. Żywe `ustawienia.json` obu serwerów
  uzupełnione jak pliki startowe (`strony.co_ile_s` 60, zakresy Cloudflare w `dopuszczone_sieci_dns`, na danaco-server cele
  e-kancelaria.app w `strony.dodatkowe`), usługa uruchomiona ponownie. Próba na żywo 01:03–01:08 UTC (plik
  `proba-e-kancelaria.json`, cel 127.0.0.1:3999): alarm krytyczny 01:03:15, e-mail i push 01:04:10, „wraca do normy”
  po 3 min, plik próby usunięty. Kopia ustawień w danaco-server-config (`diagnostic/*/diagnostic-config`) jest nieaktualna
  od wcześniejszych wydań — nie wdrażać jej `danaco-config-wdroz` bez uzgodnienia.

- 08.10.2026, sesja `3010488f` (funkcja H, gałąź `funkcja-asystent`, niewydana): asystent AI w diagnostyce. Claude Code na koncie
  `danaco-nexus` (bez sudo i SSH) w jednostce `danaco-diagnostic-asystent` (`systemd-run`: bez nowych uprawnień, system plików tylko do odczytu,
  ukryte dane produkcyjne Nexusa wraz z katalogiem tokenów), tylko `Read`, `Grep`, `Glob` i lista poleceń odczytu; tokeny kont Claude (te same
  pliki, co w Nexusie: `danaco-nexus-1.0/environments/production/nexus/data/claude-profil/oauth-tokeny/konto-*`) czyta tylko usługa i przekazuje potokiem; treść rozmów idzie
  standardowym wejściem. Przełączanie kont po limicie jak w Nexusie (odpoczynek do odnowienia limitu), wskaźnik zużycia z `rate_limit_event`.
  Strumień jako `text/event-stream` (sprawdzone przez prawdziwy Caddy bez buforowania). Propozycje napraw: blok ```akcja, walidowany tymi samymi
  walidatorami co żądania strony, lista jawna (bez kont, zapory, kluczy SSH i wzorca dostępu), przycisk otwiera zwykłe okno potwierdzenia.
  Mowa: faster-whisper `whisper-large-v3-turbo` (jak w Nexusie) i Piper `gosia`, zapas: `speechSynthesis`. Hook obowiązku opisu programów
  z konfiguracji zarządzanej blokował `Bash` asystenta (wymaga narzędzia MCP) — proces ma `DANACO_CATALOG=/nieistnieje` (udokumentowany
  przełącznik hooka); do decyzji właściciela, czy tak zostaje. Caddy (zmienione przez koordynatora, `danaco-server-config` 1095292): `Permissions-Policy` z `microphone=(self)`, trasa rozpoznawania 8 MB, pozostałe 64 KB; `ustawienia-danaco-nexus.json` włącza asystenta (instalator dopisuje pole do żywych ustawień). Limit rozmiaru strony
  w teście podniesiony do 1,4 MB (asystent dodaje ok. 59 KB).
  Weryfikacja na gałęzi: 1682 testy jednostkowe (w tym 76 asystenta i trasy API z atrapą procesu), ruff bez uwag, próba na żywo przez prawdziwy
  Claude Code (pytanie z odczytem `free`, kroki, propozycja `zwolnij-pamiec-podreczna` po walidacji; także pod piaskownicą jednostki
  produkcyjnej), Piper 0,9 s i rozpoznanie `faster-whisper` ze zdaniem odczytanym poprawnie (3,5 s). Scenariusze przeglądarkowe asystenta
  (`app/testy/przegladarka/asystent.cjs`, `test_asystent_przegladarka.py`) napisane, ale nieuruchomione: pora w oknie kopii Veeam — do
  wykonania przy weryfikacji przed wydaniem (`DANACO_TESTY_PRZEGLADARKA=1`).
  Weryfikacja przeglądarkowa 08.10.2026 (po scaleniu main, 980a05a): scenariusze ujawniły usterki strony — małe pole poza ekranem
  (leży w znaczku przesuniętym przez `transform`, więc współrzędne liczy się od znaczka), panel z tekstem „[object HTMLDivElement]”
  (`replaceChildren` z tablicą), zaznaczenie kasowane wpisaniem pytania (zapamiętane ostatnie zaznaczenie spoza asystenta, czyszczone
  przy zmianie widoku), `form` z rolą `dialog` (teraz `div` z formularzem w środku), dymek zasłaniający przyciski okienka i łapiący
  kliknięcia (dymek bez zdarzeń wskaźnika, bez dymka przy `aria-expanded="true"`), nagłówek szerszy niż 400 px (także na main:
  logo zwęża się do 72 px). Test asystenta: wszystkie sprawdzenia przechodzą. Test strony: niestabilny scenariusz szkicu edytora
  (`scenariuszEdytoraPoprawek`, pamięć karty znika przy przeładowaniu strony `file://` bez wywołania `removeItem`) pada też na main
  — do osobnej naprawy.
- 08.10.2026, sesja `3c1783df`: scenariusz szkicu edytora naprawiony. Przyczyna: Chromium nie zachowuje pewnie `sessionStorage` stron
  `file://` przy przeładowaniu (wpis zapisany w bieżącym dokumencie znika bez `removeItem`, także po 1,5 s czekania; wpis sesji testu
  przetrwa tylko dlatego, że skrypt startowy testu wstawia go w każdym dokumencie). Strona działa poprawnie. Scenariusz przeładowuje kartę
  przez `przeladujZPamieciaKarty`: pamięć karty przechodzi przez `window.name` i wraca raz, na starcie nowego dokumentu. Trzy przebiegi
  z rzędu bez błędu.
- 09.10.2026, sesja `3c1783df`: wydanie `0fdbe6f` (przedsionek 42/42) z gałęziami `funkcja-odwiedziny-dokladnosc`, `funkcja-naglowek`,
  `funkcja-wlasciwosci`, `funkcja-terminal`, `funkcja-asystent-glos` (każda po niezależnej weryfikacji Opus, od jednej do trzech rund).
  Pierwsze dwie próby wydania przerwały: niestabilny test kosza (liczył wiersze przed odświeżeniem listy), w przedsionku przywracanie z
  kosza na danaco-server (nieaktywne montowanie `/danaco-users` — przywracanie zamienia teraz ścieżkę widoku na ścieżkę na dysku), test
  kolorów wymuszonych asystenta (`waitForFunction` z tekstem blokowany przez CSP, błąd był połykany) i dane próbne E2E odwiedzin (bez
  pobrania zasobów strony wizyty są teraz „niepewne”). Przy scalaniu nagłówka koordynator zgubił rejestrację `scenariuszNaglowka`
  (wstawienie po ostatnim elemencie listy bez przecinka) — przywrócona. Limit rozmiaru strony w teście: 1,5 MB.
- 08.10.2026, sesja `3c1783df` (funkcja terminal, gałąź `funkcja-terminal`, niewydana): terminal w przeglądarce dla każdego serwera z samouczkiem poleceń.
  Decyzje właściciela z 08.10: odwrócenie decyzji z 06.10 („bez terminala w przeglądarce”); otwarcie terminala bez dodatkowego zabezpieczenia (wejście do programu
  jest już zabezpieczone; wystarczy ważna sesja logowania, jej koniec zamyka terminale); konto `admin`, lokalnie na danaco-nexus, na pozostałych serwerach przez SSH
  (`ssh -tt`), serwery wyłączone bez terminala; samouczek (krótkie etykiety i polecenia, kliknięcie wstawia bez Entera, polecenia serwera ze stanu); wpis w dzienniku
  o otwarciu i zamknięciu bez treści sesji. Moje decyzje: (1) transport SSE + POST zamiast WebSocket (serwer `http.server` nie zna WebSocket, wzorzec jak asystent,
  Caddy bez zmian); wejście z numerem bajtu (powtórzenie nie dubluje znaków), wyjście wznawiane od bajtu z buforem 256 KiB; (2) lokalnie `systemd-run --pty` z
  `User=admin` i `bash -l`, bo `runuser -l` przenosił procesy do `session-N.scope` poza jednostkę (sprawdzone: `sleep` w tle przeżywał zamknięcie), a bez PAM `$TMPDIR` i PATH
  daje `profile.d`; zamknięcie to SIGHUP/SIGKILL grupie i sesji oraz `systemctl stop` jednostki; nazwy jednostek niosą port usługi, żeby usługa próbna nie zatrzymała terminali produkcyjnych;
  (3) limity: 3 na sesję, 6 ogółem, 60 min bez wpisywania, 120 s bez połączenia strony, 12 h; (4) xterm.js 6.0.0 + addon-fit 0.11.0 + addon-unicode11 0.9.0 (22.12.2025), zbudowany esbuildem do
  `szablon/terminal/terminal.js`; polityka treści blokuje elementy `style` i `setAttribute("style")`, więc budowa zamienia je na arkusze konstruowane w cieniu DOM i `style.cssText`
  (z kontrolą liczby zamian); (5) opis sesji logowania niesie teraz nazwę klucza dostępu albo „Kod z e-maila” (dotąd był pusty), bo dziennik terminala ma pokazać urządzenie; (6) stan kosza
  niesie `sciezka`, bo samouczek pokazuje polecenia kosza właściwe dla serwera; (7) terminal przetrwa przejście do innego widoku i odświeżenie strony (identyfikator w pamięci karty).
  Scalenie `main` (nowy nagłówek z panelem stron, e0aaf50): pozycja „Terminal” w panelu stron stoi w temacie Serwery, w kolumnie wyboru serwera (osobna grupa „Narzędzia” wydłużała panel o tyle, że kursor na y=880 px nadal był nad nim i `scenariuszNaglowka` nie mógł go zamknąć; scenariusz kosza padał wtórnie po przerwanym scenariuszu nagłówka) (terminal należy do wybranego serwera, więc leży obok jego obszarów, a nie w ogólnych Narzędziach z Pomocą i Profilem); trasa terminala należy do tematu Serwery. Ctrl+C przy zapchanym PTY: strona porzuca resztę wklejenia, usługa wysyła SIGINT do grupy pierwszoplanowej terminala powłoki (tylko ten serwer; przez SSH znak idzie zwykłą kolejką); filtr odpowiedzi xterm.js obejmuje zdarzenia fokusu.
  Limit rozmiaru strony w teście podniesiony do 1,45 MB (po scaleniu z nagłówkiem i asystentem strona z terminalem ma 1,41 MB; pakiet xterm.js jest poza stroną).
  Poprawki po weryfikacji niezależnej (08.10): nieblokujący zapis do PTY z zapisem częściowym i limitem oczekiwania; synchronizacja wejścia i wstrzymanie danych xterm.js na czas powtórki (`start.do`); bezczynność liczona także od wyjścia programu (decyzja koordynatora); samouczek bez `wg` (tunele ze stanu sieci), sprawdzenie Caddy z jednostki serwera (sprawdzone na obu serwerach); opis sesji po resecie hasła.
  Weryfikacja: testy jednostkowe (w tym 51 terminala), `ruff check app` czysty, scenariusze przeglądarkowe terminala (axe-core bez uwag, 400 i 1366 px, brak naruszeń polityki treści), próba na żywo
  usługi próbnej z tego drzewa (lokalnie i na danaco-server: `sudo -n true`, polskie znaki, `htop`, `less`, Ctrl+C, wylogowanie, bez osieroconych procesów i jednostek).

- 08.10.2026, funkcja A, dokładność statystyk według niezależnego audytu (gałąź `funkcja-odwiedziny-dokladnosc`, agent Sonnet 5.5, niewydana): liczba ludzi
  zawyżona o zagraniczne wejścia bezpośrednie bez polskiego języka i wizyty z samym nagłówkiem nawigacji. Dowód przeglądarki rozdzielony na mocny (plik CSS, JS,
  obraz, font, 304 na taki plik, pomiar `/_o`) i słaby (sam nagłówek nawigacji, 304 na dokument); nowa klasa **wizyt niepewnych** (`ludzie = 2` w agregatach,
  rodzaj `niepewny`, kafel „Niepewni” obok odwiedzin, filtr „Niepewni”, zestawienie „Wizyty niepewne”): zagraniczne wejście bezpośrednie (kraj inny niż Polska,
  bez odsyłacza i kampanii, pierwszy język inny niż polski, bez pomiaru i powrotu), słaby dowód bez mocnego i ponad trzy odsłony bez dowodu. Ludzie to tylko
  mocny dowód. „Możliwy człowiek przez VPN” zmienił nazwę na „Automat z chmury z przeglądarką” (zasada niewliczania bez zmian). Wizyty robotów bez odsłony nie są
  wizytami, tylko próbami („Próby błędnych adresów”, filtr „Próby”). Odsłonami nie są pliki techniczne zwracane jako HTML (`/robots.txt`, `/favicon.ico`,
  `/sitemap.xml`, `/.env`, `/.git/config`…) ani żądania `fetch`/XHR (`Sec-Fetch-Dest` inny niż dokument i ramka, `Accept: application/json`); prośba o ukryty plik z
  odpowiedzią zastępczą 200 to błąd. Zmiana `WERSJA_ZBIERANIA` (4) nie kasuje już agregatów: dzień witryny jest czyszczony i przeliczany dopiero po pierwszym wpisie
  tego dnia w dzienniku, dni bez dziennika zostają (tabela `przebudowane_dni`). Źródło „Google Ads” i „google” z tej samej kampanii to jedna pozycja, a `utm_campaign`
  jest osobnym zestawieniem „Kampanie”. Adres z udanego `/api/auth/me` i z `NexusDesktop/` nie trafia do adresów właściciela (rodzaj „zalogowany użytkownik aplikacji”);
  właściciela wskazują tylko logowania do diagnostyki. Hierarchia domen: grupy `witryny`, `aliasy`, `uslugi`, `testowe`, `techniczne`, `zaparkowane` z reguł i list
  `odwiedziny.{witryny,aliasy,uslugi,techniczne,zaparkowane}`, domena nadrzędna każdego hosta, liczby zbiorcze domyślnie tylko z witryn z aliasami, tabela z usługami
  zwijanymi pod domeną, zwinięte sekcje i lista hostów bez dziennika; `zmiany_zrodla` (Cloudflare przed e-kancelaria.app od 07.10) jako uwaga przy porównaniu okresów.
  Przebudowa na kopiach prawdziwych baz i dzienników (08.10): ludzie e-kancelaria.app 436 → 349 (szacunek audytu 340–350), danaco-lex.pl 9 → 0,
  www.danaco-group.pl 5 → 1, danaco-nexus.pl 20 → 4, nexus.mail.pl 8 → 0; migracja istniejącej bazy i zbieranie od zera dają te same agregaty. Poza repozytorium zostaje
  Poprawki po weryfikacji: dzień z dziennikiem zaczynającym się w środku doby nie jest przebudowywany (utrata danych po rotacji), dowód pośredni z kliknięcia reklamy za Cloudflare,
  pola hierarchii tylko w kodzie (starsza wersja odrzuca nieznane pola) i przycinanie ustawień w narzędziu wydań także w obiektach zagnieżdżonych, domena nadrzędna bez aliasów,
  walidacja aliasów i zmian źródła z pełną ścieżką pola, osobna klasa zalogowanych w aplikacji, maskowanie nazw kampanii. Poza repozytorium zostaje dołączenie `/_o.js` do stron witryn (pomiar czasu nie działa, bo strony go nie ładują) i `format json` w Caddy dla `test.danaco-lex.pl`.
- 08.10.2026, funkcja A, druga poprawka po weryfikacji: ciąg dalszy starej wizyty po północy jest pomijany aż do jej końca z przerwą (nie tylko przez pierwsze 30 minut doby),
  a kompletność dnia dziennika mierzy odsetek par adres + nagłówek z bazy, które mają wpis w dzienniku (próg 95%), zamiast liczby żądań wg reguł odsłon; łańcuch aliasów a → b → c
  jest doliczany do celu ostatecznego. Kopie obu serwerów: przy pełnych dziennikach pomijane są tylko pierwsze dni hostów w dzienniku, przy skróconych także dni niepełne.

- 08.10.2026, funkcja „Nagłówek” (gałąź `funkcja-naglowek`, start z `main` `fdab0a9`, agent Sonnet 5.5): górny pasek ma tylko tematy główne
  (Pulpit, Serwery, Pliki, Witryny i ruch, Poczta, Bezpieczeństwo, Narzędzia), a najechanie na cały nagłówek wysuwa pod nim panel na całą
  szerokość okna ze wszystkimi stronami w kolumnach tematów (opis jednym zdaniem przy każdej pozycji). Zastępuje menu `#menu`; usunięte
  przewijanie paska kółkiem i przeciąganiem. Zmienione funkcje `index.html`: `pozycjeNawigacji`, `rysujNawigacje`, `przesunNawigacje`,
  `rysujMenu`, `otworzMenu`, `zamknijMenu` zastąpione przez `modelNawigacji`, `rysujNawigacje`, `rysujPanel`, `otworzPanel`, `zamknijPanel`,
  `przygotujPanelNawigacji` (blok „Nawigacja główna, panel ze wszystkimi stronami”), dalej `przygotujPrzyciskiGorne`, `poZmianieAdresu`
  i dwa nasłuchy w `uruchom`.
  Decyzje: temat w pasku jest skrótem (Serwery → przegląd wybranego serwera, Pliki → eksplorator, Bezpieczeństwo → dostęp, Witryny i ruch →
  Strony, Narzędzia → pomoc); serwer, którego obszary pokazuje panel, to wybrany w panelu, inaczej serwer trasy, inaczej pierwszy, a wybór
  jest zapominany przy zmianie trasy. Kopie zapasowe są w panelu dwa razy (Pliki i Utrzymanie, tak jak chciał właściciel), a temat bieżącej
  strony kopii to Pliki. Hover otwiera dopiero po ruchu kursora po wejściu na nagłówek, bo przeglądarka zgłasza wejście także bez ruchu (po
  wczytaniu strony pod kursorem w (0, 0) panel zakrywałby treść i testy Playwright czekałyby na klikalność bez końca). Panel otwarty
  przyciskiem, klawiaturą albo dotykiem nie zamyka się po zjechaniu kursorem; panel otwarty najechaniem zostaje, dopóki fokus jest w nim.
  Enter na temacie w pasku przechodzi do jego skrótu (zwykły link), a strzałka w dół otwiera panel w kolumnie tematu; przycisk panelu jest
  widoczny zawsze. Na ekranie bez najeżdżania (`hover: none`) dotknięcie tematu w pasku otwiera i zamyka panel, a skrót daje nagłówek kolumny.
  Telefon (do 767 px): panel jest listą na cały ekran, tematy z podstronami to zwijane grupy (domyślnie bieżący, na pulpicie Serwery),
  Pulpit i Poczta zwykłe pozycje. Progi nagłówka liczą się od jego szerokości (`container: gora / inline-size`), nie od okna, bo otwarty panel
  asystenta (`padding-right`) zawęża stronę: pełny pasek od 1280 px, wariant kompaktowy 1024–1279 px (bez wersalików, „Witryny”, stan połączenia
  jako sam znaczek), poniżej 1024 px tylko przycisk panelu. Żeby tematy się zmieściły, usunięto napis „Stan serwerów” obok logo, a opis
  „dane z …” przy stanie połączenia ukrywa się poniżej 1520 px.
  Pułapki: `backdrop-filter` nagłówka tworzy blok zawierający także dla `position: fixed`, więc panel jest `absolute` pod nagłówkiem;
  `innerText` elementów z `text-transform: uppercase` zwraca wersaliki i dołącza plakietkę, więc testy porównują po zmniejszeniu liter;
  `otworz` w scenariuszach odsuwa kursor na margines po każdym `goto` i `reload` (patrz wyżej). Testy: scenariusz `scenariuszNaglowka`
  (opóźnienia 150 i 250 ms mierzone w przeglądarce, klawiatura, aria, dotyk, 400 i 1366 px, motyw jasny i ciemny, ograniczony ruch, axe-core);
  zrzuty zapisuje zmienna `DANACO_ZRZUTY`.
- 08.10.2026, funkcja „Nagłówek”, poprawki po niezależnej weryfikacji: progi z container query (usterka z otwartym panelem asystenta: tematy
  wchodziły na przyciski), wariant kompaktowy od 1024 px, tematy i grupy panelu jako nagłówki (h2, h3) z nazwanymi sekcjami, opis pozycji
  przez `aria-describedby` (poza nazwą linku), panel otwierają tylko logo i pasek tematów (nie przyciski po prawej), reguły forced-colors,
  skrót Serwery wraca do serwera trasy po zamknięciu panelu, Ctrl i inne modyfikatory nie zamykają panelu, plakietka tematu Serwery liczy
  alarmy tak jak plakietki serwerów. Test układu nie przycina już prostokątów do ramki paska.
- 09.10.2026, funkcja H (gałąź `funkcja-asystent-glos`, start z `main` e0aaf50, niewydana): asystent w formie dwóch trybów z jednym przełącznikiem.
  Wymaganie właściciela: „asystent diagnostyczny Claude w formie bocznego okna dodatkowego, zamienianego na asystenta głosowego z pływającym
  oknem kontekstu”. Panel boczny zostaje (rozmowa tekstowa, historia); tryb głosowy chowa panel (nagłówek liczy miejsce od pełnej szerokości)
  i zostawia jedno pływające okno kontekstu, które po zwinięciu jest dotychczasowym znaczkiem (zamiast znaczka z osobnym małym polem pytania —
  pole pytania i `asystent-mini` usunięto). Okno: wskaźnik stanu rozmowy, mikrofon (kliknięcie = rozmowa ciągła, przytrzymanie = nagrywanie do
  puszczenia, czyli możliwości, które już istniały), „Zatrzymaj”, ostatnie pytanie i odpowiedź (z przyciskami propozycji napraw, tymi samymi oknami
  potwierdzenia), sekcja „Kontekst”. Przycisk w nagłówku otwiera ostatnio używany tryb (stan: `widok` = panel | okno | znaczek, `ostatni` = panel | okno,
  w `localStorage`, wraz z `rog` albo `x`, `y` i szerokością panelu); tryb głosowy bez rozpoznawania mowy na serwerze wraca do panelu.
  Decyzje własne: (1) „Kontekst” pokazuje wyłącznie pola obiektu `ekran` budowanego przez `zrzutEkranu()` (ta sama funkcja buduje podgląd i treść
  pytania): widok, adres, serwer z adresu, zaznaczenie (po zasłonięciu sekretów), otwarte okno, liczba znaków tekstu; „kluczowych liczb ze skrótu stanu”
  nie ma, bo skrót stanu serwera buduje po stronie usługi `asystent.skrot_stanu` z `stan.json` — strona go nie wysyła, więc pokazanie liczb z własnego
  stanu nie byłoby prawdą o wysyłanym kontekście (wiersz „Serwer” mówi, którego serwera skrót dołączy usługa). (2) Podgląd odświeża się z opóźnieniem
  300 ms po zmianie adresu, zaznaczenia, treści widoku (`MutationObserver`) i otwarcia okien (`open`), tylko gdy okno jest rozwinięte. (3) Warstwy:
  okno `z-index: 30` pod nagłówkiem (40, z panelem stron), położenie dodatkowo nie wchodzi pod dolną krawędź nagłówka; róg albo swobodne `x`, `y`
  (nigdy oba). (4) Na telefonie (do 640 px) rozwinięte okno to pasek u dołu bez przeciągania i przypinania, z przyciskiem „Pokaż szczegóły”; strona
  dostaje dolny zapas. (5) Ogłaszanie: jeden region `aria-live` na zmianę stanu, „Rozpoznaję” i „Myślę” to jedno „Przetwarzam…” (bez powtórzeń); bąbel
  stanu przy znaczku przestał być drugim regionem `role="status"`. (6) Przy okazji: znak asystenta był czarny (reguły CSS zależały od przodka, którego
  nie ma w symbolu wstawianym przez `use`), przycisk „Zatrzymaj” przerywa też trwające rozpoznawanie nagrania (wcześniej pytanie szło mimo zatrzymania),
  dymek znikającego przycisku nie zostaje na ekranie.
  Limit rozmiaru strony w teście podniesiony z 1,45 do 1,5 MB: po scaleniu z terminalem strona ma 1 461 396 B; tryb głosowy dodaje do szablonu netto
  ok. 17 KB (30 KB nowego kodu i stylów, 13 KB usuniętego znaczka z polem pytania), a main miał ok. 6 KB zapasu. Oszczędności w samym kodzie
  (komentarze, opisy) dałyby najwyżej kilka KB, więc nie wystarczają bez wycinania funkcji.
  Poprawki po weryfikacji (09.10): fokus klawiatury przestał być „zaznaczeniem” (`zrzutEkranu()` wysyła tylko tekst wybrany przez użytkownika;
  dotychczasowy wiersz z fokusem znikał i tak po kliknięciu mikrofonu, a podgląd go nie śledził), dymek stanu przy znaczku wybiera stronę z miejscem,
  powiadomienia ustępują rozwiniętemu oknu po prawej, „Zatrzymaj” działa także w słuchaniu, mikrofon ma opis zależny od fazy (w przetwarzaniu
  `aria-disabled`), osobna ikona „Trybu głosowego”, znaczek bez `aria-haspopup` i z `aria-expanded` zgodnym ze stanem.
  Testy: `asystent.cjs` przepisany (panel, tryby, kontekst równy wysłanemu, przeciąganie znaczka i okna, róg, klawiatura, telefon 400, 1366 i 1920 px,
  ogłaszanie stanu, ruch ograniczony i kolory wymuszone, axe-core), sprawdzenia nakładania w `scenariuszNaglowka`, który — jak się okazało — nie był
  w ogóle zarejestrowany na liście scenariuszy (od 5d8ba20); teraz jest i przechodzi. Obserwacja poza zakresem: `#dymek` (podpowiedzi) leży poza
  obszarami strony, więc axe zgłasza `region`, gdy podpowiedź jest widoczna (testy asystenta wykluczają ten element).
- 08.10.2026, funkcja „Nagłówek”, druga poprawka po weryfikacji: wcięcie i odstęp nagłówka liczone w `cqi` (od szerokości nagłówka, nie okna),
  bo przy oknie 1680–1715 px z asystentem pełny pasek nachodził na znacznik stanu; lista tematów nie kurczy się (`flex: none`); zapasowe
  progi okna w `@supports not (container-type: inline-size)`; tematy panelu to `div` z nagłówkami (bez dodatkowych landmarków); nazwy dostępne
  Chromium bierze z tekstu w HTML (zwykła wielkość liter), nie z `text-transform`, więc `aria-label` nie jest potrzebny; w wariancie
  kompaktowym logo leży w osi treści strony. Test: przemiatanie 1000–2000 px co 40 px bez asystenta i z panelem 320, 400 i 720 px,
  z najdłuższym napisem stanu i trzycyfrowymi plakietkami.
- 09.10.2026, funkcja H (gałąź `funkcja-asystent-pelny`, start z `main` 79286a6, niewydana): przebudowa asystenta po zgłoszeniu właściciela („zły moduł głosowy,
  czemu nie jak w Nexus 1.0 i głosy Google; asystent nie może nic ani naprawić, ani dokładnie zdiagnozować; dwa pływające znaczki, potrzebna jedna forma,
  lepsza jest dolna”). Decyzje właściciela: asystent ma być jak właściciel (uprawnienia nieograniczone), konto z ustawień (`asystent.uzytkownik`, dziś `admin`), model
  `claude-opus-5-5` z wysiłkiem `medium`, Code CLI według `danaco-code-cli-config`.
  Zbudowane: (1) praca na koncie z ustawień z pełnymi narzędziami, `bypassPermissions`, `sudo` i SSH, bez piaskownicy; własna konfiguracja zarządzana podłączana na
  `/etc/claude-code` tylko w jednostce asystenta (bez hooków i straży serwera), konfiguracja Claude Code w `dane/asystent`, MCP `danaco-programy`, instrukcja
  „diagnozuj samodzielnie, napraw, zgłoś, przed nieodwracalnym zaczekaj na potwierdzenie”, dziennik poleceń zmieniających w dzienniku akcji, kroki pracy w panelu
  i w głosie, limit 15 min. (2) Profil Code CLI z generatora (`app/asystent/konfiguracja-cli`: nakładka z uzasadnieniami, walidacja, lista kontrolna; `generuj.sh`
  odtwarza wynik bez różnic); przypięcie `claude-produkcja` (przedsionek `claude-przedsionek`), bez pobierania nowych wersji. (3) Mowa jak w Nexusie:
  Google Cloud (TTS Chirp 3 HD, STT) przez bibliotekę standardową z kluczem z pliku Nexusa, zapas lokalny (faster-whisper, Piper), wybór głosu, nazwy serwerów jako
  podpowiedzi rozpoznawania; strona: wykrywanie mowy i ciszy, przerwanie głosem (barge-in), zdania odczytywane z wyprzedzeniem dwóch, krótki komunikat kroku,
  wypełniacz „Odpowiem za moment.” raz na pytanie po 4,5 s, bez `speechSynthesis`. (4) Jedna forma na ekranie: ciemny pasek (uchwyt, „+”, pole, dyktowanie, rozmowa
  głosowa) zwijany do pigułki, na telefonie u dołu na całą szerokość; panel boczny i okno głosowe zostają jako widoki rozmowy; załączniki (obrazy i pliki
  tekstowe, `POST /api/asystent/plik`). (5) Testy: jednostkowe (2135 w całym programie) i przeglądarkowe (jedna forma, pasek, załączniki, dyktowanie, panel, tryby,
  kontekst, przeciąganie, telefon 400 px, 1366 i 1920 px, rozmowa głosowa z atrapą mikrofonu, axe-core).
  Usterki znalezione przez testy i naprawione: przeciąganie paska gubiło ruch po opuszczeniu go kursorem (nasłuch przeniesiony na dokument), menu „+” na telefonie
  otwierało się poniżej ekranu, lista głosów ładowała się dopiero po starcie rozmowy, okno głosowe nie przeliczało położenia po zmianie wysokości (teraz
  `ResizeObserver`), rozmowa przerwana w czasie czytania nie kończyła się jednym kliknięciem (kliknięcie przerywa czytanie, drugie kończy rozmowę).
  Próby na żywo (usługa próbna z kodem gałęzi, prawdziwy Claude Code, prawdziwy Google, Chromium z plikiem jako mikrofonem): pytanie głosowe „Ile wolnego miejsca jest
  na dysku głównym serwera danaco-nexus?” — koniec wypowiedzi do pierwszego dźwięku 5,7 s (0,7 s wykrycie ciszy, 1,0 s rozpoznanie, 3,6 s do pierwszego kroku Claude,
  0,4 s synteza), odpowiedź z liczbami odczytana zdanie po zdaniu; pytanie tekstowe z załącznikiem (dziennik) o usłudze próbnej z błędnym `ExecStart`: diagnoza,
  naprawa (`sed`, `daemon-reload`, `start`), sprawdzenie skutku i podsumowanie w 33 s, wpisy w dzienniku akcji; jednostka próbna i usługa próbna usunięte.
  Pomiary Google z tego serwera: lista głosów 0,13 s, synteza zdania 0,4–1,0 s, rozpoznanie 7 s nagrania 1,6 s.
  Odstępstwa od wzorca `danaco-code-cli-config` (skutki pełnych uprawnień, w `kontrola/raport.md` jako BRAK): tryb `bypassPermissions`
  bez `disableBypassPermissionsMode`, brak odmów sekretów i `sudo`, brak piaskownicy i zakazu sieci, brak `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB`; konto asystenta ma
  własny katalog domowy, więc `HOME` jest kontem, nie katalogiem dzierżawcy; zamiast `--input-format stream-json` i `interrupt` zatrzymanie to zatrzymanie jednostki;
  zdarzenia narzędzi czytane są ze strumienia, bez hooka dziennika zdarzeń; MCP bez `alwaysLoad`; zamiast maskowania `bwrap` izolacja od `/etc/claude-code`
  serwera przez `BindReadOnlyPaths`.
  Do zrobienia poza tą gałęzią (decyzje właściciela): Caddy (`danaco-server-config`) potrzebuje limitu treści co najmniej 5 MB dla `/api/asystent/plik`
  (bez niego pliki powyżej 64 KB są odrzucane); instalator dopisuje pole `asystent` do żywych ustawień przy wydaniu (nic nie zmieniano w żywych ustawieniach);
  znaczące dla wydania: kod asystenta działa na koncie `admin`, więc zmiany w jego uprawnieniach to zmiana ustawienia `asystent.uzytkownik`.
- 09.10.2026, funkcja „Aktualizacja aplikacji” (gałąź `funkcja-aktualizacja-aplikacji`): zainstalowana aplikacja sama przechodzi na każde wydanie.
  Przyczyna: serwer i service worker nie trzymają niczego w pamięci podręcznej (`no-store`, `fetch` zawsze z sieci), więc pełne otwarcie ładowało
  najnowszą wersję, ale zainstalowana aplikacja nie jest zamykana przez system, a strona jest aplikacją jednostronicową, która odpytywała
  `/api/stan` i nigdy się nie przeładowywała; do tego rejestracja service workera bez `updateViaCache` i bez `registration.update()`.
  Zrobione: (1) `strona.wygeneruj` wpisuje wersję programu (`wersja_programu()`, ten sam skrót co w stopce i service workerze) w `WERSJA_STRONY`
  przed liczeniem skrótu skryptu dla polityki treści; (2) strona porównuje ją z `wersja_programu` z `GET /api/zdrowie` usługi, z której
  pochodzi (nie z `app.adres`, żeby wydanie rozłożone w czasie na dwa serwery nie dawało pętli), co 30 s w pętli odświeżania i od razu przy
  `visibilitychange` (widoczna), `pageshow` z `persisted` oraz `focus` (odstęp 2 s); (3) bezpieczny moment: przeładowanie nie następuje przy
  niezapisanym pliku, otwartym `dialog`, wysyłaniu i innych trwających operacjach, działającym terminalu, odpowiedzi lub rozmowie głosowej
  asystenta, otwartym panelu asystenta z rozmową ani przy pisaniu w polu; wtedy komunikat „Jest nowa wersja programu” z „Odśwież teraz”, a po
  zakończeniu czynności (sprawdzanie co 1 s, 1 s spokoju po ostatnim dotknięciu) przeładowanie `location.reload()` z zachowanym `#/…`;
  (4) pętla: jedna samoczynna próba na wersję (`sessionStorage`), potem tylko komunikat; `controllerchange` wywołuje wyłącznie sprawdzenie
  wersji, nigdy przeładowania; bez `sessionStorage` strona nie przeładowuje się sama; (5) service worker rejestrowany z `updateViaCache: "none"`
  i odświeżany (`registration.update()`) przy powrocie na pierwszy plan i wykryciu nowej wersji; (6) subskrypcja push należy do rejestracji
  (zakres `/`), więc przeładowanie i nowy skrypt jej nie ruszają (test: po aktualizacji ta sama subskrypcja i to samo urządzenie na liście);
  zainstalowana aplikacja (tryb `standalone`), która nie ma urządzenia na liście usługi i nie ma zablokowanych powiadomień, raz na uruchomienie
  pyta „Włączyć powiadomienia o alarmach na tym urządzeniu?”; „Nie teraz” zapisuje odmowę w `localStorage`, a zdarzenie `appinstalled` ją czyści.
  Pułapki: wersje to skróty bez porządku, więc „nowsza” znaczy „inna” (cofnięcie wydania też przeładowuje); strona z `file://` i wersja
  „nieznana” (brak pliku `WERSJA`) nie sprawdzają wersji; komunikat leży pod otwartym `dialog` (warstwa najwyższa), ale po zamknięciu okna
  przeładowanie następuje od razu. Testy: `testy/przegladarka/aktualizacja.cjs` (uruchamia `test_aktualizacja_przegladarka.py`).
  Poprawki po weryfikacji (09.10, po scaleniu z przebudowanym asystentem): warunek blokady dopasowany do nowego asystenta (pasek zamiast znaczka,
  rozmowa głosowa `glos.aktywna`, czytanie odpowiedzi, dyktowanie, niewysłane załączniki, niewysłane pytanie w polu paska lub panelu także bez fokusu);
  komunikat o nowej wersji nie znika w sekundzie po dotknięciu (znikał spod palca między `pointerdown` a `click`). Limit rozmiaru strony w teście
  podniesiony z 1,5 do 1,55 MB: po scaleniu strona ma ok. 1,503 MB (main 1,493 MB, funkcja dodaje ok. 10 KB).
- 09.10.2026, funkcja „Pamięć rozmowy asystenta” (gałąź `funkcja-pamiec-rozmowy`, start z `main` 0997278, niewydana). Zgłoszenie właściciela:
  „po przeładowaniu nowa rozmowa nie zachowuje pamięci”. Przyczyna: identyfikator i wiadomości były tylko w pamięci strony, a mapa rozmowa → sesja
  Code CLI tylko w pamięci procesu usługi (znikała przy każdym wydaniu); sesje Code CLI już były trwałe (`dane/asystent/konfiguracja`, nie `/run`).
  Teraz historia i mapa leżą w `dane/asystent/rozmowy.json` (root, 0600, zapis atomowy, treść zamaskowana), najwyżej 8 rozmów, nieużywane 30 dni
  usuwane przy zapisie; uszkodzony plik → pusta mapa i ostrzeżenie. Przeglądarka trzyma w `localStorage` tylko identyfikator ostatniej rozmowy,
  treść wraca przez `GET /api/asystent/rozmowa` (sesja właściciela). Model pamięta kontekst tak długo, jak Code CLI trzyma transkrypt (2 dni,
  `cleanupPeriodDays`); później usługa sama zaczyna nową sesję, a historia na ekranie zostaje.
- 09.10.2026, funkcja H (gałąź `funkcja-skroty-glosu`, start z `main` e4b1ff8, niewydana): szybkie wybieranie i skróty rozmowy głosowej (zlecenie
  właściciela: „skróty klawiszowe na włączanie i wyłączanie rozmowy głosowej + wyciszenie”). (1) Wyciszenie: przycisk z przekreślonym mikrofonem
  (`[data-asystent-wycisz]`, `aria-pressed`) obok przycisku rozmowy w oknie, na pasku i w pigułce, widoczny tylko w trakcie rozmowy; wyłącza ścieżki
  strumienia (`track.enabled = false`), porzuca bieżące nagranie, faza `wyciszony` („Wyciszony”, żółty przerywany pierścień), bez wykrywania mowy
  i przerywania głosem; odpowiedź jest czytana dalej („Mówię — mikrofon wyciszony”); włączenie wraca do „Słucham…”, koniec rozmowy kasuje wyciszenie.
  (2) Skróty na całej stronie, także w polu pytania (nasłuch `keydown` w fazie przechwytywania): Ctrl+Shift+Spacja zaczyna rozmowę (z paska
  i pigułki otwiera okno głosowe) albo ją kończy, Ctrl+Alt+Spacja wycisza i włącza mikrofon (bez rozmowy nic nie robi), Esc w czasie czytania
  przerywa czytanie, a w pozostałych sytuacjach działa jak dotąd (zwija okno, zamyka menu i `dialog`). Skróty zawsze blokują wstawienie znaku
  (AltGr to w Windows Ctrl+Alt; AltGr+Spacja w polskim układzie nie daje litery). W terminalu nie działają, bo xterm.js wysyła je do powłoki
  (NUL, ESC NUL, ESC); w edytorze plików CodeMirror nie ma wiązań ze Spacją, więc Ctrl+Shift/Alt+Spacja działają, a Esc nie (zamyka szukanie).
  Skróty są w pomocy (rozdział „Klawiatura”, `?`), w opisach przycisków i w `aria-keyshortcuts`. (3) Manifest: `shortcuts` „Rozmowa głosowa”
  z adresem `/?rozmowa=glosowa` (menu ikony na pasku zadań i długie przytrzymanie na telefonie); strona usuwa parametr z adresu i po wczytaniu
  stanu asystenta zaczyna rozmowę. Gdy przeglądarka blokuje dźwięk bez gestu (`AudioContext` tworzony w stanie innym niż `running`), okno
  pokazuje przycisk „Zacznij rozmowę głosową” z fokusem zamiast cichego błędu. Testy: `testy/przegladarka/asystent-glos.cjs` (scenariusze
  skrótów i wyciszenia, wyciszenia w czasie czytania, startu z adresu z blokadą dźwięku i bez), `testy/test_serwer.py` (skrót w manifeście).
- 10.10.2026, „Szybsze testy i wydanie” (gałąź `funkcja-szybsze-testy`, start z `main` e4b1ff8, scalony `main` do edbbb36, niewydana). Zgłoszenie
  właściciela: wydanie trwało ok. 15 minut. Pomiar przed zmianą: testy jednostkowe 133 s przy 15% jednego rdzenia (czekanie, nie liczenie;
  98 testów `test_dostep` po 0,5 s, bo `serve_forever` serwera próbnego odpytuje domyślnie co 0,5 s przy zamknięciu, to samo w `test_mmdb` i
  `test_strony_sondy`), testy przeglądarkowe sekwencyjnie w tym samym `unittest discover` ok. 640 s (strona 392, asystent 105, aktualizacja 105,
  terminal 20, pomiar 18; najdłuższe scenariusze: układ 89 s, odporność 54 s, trasy 30 s, dane zatrute i niepełne 30 s, dostępność 28 s),
  przedsionek 80 s; wszystko po kolei. Zmiany: (1) `testy/rownolegle.py` — każda klasa testów jednostkowych w osobnym procesie (połowa rdzeni
  naraz), pliki przeglądarkowe w kilku procesach (strona 8, asystent 3, aktualizacja 3) z kolejką scenariuszy `przegladarka/kolejka.cjs`
  (`DANACO_KOLEJKA`, znacznik `mkdir`), każdy proces z własnym portem, katalogiem i serwerem próbnym; (2) wydanie: testy jednostkowe → wersja →
  testy przeglądarkowe w tle w czasie przedsionka → produkcja dopiero, gdy przejdą oba (nieudane testy przeglądarkowe usuwają wersję jak
  nieudany przedsionek, bez wpisu w rejestrze); (3) najdłuższe scenariusze podzielone na niezależne części bez zmiany sprawdzeń; ciemne
  ustawienie systemu sprawdzane raz przy 1366 px, bo strona nie ma reguł `prefers-color-scheme` (gdy się pojawią, test wraca sam do pełnego
  przebiegu na wszystkich szerokościach); axe wczytywane raz na kartę; stałe 1,8 s zastąpione czekaniem na licznik usługi próbnej; czas każdego
  scenariusza w wyniku (`CZAS`); (4) przedsionek z blokadą `/run/lock/<jednostka>.lock` (dwa równoczesne wydania z różnych sesji psuły sobie
  przedsionek: drugie nie startowało jednostki i w sprzątaniu zatrzymywało cudzą) oraz `DANACO_E2E_PORT` i `DANACO_E2E_JEDNOSTKA` dla prób;
  (5) test terminala `test_powtorzone_zadanie_wejscia_nie_wpisuje_drugi_raz` liczy sam wynik polecenia (pod obciążeniem wejście przychodziło
  przed znakiem zachęty i dawało fałszywy błąd, 3 na 40 prób). Pomiar po: testy jednostkowe 21 s, przeglądarkowe 54 s (równolegle z
  przedsionkiem 85 s), próba całego wydania w piaskownicy bez instalacji 107 s (instalacja ok. 6 s); pięć pełnych przebiegów z rzędu bez błędu;
  celowy błąd w kolejności rogów okna asystenta wykryty (4 sprawdzenia). Luka zastana: żaden test nie sprawdza, że blok kodu w odpowiedzi
  asystenta jest renderowany jako `pre` (celowy błąd w `asystMarkdown` przeszedł niezauważony).
- 10.10.2026, funkcja „Pasek na wierzchu” (gałąź `funkcja-pasek-na-wierzchu`, start z `funkcja-skroty-glosu` edbbb36, niewydana; plan
  wykonawczy rozdz. 16, etap 21). Potrzeba właściciela: rozmowa głosowa trwa, gdy pracuje w innym oknie, a pasek rozmowy jest widoczny nad innymi
  programami. (1) Okno Document Picture-in-Picture (Edge/Chrome na komputerze, 460×64 px na start, położenie pamięta przeglądarka): stan
  (Słucham…/Mówię/Przetwarzam…/Wyciszony/Rozmowa wyłączona), czytane zdanie (przewija się, gdy dłuższe niż okno; przy ograniczonym ruchu
  wielokropek i pełny tekst w podpowiedzi), przyciski rozmowy, wyciszenia, przerwania czytania i powrotu do karty (`window.focus()` strony);
  w oknie działają Ctrl+Shift+Spacja, Ctrl+Alt+Spacja i Esc. Arkusz stylów i symbole ikon są kopiowane ze strony (ten sam `<style>`, więc ten
  sam skrót w polityce treści — sprawdzone: okno dziedziczy politykę strony). Zamknięcie okna nie kończy rozmowy; odświeżenie strony zamyka okno
  razem z nią. (2) Otwieranie: przycisk „Pasek na wierzchu” w nagłówku okna głosowego, pozycja menu „+” paska, Ctrl+Alt+P (Ctrl+Shift+P
  zajmuje Edge: okno InPrivate) oraz działanie Media Session `enterpictureinpicture` (Chrome/Edge od 120: przy przejściu na inną kartę, gdy strona
  używa mikrofonu; przy przejściu do innego programu przeglądarka go nie wywołuje). (3) Media Session w trakcie rozmowy: tytuł „Asystent Danaco —
  rozmowa głosowa”, `togglemicrophone`, `hangup`, `pause`/`stop` (przerwanie czytania), `setMicrophoneActive`; po zakończeniu obsługa jest zdejmowana.
  (4) Praca w tle: poziom mikrofonu liczy `AudioWorkletNode` (moduł z adresu `blob:`, ramka 40 ms, komunikaty do strony), więc dławienie zegarów
  karty w tle nie spowalnia wykrywania mowy; bez modułu (strona z `file://`, brak AudioWorklet) zostaje dawna pętla `setInterval`. Polityka treści:
  `script-src` dostała `blob:` (moduł workletu nie może być skryptem ze skrótem; adres `blob:` tworzy tylko skrypt już działający na stronie),
  Caddy nie ustawia własnej polityki. Odłączenie mikrofonu (`ended` ścieżki) kończy rozmowę z komunikatem na stronie i w oknie. Otwarte okno
  na wierzchu blokuje samoczynne przeładowanie po aktualizacji. (5) Bez Document PiP: przycisk z `aria-disabled` i wyjaśnieniem, pozycja menu
  wyłączona, rozmowa trwa w tle, a przy istniejącej zgodzie na powiadomienia jedno ciche powiadomienie ze znacznikiem `danaco-asystent-rozmowa`
  (Słucham…/Mówię ze zdaniem/Wyciszony, bez „Przetwarzam…”), zamykane po powrocie na stronę; strona o zgodę nie pyta. (6) Standard interfejsu:
  osobny blok stylów `.pasek-wierzch-*` (kolory tylko ze zmiennych motywu, także `color-mix`, bez `!important` i powtórzeń) i osobny blok skryptu
  `pasekWierzch*` na końcu części głosowej; szablon wymaga jednego `<style>` i jednego skryptu programu (skróty w polityce), więc osobne pliki
  przyjdą z etapem 16 — wtedy oba bloki przechodzą do komponentu bez zmian w reszcie (punkty styku wypisane w komentarzu bloku). Limit rozmiaru
  strony w teście podniesiony z 1,55 do 1,6 MB (main 1,544 MB, funkcja dodaje ok. 23 KB). Testy: `testy/przegladarka/asystent-pasek-wierzch.cjs`
  (prawdziwe okno PiP w Chromium bez okna, AudioWorklet z atrapą strumienia, Media Session, utrata mikrofonu, odświeżenie, przeglądarka bez PiP
  z powiadomieniami i bez zgody), `testy/test_strona.py` (polityka `script-src`).
- 10.10.2026, funkcja „Sesje Claude” (gałąź `funkcja-sesje-claude`, niewydana). Zgłoszenie właściciela: widok pokazywał tylko 3 procesy, w
  tabeli kont tylko admin, surowy `<!-- szablon: uzupełnij -->` zamiast celu, brak otwarcia katalogu i usuwania. (1) Nowy moduł
  `sesje_claude.py`: sesje zapisane wszystkich kont i korzeni konfiguracji Claude (na danaco-nexus 224 sesje: admin 129, danaco-nexus 93,
  agent 2; odczyt listy 0,23 s, ponownie 0,06 s dzięki pamięci metadanych transkryptów), opis README i przebieg stronami. (2) Akcje
  `usun-sesje-claude` (tylko do kosza, przez `eksplorator.usun`, odmowa dla działającej sesji, świeżego zapisu i ścieżek spoza korzeni) i
  `zakoncz-sesje-claude` (sesja w użyciu po wpisaniu „zakończ”). (3) Cel sesji w porządku procesów bez znaczników szablonu
  (`sesje.tekst_sekcji`). (4) Procesy Code CLI aplikacji (`code-cli/bin/claude-*`) wcześniej nie były rozpoznawane jako Claude.
  (5) Interfejs: blok skryptu „Sesje Claude” i blok stylów `.sesje-claude-*` (tylko zmienne motywu); punkty styku do etapu 16: wywołanie
  `pobierzSesjeClaude(t)` w `rysujWidok`, gałąź UUID w `widokSesja`, wpisy w `NAZWY_AKCJI`, `OPISY.sesjeClaude`; korzysta z ogólnych
  `tabelaStopniowa`, `filtry`, `przyciskAkcji`, `otworzOknoAkcji`, `przyciskKopiuj`, `pobierzOdczytZarzadzania`. Testy: `test_sesje_claude.py`,
  `test_sesje_claude_przegladarka.py` z `przegladarka/sesje-claude.cjs` i atrapą `stub-sesje.cjs`. Limit rozmiaru strony w teście podniesiony z 1,6 do 1,65 MB (strona ze stanem próbnym: 1,602 MB, funkcja dodaje ok. 35 KB).
- 10.10.2026, okno „Ustawienia asystenta” (gałąź `funkcja-ustawienia-asystenta` od `main` bc24e11, niewydana; plan wykonawczy rozdz. 15, etap 20).
  (1) Usługa: `asystent_ustawienia.py` — plik ustawień właściciela `dane/asystent/ustawienia-asystenta.json` (root 0600, zapis atomowy, walidacja
  typów i zakresów, uszkodzony plik → wartości domyślne i ostrzeżenie), instrukcja z historią 20 wersji i zapisem tylko przy zgodnej wersji
  (skrót treści; dwa okna nie nadpiszą sobie zmian); `asystent_rozmowy.py` — usuwanie sesji Code CLI rozmowy (transkrypt, `session-env`,
  `file-history`, `todos`; bez kosza, bo transkrypt ma niezamaskowane wyniki poleceń; dowiązanie w ścieżce przerywa usuwanie wpisu); limit
  i retencja rozmów z ustawień, zapominanie nadmiaru przy zapisie (z sesją i załącznikami), nigdy rozmowy z trwającą odpowiedzią; „usuń wszystkie”
  sprząta też osierocone sesje w katalogu CLI, ale pomija sesję rozmowy założonej w trakcie sprzątania (wyścig znaleziony w przeglądzie, test); pamięć modelu
  (`cleanupPeriodDays`) składana przy każdym pytaniu do pliku `--settings` w katalogu roboczym; tempo z ustawień dla Google i Piper
  (`--length_scale`); głos domyślny z ustawień przed `glos_domyslny` usługi. API pod `/api/asystent/ustawienia`, `/rozmowy`, `/rozmowy/usun`,
  `/instrukcja`, `/instrukcja/wersja`, `/instrukcja/przywroc` z tą samą ochroną co inne akcje zmieniające (źródło strony, sesja z aktywnością,
  wpis w dzienniku akcji; instrukcja w dzienniku tylko jako skróty i rozmiar). Usuwanie idzie przez `POST …/usun` (jak reszta akcji usługi,
  która nie obsługuje metody DELETE). (2) Strona: okno w bloku `.ustawienia-asystenta-*` (każdy selektor jedną regułą, bez zapytań o szerokość,
  bez `!important`, kolory ze zmiennych motywu) i blok skryptu `ustawieniaAsystenta*`; czytanie odpowiedzi tekstowych (mówca bez faz rozmowy
  głosowej, Esc przerywa samo czytanie), koniec rozmowy po N minutach słuchania bez mowy, wypełniacz i samoczynny pasek na wierzchu zależne od
  ustawień, powrót do ostatniej rozmowy wyłączalny, mikrofon (próg mowy w pięciu stopniach, 3 = dotychczasowe 0,018; cisza 0,6–3 s, domyślnie
  1,4 s; `deviceId` jako `ideal`, więc odłączony mikrofon nie blokuje rozmowy) w `localStorage`. (3) Punkty styku do przeniesienia w etapie 16
  (moduł „ustawienia-asystenta”): wpis `<dialog id="ustawienia-asystenta">`, symbol `i-ustawienia`, pozycja menu „+” paska (`asystBudujPlus`),
  pozycja tematu Narzędzia (`modelNawigacji`) z polem `akcja` obsługiwanym w `linkPanelu`, wywołania `ustawieniaAsystentaUruchom`
  (`asystUruchom`) i `ustawieniaAsystentaZamknij` (`asystPoZmianieSesji`), odczyty `ustawieniaAsystentaWartosc` (tempo w `asystPobierzMowe`,
  wypełniacz i koniec po ciszy w `asystKlatkaGlosu`, pasek w `asystSesjaMediow`, pamięć w `asystPrzywrocRozmowe`), `ustawieniaAsystentaMikrofon`
  (`asystKlatkaGlosu`), `ustawieniaAsystentaAudio` (oba `getUserMedia`) i `ustawieniaAsystentaCzytajTekst` (`asystWyslij`); blok woła z asystenta
  `asystZadanie`, `asystWczytajGlosy`, `asystWybranyGlos`, `asystZapamietajGlos`, `asystRysujWyborGlosu`, `asystZapamietajRozmowe`,
  `asystWiadomoscZHistorii`, `asystRysujRozmowe`, `asystRysujZalaczniki`, `asystPrzerwijMowe`, `asystZakonczRozmoweGlosowa` i `asystZmienWidok`.
  (4) Testy: `test_asystent_ustawienia.py`, `test_asystent_ustawienia_api.py` (45 testów) i `testy/przegladarka/asystent-ustawienia.cjs`
  (okno z menu i z Narzędzi, zakładki z klawiatury, Esc, 400 px, axe; tempo w żądaniu mowy i czytanie odpowiedzi tekstowej; lista, otwarcie,
  usunięcie pojedynczej i wszystkich z potwierdzeniem; instrukcja z odmową, konfliktem wersji, historią i domyślną; mikrofon w `localStorage`)
  oraz uzupełniona luka: blok kodu w odpowiedzi (`asystMarkdown`) jako `pre > code`. Limit rozmiaru strony w teście podniesiony z 1,6 do
  1,7 MB (strona z pełnym stanem próbnym ok. 1,63 MB), asystent w testach równoległych w 4 procesach zamiast 3. Przy wspólnym wydaniu
  z Sesjami Claude i paczką ścieżek strona ma 1,702 MB; limit 1,75 MB do czasu podziału `index.html` w etapie 16.
- 10.10.2026, paczka ścieżek audytu zarządzania (gałąź `funkcja-sciezki`, start z `main` `bc24e11`, niewydana; audyt `audyt-zarzadzania.md`, rozdz. 7–8,
  pozycje 1, 2 i 19). Zgłoszenie właściciela: zakładki tylko pokazują, bez działań na tym, co pokazują. (1) Element ścieżki (`elementSciezki`, blok
  stylów `.element-sciezki-*`): każda ścieżka pliku albo katalogu w całości z działaniami „Otwórz w eksploratorze” (dla pliku katalog z
  zaznaczonym plikiem), „Podgląd” (plik), „Otwórz w terminalu” (katalog), „Kopiuj ścieżkę”; wariant pełny (rząd przycisków, poniżej 600 px menu
  „Działania”) i zwarty do tabel (skrót z podpowiedzią, rozwinięcie z pełną ścieżką i działaniami, Esc zwija). Wpięty w: proces (katalog roboczy,
  `MAKS_KATALOG_ROBOCZY` 300 → 4096, bez ucinania), Dyski (tabela zajętości, Montowania bez systemów wirtualnych, pomiar katalogów), usługa (nowe
  pola `sciezka_jednostki` z `FragmentPath` i `katalog_roboczy` z `WorkingDirectory`; dawne `plik_jednostki` to nadal `UnitFileState`), zadanie
  (`sciezka_timera`, `sciezka_uslugi`), Witryny Caddy (`sciezka_pliku`, `katalog` z `root`), Konta (`dom`), Maszyny (`katalog` strefy z konfiguracji
  usługi maszyn). Pola danych zbiera ta paczka, więc paczki usług i dzienników oraz witryn i odnośników ich nie dodają. Sesje Claude celowo bez zmian (gałąź `funkcja-sesje-claude`). (2) Parametry
  adresu: `rozbierzAdres` dokłada `parametry` (`PARAMETRY_ADRESU`: `katalog`, `plik`, `jednostka`; walidacja w `parametrPoprawny`),
  `zParametrami` buduje adres, `zmienParametryAdresu` zmienia bieżący bez nowego wpisu historii; `adresPlikow(n, ścieżka, parametry)` i
  `adresTerminala(n, parametry)`; eksplorator zaznacza `?plik=` (raz na wejście w adres, z przewinięciem i fokusem). (3) Terminal w zadanym katalogu:
  `POST /api/terminal/otworz` z `katalog`, sprawdzenie operacją eksploratora `katalog-terminala` (`katalog_terminala.py`) na serwerze terminala —
  istnieje, katalog, nie w koszu (po obiekcie), konto terminala wejdzie (`chdir` w procesie potomnym); lokalnie `WorkingDirectory`, zdalnie `cd --`
  przed powłoką logowania. Sprawdzone na danaco-nexus: `systemd-run -p WorkingDirectory=` bierze wartość dosłownie (`%` bez podwajania — podwojenie
  dawało kod 200 CHDIR), spacja, cudzysłów i `$(...)` działają; na danaco-server `cd -- <zacytowana ścieżka> && exec "$SHELL" -l` przez SSH wchodzi
  do katalogu, a ścieżka z `'; echo …` nie wykonuje niczego. Przy działającym terminalu odnośnik nie wpisuje nic sam („Wstaw polecenie cd” bez Entera,
  „Zamknij obecny i otwórz w tym katalogu”, „Zostań w obecnym”). (4) Eksplorator: kopiuj, przenieś (drugie potwierdzenie) i spakuj zaznaczone;
  kopiowanie i przenoszenie wpis po wpisie istniejącymi trasami (wpis w dzienniku akcji na każdy wpis), pakowanie jednym żądaniem `spakuj` z nowym
  polem `nazwy` (jedno archiwum, limity łącznie, w dzienniku `nazwy` do 50 i `liczba`). Standard interfejsu: bez `!important`, kolorów wpisanych wprost
  i nadpisań stylów ogólnych; formularz operacji używa wspólnych `poleTekstowe`, `poleWyboru` i `pasek-zaznaczonych`. Punkty styku do etapu 16 (moduł
  „element-sciezki”): `elementSciezki`, `dzialaniaSciezki`, `przyciskDzialaniaSciezki`, `kopiujSciezke`, `ELEMENT_SCIEZKI` oraz wspólne `adresPlikow`,
  `adresEdycji`, `adresTerminala`, `rodzicSciezki`, `sciezkaPoprawna`, `kopiujDoSchowka`, `powiadom`, `moznaZmieniacSerwery`; parametry adresu
  (`PARAMETRY_ADRESU`, `parametryAdresu`, `zParametrami`, `zmienParametryAdresu`) zostają w module tras; operacje zbiorcze (`OPERACJE_ZBIORCZE`,
  `przyciskiOperacjiZbiorczych`, `formularzOperacjiZbiorczej`, `wykonajOperacjeZbiorcza`, `zaznaczPlikZAdresu`, `przewinDoWskazanegoPliku`) przechodzą
  do modułu eksploratora. `kopiujDoSchowka` działa też poza oknem Właściwości (pole zapasowe w oknie, gdy jest otwarte, inaczej na stronie; fokus wraca).
  Limit rozmiaru strony w teście 1,6 → 1,65 MB (paczka dodaje ok. 30 KB z danymi próbnymi). Testy: `test_katalog_terminala.py` (także ścieżka roota z
  `sudo`), nowe przypadki w `test_terminal.py`, `test_terminal_api.py`, `test_archiwum_zip.py`, `test_wlasciwosci_api.py`, `test_uslugi.py`,
  `test_zadania.py`, `test_witryny_caddy.py`, `test_maszyny.py`, `test_procesy.py`; przeglądarkowe `przegladarka/sciezki.cjs` (8 niezależnych
  scenariuszy, 2 procesy w `rownolegle.py`).
- 10.10.2026, paczka usług i dzienników audytu zarządzania (gałąź `funkcja-uslugi-dzienniki`, start z `main` `7e229ca`, niewydana; audyt `audyt-zarzadzania.md`,
  rozdz. 3, 7 i 8, pozycje 6, 7 i linki z pozycji 8). (1) Usługi niewczytane: `uslugi.zbierz` dokłada usługi z `systemctl list-unit-files
  --type=service --state=enabled,enabled-runtime,disabled`, których nie ma w `list-units --all` (na danaco-nexus 29, m.in. `mariadb`,
  `php8.5-fpm`, `danaco-nexus-valkey-przedsionek`, odczyt nowym kodem; na danaco-server według porównania list ok. 20), z polem `niewczytana`; `systemctl show` wczytuje je na chwilę, więc
  mają zwykłe akcje i ochronę z `zarzadzanie_uslugami.ocen_akcje`. Szablony, nazwy niepoprawne i aliasy jednostek już obecnych są pomijane,
  niewczytana, która zdążyła ruszyć, idzie do zwykłego podziału, a błąd listy plików trafia do dziennika usługi (`uslugi-niewczytane`) bez psucia
  wykazu. Strona: osobna grupa „Usługi niewczytane” pod listą (`blokUslugNiewczytanych`, te same filtry i szukanie, „Uruchom” oraz „Włącz/Wyłącz
  przy starcie” przez istniejące okno akcji) i wyjaśnienie w karcie. (2) Dziennik usługi w karcie (`sekcjaDziennikaUslugi`): istniejący odczyt
  `dziennik` z `jednostka` (100 najnowszych, przedział godzina/doba/7 dni, poziom), pobierany przy wejściu na kartę i przyciskiem, ze stanami
  ładowania, pustym i błędu z ponowieniem; zastępuje polecenie `journalctl` do przepisania. Rada alarmów usług mówi „dziennik usługi (jest na
  stronie usługi)”. (3) Dzienniki: `?jednostka=` z adresu (parametr z paczki ścieżek) ustawia pole i pobiera wpisy także przy kolejnym wejściu
  (`jednostkaDziennikaZAdresu`, `pobierzDziennikZAdresuGdyPotrzebny`), wysłany formularz zapisuje jednostkę w adresie (`zapamietajJednostkeDziennika`
  przez `zmienParametryAdresu`), źródło wpisu będące usługą z listy jest linkiem do usługi. (4) Przejścia: wyzwalacz-timer usługi → strona zadania,
  zadanie → usługa uruchamiana przez timer (gdy jest na liście) i jej dziennik w Dziennikach, „Powiązane” w obu kartach. Pola ścieżek
  (`sciezka_jednostki`, `sciezka_timera`, `sciezka_uslugi`) zostają z paczki ścieżek bez zmian. Danaco-server: zbieranie działa na każdym serwerze w jego
  własnym stanie, akcje idą podpisanymi poleceniami, a dziennik odczytem zdalnym `zarzadzanie-odczyt` — bez nowego mechanizmu. Standard interfejsu:
  blok skryptu z komentarzem „Etap 16”, bez nowych reguł stylu (klasy wspólne `dziennik-zadania`, `formularz-zarzadzania`), bez `!important`
  i kolorów wpisanych wprost; strażnik interfejsu: kod 0. Punkty styku do etapu 16 (moduł „uslugi-dzienniki”): stan `DZIENNIK_USLUGI`,
  stałe `PRZEDZIALY_DZIENNIKA_USLUGI`, `FORMULARZ_DZIENNIKA_USLUGI`, `WZOR_JEDNOSTKI_DZIENNIKA`, `OPISY_DZIENNIKA_USLUGI`; wywołania z innych modułów:
  `blokUslugNiewczytanych` (`trescUslugi`), `sekcjaNiewczytanejUslugi`, `sekcjaDziennikaUslugi`, `wyzwalaczeUslugi`, `powiazaniaUslugi`
  (`widokUsluga`), `uslugaZadania`, `powiazaniaZadania` (`widokZadanie`), `jednostkaDziennikaZAdresu`, `zapamietajJednostkeDziennika`,
  `zrodloWpisuDziennika` (`trescDzienniki`, `formularzDziennika`, `wierszeDziennika`), `pobierzDziennikiUslugGdyPotrzebne` (`rysujWidok`); zależności
  wspólne: `uslugi`, `zadaniaZStanu`, `nazwaZadania`, `adresUslugi`, `adresZadania`, `adresObszaru`, `zParametrami`, `zmienParametryAdresu`,
  `wpisZarzadzania`, `formularzZarzadzania`, `pobierzOdczytZarzadzania`, `pobierzDziennikSystemowy`, `przyciskDzialaniaUslugi`, `akcjeUslugi`,
  `KOLEJNOSC_DZIALAN_USLUG`, `POZIOMY_DZIENNIKA`, `tabelaStopniowa`, `pustyPoFiltrze`, `poleWyboru`, `sekcjaSzczegolow`, `blok`, `h`. Strona z pełnym
  stanem próbnym: 1,721 MB (było 1,702 MB; paczka z danymi próbnymi dodaje ok. 19 KB), limit w `test_strona.py` 1,75 MB bez zmian. Testy:
  `test_uslugi.py` (klasa `TestUslugNiewczytanych`: grupa i akcje, szablony, aliasy i złe nazwy, niewczytana uruchomiona, błąd i przekroczony czas
  listy plików), przeglądarkowe `przegladarka/uslugi-dzienniki.cjs` (5 niezależnych scenariuszy, jeden proces w `rownolegle.py`).
  Po weryfikacji: nowa lista ochrony `uslugi_bez_uruchomienia` (`USLUGI_BEZ_URUCHOMIENIA_DOMYSLNE`, minimum z kodu, ustawienia ją tylko
  rozszerzają): usługi, których nie wolno uruchomić, uruchomić ponownie ani włączyć przy starcie, a zatrzymać i wyłączyć wolno. Obejmuje powłokę
  roota bez logowania (`debug-shell`, `breakpoint-pre-*`), tryby ratunkowe (`rescue`, `emergency`), wyłączenie, uśpienie i ponowne uruchomienie
  serwera (`systemd-poweroff`, `-reboot`, `-halt`, `-kexec`, `-soft-reboot`, `-suspend*`, `-hibernate`, `-hybrid-sleep`; przez API dawały się
  uruchomić z pominięciem działania `restart-serwera`) oraz czyszczenie TPM i ustawienia fabryczne (`systemd-tpm2-clear`, `systemd-pcrlock-*`,
  `systemd-factory-reset*`). Sprawdzane w `ocen_akcje`, `restart_dozwolony` i przy wykonaniu (także pod inną nazwą jednostki); testy w
  `test_zarzadzanie_uslugami.py` i `test_uslugi.py`.
- 10.10.2026, paczka witryn i odnośników audytu zarządzania (gałąź `funkcja-witryny-linki`, start z `main` `7e229ca`, niewydana; audyt `audyt-zarzadzania.md`, rozdz. 5–8,
  pozycja 11). (1) Witryny Caddy: odczyt `witryny` niesie `domeny` (nazwy z adresów bez IP, wildcardów, nazw lokalnych i symboli zastępczych) i `adres_strony`
  (pierwszy taki adres ze schematem i nietypowym portem); przy witrynie „Otwórz stronę” (nowa karta), „Monitoring” (cel strony o tym hoście, przy kilku celach strona
  główna) i „Odwiedziny” (przegląd zawężony do domeny). Plik konfiguracji i katalog witryny dawał już element ścieżki z paczki ścieżek. (2) „Sprawdź ustawienia”: odczyt
  `caddy-sprawdzenie` (`witryny_caddy.sprawdz_ustawienia`, na drugim serwerze przez `zarzadzanie-odczyt`) robi samo `caddy validate` na koncie Caddy, bez przeładowania.
  Nowy `caddy_walidacja.py` opisuje błąd: plik i wiersz, opis po polsku znanych komunikatów (brzmienie sprawdzone na Caddy 2.11 i pilnowane testem na zainstalowanym
  programie), oryginalny komunikat bez dziennika JSON i łańcucha importów. `zarzadzanie_uslugami.walidacja_caddy` zwraca wynik, a `sprawdz_konfiguracje_caddy` odmawia
  z tym opisem, więc przeładowanie Caddy i restart Caddy w Usługach dostają czytelny komunikat. Na żywo tylko odczyt: `caddy validate` na danaco-nexus „poprawne”;
  na danaco-server sprawdzone same założenia (jednostka `danaco-caddy.service` z `--config`, konto `caddy`, `strony.cele` w `stan.json`). (3) „Sprawdź teraz” w szczegółach
  celu strony: odczyt `strona-sprawdzenie` z `{"id"}` (`strony_na_zadanie.py`) idzie do drugiego serwera (droga z zewnątrz), a bez niego do serwera celu; cel z ostatniego
  `stan.json` tego serwera (sprawdza się tylko to, co i tak jest w cyklu), jedna próba sondą `strony_sondy`, bez powtórek, historii, liczników potwierdzeń i alarmów.
  Nazwa EHLO wydzielona do `strony.nazwa_ehlo`. Na żywo (danaco-nexus) `https:app.danaco-nexus.pl` → 200, 46 ms. W szczegółach celu także przejścia do Witryn Caddy
  serwera celu i do odwiedzin domeny (tylko cele https). (4) Karta wizyty: „Wizyty z tego adresu” (90 dni, wszyscy, witryny i usługi), „Odwiedziny witryny”,
  „Otwórz witrynę”, a każdy krok wizyty to odnośnik do strony w nowej karcie; ścieżka z maską `•••` albo z białym znakiem zostaje tekstem. (5) Standard interfejsu:
  blok skryptu `witrynyLinki*` (komentarz „Etap 16”) i blok stylu `.witryny-linki-*` na końcu arkusza (każdy selektor jedną regułą, bez `!important`, kolorów wpisanych
  wprost i zapytań o szerokość); odnośniki i przyciski to wspólne klasy `przycisk`. Punkty styku do etapu 16 (moduł „witryny-linki”): wywołania `witrynyLinkiWiersza`
  (w `wierszeWitryn`, z mapą z `witrynyLinkiCeleMonitoringu` w `trescWitryny`), `witrynyLinkiPrzyciskSprawdzenia` i `witrynyLinkiWynikSprawdzenia` (blok „Ustawienia
  Caddy” w `trescWitryny`), `witrynyLinkiPrzyciskTeraz`, `witrynyLinkiPrzejsciaCelu` (pasmo akcji) i `witrynyLinkiWynikTeraz` (treść) w `widokCelStrony`,
  `witrynyLinkiWizyty` i `witrynyLinkiKrokWizyty` w `trescKartyWizyty`; blok korzysta ze wspólnych `celeStron`, `stanCeluStrony`, `opisDrogi`, `WAGA_STANU_STRONY`,
  `czasOdpowiedziTekst`, `certyfikatTekst`, `adresCelu`, `adresObszaru`, `adresOdwiedzin`, `elementSciezki`, `sciezkaPoprawna`, `pobierzOdczytZarzadzania`,
  `wpisZarzadzania`, `przyciskAkcji`, `blok`, `komunikat`, `plakietka`, `faktySzczegolow`, `kontekstSerwera`, `kolejnoscSerwerow`, `odswiezWidok` i
  `OPISY.zarzadzanie.przyciski`; wyniki trzyma we wspólnym `app.zarzadzanie` (klucze `<serwer>|caddy-sprawdzenie` i `strony|teraz|<id>`). Strażnik interfejsu: kod 0.
  (6) Testy: `test_caddy_walidacja.py`, `test_strony_na_zadanie.py`, nowe przypadki w `test_witryny_caddy.py` (domeny, sprawdzenie ustawień, opis przy
  przeładowaniu), `test_zarzadzanie_uslugami.py`, `test_odczyty_zarzadzania.py`; przeglądarkowe `przegladarka/witryny-linki.cjs` (6 scenariuszy) z atrapami w
  `stub-api.cjs`. Rozmiar strony z pełnym stanem próbnym 1,702 → 1,716 MB (+13,6 KB); limit w `test_strona.py` zostaje 1,75 MB, bo paczka się w nim mieści.
- Scalenie wydania `scalenie-wydania-3` (paczki: historia napraw, usługi i dzienniki, witryny-linki oraz `main` z przeniesieniem programu do katalogu usług): rozmiar strony z pełnym
  stanem próbnym 1 757 874 B, limit w `test_strona.py` podniesiony z 1,75 do 1,8 MB. Docelowo rozmiar jednego pliku strony rozwiązuje etap 16 (komponenty w osobnych
  plikach); do tego czasu limit rośnie przy scaleniach tylko o przyrost wnoszony przez scalane paczki.
- 10.10.2026, paczka kosz, kopie i aktualizacje (gałąź `funkcja-kosz-kopie-aktualizacje`): (1) kosz: akcja `kosz-oproznij` (`kosz_wpisy.oproznij`, trasa `/api/kosz/oproznij`) usuwa wszystkie wpisy paczkami po 200 po wpisaniu słowa „opróżnij”, jeden wpis dziennika akcji (`wpis_dziennika_paczki`, lista elementów ograniczona do 500, nieudane pierwsze); `lista` korzysta z wspólnego przejścia drzewa `_elementy_kosza`. (2) kopie Veeam tylko do odczytu: odczyty `kopie-sesje` (strony po 25) i `kopie-sesja-dziennik` (z filtrem błędów i ostrzeżeń); przycisku „Uruchom kopię teraz” z audytu nie ma (decyzja właściciela: program nie wywołuje `veeamconfig job start` ani poleceń zmieniających agenta). (3) aktualizacje: lista pakietów wstrzymanych ręcznie (`apt-mark showhold`) w stanie, akcje `wstrzymaj-pakiet` i `zdejmij-wstrzymanie-pakietu` (`wstrzymanie_pakietow.py`), odczyt `aktualizacje-historia` z `var/log/apt/history.log` i obrotów. Testy: `test_kosz_wpisy.py`, `test_kopie.py`, `test_aktualizacje.py`, `test_wstrzymanie_pakietow.py`, `test_serwer.py`, przeglądarkowe `kosz-kopie-aktualizacje.cjs` (10 scenariuszy). Rozmiar strony z pełnym stanem próbnym 1 757 874 → 1 783 696 B (+25 822 B), w limicie 1,8 MB.
- Testy przeglądarkowe w `testy/rownolegle.py`: liczba grup uruchamianych naraz zależy od wolnych wątków procesora (`procesy_przegladarki`: wolne wątki / 2,
  najmniej 4, najwyżej liczba grup; ręcznie `--procesy-przegladarki N`). Przy obciążeniu serwera 50–120 wszystkie 24 grupy naraz przekraczały czasy
  oczekiwania scenariuszy w przypadkowych miejscach (w kolejnych przebiegach za każdym razem inne scenariusze). Grupy jednego pliku dzielą kolejkę
  scenariuszy (`kolejka.cjs`), więc mniej procesów nie gubi scenariuszy. Test `test_rownolegle.py`.
- 10.10.2026, paczka procesów i dysków audytu zarządzania (gałąź `funkcja-procesy-dyski`, start z `scalenie-wydania-3`, niewydana; pozycje 4, 9, 13 i link katalogu roboczego procesu). (1) Pełna lista
  procesów na żądanie: odczyt `procesy-lista` (`procesy_lista.py`, bez zmian w `procesy.py`), szukanie po nazwie, koncie, poleceniu i PID, wątki jądra na żądanie, limit 500;
  polecenia zasłaniane przez `oczysc_polecenie`, `maskuj_tekst` (te same wzorce co asystent) i regułę długich ciągów; szukanie działa na tekście zasłoniętym. `oczysc_polecenie` zasłania też
  argument po samym `-p` klientów MySQL. „Zakończ” to dotychczasowa akcja `zakoncz-proces`; lista odświeża się sama po naprawie; strona procesu działa też dla procesu spoza stanu.
  Katalog roboczy procesu ma element ścieżki (strona procesu z paczki ścieżek i kolumna listy). (2) Pomiar katalogów w głąb: „Zmierz głębiej”, „Wyżej”, „Otwórz”, „Usuń do kosza” (nowa akcja `usun-katalog`
  w `dyski_szczegoly.py`: ryzyko wysokie, wpisanie nazwy, ochrona po obiekcie, tylko kosz, wpis w dzienniku; po usunięciu pomiar rusza ponownie). (3) Macierze RAID i zdrowie dysków:
  sekcja stanu `zdrowie_dyskow` (`zdrowie_dyskow.py`: `/proc/mdstat` co próbkę, `smartctl -j -a` co 10 min, bez `smartctl` dane z sysfs bez oceny), blok „Macierze i dyski”, statystyka i znacznik
  obszaru Dyski, alarmy `dysk:raid-*` i `dysk:zdrowie-*` w `alarmy.py`. Interfejs: bloki skryptu `procesy-lista`, `zdrowie-dyskow` i pomiar (komentarze „Etap 16”), reguły `.procesy-lista-*`,
  `.zdrowie-dyskow-*`, `.pomiar-katalogu-*` na końcu arkusza. Uwaga: pola formularza nie są nadpisywane przy uzgadnianiu drzewa, więc wyczyszczenie pola trzeba wpisać także w element
  (`wyczyscListeProcesow`, `zmierzKatalog`). Rozmiar strony z pełnym stanem próbnym: 1 757 874 → 1 790 878 B (+33 004 B, w tym ok. 6 KB danych próbnych); limit w `test_strona.py` bez zmian.
  Testy: `test_procesy_lista.py`, `test_zdrowie_dyskow.py`, `test_usuniecie_katalogu.py`, przeglądarkowe `procesy-dyski.cjs` (7 scenariuszy).
- 10.10.2026, paczka kontenerów i maszyn audytu zarządzania (gałąź `funkcja-kontenery-maszyny`, start z `scalenie-wydania-3`, niewydana; audyt `audyt-zarzadzania.md`, rozdz. 3, 7 i 8,
  pozycje 10 i 17). (1) Usunięcie zatrzymanego kontenera: akcja `usun-kontener` w `kontenery_akcje.py` (`DELETE` bez wolumenów i bez wymuszenia, potem sprawdzenie, że
  Docker nie zna kontenera), tylko dla kontenera zatrzymanego i niechronionego, z wpisaniem nazwy; przyciski „Usuń” na liście i w karcie. Kontenery nie idą do kosza serwera
  (nie są plikami), więc okno mówi wprost, że usunięcia nie da się cofnąć. (2) Grupowanie: przełącznik „Lista / Według projektów” w filtrach listy (wymiar `widok`, stan
  filtra wraca z „Wstecz”), karta na projekt Docker Compose z liczbami, kontenery bez projektu na końcu. (3) Woluminy: nowy odczyt `kontenery-montowania` (osobno od
  stanu, żeby nie powiększać go o dane, których strona nie potrzebuje przy każdym odświeżeniu; na drugim serwerze przez `zarzadzanie-odczyt`) z `kontenery.montowania`;
  blok „Woluminy i katalogi kontenerów” pod listą i sekcja w karcie kontenera z elementem ścieżki z paczki ścieżek (zwarty w tabeli), czyli „Otwórz w eksploratorze” dla każdej ścieżki.
  Szukany tekst listy dopasowuje też kontener, ścieżkę i miejsce w kontenerze, a filtr grupy zawęża montowania. (4) Maszyny: `uruchom-maszyne` (broker, operacja
  `start` w trybie `praca`, czekanie na gniazdo do 2 s; start w wątku w tle, jeden na strefę, wynik w dzienniku akcji), pola `wolne_gniazda` i `akcje` strefy oraz
  `uruchomiona_stad` i `mozna_pobrac_wyniki` maszyny w stanie; pobranie wyników `POST /api/maszyny/wyniki` + `GET /api/maszyny/wyniki/plik?t=…` (`wyniki_maszyn.py`:
  archiwum tar.gz w `data/wyniki-maszyn/`, jednorazowy link na 120 s) i okno „Zanim zatrzymasz maszynę” z ostrzeżeniem, polem ścieżek, „Pobierz wyniki” i „Zatrzymaj bez
  pobierania”. Decyzja: wszystko idzie przez brokera stref tym samym protokołem gniazda, którego używa polecenie `danaco-srodowisko` (jak dotychczasowe zatrzymanie),
  a nie przez wywołanie polecenia w podprocesie. Ograniczenie brokera: operacje na maszynie wykonuje tylko właściciel sesji (konto/zadanie), więc usługa (root,
  zadanie `danaco-diagnostic`) pobiera wyniki tylko z maszyn uruchomionych z tej strony; dla cudzych maszyn okno zatrzymania podaje polecenie właściciela
  (`danaco-srodowisko <strefa> pobierz … --do …`), a karta uruchomionej maszyny podaje polecenie pracy `sudo danaco-srodowisko --zadanie danaco-diagnostic …`.
  Nie zrobiono: uruchamiania i zatrzymywania całego projektu Compose, powłoki w kontenerze, dysku maszyn (pozycje audytu spoza paczki kontenerów i maszyn). (5) Standard interfejsu: blok styli
  `.kontener-montowan*` i `.maszyny-wyniki-*` na końcu arkusza, okno `#okno-wynikow-maszyny` na wspólnych klasach okna, bez `!important` i kolorów wpisanych wprost; punkty
  styku do etapu 16 (moduł „kontenery-maszyny”): `WIDOK_KONTENEROW`, `KOLUMNY_KONTENEROW`, `wierszKontenera`, `blokiProjektowKontenerow`, `blokMontowanKontenerow`,
  `sekcjaMontowanKontenera`, `pobierzMontowania`, `przyciskUruchomMaszyne`, `panelMaszyny`, `sekcjaPracyWMaszynie`, `otworzOknoWynikow`, `rysujOknoWynikow`,
  `pobierzWynikiMaszyny`, `kontekstUruchomMaszyne`; wspólne: `elementSciezki`, `wstepZarzadzania`, `pobierzOdczytZarzadzania`, `zapytaniePlikow`, `otworzOknoAkcji`,
  `przyciskAkcji`, `filtry` (wymiary), `tabela`, `tabelaStopniowa`, `blok`. (6) Testy: nowe `test_akcje_maszyn.py`, `test_wyniki_maszyn.py`, `test_serwer_maszyny.py`, przypadki
  w `test_kontenery_akcje.py` (usunięcie, montowania) i `test_maszyny.py` (pola strefy, start, wyniki, wątek startu), przeglądarkowe `przegladarka/kontenery-maszyny.cjs`
  (6 scenariuszy, atrapa `stub-maszyny.cjs`) w `test_kontenery_maszyny_przegladarka.py`; w `scenariusze.cjs` zmieniony jeden warunek (zatrzymany kontener ma „Uruchom” i „Usuń”).
  Rozmiar strony z pełnym stanem próbnym 1 757 874 → 1 783 783 B (+25,9 KB); `test_strona.py` przekracza limit 1,75 MB już na bazie (historia napraw + usługi i dzienniki + witryny i odnośniki), limit ustala koordynator.
- 10.10.2026, paczka alarmów i działań audytu zarządzania (gałąź `funkcja-alarmy-dzialania`, start ze `scalenie-wydania-3`, niewydana; audyt rozdz. 1, 7 i 8, pozycje 8 (alarmy) i 15).
  (1) Wyciszenie: akcje `wycisz-alarm` (cel `{alarm, na}`, `na` = `1h`, `4h`, `24h`, `rano` = najbliższe 8:00 czasu polskiego, nigdy dłużej niż doba; serwer sam liczy
  koniec i odrzuca wszystko dłuższe lub z przeszłości) i `zdejmij-wyciszenie-alarmu`, w `wyciszenia_alarmow.py`, wpisane do `akcje_zarzadzania`. Wyciszyć można tylko alarm
  krytyczny, bo tylko o takich idą e-mail i push. Zapis trafia na serwer, którego dotyczy alarm (plik `data/wyciszenia-alarmow.json`), a akcja na drugim serwerze idzie
  zwykłym podpisanym poleceniem; `alarmy.py` dokłada do alarmu pole `wyciszony` {od, do}, więc oba serwery i serwer rozsyłający widzą to samo ze stanu zbiorczego.
  `powiadomienia_alarmow.py` pomija wyciszone alarmy krytyczne i ich „wraca do normy”; po końcu wyciszenia trwający alarm idzie od razu. Akcje są w dzienniku akcji (źródło, alarm,
  czas, komunikat z końcem wyciszenia i opisem alarmu). (2) Historia: `historia_alarmow.py` zapisuje alarmy trwające i minione (30 dni, 500), alarm kończy się po 120 s
  nieprzerwanego braku; odczyt `alarmy-historia` na każdym serwerze, strona składa listę z obu, filtr serwera i rodzaju. (3) Karta alarmu: „Uruchom usługę” (usługa nie działa) i
  „Uruchom teraz” (zadanie) przez istniejące okno akcji, menu „Wycisz”, „Zdejmij wyciszenie”, plakietka „Wyciszony do”; szczegóły alarmu mają sekcję „Co możesz zrobić”.
  (4) Pulpit: informacje w osobnym bloku „Do wiadomości” (najwyżej 3 i link), wyciszony alarm krytyczny zostaje na liście z oznaczeniem. Blok `alarmyDzialania*`, styl `.alarmy-dzialania-*`
  (komentarz „Etap 16”, moduł „alarmy-dzialania”); punkty styku: `alarmyDzialaniaKarty` (kartaAlarmu), `alarmyDzialaniaSekcja` (widokAlarm), `alarmyDzialaniaHistoria` (trescAlarmy),
  `pobierzHistorieAlarmowGdyPotrzebna` (rysujWidok), `alarmyDzialaniaInformacje` (widokPulpit), `problemyPulpitu` zwraca {problemy, informacje}; wspólne: `przyciskAkcji`, `otworzOknoAkcji`,
  `kontekstSerwera`, `kontekstUruchomZadanie`, `kontekstAkcjiUslugi`, `wpisZarzadzania`, `pobierzOdczytZarzadzania`, `poleWyboru`, `tabelaStopniowa`. Testy: `test_alarmy_dzialania.py`,
  przeglądarkowe `przegladarka/alarmy-dzialania.cjs` (10 scenariuszy).
- 10.10.2026, paczka bezpieczeństwa audytu zarządzania (gałąź `funkcja-bezpieczenstwo`, start z `scalenie-wydania-3`, niewydana; audyt `audyt-zarzadzania.md`, rozdz. 5–8, pozycje 12 i 18).
  (1) Zapora: akcja `zablokuj-adres-w-zaporze` (`ufw insert … deny in from … to any` na początku listy swojej rodziny adresów; numer pozycji liczony jak w ufw), reguły
  DENY/REJECT zawsze usuwalne („Zdejmij blokadę”), widok portów opublikowanych przez Docker (`porty_dockera.py`, odczyt przez gniazdo, zasięg i oznaczenie „Omija UFW”) oraz
  blokady Fail2ban (`fail2ban.py`: odczyt więzień, `zdejmij-blokade-fail2ban`); odczyt `zapora` niesie sekcje `fail2ban` i `docker`. „Zablokuj adres” także na karcie wizyty.
  Bezpieczniki blokady (`ochrona_adresow.py`): źródło żądania (przekazywane też w poleceniu podpisanym dla drugiego serwera), logowania właściciela z doby, serwery Danaco (także nazwy
  domenowe i aliasy SSH rozwiązywane na IPv4 i IPv6; nierozwiązana nazwa wstrzymuje blokadę), sieć prywatna, pętla zwrotna, sieci szersze niż /16 i /48. (2) Dostęp: `dodaj-klucz-ssh`
  (walidacja własnym rozbiorem i `ssh-keygen -l -f`, zapis atomowy, kontrola po zapisie), elementy ścieżek plików kluczy, `.ssh` i `sshd_config.d`. (3) Konta: `usun-konto` (`userdel`
  bez `-r`, katalog domowy do kosza, lista kont chronionych w `konta_serwera.powod_ochrony_usuniecia`) i `ustaw-haslo-konta` (hasło w polu `sekret` żądania, w tokenie z `repr=False`,
  do systemu plikiem 0600; ContextVar `ZRODLO_ZADANIA` i `SEKRET_ZADANIA` w `akcje.py`). (4) Standard interfejsu: bloki z przedrostkiem `bezp-` na końcu stylu, bez `!important` i kolorów
  wprost; test `test_szablon_funkcje.py` pilnuje unikalności funkcji szablonu (nazwa `blokHaslaKonta` kolidowała z blokiem poczty). (5) Testy: `test_zapora_blokada.py`, `test_fail2ban.py`,
  `test_porty_dockera.py`, `test_konta_bezpieczenstwo.py`, `test_dostep_klucz.py`, `test_szablon_funkcje.py` oraz przeglądarkowe `bezpieczenstwo.cjs` (10 scenariuszy). Rozmiar szablonu
  strony 1 296 852 → 1 322 786 B (+25 934 B); strona z pełnym stanem próbnym 1 757 874 → 1 783 808 B.
- Scalenie paczek procesów i dysków, kontenerów i maszyn, bezpieczeństwa, opróżniania kosza oraz alarmów i działań w `scalenie-wydania-3`: rozmiar strony z pełnym stanem próbnym 1 890 799 B (suma przyrostów paczek: opróżnianie kosza +25,8 KB, procesy i dyski +33,0 KB,
  kontenery i maszyny +26,1 KB, bezpieczeństwo +26,2 KB, alarmy i działania +21,9 KB), limit w `test_strona.py` 1,8 → 1,9 MB.
- 10.10.2026, etap 8 planu Code CLI, zaplecze zakładki Danaco Config (gałąź `funkcja-etap-8-zaplecze`, start ze `scalenie-wydania-3`, niewydana; interfejs zamrożony do etapu 16,
  `szablon/index.html` bez zmian). Opis w README, rozdział „Danaco Config (zaplecze zakładki)”; kontrakt dla komponentu: `materialy/etapy/etap-8-zaplecze.md` planu.
  (1) usługi i dzienniki: wychwytywanie uruchomień Claude na każdym serwerze niezależnie od rejestru: zdarzenia jądra z konektora procesów (sprawdzone na żywo: `claude --version` złapane z `exe` i
  `cmdline`) plus przegląd `/proc` co 5 s; dziennik `data/danaco-config/uruchomienia/`; przeszukiwanie kodu (CLI, SDK, API, treść zaszyta) co 6 h. (2) procesy i dyski, kontenery i maszyny: rejestr miejsc z plików
  `danaco-code-cli-config`, porównanie piętnastu elementów profilu z procesem, alarmy obszaru `config` w istniejącym mechanizmie (sekcja stanu `danaco_config`), raport miejsc obu
  serwerów (odczyt `config-raport`, trasa `GET /api/danaco-config/raport`). (3) alarmy i działania: dane aktualizacji ze `stan-automatu.json`, alarmy wersji, akcje `wroc-wersje-code-cli` i
  `przypnij-wersje-code-cli`. (4) bezpieczeństwo oraz witryny i odnośniki: katalog opcji, podgląd zmiany przez `danaco-code-cli zloz --bez-proby` w nakładce, zapis z zatwierdzeniem w git, próbą Code CLI, cofnięciem przy
  błędzie, publikacją i wdrożeniem na drugim serwerze, historia z autorem i cofnięcie zmiany. Zmiany w istniejącym kodzie: `tokeny_kont.py` (wydzielone z `asystent.py` `nazwy_kont`, żeby
  uniknąć cyklu importów), sekcja `danaco_config` w `stan.py`, reguła w `alarmy.py`, wpisy w `odczyty_zarzadzania.py` i `akcje_zarzadzania.py`, trasy w `serwer.py`, wątki w `usluga.py`,
  pole `danaco_config` w `ustawienia.py`, `testy/podstawa.py` (ścieżki próbne i wyłączone przechwytywanie), `test_nazwy_akcji.py` (nazwy akcji Danaco Config dostarczy komponent zakładki w
  etapie 16; wyjątek jest zamknięty i test pilnuje, by zniknął, gdy nazwy trafią na stronę). Punkty styku dla etapu 16: etykieta obszaru alarmów `config` („Danaco Config”) w
  `OBSZARY_ALARMOW` i nazwy akcji w `NAZWY_AKCJI`.

- 10.10.2026, asystent z konfiguracji miejsca (gałąź `funkcja-asystent-miejsce`, start ze `scalenie-wydania-3`, niewydana; plan Code CLI etap 3, warunek
  „asystent diagnostyki działa na profilu z nowej konfiguracji”). (1) Proces asystenta bierze program, argumenty, zmienne i właściwości jednostki z polecenia
  `danaco-code-cli polecenie <asystent.miejsce>` (moduł `asystent_miejsce.py`, wywołanie przy każdym pytaniu i przy otwarciu zakładki modelu, ok. 0,06 s);
  usunięte `app/asystent/konfiguracja-cli` i `app/asystent/zarzadzane`, pola ustawień `claude`, `mcp_programy`, `model`, `wysilek`, `limit_czasu_s`,
  `maks_krokow` (nowe: `code_cli`, domyślnie `/usr/local/sbin/danaco-code-cli`, i `miejsce`, domyślnie `diagnostic/asystent`); instalator usuwa wycofane pola
  z żywych ustawień. (2) Usługa dokłada tylko `--system-prompt-file` z okna ustawień (`tresc.zrodlo: aplikacja`), `--session-id`/`--resume`, katalog konfiguracji
  `data/asystent/konfiguracja` w miejsce pola `CLAUDE_CONFIG_DIR`, `WorkingDirectory`, `TimeoutStopSec` oraz `MemoryMax`/`TasksMax`/`RuntimeMaxSec`, gdy miejsce
  ich nie ustawia; pamięć modelu z okna ustawień różna od `cleanupPeriodDays` miejsca daje kopię ustawień miejsca w katalogu roboczym. (3) Brak polecenia, miejsce
  niezłożone, niepoprawny wynik, brak programu, konto miejsca różne od `asystent.uzytkownik` albo argument instrukcji lub sesji w poleceniu miejsca: błąd
  `konfiguracja-asystenta` w rozmowie z przyczyną i wpis `asystent: konfiguracja Code CLI niedostępna` w dzienniku; zakładka modelu pokazuje przyczynę;
  samokontrola instalacji sprawdza miejsce. Bez powrotu do konfiguracji w programie. (4) Sesje: katalog projektu z miejsca (`diagnostic-asystent`), dawny
  `projects/asystent` przenoszony raz (względem deskryptora, bez podążania za dowiązaniem); usuwanie sesji przeszukuje wszystkie katalogi projektów.
  (5) Usługa próbna e2e nie podmienia już programu na przypięcie przedsionka (wersję wyznacza miejsce). Testy: `test_asystent.py` (atrapa `danaco-code-cli`
  w `testy/podstawa.py`: wynik, błąd, wywołania), `test_asystent_ustawienia.py`, `test_asystent_api.py`, `test_sprawdzenie.py`, `test_usluga_probna.py`,
  przeglądarkowe `asystent-ustawienia.cjs`. Różnice wiersza polecenia względem poprzedniej wersji i sprawy do decyzji: raport
  `wdrozenie-code-cli/materialy/sesja-0e4d633b/asystent-miejsce.md`.

- 10.10.2026, etap 13 planu Code CLI, część zaplecza (gałąź `funkcja-etap-13-zaplecze`, start z `scalenie-wydania-3`, niewydana; interfejs zamrożony do etapu 16): API podglądu
  i edycji repozytorium `/<serwer>/danaco-config` (decyzja Dk2). Eksplorator dawał odczyt i zapis pojedynczego pliku z kontrolą wersji, ale bez gita, więc dobudowano: wspólny moduł
  `git_repozytorium.py` (otwarcie repozytorium bez dowiązań, stan, historia pliku ze zmianą nazwy i z doklejaniem historii sprzed scalenia poddrzewa, treść w rewizji, różnica
  `git diff --no-index` jako cały plik z wierszami dodanymi i usuniętymi, zatwierdzenie jednego pliku, cofnięcie rewizji, blokada między procesami; do użycia także przez etap 8),
  `repozytorium_konfiguracji.py` (operacje `konfig-*`), `kontrola_skladni.py`, `wdrozenie_konfiguracji.py` oraz trasy `/api/konfiguracja/*`. Zmiany w istniejącym kodzie:
  `eksplorator.zapisz` podzielono na `zapisz` i `zapisz_w_katalogu` (zapis w już otwartym katalogu; zachowanie bez zmian), ustawienie `konfiguracja_git`, operacje w `__main__`
  i `pliki_serwerow`, kody błędów w `serwer.py`. Dziennik akcji używa istniejącej nazwy `pliki-zapisz` (nazw akcji nie można dopisać do strony zamrożonej do etapu 16;
  rodzaj w polu celu). Testy: `test_git_repozytorium.py`, `test_kontrola_skladni.py`, `test_repozytorium_konfiguracji.py`, `test_konfiguracja_api.py`.

- Etap 16, kroki (1) i (6): narzędzie zrzutów ekranu `app/testy/zrzuty_ekranu.py` (skrypt przeglądarki `testy/przegladarka/zrzuty.cjs`, stany `zrzuty-stany.cjs`). Z katalogu `app`:
  `python3 -m testy.zrzuty_ekranu zrob <katalog> [--procesy N] [--widoki FRAGMENT,...] [--warianty ...]` zapisuje zrzuty całej strony każdego widoku i stanu
  (trasy z `ID_OBSZAROW`, `ROZDZIALY_POMOCY`, `PODWIDOKI_PAMIECI`, panel nawigacji dla każdego z `TEMATY_NAWIGACJI`, okna, asystent, stany pusty, błędu i
  ładowania z atrapy API) w wariantach `jasny-komputer` i `ciemny-komputer` (1440×900) oraz `telefon` (390×844) jako `<widok>--<wariant>.png`;
  `... porownaj <wzorzec> <nowy> [--prog PIKSELI] [--tolerancja KANAL]` wypisuje różniące się zrzuty z liczbą pikseli i obszarem, zapisuje obrazy różnic
  (domyślnie `<nowy>/roznice`), kod wyjścia 0 tylko przy pełnej zgodności (brakujące i nadmiarowe zrzuty to niezgodność); `... powtarzalnosc <katalog>` robi
  dwa przebiegi i je porównuje. Warunki stałe: ta sama chwila w stronie (zegar Playwright) i w atrapie API (`zrzuty-czas.cjs`), losowość o stałym ziarnie,
  ruch ograniczony i animacje wyłączone, wersja programu w stopce stała, ten sam stan atrapy przed każdym zrzutem, okno dopasowane do wysokości treści przed
  zrzutem (zrzut „całej strony” zmieniał układ paneli przypiętych), czekanie na brak żądań i na stały układ, Chromium z jednym wątkiem rastrowania (bez tego brzeg plakietki pod nagłówkiem z rozmyciem tła różnił się o 1 na kanale w co trzecim zrzucie); zrzut powtarza się do dwóch identycznych z rzędu,
  widok nieustalony jest zgłaszany. Zrzutów nie commitujemy: katalog wyników leży w `$TMPDIR`. Nowy widok: dopisz trasę do list w źródłach albo stan do
  `zrzuty-stany.cjs`; po przebudowie nazwy `ID_OBSZAROW`, `TEMATY_NAWIGACJI`, `ROZDZIALY_POMOCY`, `PODWIDOKI_PAMIECI` i `rozbierzAdres` muszą zostać w którymś
  pliku `.js` szablonu (inaczej narzędzie zgłosi, której stałej brakuje). Testy: `test_zrzuty_ekranu.py` i przeglądarkowy `test_zrzuty_ekranu_przegladarka.py`.

- Etap 16, kroki (2)–(5): interfejs z komponentów (gałąź `funkcja-komponenty-s2`). `app/szablon/index.html` to wyłącznie punkt montowania (metadane, 3 warstwy ogólne
  `style/{motyw,podstawa,uklad}.css`, 74 arkusze komponentów, kontenery `data-komponent`, 72 moduły ES); każdy z 86 komponentów w `komponenty/<nazwa>/` ma
  `README.md`, arkusz z klasami `<nazwa>-*` i — gdy ma logikę — moduł; wspólne moduły w `wspolne/`. Strona powstaje przy generowaniu
  (`danaco_diagnostic/skladanie_interfejsu.py`: arkusze w jeden `<style>` bez komentarzy i wcięć, moduły w jeden skrypt, fragmenty `.html` w kontenerach), więc
  CSP, `stub-api.cjs`, otwarcie z `file://` i usługa działają jak dawniej. Zrzuty ekranu są identyczne piksel po pikselu z produkcją `83e5f3c` (wyjątek: niestabilny
  widok `stan-blad-stanu`, który różni się też na samej produkcji). Przyczyny różnic po podziale arkusza i ich naprawa: kolejność arkuszy (komponent rozszerzający element
  podstawowy musi stać po nim — kolejność odtwarza dawny arkusz), klasy modyfikatorów bez przedrostka (`alarm-krytyczny`, `tabela-problem`), wyrównanie przycisku przez zmienną
  `--przycisk-wyrownanie` zamiast reguły na cudzej klasie, reguła `[data-dopasowanie="karty"]` w arkuszu tabeli, klasy przycisków paska edytora (`edytor-przycisk`,
  `edytor-wlaczony`; zmiana w `edytor/zrodlo/wejscie.js` i w zbudowanym `edytor/edytor.js`, te same literały). Zachowany wtedy błąd produkcji (cały arkusz `alarmy-dzialania` w
  niedomkniętym `@media (max-width: 599px)`) został później naprawiony (`c6d5e20`, domknięty blok, panel działań ma zamierzony wygląd także na komputerze). `danaco-diagnostic-wydanie wydaj` uruchamia
  najpierw `danaco-straznik-interfejsu wydanie <drzewo> <commit z produkcji>` (naruszenie blokuje wydanie; test `test_wydanie_straznik.py`); do włączenia kontroli w pełnym
  zakresie projekt `danaco-diagnostic` w `danaco-config/danaco-server-config/interface-guard/projekty.json` dostaje `"przebudowany": true` po scaleniu tej gałęzi.
  Nazwy akcji Danaco Config (`config-podglad`, `zapisz-konfiguracje-miejsca`, `cofnij-zmiane-konfiguracji`, `opublikuj-konfiguracje`, `wdroz-konfiguracje-miejsca`,
  `wroc-wersje-code-cli`, `przypnij-wersje-code-cli`) są w `NAZWY_AKCJI` komponentu `historia-napraw`, wyjątek w `test_nazwy_akcji.py` usunięty. Scenariusze
  przeglądarkowe używają nowych klas (`.tabela-nazwa-wiersza`, `.kosz-tabela`, `.plakietka-krytyczne` i inne). Rozmiar strony z pełnym stanem próbnym: 1 893 801 B (po
  podziale skryptu) → 1 904 685 B (przedrostki klas i warstwy arkuszy; odjęto komentarze historyczne z modułów i komentarze oraz wcięcia z arkuszy); limit w
  `test_strona.py` 1,9 → 1,92 MB. Układ katalogu opisuje `app/szablon/README.md`.
- 10.10.2026, interfejs Danaco Config i repozytorium konfiguracji (gałąź `funkcja-zakladki-config`, start z `a61a44f`, niewydana): 16 nowych komponentów
  (`zakladka-config`, `config-*`, `repozytorium-konfiguracji`, `konfiguracja-*`, `roznice`, `rozwijany-blok`) i 7 modułów w `wspolne/` na API etapów 8 i 13 (opis w README głównym,
  rozdział „Danaco Config”, część „Interfejs”). Okno potwierdzenia (`okno-naprawy`) dostało pola `nastepne`, `poSukcesie`, `tytulSukcesu` i `tytulBledu`; podpis obszaru alarmów
  `config` to „Danaco Config”. Dane testowe widoków liczy prawdziwy kod zaplecza (`testy/dane_config.py`), a nie ręcznie pisane odpowiedzi. Brak: tworzenie, usuwanie i zmiana
  nazwy plików z interfejsu. Caddy: zapis większego pliku wymaga wpisu `/api/konfiguracja/zapisz` w `diagnostyka.caddy` (łata obok raportu `zakladki-config.md`).
  Zaplecze: `wdrozenie_konfiguracji.NARZEDZIA` według układu `danaco-config` po etapie 11 (bez `danaco-claude-code-config`; `skrypty_testow` dla `tests/danaco-hooki-testy`
  i `tests/run-tests.sh`, pełne listy testów obu katalogów); `danaco-mcp-config` nie ma jeszcze wpisu narzędzi.
  Limit rozmiaru strony w teście podniesiony z 1,92 do 2,15 MB: strona ze stanem próbnym ma 2 087 335 B (na `main` `f61df36` 1 905 635 B; nowe komponenty dodają ok. 182 KB).
- 10.10.2026, etap 19 planu Code CLI (gałąź `etap-19`, start z `83e5f3c`, niewydana; interfejs bez zmian): przeniesienie całej diagnostyki na danaco-server. Kod zaplecza bez zmian: role serwerów wynikają z ustawień (`serwer_akcji`, `haslo_modul`, `gniazdo_caddy`, `adres_publiczny`, `asystent`, `odwiedziny.search_console`). Zmienione: pliki startowe `diagnostic-config/` (danaco-server jest serwerem naprawczym; danaco-nexus tylko odczytuje stan i nie ma strony publicznej, hasła, asystenta, poczty ani powiadomień; serwery bez sieci prywatnej i nowy serwer przyjmują polecenia od danaco-server), `app/danaco-diagnostic-wydanie` (katalog projektu z nazwy serwera; testy jednostkowe, przeglądarkowe i przedsionek na serwerze innym niż danaco-nexus idą przez SSH na danaco-nexus, bo tylko tam jest Chromium: kod commita jedzie do katalogu w `$TMPDIR`, zrzuty ekranu wracają do `environments/staging/ostatni-test`), testy `test_wydanie_zdalne.py` i `test_ustawienia.py`. Przełączenie na żywo robi `danaco-diagnostyka-przenies` z repozytorium `danaco-config` (`danaco-server-config/migracje/`).
- 11.10.2026, gałąź `procesy-bez-blokad` (start z `main` = `992e18e`, niewydana): usunięte wszystkie blokady akcji zarządzania z powodu list chronionych (decyzja właściciela: „Usługa chroniona” przy `danaco-srodowiska` i jej procesach). Nowy moduł `krytyczne.py` wyznacza obiekty krytyczne dla serwera (usługi, kontenery, zadania, konta, reguły zapory, adresy, katalogi i pliki); zamiast odmowy okno dostaje pole `krytyczne` i pierwsze ostrzeżenie „Obiekt krytyczny dla serwera. <skutek>”, ryzyko wysokie, bez wpisywania słów. Zostają wyłącznie blokady techniczne (wątek jądra, zombie, szablon bez instancji, zamaskowana albo niewczytana jednostka, brak kosza, punkty montowania), wymóg zalogowania i podpisanych poleceń, polityka zakresu narzędzia uprawnień (`uprawnienia.py`), oraz ochrona przed wyścigiem (PID i czas startu, `pidfd`). Wycofane ustawienia `uslugi_chronione`, `uslugi_bez_zatrzymania`, `uslugi_bez_uruchomienia`, `kontenery_chronione`, `zadania_chronione` (instalator usuwa je z żywych ustawień). Zakończenie procesu usługi diagnostyki i zatrzymanie jej samej idą z opóźnieniem 2 s, żeby odpowiedź zdążyła wrócić. Pola stanu: procesy mają `krytyczny`, `krytyczny_rodzaj`, `niemozliwe`, `niemozliwe_rodzaj` zamiast `blokada` i `blokada_rodzaj`.
- 11.10.2026, układ danaco-services (gałąź `uklad-danaco-services` od `main` `992e18e`, niewydana; decyzja właściciela): program działa w katalogu usług każdego serwera, `/danaco-nexus/danaco-services/danaco-diagnostic` i `/danaco-server/danaco-services/danaco-diagnostic` (`app/` program, `data/` stan i dane, `index.html`, `README.md`), a dziennik akcji naprawczych w katalogu dzienników aplikacji, `/<serwer>/danaco-services/logs/danaco-diagnostic/production` (nowe ustawienie `katalog_logow`, brak = `<wyjscie>/logs`); projekt (repozytorium, drzewa robocze, wydania, przedsionek) zostaje tylko na danaco-server. Instalator: domyślne wyjście w katalogu usług, dawne `/<serwer>/danaco-diagnostic` (układ z programem w katalogu głównym serwera) przechodzi tam razem z danymi i dziennikiem akcji; przeniesienie jest ponawialne, scala istniejący szkielet nowego katalogu (opis wdrożony z konfiguracji przed instalacją), niczego nie nadpisuje, a ta sama opcja `--wyjscie <dawny katalog>` je cofa; zdalne wdrożenie ustala katalog drugiego serwera w jego katalogu usług. Samokontrola sprawdza katalog dziennika akcji z ustawień, strażnik ścieżek eksploratora chroni `app/`, `data/`, `index.html` i `README.md` usługi oraz katalogi `logs/danaco-diagnostic`, eksplorator uprawnień wyłącza z działań także dziennik akcji poza wyjściem, usługa próbna przedsionka ma własny dziennik akcji (produkcyjny nie dostaje wpisów z testu), narzędzie wydań zna projekt tylko na danaco-server i pokazuje komunikaty o przeniesieniu. Cofnięcie wydania (`danaco-diagnostic-wydanie cofnij`) instaluje poprzednią wersję w poprzednim miejscu (jej instalator rozpoznaje katalog usług jako dawny i przenosi dane z powrotem; narzędzie usuwa przed tym pole `katalog_logow`, którego poprzednia wersja nie zna).
- 11.10.2026, gałąź `uklad-danaco-services`, osobny commit: zapasowa mowa lokalna asystenta przez sąsiada (ustawienie `asystent.mowa.mowa_serwer`): rozpoznawanie `faster-whisper` i Piper na serwerze bez katalogu programów Danaco (danaco-server) uruchamia przez SSH danaco-nexus tak jak ffmpeg (`cd0a427`): stałe polecenie z `timeout`, dane na standardowym wejściu i wyjściu (moduł `mowa_zdalna.py`), samokontrola `sprawdz` sprawdza programy na sąsiedzie.
- 11.10.2026, potwierdzenia bez przepisywania słów (gałąź `bez-wpisywania-potwierdzen`, start z `992e18e`, niewydana). Decyzja właściciela: żadna czynność w programie nie wymaga wpisania słowa, nazwy ani adresu, żeby ją potwierdzić (dotąd m.in. „opróżnij”, „zakończ”, „klucze”, „usuń klucz”, „usuń regułę”, „cofnij”, nazwa serwera, konta, kontenera, usługi i katalogu, numer portu, adres). Wpisy poniżej w tym dzienniku, które mówią o wpisywaniu słów (m.in. wpis z 10.10.2026 o `kosz-oproznij`), opisują stan sprzed tej zmiany. Zaplecze: z opisu akcji (`opis_akcji.OpisAkcji`, `akcje._opis_przygotowania`, `zarzadzanie_uslugami.Przygotowanie`) zniknęło pole `potwierdzenie_dodatkowe` (funkcja `potwierdzenie_wpisem`, stałe `POTWIERDZENIE_KLUCZY`, `POTWIERDZENIE_USUNIECIA_KLUCZA`, `zakonczenie_grup.potwierdzenie` i `SLOWO_POTWIERDZENIA`), token akcji (`uwierzytelnianie.Token`, `wydaj_token`) nie niesie wymaganego tekstu, `akcje.wykonaj` przyjmuje `{"token", "haslo"}` i ignoruje dawne pole `potwierdzenie`, kod błędu `potwierdzenie-niezgodne` nie istnieje; `kosz_wpisy.oproznij(glowny)` nie sprawdza słowa (`SLOWO_OPROZNIANIA` usunięte), a `konto_usun` i `domena_usun` poczty nie porównują adresu ani nazwy. Zostały: logowanie hasłem właściciela, hasło w oknie dla wywołań bez sesji, podpisane polecenia między serwerami, ochrony i odmowy (konta, usługi i kontenery chronione, reguły zapory, ścieżki) oraz echo ścieżki pliku w `potwierdzam_plik_krytyczny` i `potwierdzam` (ustawia je strona po kliknięciu „Zapisz mimo to” albo po zaznaczeniu pola wyboru, nikt niczego nie przepisuje). Interfejs: okno naprawy (`okno-naprawy`) nie ma pola „Potwierdzenie dodatkowe” — zostają opis, ryzyko, możliwość cofnięcia, ostrzeżenia, odliczanie, „Anuluj” i przycisk czynności; panel „Opróżnij cały kosz” (`kosz`) ma ostrzeżenie z liczbą wpisów oraz przyciski „Opróżnij kosz na stałe” i „Anuluj”; usunięcie konta i domeny w Poczcie ma ostrzeżenie i przyciski „Usuń … na stałe” i „Anuluj”; opisy przycisków i pomoc nie mówią już o wpisywaniu. Testy: asercje na `potwierdzenie_dodatkowe` zastąpione sprawdzeniem, że pola nie ma, a wykonanie przechodzi bez potwierdzenia i ignoruje dawne pole; atrapy `stub-api.cjs` i `stub-sesje.cjs` nie wymagają słowa, scenariusze przeglądarkowe sprawdzają brak pola do wpisywania i że samo otwarcie okna niczego nie wykonuje.
- 11.10.2026, gałąź `wydanie-wspolne` (polecenie koordynatora 03:58): (1) zakończenie procesu, którego już nie ma: stan drugiego serwera to migawka starsza o ponad minutę, a procesy pracy w tle żyją 48 s–2 min, więc kliknięcie „Zakończ” trafiało w proces z przeszłości (12 z 26 prób na danaco-nexus kończyło się `cel-zmienil-sie`). Przygotowanie zakończenia czyta świeżą tabelę procesów serwera docelowego (także zdalnie) i przy zniknięciu procesu zwraca `proces-zakonczony` (409); okno pokazuje wtedy fazę „Proces już się zakończył” zamiast „Naprawa się nie udała”, a `komunikacja.js` (`oznaczProcesZakonczony`, `usunZakonczoneZeStanu`) usuwa proces z każdego stanu do następnej migawki (do 5 minut), zeruje wyszukiwanie procesów i odświeża stan od razu. (2) Usunięcie poza koszem: odczyt listy (`pliki lista`) oznacza wpisy `poza_koszem`, więc strona od razu pokazuje ostrzeżenie „usunięcie jest trwałe i nie da się go cofnąć” i przycisk „Usuń trwale” (też przy zaznaczeniu wielu wpisów i w oknie właściwości); pytanie `bez-kosza` bez `trwale` nie jest już zapisywane w dzienniku akcji jako odmowa.
- 11.10.2026, gałąź `wydanie-wspolne` (usterki z audytu klikanego): (1) po „Zapisz” w edytorze lista katalogu pobiera się od nowa (`edytor.js` zeruje `app.pliki.klucz`); (2) lista kosza (`kosz_wpisy.lista`) zostawia najnowsze wpisy (kopiec po czasie z nazwy wpisu, odczyt samych nazw bez `stat`; kosz danaco-nexus z ok. 550 tysiącami wpisów czyta się w ok. 4 s), odpowiedź niesie `pasuje` i `szukaj`, a przycisk „Szukaj w całym koszu” przeszukuje po nazwie wszystkie wpisy; (3) kopie zapasowe tuż po starcie usługi pokazują „Wczytuję punkty przywracania…” (`wczytywanie` w stanie początkowym); (4) elementy Danaco Config oznaczone w odcisku „nie dotyczy: ustala aplikacja” (tryb uprawnień, narzędzia, model, wysiłek Huba i Console) mają wynik `nie_dotyczy`, także w miejscu bez uruchomień; (5) nowy odczyt `procesy-zywe` (numer i czas startu każdego żywego procesu): widoki procesów, procesora i pamięci co 15 s oraz po komunikacie „Proces już się zakończył” porównują z nim migawkę stanu i usuwają z niej wszystkie procesy, których już nie ma.
- 11.10.2026, gałąź `naprawy-asystent` (start z `3232556`, niewydana; zgłoszenie właściciela: „nie działa rozmowa głosowa z modelem, model praktycznie w ogóle się nie uruchamia”). Rozpoznanie na żywo: kod produkcji `366f9bf` i kod gałęzi na instancjach próbnych (kopia prawdziwych ustawień, Chromium na danaco-nexus z fałszywym mikrofonem i plikiem WAV z polskim pytaniem). Dowody: `/danaco-server/danaco-projects/danaco-diagnostic/dowody-naprawy-asystenta/`. Ustalenia: (1) do wydania `366f9bf` (02:25) rozmowa głosowa nie działała (`/api/asystent/glosy`: `'FfmpegZdalny' object is not callable`, potem `ffmpeg: FileNotFoundError` na danaco-server) i wydanie już to naprawiło, o 14:27 właściciel prowadzi na produkcji rozmowę głosową z `glos=True`; (2) po zmianie nazwy serwera MCP na `danaco-programs` (konfiguracja miejsca, 11.10 07:03) instrukcja domyślna, instrukcja zapisana przez właściciela w `data/asystent/instrukcja.txt`, opisy kroków i dziennik akcji znały tylko `danaco-programy`, więc model dostawał polecenie korzystania z serwera, którego nie ma (naprawa: `NAZWA_SERWERA_PROGRAMOW`, dawna nazwa rozpoznawana, w zapisanej instrukcji podmieniana przy składaniu); (3) czas pamięci modelu z okna ustawień (właściciel ustawił 360 dni) dawał kopię ustawień miejsca `/run/danaco-diagnostic/asystent/ustawienia-cli.json` i alarm „Miejsce diagnostic/asystent działa inaczej niż jego konfiguracja” (naprawa: proces zawsze dostaje plik miejsca, czas pamięci egzekwuje program przez `wiek_sesji_cli_s` i `usun_sesje_cli`, widok ustawień podaje `model.pamiec_dni`, okno ostrzega o dłuższym czasie niż w miejscu); (4) wydanie dopisywało do żywych ustawień tylko brakujące klucze najwyższego poziomu, więc `asystent.mowa.mowa_serwer` (zapasowa mowa lokalna przez danaco-nexus) nie trafiłby na produkcję, a przy niedostępnym Google rozmowa głosowa nie miałaby odpowiedzi (naprawa w `danaco-diagnostic-zainstaluj`, test `test_nowe_pola_sekcji_asystenta_trafiaja_do_istniejacych_ustawien`; ta sama zasada w `testy/e2e/usluga_probna.py`); (5) wpis „odpowiedź nieudana” nie podawał przyczyny (nieudany start jednostki, kod 200, wyglądał jak „model się nie uruchamia”): dziennik ma teraz `kod=` i `powod=` (wynik z błędem, stderr Code CLI i `systemd-run`, opis kodów 127/200/203/216/217/226). Sprawdzenie prawdziwą drogą: tekst, głos (Google przez ffmpeg na danaco-nexus, odpowiedź modelu, mowa zwrotna odtworzona w przeglądarce) i głos bez klucza Google (faster-whisper i Piper na danaco-nexus przez SSH) dały prawdziwe odpowiedzi modelu; obok siebie widać proces produkcji z `--settings /run/danaco-diagnostic/asystent/ustawienia-cli.json` i proces gałęzi z plikiem miejsca. Poza kodem diagnostyki (konfiguracja miejsca w `danaco-config`): `cleanupPeriodDays` miejsca `diagnostic/asystent` = 30, więc czas pamięci modelu dłuższy niż 30 dni z okna ustawień nie zadziała, dopóki miejsce nie ustawi ≥ 365 (`pamiec.dni` w `profile.json`); konfiguracja złożona z `57f3f36`, a repozytorium ma nowsze `2c0712a` (alarm „niezłożone”: `danaco-code-cli zloz diagnostic/asystent` na obu serwerach); przydział programów miejsca ma 88 pozycji i nie zawiera programów mowy (asystent nie znajduje `piper`).
- 11.10.2026, gałąź `naprawy-procesy` (polecenie: „nie można kończyć procesów, są poblokowane niektóre opcje”; stan: niewydane): (1) przyczyna odmów `cel-zmienil-sie` z dziennika (12 prób 01:50–02:02 na produkcji `aae13af`): kliknięty proces już nie istniał. Wiek procesów w chwili kliknięcia z czasu startu: 27–63 s dla ośmiu z dziesięciu (krótkie procesy nexusa), jeden 7 min i jeden 1,9 h; jednostki startu w stanie i w akcji są te same (pole 22 `/proc/<pid>/stat`), piaskownica jednostki (`ProtectSystem=full`, bez `ProtectProc`/`hidepid`/`PrivatePIDs`) niczego nie ukrywa, polecenie podpisane server→nexus działa (instancja próbna, prawdziwe polecenie przez HTTP). Odtworzone na wydaniu produkcyjnym: proces próbny obciążający procesor, widoczny na liście stanu, kończy się sam, klik w wiersz daje „Naprawa się nie udała — Ten proces już nie istnieje albo jego numer dostał inny program”; trwający proces z wyszukiwarki kończy się poprawnie. (2) Tożsamość procesu sprawdza świeży odczyt jednego numeru z `/proc/<pid>/stat` (`procesy.sprawdz_tozsamosc`) przed otwarciem uchwytu pidfd i po nim, nie wiek stanu ani tabela wszystkich procesów; dwie jawne odpowiedzi: `proces-zakonczony` (numeru nie ma) i nowy `numer-przejety` (numer dostał inny program, komunikat nazywa go i mówi, że nic nie zakończono); okno strony pokazuje oba jako informację i odświeża listę; dotyczy też zakończenia sesji Claude. (3) Zadania: wyłączenie timera włączonego tylko do restartu (`enabled-runtime`) kończyło się „nadal jest włączone”; teraz dodatkowo `disable --runtime`. (4) Scenariusz e2e (`testy/e2e/scenariusz.cjs`) dostosowany do usuwania poza koszem po ostrzeżeniu (trwale, bez odmowy). Sprawdzone przeglądarką Chromium na instancji próbnej na obu serwerach: zakończenie, wymuszenie po 10 s, usługa (uruchom, uruchom ponownie, włącz, wyłącz, zatrzymaj), kontener (zatrzymaj, uruchom, uruchom ponownie, usuń), zadanie (uruchom teraz, wyłącz, włącz), pliki i kosz (scenariusz e2e). Nie zmieniono: odmowy uprawnień plików poza drzewami danych, w katalogu usługi diagnostyki i w kluczach SSH (chronią dostęp do serwera i samą diagnostykę), usunięcia kontenera tylko zatrzymanego, braku akcji na kontenerze wstrzymanym oraz blokady przycisków przy serwerze bez łączności; uzasadnienie w raporcie zlecenia.

- 11.10.2026, gałąź `debug-czesc-3` (od `e2dfc41`, niewydana; część 3: asystent i mowa, Danaco Config, poczta, strony i witryny, odwiedziny). Przeczytane w całości: zaplecze (ok. 15,6 tys. linii) i interfejs części 3 (ok. 8 tys. linii); postęp wiersz po wierszu w `robocze/debug-czesc-3/postep.md` sesji d606bd24. Usterki naprawione (każda osobnym commitem): (1) załączniki asystenta, wyścig dwóch zapisów o ten sam numer pliku dawał błąd 500 (test); (2) odwiedziny, kubełki godzinowe agregatów liczone jako godziny od północy, więc w dni zmiany czasu etykiety były przesunięte o godzinę, a dzień miał 25 kubełków; teraz godzina zegara czasu polskiego (`godzina_scienna`, test `test_odwiedziny_godziny.py`; agregaty dawnych dni zmiany czasu zostają ze starymi etykietami); (3) `config_zapis`, nieodpowiadający git przy cofaniu nieudanej zmiany dawał wyjątek zamiast komunikatu „UWAGA: nie udało się cofnąć” (test); (4) asystent, odmowa HTTP usługi w rozmowie głosowej zostawiała fazę „Przetwarzam…” bez powrotu do słuchania, a urwany strumień nie miał opisu; (5) dyktowanie, podwójne kliknięcie mikrofonu otwierało drugi niezwalniany strumień; (6) Danaco Config › Raport, kolumna „Limit” kont wypisywała „[object Object]”; (7) repozytorium konfiguracji, okruszki nagłówka przekazywane pod złym polem. Sprawdzenie prawdziwą drogą: instancja próbna z kopią prawdziwych ustawień (port 9231, Chromium na danaco-nexus): rozmowa tekstowa z dwiema odpowiedziami modelu, wszystkie zakładki Danaco Config, poczta (tylko odczyt), strony, witryny, odwiedziny (instancja 613 odwiedzin ludzi z 7 dni wobec 614 w bazie produkcji; różnica to chwila zbierania) i widok 400 px, bez błędów JS i odpowiedzi 4xx. Testy: 3568, 4 błędy w `test_uprawnienia*` (`setxattr`, piaskownica, znane). Nie sprawdzono: rozmowy głosowej w tym przebiegu (wcześniejszy dowód w `dowody-naprawy-asystenta`), scenariusza `scenariuszStanow` (Danaco Config w Chromium), zapisu do repozytorium próbnego z przeglądarki.
- 11.10.2026, gałąź `funkcja-silnik-panel` (sesja `e12d41a6`, stan: w toku, niewydane): „Code CLI w panelu Danaco Config” — polecenie właściciela, by każda pozycja konfiguracji Code CLI (1178 pozycji z `opcje/code-cli.json`, dawniej `opcje/silnik.json`: zmienne, ustawienia, flagi, narzędzia, hooki, pola miejsca) była ustawialna z zakładki Danaco Config dla każdego miejsca, z wartościami startowymi z wyborów właściciela. Zakres: adresy pól `code-cli:<id>`, odczyt i zapis dziewięciu plików miejsca (`profile.json`, `zmienne.json`, `ustawienia.json`, `flagi.json`, `narzedzia.json`, `hooki.json`, `skille.json`, `instrukcja.json` i opcjonalnego `polityka.json` z polityką zarządzaną; pozycja ma poziom „miejsce” albo „polityka”, nigdy oba), blokady i wartości zakazane z katalogu, sekcja „Code CLI” w ekranie miejsca; miejsca w dawnym układzie tylko do odczytu. Kontrakt: `dokumentacja/code-cli-panel-kontrakt.md`. Podział pracy: agent A — `config_katalog.py`, `config_zmiany.py` i `testy/test_config_code_cli_katalog.py`; agent B — `config_rejestr.py`, `config_nakladka.py`, `config_zapis.py` (trasy w `serwer.py` tylko w razie potrzeby), `testy/test_config_code_cli_zapis.py` i dane nowego układu w `testy/dane_config.py`; agent C — komponent `config-code-cli` z jednym wpisem montującym w `config-miejsce` i scenariusz przeglądarkowy. Zależność: układ ośmiu plików, składanie w `danaco-code-cli` i przeniesienie miejsc wprowadza sesja `2e61e2b8` (schemat `dokumentacja/danaco-code-cli-config/schemat-konfiguracji-miejsca.md`); do czasu przeniesienia panel czyta miejsca w obu układach. Do zrobienia po agentach: pełny zestaw testów, kontrola prawdziwą drogą w przeglądarce, jedno wydanie po całym zleceniu.

- 11.10.2026, audyt i domknięcie (gałąź `wydanie-naprawy` od `audyt-baza` `9b0b916`, integracja gałęzi wykonawców; niewydana, wydanie jedno po całości). Scalone w kolejności: `audyt-e3`, `audyt-e2`, `audyt-e1`, `audyt-e4`, `funkcja-silnik-panel` (4 konflikty rozstrzygnięte z zachowaniem obu stron: `config_zapis.py`, `config_zgodnosc.py`, README modułów, ten plik; decyzje w `docs/audyt/e5.md`). Zawartość gałęzi: (wykonawca alarmów, zasobów i usług) początek alarmu po restarcie z historii, kontenery adresowane identyfikatorem, opis wyciszenia „do rana”, przywracanie z kopii bez dodatkowego zaznaczenia przy pliku krytycznym (zasada rejestru ograniczeń: okno ze skutkami zamiast blokady), rozpoznanie sesji aplikacji Claude, krótszy cache tytułów sesji, montowania przy przeniesionym Dockerze; (wykonawca eksploratora, uprawnień i poczty) ostrzeżenie zamiast twardej odmowy zmiany praw poza drzewami danych (sprawa otwarta o prawa plików, rozstrzygnięta jako ostrzeżenie) i dowolne istniejące konto lub grupa, prawa 0600 dla wysyłanych plików z sekretami, opis skutku dla wpisów krytycznych przy usuwaniu i przenoszeniu zaznaczonych, usuwanie obcego klucza SSH i blokada szerokiej sieci z ostrzeżeniami; (wykonawca stron, odwiedzin i asystenta) strony i usługi (podwójna kropka, nazwy hostów nie do zakodowania, zapis atomowy), koniec śladu błędu asystenta, narzędzia katalogów repozytorium konfiguracji według układu repozytorium, „Nowy plik”, wynik testów przy cofnięciu, odnośnik do edycji modelu asystenta, komunikat 413 z Caddy; (wykonawca rdzenia, akcji i narzędzia wydań) dziennik uruchomień z limitem rozmiaru pliku doby i zwartymi rekordami pomocniczymi, zwolnienie miejsca w limicie połączeń przy błędzie wątku, narzędzie wydań z opcją `wydaj --bez-testow`, kontrolą produkcji i powrotem z alarmem; (`funkcja-silnik-panel`) sekcja Code CLI zakładki Danaco Config i edytory instrukcji, MCP i programów, polityki serwera i nowego miejsca. Zmiany integratora w plikach wspólnych: usunięty parametr `potwierdzam_plik_krytyczny` z zapisu pliku (edytor działa jak przywracanie z kopii), ostrzeżenia usunięcia obcego klucza w oknie akcji, trasa `POST /api/konfiguracja/usun` i przycisk „Usuń plik” w repozytorium konfiguracji (plik do kosza serwera albo, poza zakresem kosza, tylko w historii git; odmowa przy niezatwierdzonych zmianach; cofnięcie z historii), router widoków w `wspolne/widoki.js`, usługa próbna podmienia program poczty, zadań i odczytów na testowany kod i zapisuje dzienniki operacji w swoim katalogu, nieużywane kody błędów usunięte z `STATUSY_BLEDOW`. Do repozytorium włączone wykazy i dokumentacja konfiguracji Code CLI sesji 16aa8826 (`dokumentacja/danaco-code-cli-config/`, dwa wykazy w `diagnostic-config/`); łatka `k16-publikacja-panelu.patch` nie jest stosowana (zasada rejestru ograniczeń: zakres tylko program diagnostic, bez zmian w danaco-config). Commit `292c55a` z `funkcja-odwiedziny` ma treść już w bazie. Układ projektu: `przekazanie-sesji-napraw.md` i `dowody-naprawy-asystenta/` przeniesione do `docs/` (zasada rejestru ograniczeń: układ projektu danaco-diagnostic). Sprawdzenie prawdziwą drogą na instancjach próbnych obu serwerów (porty 9440–9441, kopia danaco-config w `/run/diag-audyt-e5`, bez zapisu do produkcji): `docs/audyt/e5.md`. Testy nieuruchamiane (jedyny przebieg w etapie debugowania przez czytanie).
- 11.10.2026, etap debugowania przez czytanie (wykonawca debugowania, gałąź `wydanie-naprawy`; niewydane): pola „Rozumiem ryzyko” i „Zapisz mimo błędu składni” usunięte z repozytorium konfiguracji (ostrzeżenie w oknie i przycisk, bez blokady; zasada rejestru ograniczeń: okno ze skutkami zamiast blokady); powrót do poprzedniej wersji po nieudanej kontroli produkcji odporny na wyjątki i zawieszone połączenia SSH (limity czasu, alarm także przy nieudanym cofnięciu), kody `brak-kosza` i `inny-dysk` zwracają 409, pliki stanu asystenta powstają od razu z prawami 0640, limit rozmiaru strony w teście 2 300 000 B (panel Code CLI dodał 126 743 B), README uprawnień plików zgodne z ostrzeżeniami zamiast odmów. Szczegóły i wstrzymania: `docs/audyt/e6.md`.
- 12.10.2026, domknięcie wstrzymań (gałąź `domkniecie-wstrzyman` od `main` `da167c6`; niewydane): widok Sieć ma przycisk „Uruchom tunel ponownie” (akcja `uruchom-ponownie-tunel`) i odnośnik do zapory, Ostatnia godzina i Dzienniki mają odnośniki do obszarów, w których zarządza się przyczyną (zasada rejestru ograniczeń: zarządzanie w każdej zakładce); usuwanie rozmów asystenta przenosi sesje Code CLI do kosza serwera (`asystent_rozmowy.przenies_do_kosza`; zasada rejestru ograniczeń: kasowanie wyłącznie przez kosz); etykieta ryzyka „Zapis mimo błędu składni”; repozytorium konfiguracji zna narzędzia katalogu `danaco-mcp-programs-config`. Sprawdzone na instancjach próbnych obu serwerów, testów nie uruchamiano; strona 2 245 195 B (limit 2 300 000 B). Szczegóły: `docs/audyt/e6-c2.md`.
