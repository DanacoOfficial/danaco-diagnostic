# Raport obszaru: zbieranie-uslug

Rola: wykonawca (weryfikacja i dokończenie). Worktree:
`/danaco/cache/konta/admin/tmp/diagnostyka-dokonczenie/zbieranie-uslug/diagnostyka`,
gałąź `diagnostyka-dokonczenie-zbieranie-uslug` (od `diagnostyka-dokonczenie` 12c79c4).
Data: 04.10.2026, ok. 08:05–08:35 UTC.

## Wynik w skrócie
- Ostatni commit: `e064b6b`. Dwa commity ponad 12c79c4: `1f3179e` (naprawa kodu), `e064b6b` (porządki opisów i README).
- Testy: `219 OK, 2 pominięte` (polecenie z zadania); osobno test WireGuard jako root z prawdziwym interfejsem w przestrzeni nazw — `6 OK` (w tym `test_odczyt_prawdziwego_interfejsu`).
- Usterki naprawione: 1 (fałszywe alarmy o jednostkach przejściowych) + porządek katalogów.
- Usterki otwarte w moim obszarze: brak.
- Produkcja nietknięta (usługa, katalog wyjścia, port 9180 bez zmian).

## Co zastałem (weryfikacja na żywo)

Zbieracze obszaru sprawdzone na danaco-nexus jako root (`__main__ stan`, ustawienia próbne w `$TMPDIR`,
`wyjscie` przekierowane do katalogu prób — bez dotykania produkcji):

- `uslugi.py` — porównane z `systemctl list-units --type=service --all` i `systemctl show`. Zgodne co do
  liczby i stanów, z jednym wyjątkiem (usterka niżej).
- `kontenery.py` — 31 kontenerów (26 działa, 5 zatrzymanych), zgodne z zapytaniem do `/var/run/docker.sock`
  (`GET /containers/json?all=1`). Pamięć z grup procesów uzupełniana dla 26 działających.
- `maszyny.py` — 3 strefy (windows, android, linux), po 2 gniazda, wszystkie zatrzymane; dane z prawdziwego
  pośrednika stref (`srodowiska.protokol`), zgodne z rozpoznaniem z planu. Zmiany z 12c79c4 (stała `BRAK_STREF`,
  `try/except ImportError` w `_moduly`, wczesny zwrot w `zbierz`, gdy brak `srodowiska_kod`) są poprawne:
  łagodzą brak kodu stref bez wyjątku. Zatrzymania maszyny na żywo nie wykonywałem (wymagałoby uruchomienia
  jednorazowej sesji strefy linux); funkcja `zatrzymaj` to cienkie przekazanie `{"op":"koniec",...}` do
  pośrednika, pokryte testami jednostkowymi (`test_maszyny.py`), a odczyt stref z żywego pośrednika działa.
- `siec.py` — interfejsy zgodne z `ip -j -d addr` (enp6s0 publiczny, enp7s0 vrack MTU 9000, wg-danaco „brak”,
  mostki kontenerów). WireGuard: `jest=false` (interfejs wg-danaco jeszcze nie istnieje — zgodnie z planem).
  Parser netlink zweryfikowany osobno na prawdziwym interfejsie WireGuard w przestrzeni nazw (jako root).
  Sąsiad danaco-server w jednorazowym `stan` ma stan „Pierwsze sprawdzenie jeszcze trwa” — to stan początkowy
  przed pierwszym cyklem wątku sąsiada (w usłudze wypełnia go wątek co 15 s), nie usterka.
- `wireguard.py` — bez zmian; parser czyta tylko dane publiczne (port, adresy dozwolone, punkt końcowy, czas
  uzgodnienia, liczniki), klucze prywatne i PSK pomija (potwierdzone testem).
- `alarmy.py` — bez zmian; po naprawie usług daje spójny zestaw (dowód niżej).

### Usterka 1 (naprawiona): fałszywe alarmy o jednostkach przejściowych

Dowód (przed naprawą, `stan` na żywo): na liście usług było 9 pozycji „awaria”, z czego 8 to jednostki
przejściowe `run-pNNNN-iNNNN.service`. `systemctl show` dla nich:

    Id=run-p1492313-i64430223.service
    Description=[systemd-run] /danaco/nexus/aplikacja/.../python -m nexus.cli doctor
    ActiveState=failed  UnitFileState=transient  Transient=yes
    FragmentPath=/run/systemd/transient/run-p1492313-i64430223.service

Każda generowała osobny alarm „Usługa … nie działa (awaria)”. To zakończone jednorazowe uruchomienia przez
`systemd-run` (pozostałości po `nexus.cli doctor`), nie trwałe usługi. Kontrakt (uzupełnienia, rozdz. 2) mówi
„zakończone jednorazowe usługi systemowe pomijane”, a zadanie wymaga braku fałszywych alarmów.

Naprawa (`uslugi.py`, `_do_listy`): jednostki o `UnitFileState=transient` w stanie `failed` albo `inactive`
nie trafiają na listę. Jednostki przejściowe aktywne/uruchamiające się zostają (żywe zadanie w tle).

Dowód po naprawie: lista usług 51 (50 działa, 1 awaria = `danaco-zapis-kontrola.service` — prawdziwa, trwała,
`UnitFileState=static`, `FragmentPath=/etc/systemd/system/...`, zostaje). Alarmy spadły z 18 do 9; jedyny alarm
usług to realna awaria `danaco-zapis-kontrola.service`. Test: dodana jednostka przejściowa w `test_uslugi.py`
z asercją, że nie trafia na listę.

### Weryfikacja instalatora i plików systemowych

- Instalator sprawdzony w trybie próbnym `--korzen` w `$TMPDIR` (pliki `/etc` i `/usr` pod katalogiem próbnym,
  bez systemd, zapory i produkcji). Pierwsza instalacja: wdraża `app/`, `diagnostic-config/`, `logs/`, `README.md`;
  na wierzchu wyjścia dokładnie `index.html` (generuje usługa), `README.md`, `app/`, `diagnostic-config/`, `logs/`.
  Nakładka z poprawnie podstawioną ścieżką (`PYTHONPATH=<wyjscie>/app`). Klucz serwerów 0600 wygenerowany.
- Idempotentność: druga instalacja zachowuje klucz i `ustawienia.json`, nie tworzy artefaktów `.bak/.nowy/.old`.
- `--sprawdz`, `--odinstaluj` obecne; `--odinstaluj` kasuje przez nakładkę `rm` (kosz), katalog wyjścia zostawia.
- `--zdalnie danaco-server`: zmiana z 12c79c4 wydzieliła `ssh_zdalnie()`, które jako root używa
  `runuser -u admin -- ssh` (alias i klucz SSH są u konta admin, nie roota) — zgodne z kontraktem rozdz. 7.
- Reguła tmpfiles `x`: instalowana tylko dla ścieżek pod `/danaco/wymiana/*`, poza nimi usuwana. Render szablonu:
  `x /danaco/wymiana/admin/diagnostyka`. Logiki tmpfiles nie uruchamiałem na realnej ścieżce `/danaco/wymiana`
  (zakaz zapisu w produkcji); sprawdzona przez render szablonu i prostą gałąź `case` w instalatorze.
- Szablon jednostki: `Type=notify`, `WatchdogSec=90`, `RuntimeDirectory=danaco-diagnostyka`,
  `RestrictAddressFamilies` zawiera `AF_NETLINK` (potrzebne dla `wireguard.py`), `AF_UNIX`, `AF_INET(6)`.
  `ProtectSystem=full` nie blokuje zapisu do `/proc/sys/vm/drop_caches` (akcja zwolnienia pamięci). Poprawne.

### Plik WERSJA

Instalator zapisuje `app/WERSJA` (skrót commita lub wartość `--wersja`), wykluczony z rsync (`--exclude='/WERSJA'`)
i z repozytorium. Decyzja: WERSJA to artefakt wdrożenia (odzwierciedla wdrożony commit), NIE powinien być w
repozytorium. Jest już poprawnie udokumentowany w `app/OPIS.md` (kolumna „Trwały”: „nie — powstaje przy
wdrożeniu”). Bez zmian.

### Porządek katalogów (danaco-porzadek-kontrola)

Przed: bez opisu 1 (`app/testy/dane`), spoza wykazu 2 (`app/testy/przegladarka`, `app/testy/stan_probny.py`).
Naprawa: dodane `app/testy/dane/OPIS.md` i `app/testy/przegladarka/OPIS.md`; wpisy `stan_probny.py` i
`przegladarka/` w `app/testy/OPIS.md`. Po: bez opisu 0, spoza wykazu 0, nazwy 0, opisy niepełne 0.

Pozostałe wskazania narzędzia są oczekiwane, nie są usterkami:
- „wpisy wykazu bez pliku 2”: `diagnostic-config/ustawienia.json` (tworzy instalator) i
  `logs/akcje-RRRR-MM.jsonl` (tworzy usługa) — pliki opisane w wykazie układu katalogu wyjścia, w repozytorium
  nie występują celowo.
- „OPIS.md do zmiany na README.md (7)”: decyzja planu D8 — wierzch katalogu opisuje `README.md`, podkatalogi
  `OPIS.md` (wymóg zadania i `serwer.md`). Świadome odstępstwo od preferencji narzędzia.

## Co zmieniłem (pliki, commity)

Commit `1f3179e`:
- `app/diagnostyka/uslugi.py` — pominięcie przejściowych jednostek failed/inactive.
- `app/testy/test_uslugi.py` — jednostka przejściowa w danych testu + asercja.

Commit `e064b6b`:
- `app/testy/dane/OPIS.md`, `app/testy/przegladarka/OPIS.md` — nowe opisy katalogów.
- `app/testy/OPIS.md` — wpisy wykazu `stan_probny.py` i `przegladarka/`.
- `README.md` — usunięty rozdział „Stan budowy (04.10.2026)” (notatki o sesjach, orkiestracji i lista
  „Do zrobienia”); README jest trwałym dokumentem właściciela wdrażanym do katalogu wyjścia.

## Jak sprawdziłem (polecenia i wyniki)

- Testy całości: `cd <worktree>/diagnostyka && PYTHONPYCACHEPREFIX=$TMPDIR/pycache /usr/bin/python3 -m unittest discover -s app/testy -t app` → `Ran 219 tests OK (skipped=2)`.
- WireGuard na żywym interfejsie: `sudo env PYTHONPATH=app /usr/bin/python3 -s -m unittest app.testy.test_wireguard` → `6 OK`.
- Stan na żywo: `sudo env PYTHONPATH=app /usr/bin/python3 -s -m diagnostyka --ustawienia <proby>/ustawienia.json stan` — porównany z `systemctl`, gniazdem Dockera, pośrednikiem stref, `ip -j -d addr`.
- Instalator: `bash app/danaco-diagnostyka-zainstaluj --korzen <proby>/korzen --wyjscie <proby>/wyjscie-inst --serwer danaco-nexus` (dwa razy — idempotentność).
- Porządek: `danaco-porzadek-kontrola --zakres <worktree>/diagnostyka` (przed i po).

Instancja próbna usługi na porcie 18982 nie była uruchamiana (wystarczył jednorazowy `stan`); po pracy brak
własnych procesów i nasłuchów (`ss -ltnp`, `ps` — port 18982 nie nasłuchuje).

## Czego nie sprawdzono i dlaczego

- Zatrzymanie maszyny na żywo (`zatrzymaj-maszyne`) — wymagałoby uruchomienia jednorazowej sesji strefy linux;
  pominięte na rzecz testów jednostkowych i żywego odczytu stref. Funkcja to przekazanie polecenia do pośrednika.
- Reguła tmpfiles na realnej ścieżce `/danaco/wymiana/admin/diagnostyka` — zakaz zapisu w produkcji; sprawdzona
  przez render szablonu i gałąź `case`.
- Wdrożenie zdalne `--zdalnie danaco-server` — należy do agenta końcowego (zmiana produkcji).

## Dla agenta końcowego

1. Rozbieżność portu: kontrakt i `diagnostic-config/ustawienia-*.json` mają `8960`, wdrożenie na nexusie ma
   `9180`. Nie zmieniałem — to decyzja wdrożeniowa. Przy wdrożeniu ujednolicić repo z produkcją (kontrakt mówi 8960).
2. Treść usuniętego z README rozdziału „Stan budowy” (do decyzji, gdzie trafi — nie do README programu):
   - Pliki planu leżą w `/danaco/sesje/admin/2026-10-03-6d66cf5f/robocze/diagnostyka/` (katalog sesji znika po 48 h);
     docelowo miały trafić do `plan/` w repozytorium — przeniesienie nie zostało wykonane.
   - Pozostałe etapy planu: wdrożenie na danaco-server, weryfikacja końcowa wg rozdz. 6, droga HTTP między
     serwerami po uruchomieniu WireGuard, monitoring sieci (D9), docelowe wyjście `/danaco-diagnostic` bez tmpfiles.
   - Pozostawiona instancja próbna PID 964933 (root, port 18971) — do usunięcia przez agenta końcowego.
3. Obserwacja spoza mojego obszaru (moduł `procesy.py`, obszar zbieranie-systemu): w jednorazowym `stan` procesy
   `grep` w stanie D bywają klasyfikowane jako „wiszące” (alarm), bo CLI robi dwie próbki w 1 s, a reguła zakłada
   ≥10 s. W usłudze próbki są co 10 s, więc efekt nie wystąpi, ale warto, by `procesy.py` wiązał „wiszące” z realnym
   odstępem czasu między próbkami, nie z samym faktem dwóch próbek.
4. Alarm „Powiadomienie o awarii usługi danaco-nexus-languagetool.service (wynik: success)” jest wierny
   rzeczywistemu wpisowi `danaco-powiadom` (`awaria: ... (wynik: success)`), więc nie jest fałszywy; brzmi jednak
   sprzecznie. Jeśli właściciel uzna to za mylące, można w `alarmy.py` rozróżnić wynik „success” od błędu w treści
   — zostawiłem bez zmiany jako wierne odwzorowanie źródła.

Żadnych zmian w plikach spoza obszaru ani w kontrakcie nie wprowadzałem.
