# Raport weryfikacji obszaru: zbieranie-uslug

Rola: weryfikator niezależny z prawem poprawek. Worktree:
`/danaco/cache/konta/admin/tmp/diagnostyka-dokonczenie/zbieranie-uslug`, gałąź `diagnostyka-dokonczenie-zbieranie-uslug`.
Data: 04.10.2026, ok. 08:33–09:05 UTC. Wykonawca zakończył na `e064b6b`; moje commity: `a2c6330` (kod i testy),
`0342f1b` (instalator i README). Zmiany wyłącznie w `diagnostyka/`, bez wypychania, `main` (c32879a) nietknięty.

## Wynik w skrócie

- Testy: `229 OK, 2 pominięte` (polecenie z zadania; było 219). Jako root dodatkowo `test_wireguard` + `test_maszyny`:
  22 OK (prawdziwy interfejs WireGuard w przestrzeni nazw, prawdziwy pośrednik stref).
- `shellcheck` instalatora: 0 zgłoszeń. `ruff` całej aplikacji: te same 23 zgłoszenia co w bazie 12c79c4 (nic nowego).
- `danaco-porzadek-kontrola --zakres diagnostyka/`: bez opisu 0, spoza wykazu 0, nazwy 0, opisy niepełne 0.
- Naprawy wykonawcy potwierdzone (jednostki `run-p*` poza listą usług, opisy katalogów, README bez notatek budowy).
- Znalezione i naprawione: 5 usterek istotnych, 3 drobne, 1 pozostawiony proces. Otwarte w obszarze: 3 drobne
  (bez wpływu na dziś, opisane niżej). Produkcja nietknięta.

## Usterki

### U1 — istotna, naprawiona: zatrzymanie maszyny bez sesji kończyło się fałszywym sukcesem
Dowód: pośrednik stref (`/danaco/uslugi/srodowiska/srodowiska/serwer.py`, op `koniec`) dla gniazda bez sesji zwraca
`{"sesja": null}` i niczego nie zatrzymuje. `maszyny.py` oferował akcję także maszynie działającej bez sesji
(`akcje` przy `sesja is not None or dziala`), a `maszyny.zatrzymaj` oddawał odpowiedź bez sprawdzenia. Odtworzenie
całego przepływu akcji (test w `$TMPDIR`, fałszywe połączenie z pośrednikiem):
- stary kod: `WYNIK: sukces -> Maszyna linux (gniazdo 1) została zatrzymana, a jej sesja zakończona.`
- nowy kod: `WYNIK: blad -> blad-wykonania W gnieździe 1 strefy linux nie ma sesji, więc usługa maszyn wirtualnych niczego nie zatrzymała. …`

Naprawa (`maszyny.py`): odpowiedź bez `zakonczono` to błąd z jasnym komunikatem; gniazdo < 1 odrzucane przed wysłaniem
(pośrednik traktuje 0 jako „dowolne” i zakończyłby jedyną sesję strefy w innym gnieździe); maszyna bez sesji nie dostaje
akcji, a `powod_podejrzenia` mówi, że wyłączy ją restart `danaco-srodowiska` (robi to administrator).
Testy: `TestZatrzymaniaMaszyny` (5 przypadków na fałszywym połączeniu z pośrednikiem) — na starym kodzie 4 z nich
przegrywają, na nowym przechodzą.
Na żywo (nexus, jako root, kod gałęzi): własna sesja `danaco-srodowisko --zadanie weryfikacja-zbieranie-uslug linux start`
→ `maszyny.zbierz` pokazał gniazdo 1 `dziala`, sesja, właściciel admin, `akcje: ["zatrzymaj-maszyne"]` → `maszyny.zatrzymaj`
zwrócił `{'zakonczono': True, 'gniazdo': 1}` w 0,2 s, dziennik pośrednika: `op=koniec … wymuszone_dla=admin/weryfikacja-zbieranie-uslug`,
strefa pusta. Wykonawca nie testował zatrzymania i błędnie podał, że `zatrzymaj` pokrywa `test_maszyny.py` (było tylko
zastąpione atrapą w `test_akcje.py`).

### U2 — istotna, naprawiona: zmiana katalogu wyjścia cofała ustawienia do wartości startowych
Dowód (instalator z e064b6b, tryb `--korzen` w `$TMPDIR`): po zmianie `port` na 9180 i progów w żywych ustawieniach,
`--wyjscie <nowy>` dał w nowym katalogu `port 8960, dysk_proc [85, 95]` (wartości z pliku startowego). Dziś produkcja
działa na 9180 — przeprowadzka na `/danaco-diagnostic` po cichu zmieniłaby port i rozjechała serwery.
Naprawa (`krok_ustawienia`): gdy w nowym katalogu nie ma `ustawienia.json`, a dowiązanie w `/etc` wskazuje istniejący plik,
instalator przenosi bieżące ustawienia (zmienia tylko `wyjscie`); poprzedni katalog zostaje. Po naprawie: `port 9180,
dysk_proc [80, 90]` w obu katalogach, dowiązanie na nowy plik, nakładka i jednostka z nową ścieżką.

### U3 — istotna, naprawiona: reguła zapory nie nadążała za zmianą portu
Dowód: `krok_zapora` uznawał regułę za istniejącą po samym komentarzu `danaco-diagnostyka`. Na obu serwerach jest
reguła `9180/tcp on wg-danaco`. Ujednolicenie portu do 8960 (kontrakt) zostawiłoby 9180 otwarty, a 8960 zablokowany na
`wg-danaco` (symulacja `ufw` na starym kodzie: „Reguła zapory dla diagnostyki już istnieje.”, brak reguły 8960).
Naprawa: `reguly_zapory` czyta własne reguły z `ufw status`; reguła dla portu i interfejsu z ustawień jest zostawiana albo
dodawana, własne reguły z innym portem lub interfejsem usuwane; `--odinstaluj` usuwa wszystkie własne reguły niezależnie od
bieżącego portu. Sprawdzone na symulowanym `ufw` (brak reguły → dodanie; 9180→8960 → `ufw --force delete allow in on
wg-danaco to any port 9180 proto tcp` + dodanie 8960; ta sama reguła → bez zmian; obca reguła → nietknięta). Na
prawdziwej zaporze nie testowałem (zakaz zmian w produkcji).

### U4 — istotna, naprawiona: `--korzen` z `--zdalnie` instalował drugi serwer naprawdę
Dowód: `wdroz_zdalnie` uruchamia zdalny instalator bez `--korzen`, a nic nie blokowało połączenia tych opcji — tryb
„próbny” wykonałby prawdziwą instalację na danaco-server. Naprawa: odmowa na starcie z komunikatem; sprawdzone (kod 1,
nic nie powstało). Nie uruchamiałem starej wersji z tą kombinacją.

### U5 — istotna, naprawiona: fałszywe alarmy o drugim serwerze, próg ostrzeżenia `sasiad_brak_s[0]` ignorowany
Dowód: każde nieudane odpytanie (co 15 s) dawało od razu ostrzeżenie; przy starcie usługi pierwsza próbka i pierwszy
`index.html` miały alarm „Brak połączenia z serwerem danaco-server. Pierwsze sprawdzenie jeszcze trwa.” (widoczny też w
jednorazowym `stan` na obu serwerach). Naprawa (`alarmy.sasiad`): czas bez kontaktu od `ostatni_kontakt`, a gdy kontaktu
nie było od startu — od pierwszej obserwacji braku; poziom z obu progów; tekst bez powtórzeń.
Na żywo (instancja próbna 127.0.0.1:18982, root, hasło wyłączone `haslo_modul: null`, sąsiedzi: prawdziwy danaco-server
drogą SSH i nieosiągalny `danaco-proba`): t=2 s brak alarmów; danaco-server osiągalny (`ssh`) od t≈5–20 s, bez alarmu;
`danaco-proba`: brak alarmu do 60 s, w t=68 s „Brak połączenia z serwerem danaco-proba od 1 min (sieć prywatna i SSH nie
odpowiadają).” (ostrzeżenie). Testy: `test_sasiad_alarm_dopiero_po_progu_bez_kontaktu`, `test_sasiad_bez_kontaktu_od_startu_uslugi`.

### U6 — drobna, naprawiona: awaria zadania okresowego opisana jako „od tego czasu nie działa”
Dowód: jedyny realny alarm usług na nexusie: `danaco-zapis-kontrola.service` (oneshot, `TriggeredBy=danaco-zapis-kontrola.timer`,
ostatnie uruchomienie kod 1) — tekst „nie działa (awaria) … od tego czasu nie działa” sugerował zatrzymaną usługę.
Teraz: „Usługa danaco-zapis-kontrola.service jest w stanie awarii. Usługa zakończyła się kodem błędu przy ostatnim
uruchomieniu. Nie musi działać stale — uruchamia ją harmonogram danaco-zapis-kontrola.timer.” Usługi stale działające
zachowują dotychczasowy opis.

### U7 — drobna, naprawiona: powiadomienie „(wynik: success)” było niezrozumiałe
Dowód: `journalctl -t danaco-powiadom`: 03.10 11:13 `danaco-nexus-languagetool.service` przy zatrzymaniu zakończyła się
`exit-code` (Java 143), `OnFailure` uruchomił powiadomienie, a usługa już działała ponownie → alarm „Powiadomienie o
awarii usługi … (wynik: success).” Teraz: „Usługa … zgłosiła awarię, ale zanim wysłano powiadomienie, została
uruchomiona ponownie.”; inne wyniki po polsku z tego samego słownika co usługi.

### U8 — drobna, naprawiona: WireGuard — komputer właściciela jako ostrzeżenie, mylący opis sieci
Komputer łączy się tylko, gdy jest włączony, więc brak połączenia był stałym ostrzeżeniem; teraz informacja z
wyjaśnieniem. Serwery: ostrzeżenie/krytyczny bez zmian progów. Opis interfejsu: „sieć prywatna serwerów i komputera
właściciela”. WireGuard jeszcze nie istnieje na żadnym serwerze, więc sprawdzone testami i parserem na prawdziwym
interfejsie w przestrzeni nazw (root).

### U9 — istotna (porządek), usunięta: proces usługi testowej pozostawiony przez wykonawcę
Dowód: PID 2675935 (admin, rodzic 1, start 08:26:55, katalog roboczy = worktree zbieranie-uslug,
`python3 -s -m diagnostyka --ustawienia …/diag-test-mtx5qe41/ustawienia.json usluga`, nasłuch 127.0.0.1:33473) — usługa
uruchamiana przez `TestZatrzymaniaSygnalem` z przerwanego przebiegu testów wykonawcy. Raport wykonawcy twierdził
„brak własnych procesów”. Zakończony SIGTERM (zamknął się sam, port wolny).

### U10 — drobna, nienaprawiona: `maszyny._limity_roli` pomija limity strefy i tryb wzorca
Strażnik pośrednika liczy `min(limit strefy, limit roli)`, a w trybie `wzorzec` limit strefy. Przy dzisiejszej
konfiguracji (strefy 1800/14400 s ≥ role) wynik jest identyczny, więc brak fałszywych alarmów; zmiana limitów strefy w
`/etc/danaco/srodowiska.json` mogłaby je dać. Zostawione, żeby nie zmieniać kodu bez wpływu.

### U11 — drobna, nienaprawiona: pozostałość `<wyjscie>.nowe` na drugim serwerze po nieudanym wdrożeniu
Gdy zdalna instalacja przerwie się po rozpakowaniu, kolejne `--zdalnie` rozpakuje pliki na stary `.nowe`; plik usunięty z
repozytorium mógłby wrócić. Mało prawdopodobne; wymaga decyzji o kasowaniu na danaco-server (tam `rm` to kosz
`/danaco/uslugi/kosz/bin/rm`).

### U12 — drobna, nienaprawiona: `--zdalnie <alias>` używa aliasu jako nazwy serwera
Alias inny niż nazwa serwera dałby brak pliku `ustawienia-<alias>.json` (instalator przerwie z komunikatem). Dziś alias =
nazwa (`danaco-server`).

## Sprawdzenia

| Co | Jak | Wynik |
|---|---|---|
| usługi | `stan` kodem gałęzi (root) vs `systemctl list-units --type=service --all --output=json` na obu serwerach | nexus 52 (wszystkie działające + 1 awaria), 8 `run-p*` (failed, transient) pominiętych; server 50 (49 działa + `danaco-zapora-docker` oneshot) — zgodne |
| kontenery | `docker ps -a`, `docker stats`, cgroup `memory.current`/`memory.stat` | nexus 31 (stany, zdrowie, kody zgodne), server 1 (qdrant); pamięć = PSS (qdrant 2,6 GB, w tym 2,4 GB plików zmapowanych; `docker stats` 515 MiB) — opisane w README |
| maszyny | pośrednik stref, `danaco-srodowisko linux stan`, własna sesja start/stop | zgodne; zatrzymanie działa (U1) |
| sieć | `ip -br addr`, `ip -d link show type wireguard` | enp6s0, enp7s0 (nexus działa, server DOWN), wg-danaco brak — zgodne |
| WireGuard | `test_wireguard` jako root (prawdziwy interfejs w przestrzeni nazw) | 6 OK, klucze prywatne nie trafiają do wyniku |
| alarmy | alarmy na żywo na obu serwerach przed i po naprawach, porównanie z PSI, `systemctl`, `journalctl -t danaco-powiadom` | prawdziwe; fałszywe usunięte (U5–U8); stara produkcja nadal pokazuje 8 fałszywych alarmów `run-p*` |
| instalator | `--korzen` w `$TMPDIR`: 2× instalacja, zmiana wyjścia, `--korzen`+`--zdalnie`, wariant danaco-server | idempotentny (klucz bez zmian), wierzch: README.md, app/, diagnostic-config/, logs/ (+ index.html z usługi), bez `.bak/.nowy/.old`, WERSJA = `0342f1b`, na danaco-server bez generowania klucza |
| `--sprawdz` | nie uruchamiany w trybie próbnym | odczytałby prawdziwy skrót hasła i klucz (ustawienia startowe wskazują pliki produkcyjne) — zakaz zadania |
| tmpfiles | analiza `case` i render szablonu | `x <wyjscie>` tylko dla `/danaco/wymiana/*`; poza nim plik usuwany |
| jednostka | przegląd szablonu | `Type=notify`, strażnik 90 s, `ProtectSystem=full` nie blokuje `/proc/sys/vm/drop_caches`, `AF_NETLINK` dla WireGuard i `ss` |
| standardy | `shellcheck`, `ruff`, przegląd diffu 12c79c4..HEAD | bez komentarzy narracyjnych, atrap i kodu debugującego; nowe testy sprawdzają zachowanie (przegrywają na starym kodzie) |

Kryteria rozdz. 6 w zakresie obszaru: 3 (sekcje usług, kontenerów, maszyn i sieci na żywych danych obu serwerów) —
spełnione; 4 (akcja `zatrzymaj-maszyne` na sesji uruchomionej do testu) — spełnione na poziomie modułu na żywo; 5 (testy)
— spełnione; 6 (porządek w `diagnostyka/`) — spełnione. Kryteria 1–2 i pełne 4 (przez API z hasłem) należą do wdrożenia.

## Dla agenta końcowego

1. Port: kontrakt i `diagnostic-config/ustawienia-*.json` = 8960, produkcja = 9180 (ustawienia i reguły UFW na obu
   serwerach). Po U3 instalator sam przestawi regułę zapory na port z ustawień; po U2 zmiana wyjścia zachowa port.
   Decyzja, który port obowiązuje, należy do wdrożenia.
2. Pozostałości z 03.10 (poprzednia orkiestracja) do usunięcia:
   - nexus: `danaco-diagnostyka-proba-akcji.service` (przejściowa, MainPID = 964933 — to ta „instancja próbna”, port
     18971; zatrzymywać `systemctl stop`, nie samym `kill`) i `danaco-diagnostyka-proba.service` (sleep 100000, PID 968126);
   - danaco-server: `danaco-diagnostyka-proba.service` (sleep 100000, PID 83825).
   Obie `danaco-diagnostyka-proba` widać na stronie jako działające usługi danaco-* z przyciskiem restartu.
3. Poza moim obszarem, do decyzji:
   - `akcje._maszyna` (usluga-i-akcje): przy `przygotuj` odrzucać cel, gdy `"zatrzymaj-maszyne" not in wpis["akcje"]`
     (komunikat = `powod_podejrzenia`); dziś maszyna bez sesji przechodzi przygotowanie i dopiero wykonanie zwraca błąd (U1).
   - szablon strony (interfejs): dla maszyny bez akcji dymek „Maszyna jest już zatrzymana…” jest błędny, gdy maszyna działa
     bez sesji — pokazać `powod_podejrzenia`.
   - testy piszą do prawdziwego dziennika `journalctl -t danaco-diagnostyka` (np. `zrodlo=alarmy.uslugi blad=KeyError`,
     `zrodlo=haslo-modul …diag-test-…`); `test_usluga` zostawia po każdym przebiegu `$TMPDIR/diag-test-*/b/stan/stan.json`
     (dziś 103 katalogi; wątek drugiej usługi pisze po sprzątnięciu); przerwany przebieg `TestZatrzymaniaSygnalem` zostawia
     działającą usługę (U9).
   - `zapomniane` (procesy.py): produkcja nexusa ma 25 alarmów informacyjnych o `node main.js`/`chrome` — do przejrzenia
     przez zbieranie-systemu.
   - Zapasowa droga SSH (sasiedzi.py) daje co 15 s parę wpisów `pam_unix(runuser) session opened/closed`; to skutek braku
     `wg-danaco` (HTTP do 10.77.0.x nie przechodzi) i zniknie po uruchomieniu WireGuard.
   - Standard opisów: `danaco-porzadek-kontrola` (zmieniony 04.10 08:17) zgłasza 9 plików `OPIS.md` „do zmiany na README.md”
     (polecenie właściciela z 02.10 według komentarza narzędzia), a `/etc/danaco/zasady/serwer.md` i zadanie wymagają `OPIS.md`.
     Zostawiłem `OPIS.md` (decyzja D8 planu).
4. Wdrożenie: `app/danaco-diagnostyka-zainstaluj --zdalnie danaco-server` z repozytorium po scaleniu; `--korzen` nie łączy
   się już z `--zdalnie`. Plik `app/WERSJA` powstaje tylko w katalogu wyjścia (opis w README i `app/OPIS.md`), nie dodawać
   go do repozytorium.

## Stan po pracy

- Moje procesy: brak (instancja próbna 18982 zatrzymana SIGTERM, port wolny; sesja strefy linux zakończona, strefa pusta).
- Pliki prób: `$TMPDIR/diagnostyka-proby/zbieranie-uslug/weryfikacja/` na nexusie (czyści się samo); katalog prób na
  danaco-server usunięty.
- Produkcja: `danaco-diagnostyka.service` na obu serwerach nietknięta (wersja `c32879a-zmiany`, port 9180), bez zmian w
  `/etc`, `/usr/local/sbin`, `/danaco/wymiana/admin/diagnostyka` i zaporze.
