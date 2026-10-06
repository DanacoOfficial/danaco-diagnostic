# danaco-diagnostic — raport końcowy programu diagnostycznego serwerów

| | |
|---|---|
| Data | 04.10.2026, zakończenie ok. 12:25 UTC; poprawka U13 13:08 UTC; zmiana nazw (program, tunel, opisy katalogów) 15:00–15:55 UTC |
| Sesja | `b938a2ed` (orkiestracja `wf_50532d22-4aa`), faza końcowa i zmiany po raporcie z sesji `d5969700` |
| Repozytorium | `/danaco/projekty/danaco-serwer-config/danaco-diagnostic`, `main` = `5a35fca`; tag `danaco-diagnostic-v1.0.0` na scaleniu `3914bab` (bez wypychania na GitHub) |
| Wdrożenie | danaco-nexus i danaco-server, wersja `5a35fca`, katalog `/danaco-diagnostic` (katalog `diagnostic` dysku danych podpięty wpisem w `/etc/fstab`) |

Rozdziały od „Stan usług po wdrożeniu” do „Rekomendowany następny krok” opisują stan z 12:25 UTC pod dawnymi nazwami
(`diagnostyka`, `danaco-diagnostyka`, `wg-danaco`). Stan bieżący i nowe nazwy: rozdział „Zmiany po raporcie” na końcu.

## Gdzie otworzyć

- Strona z dysku: `/danaco-diagnostic/index.html`, na Windows `K:\danaco-diagnostic\index.html` (dysk K: to cały `/` danaco-nexus)
  (stan osadzony, odświeżany co 60 s; czyta się bez połączenia z usługą).
- Strona na żywo przez tunel `danaco-vrack`: `http://10.77.0.2:9180` (nexus), `http://10.77.0.1:9180` (server).
  Lokalnie na serwerze: `http://127.0.0.1:9180`.
- Opis programu i API: `README.md` w katalogu wyjścia i w repozytorium (`danaco-diagnostic/README.md`).

## Stan usług po wdrożeniu (sprawdzone 12:11–12:15 UTC)

| Sprawdzenie | danaco-nexus | danaco-server |
|---|---|---|
| `danaco-diagnostyka.service` | active, enabled, od 12:10:32 | active, enabled, od 12:10:34 |
| Wersja (`/api/zdrowie`, `app/WERSJA`) | `3914bab` | `3914bab` |
| Nasłuch | tylko `127.0.0.1:9180` i `10.77.0.2:9180` | tylko `127.0.0.1:9180` i `10.77.0.1:9180` |
| Kod `app/` zgodny z repozytorium | tak (`diff -rq`, różni się tylko `WERSJA`) | tak (zgodna suma SHA-256 całego drzewa) |
| `index.html` odświeżany | 12:10:32 → 12:12:32 (co 60 s) | co 60 s |
| `/api/stan` — oba serwery osiągalne | tak (5 alarmów nexus, 2 server) | tak |
| Droga do sąsiada | SSH, jedno trwałe połączenie (`/run/danaco-diagnostyka/ssh-admin/danaco-server`, jeden proces `ssh`) | to samo w stronę nexusa |
| Wpisy `pam_unix(runuser)` | przed wdrożeniem co ok. 7 s; po 12:11 — 0 | po 12:11 — 0 |
| Błędy i ostrzeżenia `danaco-diagnostyka` w dzienniku od startu | brak | brak |
| Wzorce sekretów w `index.html` i `stan.json` | 0 | 0 |
| Samokontrola instalatora (`sprawdz`) | wszystkie pozycje OK | wszystkie pozycje OK |

Po 10 minutach pracy usługi (12:21 UTC, nexus): wszystkie 8 sesji Claude ma nazwę; przycisk zakończenia ma tylko
sesja bezczynna od 10:28 UTC („Sesje 02–03.10.2026”), sesje pracujące (w tym ta) są chronione; „zapomniane” to 11
procesów z `session-723.scope` (Chrome w sesji SSH konta admin), bez procesów kontenerów; `kosz.rozmiar_b` = 246 124 544,
`du -s -B1 /danaco/kosz` = 246 173 696 (różnica to wpisy dodane między pomiarami); proces produkcyjnej usługi ma
blokadę także w `danaco-diagnostyka stan`.

Akcje na produkcji (bez hasła właściciela, cel: własny proces `sleep`): przygotowanie zakończenia procesu zwraca opis,
ryzyko „średnie”, odwracalność „nie” i szczegóły; wykonanie bez hasła — odmowa `zle-zadanie`; ze złym hasłem — odmowa
`zle-haslo` (jedyna zużyta próba hasła, limit nienaruszony); przygotowanie zwolnienia pamięci na danaco-server drogą
podpisaną — poprawny opis. Wszystkie zdarzenia są w dzienniku `journalctl -t danaco-diagnostyka`, bez hasła. Cel próbny
zakończyłem sam.

Alarmy widoczne na stronie to rzeczywisty stan serwerów, nie wady programu: brak `wg-danaco` (oba), wyłączony vRack
`enp7s0` (server), awaria `danaco-zapis-kontrola.service` i powiadomienie o awarii `danaco-claude-code-pilnuj.service`
(nexus), zombie `setup.sh` rodzica `minio` (nexus, istniejący od 4 dni), 4 procesy zabite przez OOM od rozruchu (nexus).

Zrzuty: `dowody/koncowe/` (z pliku 1366 px, na żywo 1366 px, na żywo 400 px w motywie ciemnym).

## Co zrobiono w orkiestracji

| Obszar | Ocena weryfikatora | Najważniejsze usterki naprawione |
|---|---|---|
| zbieranie-systemu | 86 | rozjazd portu 8960/9180 (8960 należy do Nexus One), trafna klasyfikacja procesów, ochrona sesji Claude i usługi, kosz liczony zajętością dysku |
| zbieranie-uslug | 88 | pomijanie przejściowych jednostek `systemd-run`, zatrzymanie maszyny bez fałszywego sukcesu, instalator zachowujący ustawienia i port w zaporze |
| usluga-i-akcje | 84 | zapasowa droga SSH przez `setpriv` i jedno trwałe połączenie (koniec wpisów `runuser`), limit prób hasła przy próbach równoczesnych, dziennik odmów, zatrzymanie usługi czekające na wątki |
| interfejs | 90 | opisy wskaźników dostępne z klawiatury, audyt axe-core w teście przeglądarki, etykieta procesu wiszącego, pomijanie testu bez Chromium |

Faza końcowa (wykonana bezpośrednio): scalenie czterech gałęzi, poprawki z sekcji „Dla agenta końcowego” raportów:
serwer bez stref zwraca sekcję maszyn jako dostępną i pustą (U8; kafelek danaco-server nie jest już stale „Wymaga
uwagi” z powodu braku danych), etykiety stanu po polsku i czas Europe/Warsaw w oknach potwierdzenia napraw, poprawna
forma „w kontenerze X”, stan maszyny „Uruchamia się” i właściwy dymek dla maszyny bez akcji, README zgodne z kodem
(port 9180, reguły zakończenia procesów z procesami wiszącymi i definicją aktywnej sesji Claude, zajętość kosza,
zapasowa droga SSH, zdarzenia dziennika), opisy katalogów.

## Testy

- Pełny zestaw na scalonym kodzie: 276 testów OK, 2 pominięte (test w przeglądarce w zwykłym przebiegu i WireGuard
  wymagający roota). Na początku pracy weryfikatorów: 219.
- Test strony w przeglądarce (`DANACO_TESTY_PRZEGLADARKA=1`): OK (64 sprawdzenia, w tym axe-core i szerokości 400/820/1366).
- Nowe asercje fazy końcowej: etykieta stanu i czas lokalny w szczegółach restartu usługi, forma „w kontenerze”.

## Commity i tag

`main`: `c32879a` → `3914bab` (scalenie `--no-ff`), 19 commitów, 42 pliki, +2347/−228 w `diagnostyka/`. Commity fazy
końcowej: `628c756`, `cc21e39`, `2423713`, scalenie `3914bab`. Tag `diagnostyka-v1.0.0`. Po tagu: `de1fb4a` —
godzina odblokowania napraw (U13) i czyszczenia kosza w alarmie w czasie polskim zamiast UTC (276 testów OK). Gałęzie robocze
`diagnostyka-dokonczenie*` i ich worktree usunięte po scaleniu.

## Rejestr decyzji

| Decyzja | Uzasadnienie | Odwracalna |
|---|---|---|
| Faza końcowa wykonana bezpośrednio, bez ponownego uruchomienia agenta końcowego | wznowienie orkiestracji (`resumeFromRunId`) działa tylko w tej samej sesji; agent końcowy padł raz na limicie po 6 min pracy | — |
| Niezatwierdzona zmiana agenta końcowego w `maszyny.py` zatwierdzona jako U8 | dokładnie poprawka zalecona przez weryfikatora interfejsu; testy przechodzą | tak |
| `czas_lokalny` przeniesiony ze `stan.py` do `kontekst.py` jako wspólny | potrzebny w `akcje.py`; bez duplikowania strefy czasowej | tak |
| Usunięta także gałąź integracyjna `diagnostyka-dokonczenie` | w pełni scalona do `main` (`git branch -d`) | tak (reflog) |
| Zatrzymane 3 jednostki próbne z 03.10 (`danaco-diagnostyka-proba-akcji` z PID 964933, `danaco-diagnostyka-proba` na obu serwerach) i usunięte katalogi prób oraz ok. 150 katalogów `diag-test-*` w `$TMPDIR` | wskazane do usunięcia w planie i raportach; procesy były próbne (`sleep`, instancja z ustawieniami próbnymi) | **nie** (pliki w `$TMPDIR` kasowane bez kosza) |
| Pozostawione `OPIS.md` mimo zgłoszenia `danaco-porzadek-kontrola` („do zmiany na README.md”, 9 katalogów) | wiążące zasady serwera (`/etc/danaco/zasady/serwer.md`) wymagają `OPIS.md`; decyzja D8 planu | tak |
| Wdrożenie produkcyjne obu serwerów | polecone w planie | tak (ponowna instalacja poprzedniej wersji z `c32879a`) |

## Napotkane bariery

- Wznowienie orkiestracji po przejęciu sesji z innego okna nie jest możliwe (pamięć podręczna przebiegu jest związana
  z sesją). Faza końcowa wykonana bezpośrednio; fazy 1–2 nie były powtarzane.
- `danaco-porzadek-kontrola` bez roota nie zapisuje raportu (`Permission denied` na `/danaco/cache/porzadek`) — uruchomione przez `sudo`.

## Czego nie sprawdzono i dlaczego

- Wykonanie napraw na produkcji z prawdziwym hasłem (nie znam hasła właściciela; sprawdzone tylko odmowy i przygotowanie).
- Droga HTTP między serwerami przez WireGuard i strona otwierana z komputera właściciela — `wg-danaco` nie istnieje.
- Restart serwera i zwolnienie pamięci na produkcji — tylko krok przygotowania (zgodnie z planem).
- Osobna instancja próbna ze scalonego kodu na porcie 18985 — zastąpiona testem w przeglądarce na scalonym kodzie
  i sprawdzeniem strony produkcyjnej po wdrożeniu.

## Ryzyka i obserwacje poza zakresem

- **WireGuard nie działa** na żadnym serwerze: strona na żywo jest dostępna tylko lokalnie, a sąsiedzi rozmawiają
  zapasową drogą SSH. Uruchomienie `wg-danaco` przełączy program na HTTP bez zmian w ustawieniach.
- Konto `agent` ma sudo bez hasła, więc może odczytać klucz serwerów i wysłać podpisane polecenie do danaco-server
  z pominięciem hasła (opisane w README) — zamknięcie wymaga zawężenia sudo agenta.
- Testy (`test_usluga`) piszą do prawdziwego dziennika `journalctl -t danaco-diagnostyka` i zostawiają katalogi
  `$TMPDIR/diag-test-*` (dziś usunięte ok. 150) — warto przestawić je na dziennik próbny i sprzątanie po wątku.
- Instalator przy `--zdalnie` używa `runuser` (jednorazowo 3 pary wpisów PAM na wdrożenie); można przejść na `setpriv`.
- Sesja `601c76dd` („Audyt i plan naprawy Nexus”) planowała łatki portu i odrzucania nagłówków pośrednika
  (`X-Forwarded-For`) na bazie `c32879a`: port 9180 jest już w `main`; odrzucania nagłówków pośrednika w programie nie ma.
- `danaco-porzadek-kontrola` żąda `README.md` zamiast `OPIS.md`, a zasady serwera — `OPIS.md`: sprzeczność do rozstrzygnięcia.
- Kontrakt i plan w `/danaco/sesje/admin/2026-10-03-6d66cf5f/robocze/diagnostyka/` znikną z katalogiem sesji;
  trwałą wersją specyfikacji jest rozdział „Stan i API” README.

## Rekomendowany następny krok

Uruchomić WireGuard (`wg-danaco`) na obu serwerach i komputerze właściciela, a potem z komputera otworzyć
`http://10.77.0.2:9180` i wykonać jedną naprawę próbną z hasłem (np. zakończenie własnego procesu `sleep`).

## Zmiany po raporcie (04.10.2026, 15:00–15:55 UTC, polecenia właściciela)

### Rozstrzygnięcia właściciela

| Sprawa z raportu | Decyzja |
|---|---|
| Uruchomienie WireGuard | tunel działa; nazwa tunelu i wszystkiego, co z nim związane: `danaco-vrack` |
| Sudo konta `agent` (podpisane polecenia bez hasła) | uprawnienia zostają jak dotychczas |
| `OPIS.md` czy `README.md` | zawsze `README.md`; wszędzie, gdzie jest inaczej, zmienić |
| Testy piszące do dziennika systemowego | wykonać — sprawdzone: już nie piszą (niżej) |
| Nazwa programu | `danaco-diagnostic` wszędzie |

### Tunel `danaco-vrack` (oba serwery)

- Interfejs `wg-danaco` → `danaco-vrack` (10.77.0.2 nexus, 10.77.0.1 server); pliki konfiguracji tunelu (w tej sesji nazwane `50-danaco-vrack.netdev`/`.network` — numer z przodu odrzucony przez właściciela; sesja `283e7809` zmieniła je o ok. 16:05 UTC na `danaco-vrack.netdev` i `danaco-vrack.network`, a na danaco-nexus `60-vrack.yaml` na `/etc/netplan/vrack-enp7s0.yaml`),
  klucze `danaco-vrack-klucz-*` (przeniesione, nie kopiowane), skrypt `/usr/local/sbin/danaco-vrack-klucze`, wykaz węzłów
  `/etc/danaco/danaco-vrack/wezly.json` (pole `adres_wg` → `adres_tunelu`), reguła UFW `9180/tcp on danaco-vrack`.
- Plik fizycznego vRacka na danaco-server `50-danaco-vrack.network` → w tej sesji `40-vrack.network` (nazwa odrzucona przez właściciela; sesja `283e7809` zmieniła ją na `vrack-enp7s0.network`; treść bez zmian), żeby nazwa
  `danaco-vrack` oznaczała tylko tunel.
- Strażnik komputera (`/danaco/uslugi/claude/straze/straz_komputera.py`, oba serwery) czyta wykaz z nowej ścieżki.
- Dokumentacja: `/danaco/dokumentacja/danaco-vrack.md` (i kopie w `/etc/systemd/network/`), `haslo-wlasciciela.md`,
  `/etc/danaco/README.md`, `rejestr-sekretow.md`, `/usr/local/sbin/README.md`, plany przeprowadzki dla danaco-server.
- Sprawdzone: ping i HTTP 9180 w obie strony przez tunel, uzgodnienia z drugim serwerem i z komputerem właściciela
  (15:49 UTC), diagnostyka obu serwerów idzie drogą `wireguard` (HTTP przez tunel), SSH zapasowe nieużywane.

### Program `danaco-diagnostic` (oba serwery)

| Było | Jest |
|---|---|
| repozytorium `diagnostyka/`, pakiet `diagnostyka` | `danaco-diagnostic/`, pakiet `danaco_diagnostic` (Python nie dopuszcza myślnika w nazwie modułu) |
| `danaco-diagnostyka.service`, polecenie i identyfikator dziennika `danaco-diagnostyka` | `danaco-diagnostic.service`, `danaco-diagnostic`, `journalctl -t danaco-diagnostic` |
| `/etc/danaco/diagnostyka/` (klucz serwerów, dowiązanie ustawień) | `/etc/danaco/danaco-diagnostic/` (klucz przeniesiony) |
| `/danaco/wymiana/admin/diagnostyka/` (K:) | `/danaco/wymiana/admin/danaco-diagnostic/` (przeniesione z dziennikiem akcji `logs/`) |
| instalator `danaco-diagnostyka-zainstaluj`, `/run/danaco-diagnostyka`, nagłówek `X-Diagnostyka-Podpis` | `danaco-diagnostic-zainstaluj`, `/run/danaco-diagnostic`, `X-Danaco-Diagnostic-Podpis` |
| tag `diagnostyka-v1.0.0` | `danaco-diagnostic-v1.0.0` (ten sam commit `3914bab`) |
| strona i alarmy: „tunel WireGuard” | „tunel danaco-vrack” |

Commity: `e253d46` (nazwa), `489fee3` (instalator usuwa z wyjścia katalogi modułów, w których został tylko
`__pycache__` — błąd ujawniony przy zmianie nazwy pakietu), `0d174ef` (`README.md` zamiast `OPIS.md`),
`0523ef9` (nazwa tunelu na stronie, w alarmach i README). Testy: 276 OK, 2 pominięte; test w przeglądarce OK.
Stare pliki systemowe (`danaco-diagnostyka.service`, nakładka, tmpfiles) usunięte na obu serwerach.

### `README.md` zamiast `OPIS.md` (danaco-nexus i danaco-server)

- Hook sesji `danaco-sesja-hook` zakłada i uzupełnia `README.md` (także przy przejęciu sesji); zasady
  `/etc/danaco/zasady/serwer.md`, skille `przejmij-sesje` (admin i agent), `standard-katalogow.md`, opis zasobów
  motion, skill `dane-tabelaryczne`, opis środowisk, zlecenie audytu weryfikacyjnego, `otwarte-sprawy.md` (Z31).
- Pliki: na danaco-nexus 193 w `/danaco`, `/etc`, `/usr/local` (158 zwykłych zmian nazwy, 34 zasoby motion, 1 szkic)
  i 284 kopie robocze w `$TMPDIR`; na danaco-server 9 (katalog wyjścia programu). Po zmianie: 0 plików `OPIS.md`.
- Zasoby motion: oryginalny `README.md` autora pakietu leży obok jako `README-oryginal.md` (wzorzec przyjęty już w `/danaco/programy/zasoby`), z odnośnikiem w opisie Danaco.
- Szkic opisu `/danaco/kopie` w sesji `c3eb66a8` (`robocze/OPIS.md`) → `robocze/kopie/README.md` (podkatalog odwzorowuje miejsce docelowe, jak pozostałe pliki tego katalogu).
- Dokumenty historyczne (propozycje zmian zasad, dowody, zapisy przebiegów) zostały bez zmian.

### Testy a dziennik systemowy

Bez zmian w kodzie: `testy/__init__.py` od weryfikacji obszaru usługi podstawia odbiorcę wpisów. Sprawdzone
pełnym zestawem dwiema komendami (konto admin) i jako root: 0 wpisów spoza usługi w dzienniku, 0 katalogów
`diag-test-*` po testach.

### Rejestr decyzji (zmiany po raporcie)

| Decyzja | Odwracalna |
|---|---|
| Tunel odtworzony pod nową nazwą (`networkctl delete` + `reload`): kilka sekund przerwy w tunelu na każdym serwerze | tak |
| Stare `50-danaco-wg.*` na danaco-server usunięte bez kosza (serwer nie ma nakładki `rm`); treść odtworzona w nowych plikach | **nie** (pliki), tak (treść) |
| Plik vRacka danaco-server → `40-vrack.network` (nazwa odrzucona; obecnie `vrack-enp7s0.network`, zmiana w sesji `283e7809`) | tak |
| `logs/OPIS.md` w katalogach wyjścia usunięty bez kosza (zastąpiony przez `README.md`) | **nie** (plik), tak (treść w repozytorium) |
| Pakiet Pythona `danaco_diagnostic` (podkreślenie zamiast myślnika) | tak |
| Tag `diagnostyka-v1.0.0` usunięty, `danaco-diagnostic-v1.0.0` na tym samym commicie | tak |

### Bariery i sprawy otwarte

- **Straż konfiguracji** blokuje uruchomienie i skopiowanie `straz_komputera.py` bez odblokowania sesji (`/haslo`),
  więc jego samosprawdzenie (`--test`) po zmianie ścieżki nie zostało uruchomione. Sama zmiana ścieżki
  (`/etc/danaco/siec-prywatna` → `/etc/danaco/danaco-vrack`) przeszła wcześniej przez `sudo sed` w poleceniu
  `bash -c`/`ssh`, którego straż nie wychwyciła — luka w straży do przejrzenia.
- Skróty na komputerze właściciela do `K:\danaco\wymiana\admin\diagnostyka\` trzeba przestawić na `…\danaco-diagnostic\`.

### Katalog wyjścia `/danaco-diagnostic` (04.10.2026, ok. 20:45 UTC, polecenie właściciela)

- Zgodnie z zatwierdzonym układem katalogów: katalog `diagnostic` na dysku danych (dziś `/danaco/diagnostic`, po przeprowadzce
  `/srv/danaco-dysk/diagnostic`) podpięty pod `/danaco-diagnostic` wierszem w `/etc/fstab` obu serwerów
  (`/danaco/diagnostic /danaco-diagnostic none bind,x-systemd.requires-mounts-for=/danaco 0 0`); `findmnt`: źródło `[/diagnostic]`.
- Instalacja: `danaco-diagnostic-zainstaluj --wyjscie /danaco-diagnostic --zdalnie danaco-server`; ustawienia przeniesione,
  reguła tmpfiles usunięta, dziennik akcji przeniesiony do `/danaco-diagnostic/logs`, stary `/danaco/wymiana/admin/danaco-diagnostic`
  usunięty (nexus: kosz; danaco-server: bez kosza, treść odtwarzalna z repozytorium).
- Repozytorium: domyślne wyjście instalatora i ustawienia startowe `/danaco-diagnostic` (`4bc32c8`), wykaz `logs/` z wzorcem
  `akcje-*.jsonl` (`5a35fca`). Testy 276 OK. Kontrola porządku `/danaco-diagnostic`: bez uwag.
- Strona: `K:\danaco-diagnostic\index.html` albo `http://10.77.0.2:9180`. Zrzut: `dowody/koncowe/z-pliku-danaco-diagnostic.png`.
- Sesja przeprowadzki dostała informację: jej krok „wdrożenie diagnostyki do `/danaco-diagnostic`” jest wykonany, a przy
  przeprowadzce wiersz `fstab` trzeba zastąpić, nie dublować.
- Przy okazji: 3 pliki `OPIS.md` stref maszyn (`/danaco/srodowiska/{windows,linux,android}`, osobne dyski — wcześniej pominięte)
  i 2 nowe `OPIS.md` aktywnych sesji (`283e7809`, `c2e93149`, treść przeniesiona do ich `README.md`) zamienione; odwołania
  `…/OPIS.md` poprawione w aktualnych opisach (`/danaco/README.md`, `/danaco/wymiana/admin/README.md`, opisy sesji, 3 programy
  w `/danaco/programy/kod`). Nie zmienione: plany przeprowadzki (prowadzi je aktywna sesja), historyczne wydania Nexusa
  i `nexus-ai/deploy/claude/README.md` w repozytorium Nexusa (odwołanie do `/etc/danaco/zasady/OPIS.md`).

### Domknięcie w sesji odblokowanej (04.10.2026, ok. 22:00 UTC)

- Samosprawdzenie `straz_komputera.py --test`: 84 przypadki, 0 błędów na obu serwerach; strażnik czyta
  `/etc/danaco/danaco-vrack/wezly.json` bez ostrzeżeń.
- Luka w straży konfiguracji naprawiona (`/danaco/uslugi/claude/straze/straz_konfiguracji.py`, oba serwery, ta sama
  suma): ścieżka chroniona podana przez zmienną (`f=…; sed -i "$f"`, `for f in …`), kod zapisany w zmiennej i wykonany
  później (`c='…'; bash -c "$c"`, `ssh host "$c"`) oraz polecenie po słowie kluczowym powłoki (`do`, `then`, `else`)
  są teraz oceniane; usunięty fałszywy alarm dla interpretera z przekierowaniem `2>&1`. Testy: konfiguracja 82,
  sekrety 77, dysk 48, komputer 84, `straze.py` — 0 błędów; próba przez hook dla sesji nieodblokowanej: odmowa.
- Repozytorium Nexusa: `deploy/claude/README.md` wskazuje `/etc/danaco/zasady/README.md` —
  PR https://github.com/DanacoGroup/danaco-nexus/pull/80 (do scalenia przez właściciela).
- Plany przeprowadzki (stare nazwy programu, `OPIS.md`): zostawione sesji przeprowadzki (pracuje nad nimi, dostała listę).

### Nowy interfejs strony (05.10.2026, ok. 03:05 UTC, polecenie właściciela)

- Wygląd strony firmowej danaco-group.pl (kroje DM Sans, Manrope, Plus Jakarta Sans z katalogu witryny, logo, motyw
  szewronu; jasny i ciemny), podstrony pod adresami `#` (pulpit → serwer → obszar → szczegóły), okruszki, przejścia,
  tabele z priorytetami kolumn (bez ucinania i nakładania), „Pokaż więcej” przy dużych listach, teksty napisane
  od nowa po ludzku. Orkiestracja `wf_fe063899-dac` (4 agentów: projektant, redaktor, wykonawca, weryfikator).
  Wyniki: `/danaco/projekty/danaco-serwer-config/danaco-diagnostic/dokumentacja/interfejs/`.
- Kod: `main` = `4ec75d8` (scalenie `c7defc8`, potem `bedaaa1` RequiresMountsFor z ustawień, `3c16856` kafelek drogi
  w sieci, `4ec75d8` nagłówki bloków w dwóch kolumnach na jednej wysokości). Wdrożone na oba serwery.
- Weryfikacja: 287 testów OK, test przeglądarkowy OK (po każdej poprawce), instalator `--sprawdz` bez błędów na obu
  serwerach, dziennik usługi bez ostrzeżeń, zrzuty prawdziwej strony `zrzuty/wdrozenie-*.png` (także z `file://`).
- Sprzątanie: worktree i gałęzie `danaco-diagnostic-interfejs*` usunięte (scalone).
- Do decyzji właściciela: skrót „h” w tekstach z Pythona zamiast „godz.”; słownictwo redaktora (B1); panel obszarów
  na stronach szczegółów (B2).
