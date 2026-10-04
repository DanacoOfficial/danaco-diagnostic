# danaco-diagnostic — diagnostyka serwerów Danaco

## Cel
Bieżący stan serwerów danaco-nexus i danaco-server w jednym pliku `index.html`: procesor, pamięć z podziałem na
procesy, swap, dyski, usługi systemd, kontenery Docker, procesy martwe, osierocone, wiszące i zapomniane, maszyny
wirtualne, sieć prywatna (vRack OVH, tunel danaco-vrack), sesje Claude Code i agentów, kosz oraz alarmy, z trendem z ostatniej
godziny. Z tej samej strony — po podaniu hasła właściciela — można wykonać naprawy z zamkniętej listy: zakończyć
pojedynczy proces, zrestartować usługę, zwolnić pamięć podręczną, zatrzymać maszynę wirtualną, zrestartować serwer.

## Kto korzysta
- Właściciel: otwiera `index.html` (z dysku K: albo z adresu usługi w sieci prywatnej).
- Usługa `danaco-diagnostic.service` na każdym serwerze: zbiera stan co 10 s, co 60 s zapisuje `index.html`,
  odpowiada stronie i drugiemu serwerowi.
- Konto `admin`: instalacja i aktualizacja (`app/danaco-diagnostic-zainstaluj`), testy.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis: cel, obsługa, instalacja, rozdział „Stan i API” | admin | tak |
| `index.html` | strona ze stanem obu serwerów (tylko w katalogu wyjścia, nie w repozytorium); zapisywana co 60 s | `danaco-diagnostic.service` | nie (odtwarzany co minutę) |
| `app/` | program: pakiet Pythona, szablon strony, szablony plików systemowych, instalator, testy (opis: `app/README.md`) | admin | tak |
| `diagnostic-config/` | konfiguracja: żywe `ustawienia.json` i wartości startowe obu serwerów (opis: `diagnostic-config/README.md`) | admin, instalator | tak |
| `logs/` | dziennik akcji naprawczych `akcje-RRRR-MM.jsonl` (opis: `logs/README.md`) | usługa | tak |

## Sprzątanie
W repozytorium nic nie jest czyszczone automatycznie. W katalogu wyjścia usługa nadpisuje tylko `index.html` i dopisuje
do `logs/` (pliki starsze niż 400 dni usuwa przy starcie). Katalog wyjścia `/danaco-diagnostic` to katalog `diagnostic` dysku
danych podpięty wpisem w `/etc/fstab` (dziś `/danaco/diagnostic`, po przeprowadzce `/srv/danaco-dysk/diagnostic`); nikt go
nie czyści. Reguła tmpfiles powstaje tylko dla wyjścia w `/danaco/wymiana` (czyszczonym po 7 dniach). Odinstalowanie:
`app/danaco-diagnostic-zainstaluj --odinstaluj` (pliki systemowe trafiają do kosza, katalog wyjścia zostaje).

## Obsługa strony
1. Otwórz `K:\danaco-diagnostic\index.html` (dysk K: to cały `/` danaco-nexus; plik zawiera ostatni stan, więc czyta się go bez połączenia z usługą) albo wejdź na
   adres usługi: `http://10.77.0.2:9180` (danaco-nexus) lub `http://10.77.0.1:9180` (danaco-server) w tunelu danaco-vrack.
2. Gdy usługa jest osiągalna, strona odświeża stan co 5 s i włącza przyciski napraw; gdy nie — pokazuje, od kiedy jest
   stan z pliku, i wyłącza przyciski z podaniem powodu.
3. Naprawa: przycisk → okno z opisem skutków, ryzykiem i informacją, czy da się ją cofnąć → hasło właściciela
   (to samo co polecenie `/haslo`) → wynik. Restart serwera wymaga dodatkowo wpisania nazwy serwera.
4. Naprawy przyjmuje wyłącznie danaco-nexus; akcję na danaco-server wykonuje on na polecenie podpisane przez nexus.
5. Pięć błędnych haseł z jednego adresu blokuje ten adres na 15 minut, dziesięć w godzinie blokuje wszystkie naprawy na godzinę.

### Co widać na stronie
- U góry kafelek każdego serwera z jednym zdaniem oceny („Wszystko w porządku”, „Wymaga uwagi”, „Awaria”, „Brak łączności”);
  kolor górnej krawędzi powtarza ocenę. Kafelek pokazuje procesor, pamięć, swap i najpełniejszy dysk oraz wstęgę z ostatniej
  godziny: słupek to minuta, jego wysokość to zajęcie procesora, pomarańczowy i czerwony kolor oznaczają, że programy czekały
  na zasoby. Kliknięcie kafelka przełącza szczegóły serwera.
- Szczegóły to sekcje: Alarmy, Naprawy serwera, Procesor i pamięć (z oczekiwaniem programów na zasoby), Kto trzyma pamięć
  (grupy, największe procesy, kto trzyma swap), Dyski, Usługi, Kontenery Docker, Procesy (martwe, osierocone, wiszące,
  zapomniane, zatrzymane), Maszyny wirtualne, Sieć prywatna, Sesje Claude, Kosz i Ostatnia godzina (wykresy). Pasek pod
  kafelkami przenosi do sekcji i zlicza w nich problemy; sekcje można zwijać, a długie listy rozwijać.
- Każdy przycisk, kolumna, kolor i wskaźnik ma opis w dymku — pełnym zdaniem: co to jest, co zrobi akcja, jakie ma skutki,
  czy da się ją cofnąć. Dymek pojawia się po najechaniu kursorem, po zaznaczeniu klawiaturą (Tab; strzałki, Home i End w
  tabelach, wykresach, wstędze i wskaźnikach) i po dotknięciu na telefonie. Esc chowa dymek, znak zapytania otwiera pomoc
  z legendą kolorów i słowniczkiem. Kolor nigdy nie jest jedyną informacją: zawsze towarzyszą mu słowo i kształt znaczka.
  Przycisk „Motyw” przełącza jasny i ciemny wygląd.

### Naprawy: ryzyko i cofnięcie
Okno potwierdzenia pokazuje opis z żywych danych serwera, co się stanie, ryzyko (niskie, średnie, wysokie — kolorem, słowem
i znaczkiem) oraz czy da się to cofnąć. Te same treści przychodzą z usługi, więc dotyczą też drugiego serwera.

| Przycisk | Co robi | Ryzyko | Cofnięcie |
|---|---|---|---|
| Zakończ (przy procesie), Zakończ rodzica (przy martwym procesie) | prosi proces o zamknięcie, po 10 s wymusza | niskie dla zbędnych (osierocone, zapomniane, zatrzymane), średnie dla zwykłych i pomocniczych procesów usługi, wysokie dla głównego procesu usługi, kontenera lub maszyny | nie; usługa albo kontener wstanie sam tylko wtedy, gdy ma to ustawione |
| Uruchom ponownie (usługa) | zatrzymuje usługę i uruchamia ją od nowa | średnie, niskie gdy usługa i tak nie działa | częściowo: usługa wraca sama, przepada tylko to, co trzymała w pamięci |
| Zwolnij pamięć podręczną | zapisuje dane na dysk i opróżnia pamięć podręczną plików | niskie | nie ma czego cofać; przez kilka minut wolniejsze odczyty |
| Zatrzymaj maszynę | wymusza koniec sesji maszyny wirtualnej | niskie dla zawieszonej, średnie dla działającej | nie; zawartość maszyny znika |
| Uruchom serwer ponownie | restart całego serwera po 15 s | wysokie | nie; wymaga wpisania nazwy serwera |

Procesy krytyczne (PID 1, wątki jądra, usługa diagnostyki, procesy chronionych usług takich jak SSH, systemd, Docker, procesy
wiszące w stanie D, zombie oraz aktywne sesje Claude) nie mają przycisku: zamiast niego strona pokazuje, dlaczego ich nie wolno
kończyć. Sesja Claude Code jest aktywna, dopóki używa procesora (ponad 0,5% w ostatnich 10 minutach) albo w ostatnich
30 minutach zapisała transkrypt lub zdarzenie niezakończonej sesji; sesja bez śladów na dysku jest uznawana za aktywną
przez pierwszą godzinę działania.

## Instalacja i aktualizacja
```
cd /danaco/projekty/danaco-serwer-config/danaco-diagnostic
app/danaco-diagnostic-zainstaluj --zdalnie danaco-server     # tutaj i na danaco-server
app/danaco-diagnostic-zainstaluj --sprawdz                    # samokontrola
```
Instalator (uruchamiany jako root; z konta `admin` sam wywołuje `sudo`):
1. kopiuje `app/`, `diagnostic-config/`, `logs/README.md` i `README.md` do katalogu wyjścia (domyślnie
   `/danaco-diagnostic`), ustawia właściciela root i prawa 0755/0644,
   a w `app/WERSJA` zapisuje wdrożoną wersję (skrót commita, z dopiskiem `-zmiany` przy niezatwierdzonych zmianach;
   plik powstaje tylko w katalogu wyjścia, nie ma go w repozytorium);
2. tworzy `diagnostic-config/ustawienia.json` z wartości startowych serwera (istniejącego nie nadpisuje) i dowiązanie
   `/etc/danaco/danaco-diagnostic/ustawienia.json`;
3. na serwerze naprawczym generuje klucz serwerów `/etc/danaco/danaco-diagnostic/klucz-serwerow` (0600), a przy `--zdalnie`
   wysyła ten sam klucz przez SSH na drugi serwer (nie jest nigdzie wypisywany);
4. instaluje nakładkę `/usr/local/sbin/danaco-diagnostic`, jednostkę `danaco-diagnostic.service` i (dla wyjścia
   w `/danaco/wymiana`) regułę tmpfiles;
5. dodaje regułę UFW dla portu z ustawień (domyślnie `9180/tcp`) tylko z interfejsu tunelu `danaco-vrack`, a własną regułę dla
   poprzedniego portu usuwa (`--bez-zapory` pomija ten krok); włącza i uruchamia usługę, sprawdza `GET /api/zdrowie`
   i uruchamia samokontrolę.

Pełna lista opcji: `app/danaco-diagnostic-zainstaluj --help`. `--korzen <katalog>` to tryb próbny: pliki systemowe trafiają
pod wskazany katalog, bez systemd i zapory; nie łączy się z `--zdalnie`, bo instalator na drugim serwerze działałby naprawdę.

Zmiana ścieżki wyjścia: `app/danaco-diagnostic-zainstaluj --wyjscie <katalog>` (na obu serwerach albo z `--zdalnie danaco-server`). Instalator wdraża program z repozytorium
w nowe miejsce, przenosi tam bieżące `ustawienia.json` (zmienia w nim tylko pole `wyjscie`), przestawia dowiązanie w `/etc`,
odtwarza nakładkę i jednostkę, a regułę tmpfiles usuwa, gdy nowy katalog leży poza `/danaco/wymiana`. Poprzedni katalog
wyjścia zostaje nietknięty (z dziennikiem akcji w `logs/`); po sprawdzeniu nowego miejsca usuń go przez `rm` (kosz).

Testy (bez zmian w systemie): `cd app && /usr/bin/python3 -m unittest discover -s testy -t .`

## Stan i API
Kontrakt wersji 1 z uzupełnieniami; trwała wersja tej specyfikacji (katalog sesji z planem znika po 48 h).

### Usługa i pliki
| Co | Wartość |
|---|---|
| Jednostka, polecenie | `danaco-diagnostic.service` (root, `Type=notify`, strażnik 90 s), `/usr/local/sbin/danaco-diagnostic {usluga,stan,strona,wykonaj-podpisane,sprawdz}` |
| Interpreter | `/usr/bin/python3`, tylko biblioteka standardowa |
| Nasłuch | `127.0.0.1:9180` i adres serwera w tunelu danaco-vrack (`10.77.0.2` nexus, `10.77.0.1` server; `IP_FREEBIND`, więc działa przed powstaniem `danaco-vrack`); nigdy adresy publiczne ani vRack |
| Ustawienia | `<wyjscie>/diagnostic-config/ustawienia.json` (dowiązanie `/etc/danaco/danaco-diagnostic/ustawienia.json`) |
| Klucz serwerów | `/etc/danaco/danaco-diagnostic/klucz-serwerow` (0600, 64 znaki szesnastkowe, ten sam na obu serwerach) |
| Stan bieżący | `/run/danaco-diagnostic/stan.json` (stan lokalny), `trend.json`, `nonce`, `ssh-<konto>/<serwer>` (gniazdo trwałego połączenia zapasowej drogi SSH) |
| Dziennik | `journalctl -t danaco-diagnostic` oraz `<wyjscie>/logs/akcje-RRRR-MM.jsonl` |
| Rytm | próbka 10 s, `index.html` 60 s, drugi serwer 15 s, kosz 900 s, trend 60 punktów co 60 s |

### Ustawienia (`ustawienia.json`)
Brak pola = wartość domyślna; nieznane pole albo błąd wartości = usługa nie startuje (powód w dzienniku).

| Pole | Znaczenie |
|---|---|
| `serwer`, `serwer_akcji` | nazwa tego serwera i serwera przyjmującego hasło (danaco-nexus) |
| `wyjscie` | jedyne miejsce ścieżki katalogu wyjścia |
| `port`, `nasluch` | port (9180; 8960 należy do Nexus One) i adresy IPv4 nasłuchu |
| `adresy_strony` | adresy, pod którymi strona szuka usługi (kolejność: lokalny, nexus, server); są też dozwolonymi źródłami CORS |
| `sasiedzi` | drugi serwer: `serwer`, `adresy` (HTTP przez tunel danaco-vrack), `ssh` (alias zapasowy), `ssh_konto` |
| `haslo_modul` | plik `haslo.py` (tylko serwer naprawczy; `null` na danaco-server) |
| `srodowiska_kod` | kod pośrednika maszyn wirtualnych (`null` tam, gdzie nie ma stref) |
| `kosz`, `sesje` | katalogi kosza i sesji Claude |
| `siec` | `publiczny`, `vrack`, `wireguard` (nazwy interfejsów), `monitoring_json`, `nazwy_peerow` (adres → nazwa) |
| `uslugi_restart`, `uslugi_chronione` | wzorce `fnmatch`: co wolno restartować i czego nigdy (też zakończenia procesów chronionej usługi) |
| `zapomniane` | `wiek_min_h`, `cpu_maks_proc`, `wzorce` (wyrażenia regularne) procesów prób |
| `progi` | pary [ostrzeżenie, krytyczny] dla alarmów (`dysk_proc`, `inody_proc`, `pamiec_dostepna_proc`, `swap_proc`, `psi_*`, `obciazenie_na_watek`, `wymiana_strony_na_s`, `sasiad_brak_s`, `wg_uzgodnienie_s`) |
| `co_ile_s` | `probka`, `strona`, `sasiedzi`, `kosz` |

### Stan serwera
`GET /api/stan/lokalny` (serwer), `GET /api/stan` (zbiorczy: `serwery` + `kolejnosc`, `akcje_mozliwe`, `akcje_powod`, `progi`,
`adresy_strony`), ten sam stan zbiorczy jest osadzony w `index.html` w elemencie `stan-poczatkowy`. Czasy: ISO 8601 UTC z `Z`;
bajty `_b`, sekundy `_s`, procenty `_proc`; pole nieznane = `null`. Sekcja, której źródło zawiodło:
`{"dostepne": false, "powod": "…"}` (dla list — obiekt z pustą `lista`). Serwer nieosiągalny:
`{"serwer", "osiagalny": false, "powod", "ostatni_stan"}`.

| Sekcja | Zawartość |
|---|---|
| nagłówek | `serwer`, `osiagalny`, `zebrano`, `czas_zbierania_ms`, `rozruch`, `jadro`, `system`, `wersja_programu` |
| `procesor` | `watki`, `uzycie_proc`, `obciazenie` [1, 5, 15 min], `psi` (`cpu_some10/60`, `pamiec_some10/full10`, `io_some10/full10`), `najwiecej` (10 procesów) |
| `pamiec` | `razem_b`, `dostepne_b`, `uzyte_b`, `podreczna_b`, `wolne_b`, swap (`swap_razem_b`, `swap_uzyte_b`, `swap_procesow_b`), `wymiana_we_na_s`, `wymiana_wy_na_s` (strony na sekundę), `oom_od_rozruchu`, `grupy` (kto trzyma pamięć: usługa, kontener, sesja, maszyna, użytkownik; z uwagą o procesach do przejrzenia), `najwieksze`, `najwieksze_swap` |
| `dyski` | `punkt`, `urzadzenie`, `system_plikow`, `razem_b`, `wolne_b`, `uzycie_proc`, `inody_proc` |
| `uslugi` | `jednostka`, `opis`, `stan` (`dziala`, `zatrzymana`, `awaria`, `uruchamia`, `zatrzymuje`), `pod_stan`, `od`, `pid`, `pamiec_b`, `restarty`, `restart_dozwolony`, `autostart`, `uwaga`; zakończone jednorazowe jednostki `systemd-run` (przejściowe, w awarii albo zatrzymane) są pomijane |
| `kontenery` | `lista[]`: `nazwa`, `obraz`, `stan`, `zdrowie`, `od`, `pamiec_b`, `kod_wyjscia`, `restarty`, `projekt` |
| `procesy` | `liczba`, `watki`, `zombie` (z `rodzic`), `sieroty`, `zapomniane`, `wiszace`, `zatrzymane` |
| `maszyny` | `strefy[]`: `strefa`, `gniazda`, `wolne_gb`, `kolejka`, `maszyny[]` (`gniazdo`, `stan`, `sesja`, `wlasciciel`, `rola`, `od`, `podejrzenie_zawieszenia`, `powod_podejrzenia`, `trwa_s`, `bezczynna_s`, `akcje`) |
| `siec` | `interfejsy`, `wireguard` (`jest`, `port`, `peery[]` z uzgodnieniem i licznikami), `sasiedzi` (droga: `wireguard`, `ssh`, `brak`), `monitoring_sieci` |
| `sesje` | `claude[]` (proces, nazwa, katalog, pamięć, procesor, wersja, podprocesy, rodzaj `sesja`/`podagent`/`nexus`, `ostatnia_aktywnosc`), `katalogi[]` |
| `kosz` | `rozmiar_b` (miejsce zajęte na dysku, w blokach, jak `du`), `wpisy`, `najstarszy`, `nastepne_czyszczenie`, `zmierzono` |
| `alarmy` | `poziom` (`krytyczny`, `ostrzezenie`, `informacja`), `obszar`, `tekst`, `od`, `cel` |
| `trend` | `krok_s` (60), `punkty[]`: `t`, `cpu_proc`, `pamiec_uzyta_proc`, `swap_uzyte_b`, `obciazenie`, `psi_cpu`, `psi_pamiec`, `psi_io` |

Proces: `pid`, `start` (takty od rozruchu — razem z `pid` identyfikuje proces), `uzytkownik`, `nazwa`, `polecenie` (sekrety
zamaskowane, najwyżej 200 znaków), `stan`, `od`, `wiek_s`, `cpu_proc`, `pamiec_b` (PSS), `swap_b`, `grupa`, `powod`, `skutek`,
`akcje` (`["zakoncz-proces"]` albo puste), `krytyczny`, `blokada` (dlaczego nie wolno), `ryzyko`. Pamięć usługi, kontenera i
grupy to suma PSS jej procesów; obejmuje też pliki zmapowane w pamięci, więc baza mapująca pliki (np. `qdrant`) pokazuje więcej
niż `docker stats`, które pomija pamięć podręczną plików.

Klasyfikacja: **sieroty** — reguły skryptu `danaco-sieroty-ubij` (katalog roboczy usunięty albo w koszu; właściciel
`CLAUDE_PID` już nie działa; bez `.service`, bez `DANACO_ZOSTAW=1`); **zombie** — stan `Z` (akcja na rodzicu);
**wiszące** — stan `D` w dwóch kolejnych próbkach; **zapomniane** — sesje logowania, wiek ≥ `wiek_min_h`, procesor ≤
`cpu_maks_proc` przez 10 minut (liczone po 9 minutach działania usługi), polecenie pasuje do wzorców, nie sesja Claude i nie
jej serwer MCP; **zatrzymane** — stan `T`.

Alarmy (progi w `progi`, pary [ostrzeżenie, krytyczny]): **usługa** w awarii (zadanie okresowe uruchamiane przez timer
dostaje opis ostatniego przebiegu, nie „nie działa”), restartująca się w kółko albo włączona, a stojąca; **kontener**
restartujący się, chory albo zakończony kodem błędu; **proces** zombie starszy niż godzina, osierocony, wiszący,
zapomniany, zatrzymany; **maszyna** podejrzana o zawieszenie; **sieć**: publiczny interfejs (krytyczny), vRack OVH i tunel danaco-vrack
(ostrzeżenie), brak połączeń przez tunel danaco-vrack z drugim serwerem (`wg_uzgodnienie_s`) — komputer właściciela tylko jako informacja,
bo łączy się, gdy jest włączony; **drugi serwer** dopiero po `sasiad_brak_s` sekundach bez kontaktu (pojedyncze nieudane
odpytanie nie jest alarmem); **powiadomienie** z dziennika `danaco-powiadom` z ostatnich 24 h.

### API HTTP
Odpowiedzi `application/json; charset=utf-8` (poza `GET /`), nagłówki `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`,
`Referrer-Policy: no-referrer`. Błąd: `{"ok": false, "kod", "komunikat"}` bez śladu stosu.

| Metoda i ścieżka | Odpowiedź |
|---|---|
| `GET /api/zdrowie` | `ok`, `serwer`, `wersja_programu`, `wersja_kontraktu`, `akcje_mozliwe`, `akcje_powod` |
| `GET /api/stan`, `GET /api/stan/lokalny` | stan zbiorczy / stan serwera (503 `stan-niegotowy` przed pierwszą próbką) |
| `GET /api/akcje/dziennik` | 30 ostatnich wpisów dziennika akcji |
| `GET /` | ten sam `index.html` co w katalogu wyjścia |
| `POST /api/akcje/przygotuj` | `{"serwer", "akcja", "cel"}` → `token`, `opis`, `skutek`, `ostrzezenia`, `ryzyko`, `ryzyko_opis`, `odwracalne` (`tak`/`nie`/`czesciowo`), `cofniecie`, `szczegoly`, `potwierdzenie_dodatkowe`, `wygasa_s` |
| `POST /api/akcje/wykonaj` | `{"token", "haslo", "potwierdzenie"}` → `ok`, `komunikat`, `szczegoly` |
| `POST /api/wewnetrzne/akcja` | tylko drugi serwer, treść podpisana HMAC; serwer naprawczy odmawia |
| `OPTIONS *` | preflight CORS |

CORS: dozwolone `Origin`: `null` (plik z dysku) i adresy z `adresy_strony` (dla 127.0.0.1 także `localhost`). `POST` wymaga
`Content-Type: application/json`, treści do 16 KiB i dozwolonego `Origin` (bez `Origin` tylko z 127.0.0.1). Na `GET /` nagłówek
`Content-Security-Policy: frame-ancestors 'none'`; resztę polityki niesie strona w `<meta>`.

### Akcje (zamknięta lista)
| Akcja | Cel | Reguły | Wykonanie |
|---|---|---|---|
| `zakoncz-proces` | `{"pid", "start"}` | proces istnieje, `start` się zgadza; nie jest: wątkiem jądra, PID 1, usługą diagnostyki ani jej procesem pomocniczym, procesem chronionej usługi, zombie (akcja na rodzicu), procesem wiszącym w stanie D, aktywną sesją Claude Code (definicja aktywności wyżej, w „Naprawy”) | `SIGTERM`, po 10 s `SIGKILL`, przez `pidfd` (numer nie może wskazać innego programu) |
| `restart-uslugi` | `{"jednostka"}` | `*.service`, pasuje do `uslugi_restart`, nie do `uslugi_chronione`, załadowana | `systemctl restart --no-block`, do 30 s czekania na nowe wywołanie i stan `active`; własna usługa przez `systemd-run` za 2 s |
| `zwolnij-pamiec-podreczna` | `{}` | jedna naraz | `sync`, `3` do `/proc/sys/vm/drop_caches`; wynik: pamięć przed i po |
| `zatrzymaj-maszyne` | `{"strefa", "gniazdo"}` | tylko serwer z maszynami; strefa i gniazdo istnieją; gniazdo ma sesję (pośrednik kończy tylko sesje — maszynę działającą bez sesji wyłącza restart usługi `danaco-srodowiska`) | pośrednik stref: koniec sesji z wymuszeniem; odpowiedź bez zakończonej sesji jest błędem |
| `restart-serwera` | `{}` | brak zaplanowanego restartu; drugie potwierdzenie: wpisanie nazwy serwera | `systemd-run --unit=danaco-diagnostic-restart --on-active=15 systemctl reboot` |

Przepływ: `przygotuj` (walidacja i opis z żywych danych, jednorazowy token 120 s związany z serwerem, akcją, celem i adresem; najwyżej
20 aktywnych) → `wykonaj` (token zużywa się przy pierwszej próbie niezależnie od wyniku; sprawdzenie potwierdzenia, hasła, ponowna
walidacja celu) → wpis w dzienniku (`akcja=… serwer=… cel=… zrodlo=… wynik=… zdarzenie=…`; błędne hasło `LOG_WARNING`,
wykonanie `LOG_NOTICE`). Zdarzenia: `przygotuj`, `wykonanie` i `polecenie-podpisane` (polecenie między serwerami). Odmowy
zapisuje się także wtedy, gdy żądanie odpada przed walidacją celu (`wynik=odmowa:<kod>`; pola akcji i celu tylko wtedy, gdy
żądanie je zawierało). Przy blokadzie licznikiem prób `przygotuj` i `wykonaj` zwracają `za-duzo-prob` z polem `odblokowanie`.

**Hasło**: funkcje `wczytaj()` i `zgodne(haslo, zapis)` modułu `haslo.py` ładowanego przy każdym sprawdzeniu (zmiany działają bez restartu;
plik nie jest zmieniany). Limit: 5 błędów z adresu w 15 min blokuje adres na 15 min, 10 błędów łącznie w 60 min blokuje wszystkie naprawy
na 60 min, po błędzie 2 s zwłoki; liczniki są w pamięci usługi (restart je zeruje — świadomie, restart wymaga roota). Hasła nie widać w
dzienniku, plikach ani poleceniach do drugiego serwera.

**Akcje na danaco-server**: hasło sprawdza tylko danaco-nexus. Po sprawdzeniu wysyła polecenie `{"akcja", "cel", "tryb": "przygotuj"|"wykonaj",
"zlecil", "czas", "nonce"}` (JSON z posortowanymi kluczami) z nagłówkiem `X-Danaco-Diagnostic-Podpis: HMAC-SHA256(klucz, treść)` — HTTP przez
tunel danaco-vrack, a gdy nie działa, zapasową drogą SSH (opis niżej) jako `sudo danaco-diagnostic wykonaj-podpisane`. Odbiorca sprawdza podpis, okno ±30 s, jednorazowość
`nonce` (plik z blokadą) i nadawcę (tylko serwer naprawczy), po czym waliduje cel na własnych danych. Serwer naprawczy nie przyjmuje poleceń od innych.

**Zapasowa droga SSH**: gdy HTTP przez tunel danaco-vrack nie przechodzi, usługa czyta stan sąsiada i wysyła polecenia przez SSH. Tożsamość konta
z `ssh_konto` nadaje `setpriv --reuid … --regid … --init-groups` (nie `runuser`, który co próbę otwierałby sesję PAM i zaśmiecał dziennik
wpisami `pam_unix(runuser) session opened/closed`). Wszystkie wywołania idą przez jedno trwałe połączenie: proces `ssh -N` z
`ControlMaster=yes` jest dzieckiem usługi, a jego gniazdo leży w `/run/danaco-diagnostic/ssh-<konto>/<serwer>` (katalog 0700, właściciel
konta SSH); pojedyncze polecenia dołączają się z `ControlMaster=no`. Jednostka wymaga więc `setpriv` (util-linux), zachowania
`CAP_SETUID`/`CAP_SETGID` (bez `NoNewPrivileges=yes`) i dostępu do katalogu domowego konta (bez `ProtectHome`), bo `ssh` czyta `~/.ssh`.

### Kody błędów
`zle-haslo`, `haslo-nieustawione`, `za-duzo-prob` (z `odblokowanie`), `token-niewazny`, `potwierdzenie-niezgodne`, `cel-niedozwolony` (komunikat
= powód), `cel-zmienil-sie`, `akcja-nieznana`, `serwer-nieznany`, `serwer-niedostepny`, `akcje-niedostepne`, `blad-wykonania`, `zle-zadanie`,
`zrodlo-niedozwolone`, `stan-niegotowy`.

## Bezpieczeństwo i ryzyka
- Stan nie zawiera sekretów: polecenia procesów są maskowane (`--token`, `--password`, adresy z hasłem, tokeny `sk-…`, `ghp_…`, długie ciągi
  base64 i szesnastkowe), a ze środowiska procesów czytane są tylko cztery nazwane zmienne (`CLAUDE_PID`, `CLAUDECODE`,
  `CLAUDE_CODE_SESSION_NAME`, `DANACO_ZOSTAW`); klucze tunelu danaco-vrack nie są odczytywane.
- Strona otwarta z dysku ma źródło `null`, więc każda strona w ramce piaskownicy w przeglądarce właściciela, będąc w tunelu danaco-vrack, mogłaby
  odczytać stan (bez akcji — te wymagają hasła i tokenu). Alternatywa bez tego ryzyka: otwieranie strony z adresu usługi.
- Konto `agent` ma sudo bez hasła, więc może przeczytać klucz serwerów i wysłać podpisane polecenie do danaco-server z pominięciem hasła.
  Zamknięcie tej drogi wymaga zawężenia sudo agenta (decyzja właściciela).
- Kod i ustawienia leżą w katalogu wyjścia, więc muszą należeć do roota (instalator to ustawia, `sprawdz` kontroluje).

## Rozwiązywanie problemów
| Objaw | Co sprawdzić |
|---|---|
| strona pokazuje stan z pliku i wyłączone przyciski | `systemctl status danaco-diagnostic`; z komputera: `http://10.77.0.2:9180/api/zdrowie` (tunel danaco-vrack musi działać) |
| „Hasło właściciela nie jest ustawione” | ustaw hasło poleceniem `/haslo-ustaw` w sesji Claude |
| usługa nie startuje | `journalctl -t danaco-diagnostic -n 30` (błąd w `ustawienia.json` wypisuje pole i powód) |
| `index.html` się nie odświeża | `danaco-diagnostic sprawdz`; szablon `app/szablon/index.html` musi mieć miejsce na stan |
| drugi serwer „nieosiągalny” | `danaco-diagnostic stan --zbiorczy`; zapasowa droga: `ssh danaco-server cat /run/danaco-diagnostic/stan.json` |
