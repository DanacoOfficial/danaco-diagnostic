# Raport weryfikacji obszaru: usluga-i-akcje

| Pole | Wartość |
|---|---|
| Gałąź | `diagnostyka-dokonczenie-usluga-i-akcje` (worktree `/danaco/cache/konta/admin/tmp/diagnostyka-dokonczenie/usluga-i-akcje`) |
| Punkt wyjścia | `12c79c4` (gałąź integracyjna), wykonawca: `d881b95`, `5c6bc0a` |
| Commity weryfikatora | `1c6cbfe`, `ca66292`, `04a3c5f`, `feff5ee` (ostatni) |
| Testy | `cd <worktree>/diagnostyka && /usr/bin/python3 -m unittest discover -s app/testy -t app` → **258 OK** (2 pominięte, poza obszarem: test przeglądarkowy i WireGuard jako root) |
| Próbne scalenie 4 gałęzi | HEAD + `zbieranie-uslug` 0342f1b + `zbieranie-systemu` 4cb252b + `interfejs` 4f82ef4: bez konfliktów, **275 OK** |
| Zmiany | wyłącznie `diagnostyka/`, bez wypychania; `main` (c32879a) i wdrożenie produkcyjne nietknięte |

## Wynik w skrócie

- Obszar nadaje się do scalenia i wdrożenia. Dwie usterki istotne (hałas SSH w dzienniku drugiego serwera, omijanie
  limitu prób hasła równoczesnymi próbami) i dziesięć drobnych naprawione; trzy drobne zostają (U13–U15).
- Deklaracje wykonawcy: zamiana `runuser` na `setpriv` działa i usuwa wpisy `pam_unix(runuser)` po stronie
  wysyłającej — potwierdzone. Twierdzenie „bez hałasu PAM” było niepełne: każde odpytanie sąsiada nadal otwierało
  nowe połączenie SSH, które po stronie odbiorcy dawało ok. 10 wpisów dziennika co 15 s (U1). Przyczyna źródłowa
  podana przez wykonawcę jest prawdziwa: `wg-danaco` nie istnieje na żadnym serwerze, więc HTTP do sąsiada nie ma
  trasy, a kod poprawnie zaczyna od HTTP.
- Wykonawca nie testował drogi SSH w działającej usłudze (jego instancja miała `"sasiedzi": []`); zrobiłem to na
  własnej instancji (odczyt stanu produkcyjnego danaco-server przez `cat`, bez zmian).

## Usterki

### U1 — istotna, naprawiona: zapasowa droga SSH zaśmiecała dziennik drugiego serwera
Dowód: dziennik danaco-server w 3 min — 34 połączenia SSH z nexusa, każde to ok. 10 wpisów (`sshd-session: Accepted
publickey`, `pam_unix(sshd:session) opened/closed`, `systemd-logind: New session/Removed session`, `session-N.scope`
start/stop, `Received disconnect`). Wykonawca usunął tylko 2 wpisy `runuser` na odpytanie po stronie wysyłającej.
Naprawa (`sasiedzi.py`, `usluga.py`): usługa trzyma jedno połączenie `ssh -N -o ControlMaster=yes` z gniazdem
sterującym `<katalog_stanu>/ssh-<konto>/<serwer>` (katalog 0700, właściciel konta SSH), uruchamiane przez `setpriv`
jako proces potomny usługi; odpytania i polecenia podpisane idą jego kanałami (`-o ControlMaster=no`). Połączenie:
zestawiane od nowa po zerwaniu (`ServerAliveInterval=15`, `ServerAliveCountMax=2`, usunięcie pozostałości gniazda),
kończone, gdy znów działa HTTP, i przy zatrzymaniu usługi. Gdy nie da się go zestawić albo ścieżka gniazda
przekracza 90 bajtów — polecenie idzie osobnym połączeniem jak dotąd (wpis błędu raz na 10 min). Polecenia
jednorazowe (`stan --zbiorczy`) zostają przy osobnym połączeniu.
Sprawdzenie na żywo (instancja 127.0.0.1:18983 jako root, sąsiad danaco-server tylko przez SSH): próbkowanie co
50 ms przez 75 s — jedno połączenie TCP (jeden port) przez cały czas; na danaco-server dokładnie 1 wpis
`Accepted publickey` dla tego portu i 1 sesja PAM na ponad 5 odpytań; stan sąsiada świeży (`droga: ssh`,
opóźnienie 15–48 ms zamiast ok. 137 ms); proces `ssh -N` chroniony przed zakończeniem ze strony („To usługa
diagnostyki albo jej proces pomocniczy…”); po zatrzymaniu instancji proces i gniazdo znikają (zatrzymanie 0,2 s);
brak wpisów `runuser` od instancji. Odrzucony wariant `ControlPersist` (proces w tle, rodzic PID 1): na liście
procesów wyglądałby jak „główny proces usługi danaco-diagnostyka.service” z wysokim ryzykiem.

### U2 — istotna, naprawiona: limit prób hasła omijany próbami równoczesnymi
Dowód: 20 jednoczesnych prób z błędnym hasłem z jednego adresu (każda z własnym tokenem) → 13 sprawdzeń hasła
(`zle-haslo`) i 7 odmów, czyli ponad limit 5 na adres i 10 łącznie. Przyczyna: sprawdzenie blokad i zapis błędu nie
były niepodzielne względem samego sprawdzenia hasła.
Naprawa (`uwierzytelnianie.py`): sprawdzenia hasła idą po kolei (blokady → hasło → zapis wyniku pod jedną blokadą;
zwłoka 2 s po błędzie poza nią). Po naprawie na żywo: 5 `zle-haslo`, 15 `za-duzo-prob`. Testy: 12 prób z jednego
adresu → 5/7; 16 prób z 4 adresów → 10/6 (oba padają na starym kodzie).

### U3 — drobna, naprawiona: `przygotuj` przy blokadzie bez czasu odblokowania, token z zablokowanego adresu
Dowód: po 10 błędach łącznie `przygotuj` → `429 za-duzo-prob`, `odblokowanie: None` (uzupełnienia kontraktu
wymagają pola); z zablokowanego adresu `przygotuj` wydawało token, odmowa przychodziła dopiero po wpisaniu hasła.
Naprawa (`akcje.py`, `uwierzytelnianie.sprawdz_blokady` publiczne): `przygotuj` najpierw sprawdza blokady. Na żywo:
adres → `429` z `odblokowanie` +15 min; łącznie → `429` z `odblokowanie` +60 min, `akcje_mozliwe=false`. Strona
obsługuje to już przy przygotowaniu (okno „zablokowane” z godziną). Zmieniony test
`test_limit_prob_daje_429_z_czasem_odblokowania` (przestał przechodzić przez zmianę; sprawdza teraz oba przypadki).

### U4 — drobna, naprawiona: odmowy przed walidacją akcji nie trafiały do dziennika
Dowód: 69 sprawdzeń odmów → tylko 23 wpisy zdarzeń; nie było śladu po obcym `Origin`, złym formacie, nieznanej akcji,
nieznanym serwerze, wstrzyknięciach w parametrach ani po odrzuconych poleceniach podpisanych (zły podpis,
powtórzenie, przeterminowanie). Kontrakt: „każde `przygotuj`, wynik hasła, wykonanie i wynik”.
Naprawa (`serwer.py`, `akcje.py`): wpis `ostrzezenie` z `zrodlo` i `wynik=odmowa:<kod>`, a gdy żądanie je ma —
z `akcja`, `serwer`, `cel` (wartości > 200 znaków skracane); nowe zdarzenie `polecenie-podpisane` dla odrzuconych
poleceń między serwerami (także odmów na poziomie trasy `/api/wewnetrzne/akcja`). Znak nowego wiersza w wartościach
jest zapisywany jako `\n` (bez wstrzyknięcia wierszy).

### U5 — drobna, naprawiona: `Content-Length` z cyframi Unicode dawał 500
Dowód: `Content-Length: ²` → `HTTP 500 blad-wykonania` i wpis `zrodlo=http:/api/akcje/przygotuj blad=ValueError`
(`str.isdigit()` przepuszcza `²`). Naprawa: same cyfry ASCII → `400 zle-zadanie` (obie trasy POST z treścią).

### U6 — drobna, naprawiona: walidacja przepuszczała koniec wiersza i cyfry spoza ASCII
Dowód: `"danaco-x.service\n"` → 409 zamiast 400 (`re.match` z `$` dopuszcza końcowy `\n`), `"linux\n"` jako strefa
przechodziło walidację, `start: "²"` przechodził. Bez skutków wykonawczych (argv bez powłoki, dalsze sprawdzenia
odrzucały), ale walidacja była nieścisła. Naprawa: `fullmatch`, `isascii() and isdigit()` → `400 zle-zadanie`.

### U7 — drobna, naprawiona: czas `NaN` w poleceniu podpisanym przechodził okno czasu
Dowód (`wykonaj-podpisane` jako root, klucz próbny): treść z `"czas": "nan"` i poprawnym podpisem → przyjęta
(`abs(x - nan) > 30` jest fałszem); po 120 s taki nonce można by powtórzyć. Wymaga klucza, więc tylko wzmocnienie.
Naprawa: czas musi być liczbą skończoną (`nan`, `inf`, `-inf` → `zrodlo-niedozwolone`).

### U8 — drobna, naprawiona: opis ryzyka zakończenia procesu nie mówił, skąd poziom (wymaganie nr 2)
Dowód: zwykły proces „Średnie ryzyko — proces nie jest głównym procesem żadnej usługi ani kontenera.”, sierota
„Niskie ryzyko — …” z tym samym tekstem. Naprawa (`akcje.py`): powód zależny od klasyfikacji — sierota, zapomniany,
zatrzymany, wiszący, zwykły działający proces („może być komuś potrzebny; program, do którego należy, może przestać
działać poprawnie”); przy skutku dla usługi/kontenera bez zmian.

### U9 — drobna, naprawiona: testy pisały do dziennika systemowego pod identyfikatorem usługi
Dowód: po przebiegu testów w `journalctl -t danaco-diagnostyka` wpisy w rodzaju `zrodlo=uslugi blad=BladPolecenia`,
`zrodlo=haslo-modul … diag-test-…`, `start … nasluch=127.0.0.1:<port> wyjscie=…/diag-test-…`, `zatrzymanie`
(wyglądają jak błędy produkcji). Naprawa: `testy/__init__.py` podstawia odbiorcę bez zapisu; test sygnałów uruchamia
prawdziwy proces usługi z wyciszonym dziennikiem (`runpy`). Po naprawie: 0 wpisów z testów.

### U10 — drobna, naprawiona: każdy przebieg `test_usluga` zostawiał katalogi w `$TMPDIR`
Dowód: 148 katalogów `$TMPDIR/diag-test-*/b/stan/stan.json`; `Usluga.zatrzymaj()` nie czekała na wątki, więc próbka
kończona po zatrzymaniu zakładała na nowo usunięty katalog. Na osobnym `TMPDIR`: przed naprawą 5 katalogów po
jednym przebiegu, po naprawie 0. Naprawa (`usluga.py`): zatrzymanie czeka do 5 s na wątki (mieści się w
`TimeoutStopSec=20`). Starych 148 katalogów nie usuwałem (mogą je tworzyć trwające testy innych gałęzi).

### U11 — drobna, naprawiona: zatrzymanie maszyny bez sesji przechodziło przygotowanie
Zgłoszone przez weryfikatora `zbieranie-uslug` (jego U1). Naprawa (`akcje._maszyna`): odmowa `cel-niedozwolony`
z `powod_podejrzenia`, gdy gniazdo nie ma akcji `zatrzymaj-maszyne`. Na mojej gałęzi bez zmian zachowania (stary
`maszyny.py` daje akcję maszynie działającej bez sesji); po scaleniu z 0342f1b odmowa działa (testy próbnego scalenia).

### U12 — drobna, naprawiona: samokontrola (`sprawdz`) mylna przy braku katalogu i przy kluczu
Dowód: przy braku `diagnostic-config/` raport miał jednocześnie „BŁĄD Brak katalogu …” i „OK Pliki w
diagnostic-config/ należą do roota…”; klucz konta admin dawał „musi należeć do roota i mieć prawa 0600 (jest 600)”.
Naprawa (`sprawdzenie.py`): brak oceny praw dla brakującego katalogu; osobne komunikaty o właścicielu i prawach.
Moduł nie miał testów — dodany `test_sprawdzenie.py` (katalog, klucz, nasłuch).

### U13 — drobna, nienaprawiona: godzina odblokowania w `akcje_powod` w UTC
„Zbyt wiele błędnych haseł — naprawy odblokują się o 10:10 UTC.” — pozostałe teksty z godziną (np. „Brak połączenia
… od HH:MM”) są w czasie polskim. Spójna naprawa wymaga przeniesienia `stan._czas_lokalny` do `kontekst.py` (poza
obszarem; bezpośredni import `stan` w `uwierzytelnianie` tworzy cykl).

### U14 — drobna, nienaprawiona: komunikaty commitów wykonawcy bez polskich znaków
`d881b95`, `5c6bc0a` („sasiada”, „straznik”). Nie przepisuję historii; moje commity mają polskie znaki.

### U15 — drobne, nienaprawione (informacyjnie)
- Komunikat „zakończony po prośbie o zakończenie (po 0 s)” — poprawny, ale „po 0 s” brzmi sztucznie.
- Blokada procesu pomocniczego usługi (np. `ssh -N`) mówi „Jej zakończenie wyłączyłoby tę stronę” — tekst z
  `procesy.ocen_zakonczenie` (obszar zbieranie-systemu); ochrona działa, opis jest przesadny.
- `danaco-diagnostyka --ustawienia /nie/ma sprawdz` → „… (No such file or directory)” — systemowy opis błędu po
  angielsku w zdaniu po polsku (tylko wiersz poleceń).

## Poprawki (commity)

| Commit | Pliki | Zakres |
|---|---|---|
| `1c6cbfe` | `sasiedzi.py`, `usluga.py`, `test_sasiedzi.py` | U1 |
| `ca66292` | `uwierzytelnianie.py`, `akcje.py`, `serwer.py`, `testy/__init__.py`, `test_akcje.py`, `test_serwer.py`, `test_usluga.py`, `test_uwierzytelnianie.py` | U2–U9 |
| `04a3c5f` | `usluga.py`, `akcje.py`, `test_usluga.py`, `test_akcje.py`, `test_sasiedzi.py` | U10, U11, niezależność testów od długości `TMPDIR` |
| `feff5ee` | `sprawdzenie.py`, `test_sprawdzenie.py` (nowy) | U12 |

28 nowych testów (230 → 258) i 6 rozszerzonych. Testy usterek padają na kodzie sprzed poprawek (sprawdzone przy
zachowanych testach i cofniętym kodzie: 28 błędów dla U1–U9, po 1–2 dla U10, U11, U12) i przechodzą po nich; testy
nasłuchu w `test_sprawdzenie` pokrywają zachowanie, które działało już wcześniej. Pierwszy commit sam w sobie:
241 OK (historia spójna). Testy przechodzą też przy długiej ścieżce `TMPDIR` i nie zostawiają katalogów.

## Sprawdzenia na żywo

Własna instancja: `/usr/bin/python3 -m diagnostyka usluga` jako root z kodu worktree, 127.0.0.1:18983, hasło i klucz
próbne w `$TMPDIR/diagnostyka-proby/usluga-i-akcje/weryfikacja`, sąsiad danaco-server (HTTP 10.77.0.1:9180 + SSH).

| Co | Jak | Wynik |
|---|---|---|
| Nasłuch | `ss -ltnp` | tylko `127.0.0.1:18983` |
| Sekrety | `/api/stan` (127 KB), `/api/stan/lokalny`, `/`; wzorce tokenów, `CLAUDE_CODE_OAUTH_TOKEN=`, `PRIVATE KEY`, hasło, klucz, skrót i sól próbne | brak trafień |
| Źródło i CSRF | bez `Origin` z 127.0.0.2, obce `Origin`, `Origin` innego portu, preflight obcy/`null` | 403 `zrodlo-niedozwolone` / 204 tylko dla dozwolonych |
| Format i rozmiar | `text/plain`, 17 KiB, nie-JSON, tablica, `chunked`, `Content-Length: ²` | 400 `zle-zadanie` (dla `²` po naprawie U5) |
| Akcja spoza listy, serwer | `format-dysku`, `../zakoncz-proces`, `danaco-system` | 400 `akcja-nieznana`, 404 `serwer-nieznany` |
| Wstrzyknięcia | PID: tekst, ujemny, 0, ułamek, 2^40, `true`; start: litery, `-1`, 25 cyfr, liczba, `²`; jednostki: `; reboot`, `../`, `\n`, spacja, `.timer`, `$( )`, ścieżka, `ż`, 130 znaków; strefa: `; rm`, `../`, `\n`; nadmiarowe pola | 400 `zle-zadanie` (wszystkie 69 sprawdzeń zgodne) |
| Cele niedozwolone | `ssh.service`, `systemd-journald.service`, `docker.service`, `cron.service`, nieistniejąca jednostka, nieznana strefa | 409 `cel-niedozwolony` |
| Procesy krytyczne | PID 1, PID 2, sshd główny, journald, dockerd, sama instancja, proces `ssh -N` | 409 z wyjaśnieniem; zły start / brak PID → `cel-zmienil-sie` |
| Tokeny | zmyślony, z innego adresu, zużyty, bez hasła (token nie przepada), **wygasły po 122 s** | 403 `token-niewazny` / 400 `zle-zadanie` |
| Limit prób | 5 z adresu; 10 łącznie z 3 adresów; 20 jednocześnie | 429 + `odblokowanie` (+15 / +60 min); 5/15 po naprawie U2 |
| Wymaganie nr 1 | zwykły `sleep` z żywym rodzicem | przygotowanie: ryzyko średnie z powodem; SIGTERM, rodzic kończy się kodem 0 |
| Sierota | `sleep` z usuniętym katalogiem roboczym | na liście sierot (ryzyko niskie), zakończony |
| Zombie | zombie własnego procesu / jego rodzic | zombie → odmowa „zakończ rodzica”; rodzic zakończony, zombie zniknął |
| Restart usługi | `systemd-run --unit=danaco-weryfikacja-proba-<los>.service sleep 600` | „została zrestartowana i działa”; InvocationID i MainPID zmienione |
| Pamięć podręczna | prawdziwe `drop_caches=3` | 70,5 → 23,5 GiB w ok. 28 s (patrz odstępstwa) |
| Restart serwera | przygotowanie + złe potwierdzenie (i złe hasło) | ryzyko wysokie, `potwierdzenie_dodatkowe.wpisz = danaco-nexus`; 400 `potwierdzenie-niezgodne`; `systemctl list-jobs` puste, timer `inactive` |
| Maszyna | gniazdo zatrzymane | 409 „Ta maszyna już jest zatrzymana.” |
| Pola przygotowania | każda akcja | `opis`, `skutek`, `ostrzezenia`, `ryzyko`, `ryzyko_opis`, `odwracalne`, `cofniecie`, `szczegoly`, `potwierdzenie_dodatkowe`, `wygasa_s=120` — komplet |
| Dziennik | `journalctl _PID=<instancja>`, `wyjscie/logs/akcje-2026-10.jsonl` | przygotuj ok = info, odmowy = warning, wykonanie ok = notice; brak hasła i tokenów; odmowy przed walidacją widoczne po U4 |
| Polecenia podpisane | `wykonaj-podpisane` jako root z kluczem próbnym (rola danaco-server) | przygotowanie ok; powtórzenie, zmieniona treść, sprzed 60 s, od innego serwera → odmowa; NaN → odmowa po U7; nie-JSON → `zle-zadanie`; wykonanie zakończyło własny `sleep`; plik `nonce` 0600 root |
| Polecenie wewnętrzne na serwerze naprawczym | `POST /api/wewnetrzne/akcja` | 403 `zrodlo-niedozwolone`, wpis `polecenie-podpisane` |
| Droga HTTP między serwerami (GET produkcji) | `curl /api/zdrowie` na 10.77.0.1:9180 i 10.77.0.2:9180 oraz lokalnie | 10.77.x: brak odpowiedzi w obie strony (`wg-danaco` nie istnieje na żadnym serwerze, trasa do 10.77.0.1 przez bramę publiczną); 127.0.0.1:9180 → ok na obu |
| Droga SSH | próbkowanie połączeń instancji, dziennik danaco-server | patrz U1 |
| Samokontrola | `sprawdz` na ustawieniach próbnych | wykonuje się; wady U12 naprawione |

## Odstępstwa i decyzje (rejestr)

| Decyzja | Uzasadnienie | Odwracalna |
|---|---|---|
| Zwolnienie pamięci podręcznej wykonane **dwa razy** zamiast raz: 08:50:51 UTC (scenariusz akcji, 70,5 → 23,5 GiB) i 08:52:35 UTC (niezamierzenie — ostatni krok testu limitu z poprawnym hasłem z 127.0.0.2, 34,1 → 4,0 GiB). Wcześniej wykonawca: 08:26:56 UTC. | Mój błąd w doborze akcji-nośnika testu limitu; dalej używałem zakończenia własnego `sleep`. Skutek: chwilowo wolniejsze odczyty z dysku, bez utraty danych. | tak (pamięć podręczna odbudowuje się sama) |
| Trwałe połączenie SSH jako proces potomny usługi, nie `ControlPersist` | proces w tle z rodzicem PID 1 byłby opisany jako „główny proces usługi” z wysokim ryzykiem; dziecko usługi jest chronione | tak |
| `przygotuj` odmawia przy blokadzie adresu | uzupełnienia kontraktu przewidują `za-duzo-prob` z `odblokowanie` w `przygotuj`; strona to obsługuje | tak |
| Krótszy katalog stanu instancji `$TMPDIR/diagnostyka-proby/usluga-i-akcje/s` | ścieżka gniazda w `.../weryfikacja/stan` przekraczała limit adresu gniazda Unix (stąd też zabezpieczenie w kodzie) | tak |
| Próbne scalenia przez `git merge-tree` + `git commit-tree` | sprawdzenie zgodności z innymi gałęziami bez zmiany gałęzi i worktree; zostały wiszące obiekty bez referencji (usunie je `git gc`) | tak |

## Pozostałości

- Moje: brak procesów (instancja, `ssh -N`, cele `sleep`), jednostek `danaco-weryfikacja-proba-*` i nasłuchu 18983
  (sprawdzone `ss`, `ps`, `systemctl`). Pliki prób: `$TMPDIR/diagnostyka-proby/usluga-i-akcje/weryfikacja/` (skrypty
  sprawdzeń do ponownego użycia: `sprawdzenia_odmowy.py`, `sprawdzenia_akcje.py`, `sprawdzenia_limitu.py`,
  `sprawdzenia_podpisu.py`, `polaczenia_ssh.py`, `klient.py`, `instancja.sh`; hasło i klucz próbne 0600; katalogi
  stanu, część należąca do roota) i `$TMPDIR/diagnostyka-proby/usluga-i-akcje/s/` — czyści je `$TMPDIR`.
- Wykonawcy: brak procesów i jednostek; pliki w `$TMPDIR/diagnostyka-proby/usluga-i-akcje/` (ustawienia, moduł hasła,
  klucz, stan, wyjście).
- Z 03.10 (poprzednia orkiestracja): nexus — `danaco-diagnostyka-proba-akcji.service` (PID 964933, port 18971; ona
  też odpytuje danaco-server przez `runuser` co 15 s) i `danaco-diagnostyka-proba.service` (`sleep 100000`);
  danaco-server — `danaco-diagnostyka-proba.service` (według raportu zbieranie-uslug).
- `$TMPDIR/diag-test-*` (148 katalogów z testów sprzed U10).

## Dla agenta końcowego

1. **Kontrakt i README** (nie moje pliki): rozdz. 3 (`sasiedzi.py`) i rozdz. 7 kontraktu oraz README („Stan i API”,
   pliki w `/run/danaco-diagnostyka`): droga zapasowa to `setpriv --reuid <konto> --regid <konto> --init-groups ssh`
   przez jedno trwałe połączenie `ssh -N -o ControlMaster=yes -o ControlPath="/run/danaco-diagnostyka/ssh-<konto>/<serwer>"`
   (klienci `-o ControlMaster=no`); nowy katalog `/run/danaco-diagnostyka/ssh-<konto>/` (0700, właściciel konta SSH)
   z gniazdem; proces `ssh -N` jest dzieckiem usługi. Warunki w jednostce: `setpriv` (util-linux, jest na obu
   serwerach), brak `NoNewPrivileges=yes` i brak odbierania CAP_SETUID/CAP_SETGID, brak `ProtectHome` (ssh czyta
   `~/.ssh` konta). Opis `sasiedzi.py` w `app/diagnostyka/OPIS.md` można uzupełnić o „SSH przez jedno trwałe połączenie”.
2. **Uzupełnienia API**: `przygotuj` zwraca `za-duzo-prob` z `odblokowanie` także przy blokadzie adresu; dziennik
   ma wpisy odmów przed walidacją (`zdarzenie=przygotuj|wykonanie zrodlo=… wynik=odmowa:<kod>`, pola akcji tylko gdy
   były w żądaniu) i nowe zdarzenie `polecenie-podpisane` (odrzucone polecenia między serwerami).
3. **Wdrożenie** (uwaga wykonawcy aktualna): produkcja na porcie 9180, repozytorium 8960, `app/WERSJA` tylko we
   wdrożeniu; ustawić spójnie `port`, `nasluch`, `adresy_strony`, `sasiedzi[].adresy` (różny port po obu stronach
   zepsułby HTTP po uruchomieniu WireGuard).
4. **Sprawdzenie po wdrożeniu**: na każdym serwerze `ss -tnp` — jeden proces `ssh` (dziecko usługi) z jednym
   połączeniem do drugiego serwera; `journalctl --since -3min | grep -c "Accepted publickey for admin from <adres
   drugiego serwera>"` — od usługi diagnostyki najwyżej 1 (port jak w `ss`); brak `pam_unix(runuser)` co 15 s; istnieje
   gniazdo `/run/danaco-diagnostyka/ssh-admin/<sąsiad>`. Przed pomiarem zatrzymać instancje próbne wszystkich
   obszarów i pozostałości z 03.10 — odpytują drugi serwer starym kodem i same zaśmiecają dziennik.
5. **Do usunięcia**: jednostki z 03.10 (`systemctl stop danaco-diagnostyka-proba-akcji.service
   danaco-diagnostyka-proba.service` na nexusie, `danaco-diagnostyka-proba.service` na danaco-server) i po scaleniu
   `$TMPDIR/diag-test-*`.
6. **Strona**: `przygotuj` ma limit 6 s — akcja na danaco-server bez WireGuard to 2 s sprawdzenia portu HTTP + SSH
   kanałem trwałego połączenia (ułamek sekundy) + uruchomienie programu na drugim serwerze; mieści się. Zwolnienie
   pamięci trwało ok. 28 s (limit wykonania na stronie 170 s — wystarcza).
7. **Do decyzji**: U13 (UTC w `akcje_powod`), opcjonalnie `setpriv` zamiast `runuser` w instalatorze (`--zdalnie`,
   jednorazowo — nie zaśmieca dziennika co 15 s).
8. Po scaleniu z `zbieranie-uslug` maszyna bez sesji jest odrzucana już przy przygotowaniu (U11) — potwierdzone
   testami próbnego scalenia (275 OK).
