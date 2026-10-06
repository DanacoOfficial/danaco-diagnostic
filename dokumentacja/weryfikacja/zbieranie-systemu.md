# Raport weryfikacji obszaru: zbieranie-systemu (weryfikator, 04.10.2026)

| Pole | Wartość |
|---|---|
| Gałąź | `diagnostyka-dokonczenie-zbieranie-systemu` (worktree `/danaco/cache/konta/admin/tmp/diagnostyka-dokonczenie/zbieranie-systemu`) |
| Commity | wykonawca `58c4026` (port), weryfikator `4cb252b` (poprawki poniżej); worktree czysty; `main` = `c32879a` nietknięty |
| Testy | gałąź: 226 OK, 2 pominięte (przeglądarkowy, prawdziwy moduł hasła); próbne scalenie 4 gałęzi obszarów (`git merge-tree`, bez konfliktów): 247 OK, 2 pominięte |
| Gotowość | tak — bez otwartych usterek blokujących i istotnych; zostają 3 drobne obserwacje (sekcja 2.2) |

## 1. Ocena pracy wykonawcy

- Ujednolicenie portu 9180 jest poprawne: wdrożony `app/diagnostyka/ustawienia.py` jest identyczny z gałęzią, pliki
  startowe `diagnostic-config/ustawienia-danaco-*.json` są identyczne z wdrożonymi, a żywe `ustawienia.json` nexusa
  = plik startowy.
- Przyczyny zmiany portu wykonawca nie ustalił („świadoma decyzja operatora”). Ustalona: audyt Nexusa z 03.10
  (`/danaco/sesje/admin/2026-10-04-601c76dd/robocze/zlozone/AUDYT.md`, ustalenie KRYTYCZNE w rozdz. 3) — port
  `127.0.0.1:8960` należy w Caddy (`danaco-nexus.caddy:266-267`, `import danaco-nexus-one 127.0.0.1:8960 …`) i w
  konfiguracji Nexusa (`NEXUS_SYNC_NEXUS_ONE_URL`) do serwera Sync Nexus One. Od 16:03 do 23:03 UTC brama kierowała
  ruch z internetu (`/nexus-one/sync/`) do usługi diagnostyki, więc stan serwera był publiczny. Właściciel przeniósł
  diagnostykę na 9180 o 23:03 (sesja e4e75c3b, `OPIS.md`: „decyzja właściciela … adres publiczny zwraca 502”).
- Nieprawdziwe albo niepełne twierdzenia raportu wykonawcy:
  - „weryfikacja na żywo potwierdziła trafność wszystkich sekcji” — sprawdzał jednorazowym `stan`, w którym nie ma
    średniej procesora z 10 minut, więc nie widział klasyfikacji „zapomniane” ani oceny aktywności sesji z usługi
    (usterki U1–U4);
  - „brak rozjazdu” stanu i walidacji `akcje.py` — rozjazd był (U4, U5);
  - kosz „co do bajta równy `du -sb`” — `du` na nexusie to uutils, którego `-b` liczy rozmiar pozorny bez katalogów;
    zajętość dysku (`du -s -B1`) była o ok. 10% większa, a strona opisuje pole jako „ile miejsca na dysku” (U8);
  - „`/` 50,5% vs df 62%” — na nexusie `df` pokazuje 51% (62% to `/` danaco-server); wynik programu był zgodny.
- Pliki wykonawcy w `$TMPDIR/diagnostyka-proby/zbieranie-systemu/` (`stan.json`, `ustawienia.json`, `run/`, `wyjscie/`)
  zostały; to `$TMPDIR` (czyści się sam). Procesów ani jednostek z jego worktree nie znalazłem.

## 2. Usterki

### 2.1. Naprawione (commit `4cb252b`)

| Nr | Waga | Usterka i dowód | Naprawa |
|---|---|---|---|
| U1 | istotna | „Zapomniane” obejmowały procesy kontenerów (cgroup `docker-<id>.scope` też kończy się na `.scope`). Produkcja nexusa 09:09 UTC: 22 zapomniane, w tym 11 procesów głównych kontenerów `node main.js` (m.in. `nexus-one2-produkcja-account-api-1`, `nexus-cloud-api-1`), 22 alarmy „Zapomniany proces … prawie nic nie robi” i 11 uwag grup „Procesy do przejrzenia — zapomniane”, czyli zachęta do zatrzymania produkcyjnych kontenerów jako „pozostałości po próbie”. | `procesy._znajdz_zapomniane` pomija grupy `kontener` i `maszyna` (README już mówi „zapomniane — sesje logowania”). Po naprawie, ta sama chwila: 11 zapomnianych, 0 w kontenerach (zostały procesy `chrome` z `session-723.scope`, 4 dni bez użycia procesora — trafne). |
| U2 | istotna | Aktywność sesji Claude brana tylko z `sesja.json`, a hook `danaco-sesja-hook` zapisuje ją wyłącznie przy SessionStart, SubagentStart, UserPromptSubmit, Stop, PreCompact i SessionEnd. Długa praca bez tych zdarzeń wyglądała na bezczynność: 08:42 sesja „Przeprowadzka /danaco → /danaco-*” (PID 2349444, procesor 2,6%, transkrypt zapisany 4 min wcześniej, ostatnie zdarzenie 33 min wcześniej) miała w produkcji przycisk „Zakończ” z opisem „bez ostatniej aktywności”; 09:09 to samo dla sesji tej orkiestracji (PID 2332983, procesor 4,8%). | `sesje.czy_aktywna`: sesja jest nieaktywna dopiero, gdy wiadomo, że przez 10 min używała ≤ 0,5% procesora i od 30 min nie było zapisu transkryptu (`transkrypt.jsonl` w katalogu sesji i `transkrypt_zrodla` z `sesja.json`) ani zdarzenia niezakończonej sesji; nieznany procesor (pierwsze 10 min usługi) = aktywna. `ostatnia_aktywnosc` sesji w stanie = później z dwóch: zdarzenie albo zapis transkryptu. |
| U3 | istotna | Dopasowanie procesu do `sesja.json` po czasie utworzenia wymagało różnicy ≥ 0 s, a `utworzono` jest obcięte do pełnej sekundy: 4 z 9 sesji na nexusie (różnice −0,08 … −0,29 s) nie miały nazwy ani aktywności i oceniał je tylko zapas „wiek i procesor”. | `sesje._rekord_procesu`: tolerancja −2 s i wybór najbliższego zapisu (`abs`). Po naprawie 9/9 sesji ma nazwę i aktywność. |
| U4 | istotna | Rozjazd stanu i walidacji: `akcje._znajdz_proces` czyta świeżą tabelę bez średniej procesora z 10 min, więc ocena sesji przy akcji różniła się od oceny w stanie (sesja bez zapisu: w stanie „Zakończ” dostępne, przy `przygotuj` odmowa). | `procesy.zastosuj_ostatnie_powody` (już wołana przez `akcje.py`) przywraca też `cpu_10min` z ostatniej pełnej próbki. Sprawdzone na żywo: dla 9 sesji pole `akcje` w stanie i wynik `przygotuj` zgodne 9/9. |
| U5 | istotna | „Sama usługa diagnostyki” chroniona tylko przez `os.getpid()`. Ocena liczona poza procesem usługi (polecenie `stan`, akcja zlecona przez SSH `wykonaj-podpisane` — dziś jedyna droga do danaco-server, bo `wg-danaco` nie istnieje) pokazywała produkcyjną usługę jako możliwą do zakończenia: `stan` z 08:41, PID 4151414 `danaco-diagnostyka.service`, `akcje=['zakoncz-proces']`, `blokada=None`. | `procesy.ocen_zakonczenie` rozpoznaje usługę także po jednostce `danaco-diagnostyka.service` (stała z `NAZWA_USLUGI`). Po naprawie: blokada na nexusie (instancja próbna) i na danaco-server (`stan`, PID 313894); jednostki próbne `danaco-diagnostyka-proba*` nie są chronione. |
| U6 | drobna | Wzorzec `user@*.service` chronił wszystkie zakresy aplikacji użytkownika, bo `jednostka_cgroup` brała ostatni składnik `.service`: `chrome` PID 4101805 (`user@1001.service/app.slice/app-org.chromium…scope`) z blokadą „chroniona usługa user@1001.service … mogłoby odciąć dostęp do serwera” (nieprawda). | `jednostka_cgroup` zwraca usługę tylko wtedy, gdy najgłębszą jednostką ścieżki jest `.service` (`init.scope` = sam menedżer). `systemd --user` dalej chroniony, `chrome` ma przycisk (ryzyko średnie). |
| U7 | drobna | Proces wiszący (stan D ≥ 10 s) dostawał przycisk, choć jego powód brzmiał „jądro nie pozwala go zakończyć”, a kontrakt (4.4) i strona („Nie da się go zakończyć z tej strony”) mówią „bez akcji”. | `ocen_zakonczenie`: wiszący ma blokadę z pełnym zdaniem; walidacja akcji to samo (klasyfikacja przywracana z ostatniej próbki). |
| U8 | drobna | Kosz liczył rozmiar pozorny plików (bez katalogów), a strona i alarm opisują „ile miejsca na dysku zajmują”: nexus 2 407 909 022 B wobec `du -s -B1` 2 663 919 616 B (−9,6%); plik rzadki (np. obraz maszyny) zawyżałby wynik. | `kosz.py`: zajętość z bloków (`st_blocks × 512`, jak `du`), katalogi wpisów wliczone, twarde dowiązania raz. Wynik = `du -s -B1` minus katalogi odwzorowujące ścieżki (nie są wpisami): nexus różnica 671 744 B = te katalogi, reszta 0; danaco-server różnica 565 248 B, reszta 0. Przejście 0,27 s co 900 s. |

Testy: nowe i zmienione przypadki w `test_procesy.py` (jednostka cgroup, usługa poza procesem, menedżer użytkownika,
kontener nie jest zapomniany, wiszący bez akcji, przywrócenie `cpu_10min`), `test_sesje.py` (ta sama sekunda,
transkrypt i procesor, zakończona sesja), `test_kosz.py` (zajętość, plik rzadki, dowiązania — wartości oczekiwane z
`os.lstat`, nie zaszyte). Na starym kodzie te testy padają: 10 FAIL i 2 ERROR (sprawdzone na kopii z modułami z `58c4026`).

### 2.2. Nienaprawione (drobne, poza zakresem albo do decyzji)

- O1 `sesje.katalogi[].aktywne` liczy zapisy ze stanem „aktywna” w `sesja.json` (admin: 28), a działa 9 procesów
  Claude: sesje zabite bez SessionEnd zostają „aktywne”. Opis kolumny na stronie mówi „ile sesji jest teraz
  aktywnych”, nagłówek sekcji „te, które jeszcze nie zostały zakończone”. Do decyzji obszaru strony: zmienić dymek albo
  liczyć sesje z działającym procesem.
- O2 Sesja czekająca ponad 30 min na zadanie w tle, które nie używa procesora i nie pisze do transkryptu, przy
  bezczynnym procesie Claude zostanie uznana za nieaktywną (przycisk z ryzykiem średnim i informacją, że rozmowę da się
  wznowić). Pełne rozwiązanie wymaga rozpoznawania procesów narzędzi sesji — poza minimalną poprawką.
- O3 W drodze SSH (`wykonaj-podpisane`) średnia procesora jest nieznana, więc każda sesja Claude na serwerze docelowym
  jest tam aktywna (odmowa), nawet gdy stan tego serwera pokazuje przycisk. Kierunek bezpieczny; dotyczy tylko
  danaco-server (dziś bez sesji Claude) do czasu drogi HTTP przez WireGuard (obszar usluga-i-akcje).

## 3. Sprawdzenia na żywo

| Obszar | Jak | Wynik |
|---|---|---|
| Pamięć | `free -b` tuż po próbce | nexus: `razem_b` = total (134 647 836 672), swap użyty identyczny, dostępne i pamięć podręczna w granicach dryfu (< 70 MB); danaco-server: total i swap identyczne, buff/cache różnica 4 KiB |
| PSI | `/proc/pressure/{cpu,memory,io}` | identyczne co do setnych na obu serwerach |
| Dyski | `df -B1` (Use% zaokrąglane w górę) | nexus `/` 50,6 / 51%, `/danaco` 80,9 / 81%, `/boot` 29,1 / 30%, pętle stref obecne, `/var/crash` (bind) zwinięty do `/danaco`; server `/` 61,8 / 62%, `/danaco` 69,0 / 69%, i-węzły 72,6 / 73%, `/boot/efi` (vfat) i-węzły `null` |
| Procesy | `ps -e` | nexus 833 / 834, server 408 / 406 (dryf); zombie `setup.sh` z rodzicem `minio` (akcja na rodzicu, skutek „zatrzyma cały kontener”) |
| Sieroty | cele próbne: `sleep` z usuniętym katalogiem, `sleep` z martwym `CLAUDE_PID`; `danaco-sieroty-ubij` w trybie próby | obie sieroty wykryte z trafnym powodem i ryzykiem niskim; skrypt przed testem: 0 kandydatów = program 0; reguły Pythona zgodne ze skryptem (porównanie kodu) |
| Zatrzymany, zombie | `sleep` + SIGSTOP, własny rodzic z niezebranym dzieckiem | wykryte; zombie bez akcji z wyjaśnieniem, rodzic z akcją |
| Zapomniane | instancja z poprawkami ≥ 10 min obok produkcji | przed: 22 (11 kontenerów); po: 11 (0 kontenerów) — U1 |
| Sesje Claude | `sesja.json`, czasy transkryptów, procesor | przed: 4/9 bez zapisu, sesje pracujące z przyciskiem; po: 9/9 dopasowane, chroniona m.in. sesja tej orkiestracji, przycisk tylko dla sesji 302198 (0% procesora przez 10 min, ostatnia praca 08:36) |
| Wymaganie nr 1 | wszystkie procesy z list stanu | każdy ma `akcje` albo `blokada` z pełnym zdaniem (0 wyjątków na obu serwerach); `przygotuj` dla PID 1, `systemd-journald`, `sshd` (ssh.service), produkcyjnej usługi diagnostyki, sesji aktywnych, zombie → `cel-niedozwolony` z tym samym zdaniem co w stanie; dla sierot, zatrzymanego, rodzica zombie, zwykłego `sleep`, `chrome` → OK |
| Akcja z hasłem | instancja próbna 127.0.0.1:18981, moduł hasła i skrót próbne w `$TMPDIR` | złe hasło → `zle-haslo`, proces żyje; dobre → zakończony (TERM; zatrzymany — KILL po 10 s); wszystkie cele próbne zakończone akcją |
| Kosz | `du -s -B1` na obu serwerach | U8: różnica = katalogi odwzorowujące ścieżki, reszta 0 |
| Sekrety | wzorce tokenów, `CLAUDE_CODE_OAUTH_TOKEN`, ciągi hex/base64, dane w adresach; maskowanie poleceń wszystkich 356 procesów z `cmdline` | 10 procesów ma token OAuth w `environ`; 0 trafień w `stan.json` i `index.html` produkcji, instancji próbnej i stanie danaco-server; w poleceniach tylko zamaskowane `--token-file •••`, `-auth •••` |
| Koszt zbierania | czas procesora procesu w oknie 379 s bez zakłóceń | instancja z poprawkami (bez sąsiada) 0,451 s / 10 s; produkcja w tym samym oknie (z sąsiadem przez SSH) 0,466 s / 10 s; produkcja średnio od 23:03: 0,35 s / 10 s (1204 s CPU w 34 462 s); próbka 440–520 ms czasu rzeczywistego przy ok. 830 procesach |
| Regresja | `git diff 12c79c4..HEAD -- diagnostyka/`, testy, scalenie próbne | zmiany tylko w 3 modułach i 3 testach obszaru; brak konfliktów z gałęziami usluga-i-akcje, zbieranie-uslug, interfejs |

Pozostałe moduły obszaru przejrzane bez usterek: `kontekst.py`, `ustawienia.py` (domyślne 9180, walidacja),
`pliki.py`, `system.py`, `oczyszczanie.py`, `trend.py`. Koszt nowego kodu: kilka `stat` na zapis sesji co 30 s,
jeden `lstat` na katalog kosza co 900 s.

## 4. Stan po pracy

- Moje procesy: brak. Instancja próbna (PID 28192, potem 131424) zatrzymana SIGTERM, port 18981 wolny; cele próbne
  (26525–26530) zakończone akcją usługi.
- Pliki: `$TMPDIR/diagnostyka-proby/zbieranie-systemu/weryfikator/` (stany JSON jako dowody, wyniki testów); próbne
  hasło, skrót i klucz usunięte. Katalog prób na danaco-server usunięty (`rm` z nakładką kosza).
- Produkcja: nietknięta na obu serwerach (bez restartu, bez zapisu w `/etc`, `/usr/local/sbin`,
  `/danaco/wymiana/admin/diagnostyka`, bez zmian zapory).
- Dziennik: próby akcji instancji próbnej (09:00–09:10 UTC; `przygotuj`, jedna próba złego hasła, `wykonaj` na celach
  próbnych) są w `journalctl -t danaco-diagnostyka` z PID 28192 i 131424 — to nie są działania na produkcji.

## 5. Dla agenta końcowego

1. Scalenie: gałąź `diagnostyka-dokonczenie-zbieranie-systemu` do `4cb252b`. `git merge-tree` z gałęziami
   usluga-i-akcje (`5c6bc0a`), zbieranie-uslug (`0342f1b`) i interfejs (`8110878`) — bez konfliktów; pełny zestaw na
   scaleniu: 247 OK, 2 pominięte. Po scaleniu `diagnostic-config/ustawienia-danaco-*.json` mają 9180.
2. Kontrakt i plan (tylko do odczytu) — do naniesienia przy domykaniu:
   - port 9180 zamiast 8960 (rozdz. 1, 2, 5, 7 kontraktu; plan rozdz. 2, 6, D3) z powodem: 8960 należy do Sync Nexus
     One w Caddy i konfiguracji Nexusa;
   - 4.4: „zapomniane” — zakresy logowania, bez kontenerów i maszyn; „wiszące” — bez akcji (blokada z wyjaśnieniem);
   - 4.2 `kosz.rozmiar_b` — miejsce zajęte na dysku (bloki, jak `du`), bez katalogów odwzorowujących ścieżki;
   - rozdz. 6 `zakoncz-proces` (wymaganie właściciela nr 1): każdy proces poza: wątkami jądra, PID 1, usługą
     diagnostyki (jej proces, przodkowie, potomkowie i jednostka `danaco-diagnostyka.service`), procesami usług z
     `uslugi_chronione` (`user@*.service` — tylko sam menedżer użytkownika), zombie (akcja na rodzicu), wiszącymi,
     aktywnymi sesjami Claude (definicja z U2).
3. README programu (obszar zbieranie-uslug, nie zmieniałem): tabela reguł akcji (`zakoncz-proces`, dziś „aktywną sesją
   Claude Code (ostatnia aktywność < 30 min)”) — dopisać „procesem wiszącym (stan D)” i definicję aktywności z U2
   (procesor > 0,5% w 10 min albo zapis transkryptu lub zdarzenie sesji w 30 min; do 10 min po starcie usługi każda
   sesja jest aktywna); akapit „Procesy krytyczne …” — dopisać procesy wiszące; tabela stanu `kosz` — `rozmiar_b` to
   zajętość dysku. Port: README także po scaleniu (gałąź zbieranie-uslug) ma 8960 w 5 miejscach (wiersze 33, 88, 111,
   125, 241 scalonego pliku) — zmienić na 9180; wdrożony `/danaco/wymiana/admin/diagnostyka/README.md` ma już
   poprawne brzmienie tych wierszy (m.in. „port (9180; 8960 należy do Nexus One)”).
4. Strona (obszar interfejs): dymek kolumny „Aktywne” w „Zapisane sesje” (O1).
5. Pozostałości z 03.10 do usunięcia (`systemctl stop`, nie `kill`): nexus `danaco-diagnostyka-proba-akcji.service`
   (PID 964933, port 18971) i `danaco-diagnostyka-proba.service` (`sleep 100000`, PID 968126); danaco-server
   `danaco-diagnostyka-proba.service` (`sleep 100000`, PID 83825). Strona pokazuje je jako usługi `danaco-*` z przyciskiem
   restartu.
6. Wpisy `pam_unix(runuser) session opened/closed` co 15 s: `wg-danaco` nie istnieje na żadnym serwerze (usługa
   słucha na 10.77.0.x dzięki `IP_FREEBIND`), więc stan sąsiada idzie zapasową drogą SSH — zachowanie zgodne z D4, nie
   błąd tego obszaru. Zniknie po uruchomieniu WireGuard; wcześniej można wywoływać `ssh` bez sesji PAM (np. `setpriv`
   zamiast `runuser`) — decyzja obszaru usluga-i-akcje.
7. Testy całego programu piszą do prawdziwego dziennika `journalctl -t danaco-diagnostyka` (wpisy `start serwer=…
   wyjscie=…/diag-test-…`, `zrodlo=… blad=…`) — mieszają się z dziennikiem akcji (zgłosił to też weryfikator
   zbieranie-uslug).
8. Sesja 601c76dd („Audyt i plan naprawy Nexus”) przygotowuje łatki `13-diagnostyka-port.diff` i
   `13-diagnostyka-posrednik.diff` na bazie `c32879a` (port oraz odrzucanie żądań z nagłówkami pośrednika
   `X-Forwarded-For`) — uzgodnić, żeby nie wprowadzać tych zmian dwa razy.
9. Po wdrożeniu (najwcześniej 10 min po starcie usługi) sprawdzić w `/run/danaco-diagnostyka/stan.json` nexusa:
   `procesy.zapomniane` bez procesów kontenerów (dziś zostają procesy `chrome` z `session-723.scope`), wszystkie sesje
   Claude z nazwą, brak przycisku przy sesjach pracujących (w tym sesji orkiestracji), `kosz.rozmiar_b` ≈ `du -s -B1
   /danaco/kosz`, produkcyjna usługa z blokadą także w `danaco-diagnostyka stan`.
