# Kontrakt API
Kontrakt wersji 1 z uzupełnieniami: stan serwera, trasy HTTP, kody błędów i podpolecenia programu. Tabele tras, kodów błędów i podpoleceń
są generowane z plików kontraktu w `app/testy/kontraktowe/kontrakt/` (`python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`), więc zawsze
obejmują wszystko, co program wystawia; test `testy.dokumentacja` pilnuje, żeby dokument nie rozjechał się z kontraktem.

## Usługa i pliki
| Co | Wartość |
|---|---|
| Jednostka, polecenie | `danaco-diagnostic.service` (konto usługi `danaco-diagnostic-service` z uprawnieniami z `AmbientCapabilities`, `Type=notify`, watchdog 90 s; limity i źródło prawdy jednostki: [Instalacja i wydania](instalacja-i-wydania.md#jednostki-systemd)), polecenie `/usr/local/sbin/danaco-diagnostic <podpolecenie>` ([15 podpoleceń](#podpolecenia-programu)) |
| Interpreter | `/usr/bin/python3`, biblioteka standardowa; opcjonalnie pakiety systemowe `python3-cryptography` (klucze dostępu, powiadomienia push, Search Console, Danaco Too) i `python3-yaml` (kontrola składni YAML) — instalator i `sprawdz` ostrzegają o ich braku, opis w [Instalacji](instalacja-i-wydania.md#zależności-opcjonalne) |
| Nasłuch | `127.0.0.1:9180` i adres serwera w tunelu danaco-vrack (`10.77.0.2` nexus, `10.77.0.1` server; `IP_FREEBIND`, więc działa przed powstaniem `danaco-vrack`); nigdy adresy publiczne ani vRack |
| Ustawienia | `<sekrety>/ustawienia.json` (root 0600; `<sekrety>` = `/etc/danaco/secrets/danaco-diagnostic`, na serwerze bez katalogu sekretów `/etc/danaco/danaco-diagnostic`) |
| Klucz serwerów | `<sekrety>/servers-key` (0600, 64 znaki szesnastkowe, ten sam na wszystkich serwerach) |
| Klucz powiadomień push | `<sekrety>/vapid.key` (0600, klucz prywatny VAPID, tworzony przy pierwszym uruchomieniu usługi na serwerze naprawczym; jego wymiana unieważnia subskrypcje urządzeń). Subskrypcje urządzeń są w profilu `wlasciciel.json` (pole `powiadomienia`) |
| Stan bieżący | `/run/danaco-diagnostic/stan.json` (stan lokalny; prawa 0644, bo inny serwer Danaco czyta go przez SSH — znane ryzyko opisane w [Bezpieczeństwie](bezpieczenstwo.md#znane-ryzyka-i-warianty-naprawy), decyzja D-14), `trend.json`, `nonce`, `ssh-<konto>/<serwer>` (gniazdo trwałego połączenia zapasowej drogi SSH) |
| Dziennik | `journalctl -t danaco-diagnostic` oraz `<katalog_logow>/akcje-RRRR-MM.jsonl` (`/<serwer>/danaco-services/logs/danaco-diagnostic/production`; bez pola `katalog_logow` `<wyjscie>/logs`) |
| Rytm | próbka 10 s, `index.html` 60 s, odpytanie innego serwera Danaco 15 s, kosz 900 s, trend 60 punktów co 60 s |

## Stan serwera
`GET /api/stan/lokalny` (serwer), `GET /api/stan` (zbiorczy: `serwery` + `kolejnosc`, `akcje_mozliwe`, `akcje_powod`, `progi`,
`adresy_strony`), ten sam stan zbiorczy jest osadzony w `index.html` w elemencie `stan-poczatkowy`. Czasy: ISO 8601 UTC z `Z`;
bajty `_b`, sekundy `_s`, procenty `_proc`; pole nieznane = `null`. Sekcja, której źródło zawiodło:
`{"dostepne": false, "powod": "…"}` (dla list — obiekt z pustą `lista`). Serwer nieosiągalny:
`{"serwer", "osiagalny": false, "powod", "ostatni_stan"}`.

| Sekcja | Zawartość |
|---|---|
| nagłówek | `serwer`, `osiagalny`, `zebrano`, `czas_zbierania_ms`, `rozruch`, `jadro`, `system`, `wersja_programu` |
| `procesor` | `watki`, `uzycie_proc`, `obciazenie` [1, 5, 15 min], `psi` (`cpu_some10/60`, `pamiec_some10/full10`, `io_some10/full10`), `najwiecej` (10 procesów) |
| `pamiec` | `razem_b`, `dostepne_b`, `uzyte_b`, `podreczna_b`, `wolne_b`, swap (`swap_razem_b`, `swap_uzyte_b`, `swap_procesow_b`), `wymiana_we_na_s`, `wymiana_wy_na_s` (strony na sekundę), `oom_od_rozruchu`, `grupy` (co zajmuje pamięć: usługa, kontener, sesja, maszyna, użytkownik; z uwagą o procesach do przejrzenia i `procesy_lista` — do 5 największych procesów grupy: `pid`, `start`, `nazwa`, `pamiec_b`, `swap_b`, `cpu_proc`), `najwieksze` (30), `najwieksze_swap` (10) |
| `dyski` | `punkt`, `urzadzenie`, `system_plikow`, `razem_b`, `wolne_b`, `uzycie_proc`, `inody_proc`; urządzenie z kilkoma punktami montowania występuje raz, pod katalogiem głównym serwera (`/danaco-nexus`); aliasy tego katalogu (`/danaco`) są pomijane; sekcja może mieć postać `{dostepne: false, powod, lista: []}`, gdy odczyt zawiódł |
| `uslugi` | `jednostka`, `opis`, `stan` (`dziala`, `zatrzymana`, `awaria` — na stronie „Błąd”, `uruchamia`, `zatrzymuje`), `pod_stan`, `od`, `pid`, `pamiec_b`, `restarty`, `restart_dozwolony`, `autostart`, `plik_jednostki` (`UnitFileState`), `akcje` (działania dostępne w tym stanie, nazwy akcji napraw), `blokady` (działania niemożliwe ze względu na rodzaj jednostki (statyczna, zamaskowana) → powód po polsku), `dodatkowa` (usługa spoza głównej listy: zatrzymana z ustawieniem startu, własna zatrzymana albo zamaskowana — bez alarmów i liczników problemów), `niewczytana` (usługa dodatkowa, której systemd nie trzymał w pamięci: z `list-unit-files`, nie z `list-units`), `wlasna` (usługa Danaco), `zamaskowana`, `uwaga`; ostatnie zakończenie głównego procesu z tego samego `systemctl show`: `wynik` (`Result`, np. `success`, `exit-code`), `kod_wyjscia` (gdy proces zakończył się sam), `sygnal` (gdy został przerwany), `uruchomiono`, `zakonczono`; `wyzwalacze` (`TriggeredBy`, np. `x.timer`), `typ` (`Type`), `restart_polityka` (`Restart`), `projekt`, `waznosc` (`system`/`projekt`/`narzedzie`/`pozostalosc` albo `null`), `opis_prosty` (do czego służy), `sciezka_jednostki` (`FragmentPath`) i `katalog_roboczy` (`WorkingDirectory`, gdy jest ścieżką bezwzględną); zakończone jednorazowe jednostki `systemd-run` (przejściowe, w awarii albo zatrzymane) są pomijane |
| `kontenery` | `lista[]`: `nazwa`, `obraz`, `stan`, `zdrowie`, `od`, `pamiec_b`, `kod_wyjscia`, `restarty`, `projekt`, `porty` (`adres:port→port/protokół` albo `port/protokół`), `restart_polityka`, `utworzono`, `oom` (zamknięty z braku pamięci), `blad` (komunikat Dockera, sekrety zamaskowane, do 300 znaków), `polecenie` (sekrety zamaskowane, do 300 znaków); gdy Docker nie jest uruchomiony na serwerze (brak gniazda), sekcja ma `dostepne: true`, pustą `lista` i `uwaga` („Docker nie jest uruchomiony na tym serwerze (brak gniazda).”) — to stan normalny, a awaria Dockera daje nadal `dostepne: false` z `powod` (decyzja D-41) |
| `procesy` | `liczba`, `watki`, `zombie` (z `rodzic`), `sieroty`, `zapomniane`, `wiszace`, `zatrzymane`, `porzadek` (`grupy`, `pozostalosci`: `grupy`/`procesy`/`pamiec_b`, `bezczynne`); procesy z pozostałych list mają przy sobie `porzadek` (`id`, `nazwa`, `stan`, `stan_sesji`, `sesja`), gdy należą do przeglądarki, sesji albo pozostałości |
| `maszyny` | `strefy[]`: `strefa`, `gniazda`, `wolne_gb`, `kolejka`, `katalog` (katalog strefy z konfiguracji usługi maszyn, `null`, gdy jej nie ma), `wolne_gniazda`, `akcje` (`uruchom-maszyne`, gdy jest wolne gniazdo i żadna maszyna tej strefy nie pochodzi z tej strony), `maszyny[]` (`gniazdo`, `stan`, `sesja`, `wlasciciel`, `rola`, `od`, `podejrzenie_zawieszenia`, `powod_podejrzenia`, `trwa_s`, `bezczynna_s`, `akcje`, `uruchomiona_stad`, `mozna_pobrac_wyniki`) |
| `siec` | `interfejsy`, `wireguard` (`jest`, `port`, `peery[]` z uzgodnieniem i licznikami), `sasiedzi` (droga: `wireguard`, `ssh`, `brak`), `monitoring_sieci` |
| `sesje` | `claude[]` (proces, nazwa, katalog, pamięć, procesor, wersja, podprocesy, rodzaj `sesja`/`podagent`/`nexus`, `kategoria` `wlasciciel-aplikacja`/`wlasciciel-terminal`/`podagent`/`asystent`/`aplikacja`/`inne`, `miejsce` (projekt Code CLI aplikacji), `ostatnia_aktywnosc`, `stan_sesji` `aktywna`/`bezczynna`, `bezczynna_od_s`, `cel`, `identyfikator`, `akcje` z `zakoncz-sesje-claude`), `katalogi[]` |
| `zadania` | `lista[]` zadań zaplanowanych systemu, czyli jednostek `*.timer` (bez użytkowników): `zadanie` (nazwa jednostki `*.timer`), `usluga`, `opis`, `grupa` (`danaco` — nazwa `danaco-*` albo plik jednostki w `/etc/systemd/system`/`/run/systemd`; `systemowe`), `harmonogram` (po polsku, z czasem polskim przy UTC), `okres_s`, `wlaczone` (harmonogram aktywny), `timer_awaria`, `autostart`, `zmiana_mozliwa`, `krytyczne` (tekst skutku wyłączenia zadania krytycznego albo `null`), `uruchomienie_grozne`, `uruchom_mozliwe`, `dziala_teraz`, `ostatnie`, `nastepne`, `wynik` (`sukces`, `blad`, `trwa`, `brak` — usługa nie ma wpisu od startu serwera), `wynik_systemd`, `kod_wyjscia`, `sygnal`, `komunikat`, `uruchomiono`, `zakonczono`, `czas_trwania_s`, `zalegle`, `zalegle_od`, `kopia`, `przejsciowe`, `sciezka_timera` i `sciezka_uslugi` (`FragmentPath` jednostki `*.timer` i usługi); liczniki `z_bledem` i `zalegle`; zadania z błędem są pierwsze |
| `kosz` | `sciezka` (katalog kosza serwera, dla samouczka terminala), `rozmiar_b` (miejsce zajęte na dysku, w blokach, jak `du`), `wpisy`, `najstarszy`, `nastepne_czyszczenie`, `zmierzono`, `dysk` (punkt montowania dysku z sekcji `dyski`, na którym leży kosz, albo null) |
| `aktualizacje` | `pakiety[]` (`nazwa`, `obecna` — `null` dla nowego pakietu, `nowa`, `archiwum`, `bezpieczenstwa`, `nowy`, `wstrzymany`, `powod_wstrzymania`: `etapowe` albo `zaleznosci`), `liczby` (`wszystkie`, `bezpieczenstwa` — bez wstrzymanych — i `wstrzymane`), `obcieto`, `pierwsza_poprawka_od`, `zmierzono`, `listy_sprawdzono`, `restart` (`potrzebny`, `od`, `pakiety`), `apt` (`zajety`, `proces`), `zadanie` (`stan`: `brak`/`trwa`/`gotowe`/`blad`, `rodzaj`, `start`, `koniec`, `przyczyna`, `wiersze` — ostatnie 12 wierszy dziennika), `automatyczne` (ostatni przebieg `unattended-upgrades`: `ostatni_przebieg`, `wynik`, `pakietow`, `blad`, `ostatnia_instalacja`, `ostatnia_instalacja_pakietow`) |
| `kontrole` | `dostepne`, `katalog`, `zrodla[]` (wyniki monitorów aplikacji z `data/kontrole/*.json`): `zrodlo`, `nazwa`, `plik`, `zmierzono`, `waznosc_s`, `nieswieze`, `blad` (plik nieczytelny albo niebezpieczny), `kontrole[]` (`klucz`, `nazwa`, `stan` `ok`/`uwaga`/`blad`, `tekst`, `rada`, `od`) |
| `zdrowie_dyskow` | `macierze` (`dostepne`, `powod`, `lista[]`: `nazwa`, `urzadzenie`, `stan`, `poziom`, `czlonkowie[]` (`urzadzenie`, `numer`, `uszkodzony`, `zapasowy`), `rozmiar_b`, `oczekiwane`, `dzialajace`, `mapa`, `zdegradowana`, `uszkodzone`, `operacja`, `postep_proc`, `pozostalo_min`, `predkosc_kb_s`, `bez_nadmiarowosci`, `ocena`) i `dyski` (`dostepne`, `powod`, `odczytano`, `lista[]`: `urzadzenie`, `typ`, `model`, `firmware`, `pojemnosc_b`, `dostepny`, `powod`, `zdrowie_ok`, `zuzycie_proc`, `zapas_proc`, `bledy_nosnika`, `ostrzezenie_krytyczne`, `temperatura_c`, `godziny_pracy`, `stan` `ok`/`uwaga`/`krytyczny`/`null` (dla dysku niesprawdzonego z braku czasu albo z przekroczonym czasem odczytu: ostatnia znana ocena, o ile była i nie wygasła), `ocena_z` (czas udanego odczytu, z którego pochodzi zachowana ocena; tylko przy ocenie zachowanej), `powody[]`) |
| `danaco_config` | `dostepne`, `zebrano`, `rejestr` (`miejsc`, `blad`), `przechwytywanie` (`tryb` `zdarzenia+skan`/`skan`/`przerwane`/`wylaczone`, `krotkie_procesy_pewne` — prawda tylko w trybie `zdarzenia+skan` i tylko gdy od startu usługi nie utracono żadnego zdarzenia ani nie przepełnił się bufor, liczniki), `uruchomienia` (`razem`, `doba`, `pomijane`), `naruszenia[]` (`klucz`, `rodzaj` `inaczej`/`poza-rejestrem`/`binarka`/`kod-tresc`/`kod-wywolania`/`przechwytywanie`/`wersje`, `poziom`, `tekst`, `rada`, `od`, `liczba`) i `wersje` (`produkcja`, `staging`, `aktualizacja`); z naruszeń `zbieracze/alarmy.py` robi alarmy obszaru `config` (identyfikator `config:<klucz>:<poziom>`) |
| `alarmy` | `id` (stały identyfikator `obszar:klucz:poziom`, adres strony alarmu), `poziom` (`krytyczny`, `ostrzezenie`, `informacja`), `obszar`, `tekst`, `od`, `cel`, `rada` („Co zrobić”) |
| `trend` | `krok_s` (60), `punkty[]`: `t`, `cpu_proc`, `pamiec_uzyta_proc`, `swap_uzyte_b`, `obciazenie`, `psi_cpu`, `psi_pamiec`, `psi_io` |

Proces: `pid`, `start` (takty od rozruchu — razem z `pid` identyfikuje proces), `uzytkownik`, `nazwa`, `polecenie` (sekrety
zamaskowane, najwyżej 200 znaków), `polecenie_pelne` (to samo, najwyżej 1000 znaków — dla strony szczegółów), `stan`, `od`,
`wiek_s`, `cpu_proc`, `cpu_10min_proc` (średnia z 10 minut), `pamiec_b` (PSS), `swap_b`, `watki`, `grupa`, `katalog_roboczy`
(najwyżej 4096 znaków, `PATH_MAX`), `ppid` i `rodzic_nazwa` (program nadrzędny), `potomne` (liczba procesów potomnych), `powod`, `skutek`,
`rola` (`glowny-uslugi`, `czesc-uslugi`, `glowny-kontenera`, `w-kontenerze`, `glowny-maszyny`, `w-maszynie`, `sesja-claude`,
`zbedny`, `zwykly`), `akcje` (`["zakoncz-proces"]` albo puste dla wątku jądra i zombie), `krytyczny` (czy to obiekt krytyczny dla serwera), `krytyczny_rodzaj`
(`pierwszy-proces`, `diagnostyka`, `ssh`, `usluga-krytyczna`, `sesja-aktywna` albo `null`), `niemozliwe` (techniczny powód braku akcji) i `niemozliwe_rodzaj`
(`watek-jadra`, `zombie` albo `null`), `ryzyko`. Sesja Claude w `sesje.claude[]` ma też `niemozliwe_rodzaj`, `krytyczny_rodzaj` i `w_uzyciu`. Nowe pola są uzupełnieniem kontraktu w wersji 1: strona radzi sobie z
ich brakiem (stara usługa), a dzienników usług i kontenerów stan celowo nie zawiera — mogą mieć sekrety, więc strona podaje
tylko polecenie do terminala. Pamięć usługi, kontenera i
grupy to suma PSS jej procesów; obejmuje też pliki zmapowane w pamięci, więc baza mapująca pliki (np. `qdrant`) pokazuje więcej
niż `docker stats`, które pomija pamięć podręczną plików.

Klasyfikacja: **sieroty** — reguły skryptu `danaco-sieroty-ubij` (katalog roboczy usunięty albo w koszu; właściciel
`CLAUDE_PID` już nie działa; bez `.service`, bez `DANACO_KEEP=1`); **zombie** — stan `Z` (akcja na rodzicu);
**wiszące** — stan `D` w dwóch kolejnych próbkach; **zapomniane** — sesje logowania, wiek ≥ `wiek_min_h`, procesor ≤
`cpu_maks_proc` przez 10 minut (liczone po 9 minutach działania usługi), polecenie pasuje do wzorców, nie sesja Claude i nie
jej serwer MCP; **zatrzymane** — stan `T`.

Alarmy (progi w `progi`, pary [ostrzeżenie, krytyczny]): **usługa** w awarii (zadanie okresowe uruchamiane przez harmonogram
dostaje opis ostatniego przebiegu, nie „nie działa”), restartująca się w kółko albo włączona, a stojąca; **kontener**
restartujący się, chory albo zakończony kodem błędu; **proces** zombie starszy niż godzina, osierocony, wiszący,
zapomniany, zatrzymany; **maszyna** podejrzana o zawieszenie; **sieć**: publiczny interfejs (krytyczny), vRack OVH i tunel danaco-vrack
(ostrzeżenie), brak połączeń przez tunel danaco-vrack z innym serwerem Danaco (`wg_uzgodnienie_s`) — komputer właściciela tylko jako informacja,
bo łączy się, gdy jest włączony; **inny serwer Danaco** dopiero po `sasiad_brak_s` sekundach bez kontaktu (pojedyncze nieudane
odpytanie nie jest alarmem); **zadanie zaplanowane** (obszar `zadanie`, identyfikator `zadanie:<jednostka>:blad|zaleglosc|timer:<poziom>`): przebieg zakończony błędem to ostrzeżenie, a dla nazwy zawierającej „kopia” albo „backup” (bez względu na wielkość liter; poza `dpkg-db-backup`, kopią bazy pakietów systemu) — alarm krytyczny; włączone zadanie zaplanowane, które nie uruchomiło się dłużej niż 2 okresy harmonogramu (plus zapas na losowe opóźnienie, co najmniej 2 min), to ostrzeżenie; jednostka `*.timer` w stanie `failed` to ostrzeżenie; wyłączone zadanie nie daje alarmów, a alarmy znikają same po udanym przebiegu; awaria usługi uruchamianej przez harmonogram nie daje już osobnego alarmu usługi (byłby powtórzeniem); **powiadomienie** z dziennika `danaco-powiadom` z ostatnich 24 h; **kontrola** aplikacji (identyfikator `kontrola:<źródło>:<klucz>:<poziom>`): kontrola monitora w stanie `blad` — alarm krytyczny, `uwaga` — ostrzeżenie, wynik starszy niż jego `waznosc_s` (`<źródło>:brak-wyniku`) albo nieczytelny (`<źródło>:plik`) — alarm krytyczny; **aktualizacje** (tylko ostrzeżenie): poprawki bezpieczeństwa czekające
ponad 3 dni albo restart po aktualizacji czekający ponad 7 dni.

## API HTTP
Odpowiedzi `application/json; charset=utf-8` (poza `GET /`), nagłówki `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`,
`Referrer-Policy: no-referrer`. Błąd: `{"ok": false, "kod", "komunikat"}` bez śladu stosu.

### Wykaz tras
<!-- generowane: trasy -->

*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/trasy-api.json` poleceniem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*

Kontrakt ma 194 trasy w 31 grupach. Sesja „wymagana” to ważna sesja zalogowanego właściciela; „narzędzie lokalne” to wywołanie z 127.0.0.1 bez nagłówka `Origin` i bez sesji, nie przez Caddy. „Przedłuża sesję” oznacza, że żądanie liczy się jako aktywność.

#### Strona i pliki aplikacji
Strona główna, skrypty edytora i terminala z licencjami, manifest aplikacji, service worker i ikony; odpowiedzi dla przeglądarki, nie dla programów.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/` | brak | — | tak | — |
| GET | `/edytor-licencje.txt` | brak | — | nie | — |
| GET | `/edytor.js` | brak | — | nie | — |
| GET | `/ikony/apple-touch-ikona.png` | brak | — | tak | — |
| GET | `/ikony/ikona-192.png` | brak | — | tak | — |
| GET | `/ikony/ikona-512.png` | brak | — | tak | — |
| GET | `/ikony/ikona-maskowalna-512.png` | brak | — | tak | — |
| GET | `/ikony/znaczek-96.png` | brak | — | tak | — |
| GET | `/manifest.webmanifest` | brak | — | tak | — |
| GET | `/service-worker.js` | brak | — | tak | — |
| GET | `/terminal-licencje.txt` | brak | — | nie | — |
| GET | `/terminal.js` | brak | — | nie | — |

#### Naprawy (`/api/akcje`)
Przygotowanie naprawy z zamkniętej listy (opis skutków i jednorazowy klucz akcji), jej wykonanie z hasłem oraz dziennik napraw.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/akcje/dziennik` | wymagana albo narzędzie lokalne | — | tak | — |
| POST | `/api/akcje/przygotuj` | wymagana albo narzędzie lokalne, przedłuża sesję | JSON, do 16 KiB | tak | sprawdza nagłówek `Origin` |
| POST | `/api/akcje/wykonaj` | wymagana albo narzędzie lokalne, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Asystent AI (`/api/asystent`)
Pytania i odpowiedzi strumieniem, rozmowy i załączniki, rozpoznawanie i synteza mowy, ustawienia i instrukcja asystenta oraz jego diagnoza.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/asystent/diagnoza` | wymagana | — | nie | — |
| GET | `/api/asystent/glosy` | wymagana | — | nie | — |
| GET | `/api/asystent/instrukcja` | wymagana | — | nie | — |
| POST | `/api/asystent/instrukcja` | wymagana, przedłuża sesję | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/asystent/instrukcja/przywroc` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| GET | `/api/asystent/instrukcja/wersja` | wymagana | — | nie | — |
| POST | `/api/asystent/mowa` | wymagana, przedłuża sesję | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/asystent/plik` | wymagana, przedłuża sesję | bajty, do 5 000 000 B | nie | sprawdza nagłówek `Origin` |
| GET | `/api/asystent/rozmowa` | wymagana | — | nie | — |
| GET | `/api/asystent/rozmowy` | wymagana | — | nie | — |
| POST | `/api/asystent/rozmowy/usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/asystent/rozpoznaj` | wymagana, przedłuża sesję | bajty, do 7 000 000 B | nie | sprawdza nagłówek `Origin` |
| GET | `/api/asystent/stan` | wymagana | — | tak | — |
| GET | `/api/asystent/ustawienia` | wymagana | — | nie | — |
| POST | `/api/asystent/ustawienia` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/asystent/zapytanie` | wymagana, przedłuża sesję | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/asystent/zatrzymaj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Koszty i limity (`/api/costs`)
Zużycie i koszty sesji oraz agentów, limity i konta w rozliczeniu; odczyty dla ekranu Koszty (nazwy tras są angielskie, bo to kontrakt zewnętrzny).

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/costs/accounts` | wymagana | — | tak | — |
| GET | `/api/costs/limits` | wymagana | — | tak | — |
| GET | `/api/costs/usage` | wymagana | — | tak | — |

#### Danaco Config (`/api/danaco-config`)
Zaplecze zakładki Danaco Config: raport miejsc Code CLI, edytory zasobów, hooki, historia zmian, podgląd i zapis konfiguracji.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/danaco-config/blok` | wymagana | — | tak | — |
| GET | `/api/danaco-config/bloki` | wymagana | — | tak | — |
| GET | `/api/danaco-config/historia` | wymagana | — | tak | — |
| GET | `/api/danaco-config/historia-zasobow` | wymagana | — | tak | — |
| GET | `/api/danaco-config/hooki` | wymagana | — | tak | — |
| GET | `/api/danaco-config/hooki/journal` | wymagana | — | tak | — |
| GET | `/api/danaco-config/hooki/notifications` | wymagana | — | tak | — |
| GET | `/api/danaco-config/hooki/scope` | wymagana | — | tak | — |
| POST | `/api/danaco-config/hooki/trial` | wymagana, przedłuża sesję | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |
| GET | `/api/danaco-config/hooki/trial-24h` | wymagana | — | tak | — |
| POST | `/api/danaco-config/hooki/trial-24h` | wymagana, przedłuża sesję | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/danaco-config/hooki/validate` | wymagana, przedłuża sesję | JSON, do 60 000 B | tak | sprawdza nagłówek `Origin` |
| GET | `/api/danaco-config/hooki/zainstalowane` | wymagana | — | tak | — |
| GET | `/api/danaco-config/instrukcja` | wymagana | — | tak | — |
| GET | `/api/danaco-config/katalog` | wymagana | — | tak | — |
| GET | `/api/danaco-config/mcp` | wymagana | — | tak | — |
| GET | `/api/danaco-config/miejsce` | wymagana | — | tak | — |
| GET | `/api/danaco-config/podagenci` | wymagana | — | tak | — |
| POST | `/api/danaco-config/podglad` | wymagana, przedłuża sesję | JSON, do 60 000 B | tak | sprawdza nagłówek `Origin` |
| POST | `/api/danaco-config/podglad-zasobu` | wymagana, przedłuża sesję | JSON, do 60 000 B | tak | sprawdza nagłówek `Origin` |
| GET | `/api/danaco-config/polityka-serwera` | wymagana | — | tak | — |
| GET | `/api/danaco-config/programy` | wymagana | — | tak | — |
| GET | `/api/danaco-config/publikacja` | wymagana | — | tak | — |
| GET | `/api/danaco-config/raport` | wymagana | — | tak | — |
| GET | `/api/danaco-config/szablony` | wymagana | — | tak | — |
| GET | `/api/danaco-config/wersje` | wymagana | — | tak | — |
| GET | `/api/danaco-config/zmiana` | wymagana | — | tak | — |
| GET | `/api/danaco-config/zmiana-zasobu` | wymagana | — | tak | — |
| GET | `/api/danaco-config/zmienne-danaco` | wymagana | — | tak | — |

#### Danaco Too (`/api/danaco-too`)
Stan rdzenia Danaco Too, jego akcje i rozmowa z asystentem Too.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/danaco-too/akcja` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | — |
| POST | `/api/danaco-too/rozmowa` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | — |
| GET | `/api/danaco-too/stan` | wymagana | — | nie | — |

#### Dostęp do serwera (`/api/dostep`)
Sprawdzenie dostępu: klucze SSH, ustawienia sshd i tunel względem zapamiętanego wzorca.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/dostep/sprawdz` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Model dostępów (`/api/dostepy`)
Odczyt modelu dostępów dla ekranu Dostępy.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/dostepy` | wymagana | — | nie | — |

#### Repozytorium konfiguracji (`/api/konfiguracja`)
Podgląd plików z różnicami gita, historia, zapis z zatwierdzeniem, cofnięcie, wdrożenie i testy repozytorium `/<serwer>/danaco-config`.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/konfiguracja/cofnij` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/historia` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/plik` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/pliki` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/roznica` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/sprawdz` | wymagana, przedłuża sesję | JSON, do 11 000 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/stan` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/testy` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/wdroz` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/zapisz` | wymagana, przedłuża sesję | JSON, do 11 000 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/konfiguracja/zmiana` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Punkty przywracania kopii (`/api/kopie`)
Montowanie punktu kopii zapasowej (Veeam), porównanie z plikami serwera, podgląd i przywrócenie plików.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/kopie/punkt/montuj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/kopie/punkt/odmontuj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/kopie/punkt/porownaj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/kopie/punkt/przywroc` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/kopie/punkt/przywroc/podglad` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/kopie/punkt/stan` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Kosz serwera (`/api/kosz`)
Lista, rozmiar, przywrócenie, usunięcie i opróżnienie kosza serwera.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/kosz/lista` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/kosz/oproznij` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/kosz/przywroc` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/kosz/rozmiar` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/kosz/usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Maszyny wirtualne (`/api/maszyny`)
Wyniki pracy maszyn wirtualnych do przejrzenia i pobrania.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/maszyny/wyniki` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| GET | `/api/maszyny/wyniki/plik` | brak | — | nie | — |

#### Konta modelu (`/api/model-accounts`)
Lista kont modelu z ich stanem (nazwa trasy jest angielska, bo to kontrakt zewnętrzny).

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/model-accounts` | wymagana | — | nie | — |

#### Odwiedziny (`/api/odwiedziny`)
Zestawienia ruchu na witrynach z bazy odwiedzin: przegląd, witryny, wizyty, ruch bieżący i dane z Google Search Console.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/odwiedziny/google` | wymagana | — | tak | — |
| GET | `/api/odwiedziny/przeglad` | wymagana | — | tak | — |
| GET | `/api/odwiedziny/teraz` | wymagana | — | tak | — |
| GET | `/api/odwiedziny/witryny` | wymagana | — | tak | — |
| GET | `/api/odwiedziny/wizyta` | wymagana | — | tak | — |
| GET | `/api/odwiedziny/wizyty` | wymagana | — | tak | — |

#### Centrum zleceń (`/api/orders`)
Odczyty zleceń i agentów: lista, szczegóły, decyzje i ślad (nazwy tras są angielskie, bo to kontrakt zewnętrzny).

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/orders/agents` | wymagana | — | tak | — |
| GET | `/api/orders/decisions` | wymagana | — | tak | — |
| GET | `/api/orders/details` | wymagana | — | tak | — |
| GET | `/api/orders/list` | wymagana | — | tak | — |
| GET | `/api/orders/trace` | wymagana | — | tak | — |

#### Pakiety strony (`/api/pakiet`)
Pobranie pakietu skryptów strony ładowanego na żądanie; lista pakietów pochodzi z manifestu interfejsu.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/pakiet` | wymagana | — | tak | — |

#### Eksplorator plików (`/api/pliki`)
Operacje na plikach i katalogach serwera: lista, edycja, kopiowanie, przenoszenie, pakowanie, pobieranie, wysyłanie, uprawnienia i właściwości.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/pliki/historia` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/katalog` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/kopiuj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/lista` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/nazwa` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| GET | `/api/pliki/plik` | brak | — | nie | — |
| POST | `/api/pliki/pobierz` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/przenies` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/spakuj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/sprawdz` | wymagana, przedłuża sesję | JSON, do 11 000 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/szukaj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/tekst` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/uprawnienia/odczyt` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/uprawnienia/podglad` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/uprawnienia/ustaw` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/wlasciwosci` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/wlasciwosci/rozmiar` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/wlasciwosci/suma` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/wyslij` | wymagana, przedłuża sesję | strumień bez limitu w usłudze | nie | sprawdza nagłówek `Origin` |
| POST | `/api/pliki/zapisz` | wymagana, przedłuża sesję | JSON, do 11 000 000 B | nie | sprawdza nagłówek `Origin` |

#### Poczta (`/api/poczta`)
Konta, aliasy, domeny i wiadomości na serwerze pocztowym oraz przekazywanie poczty w Cloudflare.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/poczta/alias-dodaj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/alias-usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/cloudflare` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/cloudflare/adres-dodaj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/cloudflare/adres-usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/cloudflare/regula-dodaj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/cloudflare/regula-usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/domena-dns` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/domena-dodaj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/domena-usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/foldery` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/konto-haslo` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/konto-limit` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/konto-usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/konto-utworz` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/konto-wlacz` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/przeglad` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/wiadomosc` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/wiadomosci` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/poczta/zalacznik` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| GET | `/api/poczta/zalacznik/plik` | brak | — | nie | — |

#### Test połączeń (`/api/polaczenia`)
Sprawdzenie połączeń serwera: SSH, sieć prywatna, tunel, nazwy, GitHub i Caddy.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/polaczenia/testuj` | wymagana, przedłuża sesję | JSON, do 16 KiB | tak | sprawdza nagłówek `Origin` |

#### Porządek procesów (`/api/procesy`)
Grupy procesów powiązane z sesjami Claude.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/procesy/porzadek` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Profil właściciela (`/api/profil`)
Hasło, adres e-mail, urządzenia z kluczami dostępu, zalogowane sesje i powiadomienia push.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/profil` | wymagana | — | tak | — |
| POST | `/api/profil/email` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/profil/email/kod` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/profil/haslo` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| GET | `/api/profil/powiadomienia` | wymagana | — | tak | — |
| POST | `/api/profil/powiadomienia/proba` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/profil/powiadomienia/subskrypcja` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/profil/powiadomienia/usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/profil/sesja/wyloguj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/profil/urzadzenie` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/profil/urzadzenie/opcje` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/profil/urzadzenie/usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Wydania (`/api/releases`)
Stan wydania, podgląd, postęp, zrzut ekranu i kontrola przed wydaniem (nazwy tras są angielskie, bo to kontrakt zewnętrzny).

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/releases/check` | wymagana, przedłuża sesję | JSON, do 16 KiB | tak | sprawdza nagłówek `Origin` |
| GET | `/api/releases/preview` | wymagana | — | tak | — |
| GET | `/api/releases/progress` | wymagana | — | tak | — |
| GET | `/api/releases/screenshot` | wymagana | — | tak | — |
| GET | `/api/releases/state` | wymagana | — | tak | — |

#### Serwery (`/api/serwery`)
Dodawanie i usuwanie serwerów, postęp dodawania, wyłączenie serwera z obserwacji.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/serwery/dodaj` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| GET | `/api/serwery/dodawanie` | wymagana | — | nie | — |
| POST | `/api/serwery/usun` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/serwery/wylacz` | wymagana, przedłuża sesję | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Logowanie i sesja (`/api/sesja`)
Logowanie w dwóch krokach, kod wysłany e-mailem, reset hasła, przedłużanie i kończenie sesji.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/sesja/aktywnosc` | wymagana, przedłuża sesję | JSON, do 16 KiB | tak | sprawdza nagłówek `Origin` |
| POST | `/api/sesja/klucz` | brak | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/sesja/kod` | brak | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/sesja/kod/wyslij` | brak | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/sesja/reset` | brak | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/sesja/reset/bilet` | brak | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/sesja/reset/kod` | brak | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |
| POST | `/api/sesja/wyloguj` | brak | JSON, do 16 KiB | tak | sprawdza nagłówek `Origin` |
| POST | `/api/sesja/zaloguj` | brak | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Stan serwerów (`/api/stan`)
Stan zbiorczy wszystkich serwerów i stan tego serwera.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/stan` | wymagana albo narzędzie lokalne | — | tak | — |
| GET | `/api/stan/lokalny` | brak | — | nie | tylko z adresów sąsiadów |

#### Strony i usługi firmy (`/api/strony`)
Szczegóły jednej pozycji: czasy odpowiedzi i przerwy z 30 dni.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/strony/szczegoly` | wymagana albo narzędzie lokalne | — | tak | — |
| GET | `/api/strony/szczegoly/lokalne` | brak | — | nie | tylko z adresów sąsiadów |

#### Terminal (`/api/terminal`)
Sesja terminala w przeglądarce: otwarcie, wejście, wyjście, rozmiar i zamknięcie.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/terminal/otworz` | wymagana, przedłuża sesję | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/terminal/rozmiar` | wymagana, przedłuża sesję | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/terminal/wejscie` | wymagana, przedłuża sesję | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/terminal/wyjscie` | wymagana | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |
| POST | `/api/terminal/zamknij` | wymagana, przedłuża sesję | JSON, do 60 000 B | nie | sprawdza nagłówek `Origin` |

#### Kanał między serwerami (`/api/wewnetrzne`)
Polecenie podpisane przez serwer naprawczy dla pozostałych serwerów Danaco; przyjmowane tylko z adresów sąsiadów i nigdy przez Caddy.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/wewnetrzne/akcja` | brak | bajty, do 16 KiB | nie | tylko z adresów sąsiadów |

#### Zadania zaplanowane (`/api/zadania`)
Przebiegi i dziennik jednego zadania.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/zadania/szczegoly` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Zarządzanie serwerem (`/api/zarzadzanie`)
Odczyty obszarów zarządzania (konta, zapora, kontenery, witryny, dzienniki, dyski…) na żądanie.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| POST | `/api/zarzadzanie/odczyt` | wymagana | JSON, do 16 KiB | nie | sprawdza nagłówek `Origin` |

#### Zdrowie usługi (`/api/zdrowie`)
Krótka odpowiedź kontrolna usługi.

| Metoda | Ścieżka | Sesja | Treść żądania | Konto próbne | Uwagi |
|---|---|---|---|---|---|
| GET | `/api/zdrowie` | brak | — | tak | — |

<!-- koniec -->

### Opis odpowiedzi
Znaczenie wejścia i wyniku najważniejszych tras; wymagania sesji, źródła i limity treści każdej trasy są w wykazie wyżej.

| Metoda i ścieżka | Odpowiedź |
|---|---|
| `GET /api/zdrowie` | `ok`, `serwer`, `wersja_programu`, `wersja_kontraktu`, `akcje_mozliwe`, `akcje_powod` |
| `GET /api/stan`, `GET /api/stan/lokalny` | stan zbiorczy / stan serwera (503 `stan-niegotowy` przed pierwszą próbką) |
| `GET /api/strony/szczegoly?cel=<identyfikator>` | szereg czasów odpowiedzi i przerwy celu z 30 dni: `szczegoly` = serwer sprawdzający → lista dróg (`droga`, `szereg`, `przerwy`); inny serwer Danaco jest dopytywany tylko na to żądanie (przez sieć prywatną); wymaga sesji jak `/api/stan`; strona pobiera to przy wejściu w `#/strony/<identyfikator>` i odświeża co 60 s |
| `GET /api/strony/szczegoly/lokalne?cel=` | to samo tylko dla tego serwera, wyłącznie dla innego serwera Danaco (jak `/api/stan/lokalny`) |
| `GET /api/akcje/dziennik?akcja=&serwer=&wynik=&limit=` | historia napraw (`akcje/historia_napraw.py`): tylko wykonania akcji i odrzucone hasła, od najnowszego, z 50 000 najnowszych wpisów dziennika akcji; filtry nieobowiązkowe: `akcja` (nazwa akcji), `serwer` (wpisy bez serwera, np. poczta, pasują do każdego), `wynik` = `ok`, `nieudane` (odmowa albo błąd), `czesciowo`, `limit` 1–1000 (domyślnie 300); niepoprawny filtr — 400 `dane-niepoprawne`. Kolejne wpisy `kosz-usun` i `kosz-przywroc` tego samego serwera i źródła z przerwami do 120 s są jednym wpisem (`cel`: `liczba`, `udane`, `nieudane`, `elementy[]` do 50: `zrodlo`, `do`, `wynik`, `komunikat`; `seria`: `wpisow`, `od`), także dawne wpisy zapisane po jednym elemencie. Odpowiedź: `wpisy[]` (`czas`, `akcja`, `serwer`, `cel`, `zrodlo`, `wynik`, `zdarzenie`, `komunikat`), `wiecej`, `akcje` (liczba wpisów każdej akcji przy filtrze serwera), `serwery`, `niepelna`; strona pobiera ją na pulpicie (`limit=5`) i w obszarze Naprawy (co 60 s i po zmianie filtra). `wszystkie=1` (dla agentów, dawny widok): surowe wpisy dziennika akcji od najnowszego, także logowania, przygotowania i inne zdarzenia, bez łączenia serii, `limit` domyślnie 30 (do 1000); z filtrami `akcja`, `serwer`, `wynik` — 400 |
| `POST /api/procesy/porzadek` | `{"serwer"}` (wymaga sesji, nie przedłuża jej) → `grupy[]` (`id`, `rodzaj`, `nazwa`, `opis`, `projekt`, `waznosc`, `stan` `pozostalosc`/`pracuje`/`bezczynna`/`obserwowana`, `stan_sesji`, `sesja`, `procesy`, `pamiec_b`, `cpu_proc`, `bezczynna_od_s`, `pozostalosc`, `powod`, `mozna_zakonczyc`, `blokada`, `czlonkowie`), `sesje[]`, `podsumowanie`, `progi`, `projekty[]`; dane z ostatniej próbki usługi |
| `GET /api/asystent/stan` | (sesja, nie przedłuża jej) `dostepny`, `powod`, `aktywny`, `model`, `konta[]` (`nazwa`, `odpoczywa_do`, `limit`: `rodzaj`, `uzycie_proc`, `reset`), `mowa` (`rozpoznawanie`, `synteza`, `google`), `limity`, `ustawienia` (ustawienia właściciela jak w `GET /api/asystent/ustawienia`) |
| `GET /api/asystent/diagnoza` | (sesja, nie przedłuża jej) `stan` (`ok`, `uwaga`, `blad`), `kontrole[]` (`klucz`: `wlaczony`, `miejsce`, `katalog`, `konta`, `rozpoznawanie`, `synteza`; `nazwa`, `stan`, `opis`, `rada`), `sprawdzono`; kontrola `katalog` uruchamia próbną jednostkę `/bin/true` na koncie asystenta z jego katalogiem roboczym (bez modelu) |
| `POST /api/asystent/zapytanie` | (sesja) `{"pytanie", "rozmowa"?, "glos"?, "zalaczniki"?, "ekran": {"trasa", "tytul", "tekst", "zaznaczenie", "okno"}}`, najwyżej 60 000 B; odpowiedź `text/event-stream`: zdarzenia `start`, `konto`, `limit`, `narzedzie` (`opis`, w rozmowie głosowej krótkie `mowa`), `tekst`, `nowa-sesja`, `puls` i na końcu `koniec` (`tekst`, `propozycje[]`: `serwer`, `akcja`, `cel`, `powod`) albo `blad` (`kod`, `komunikat`); 409 `asystent-zajety`, 503 `asystent-niedostepny` |
| `GET /api/asystent/rozmowa?id=<16 znaków hex>` | (sesja, nie przedłuża jej) historia rozmowy do odtworzenia panelu: `rozmowa` (identyfikator albo `null`, gdy rozmowa jest nieznana, zapomniana lub starsza niż okres przechowywania z ustawień), `wiadomosci[]` (`rola` `uzytkownik`: `tekst`, `zalaczniki`; `rola` `asystent`: `tekst`, `wtracenia`, `kroki`, `propozycje`, `blad`, `kod`); 400 `zle-zadanie` przy złym identyfikatorze |
| `POST /api/asystent/zatrzymaj` | (sesja) przerywa trwającą odpowiedź → `zatrzymano` |
| `POST /api/asystent/rozpoznaj` | (sesja) treść = nagranie (`audio/webm`, `audio/mp4`, `audio/ogg`, `audio/wav`), najwyżej 7 000 000 B (Caddy: 8 MB) → `tekst`, `engine` (`google` albo `lokalnie`); 409 `mowa-zajeta`, 502 `mowa-blad` |
| `POST /api/asystent/plik?nazwa=…&rozmowa=…` | (sesja) treść = bajty pliku (obraz do 5 MB albo tekst UTF-8 do 1 MB; typ po rozszerzeniu i zawartości) → `nazwa` zapisanego pliku, `rodzaj`, `rozmiar`, `rozmowa`; 415 `zalacznik-niedozwolony`, 413 `zalacznik-za-duzy`, 429 `zalacznik-limit` |
| `GET /api/asystent/glosy` | (sesja, nie przedłuża jej) `dostepna`, `glosy[]` (`id`, `nazwa`: Google `google:pl-PL-Chirp3-HD-…`, zapasowo `lokalny:…`), `glos_domyslny` |
| `POST /api/asystent/mowa` | (sesja) `{"tekst", "glos"?, "tempo"?}` (tempo 0,5–2,0; bez tempa obowiązuje tempo z ustawień właściciela) → dźwięk (`audio/mpeg` z Google albo `audio/wav` z Piper, tempo przez `--length_scale`); 502 `mowa-blad` |
| `GET /api/asystent/ustawienia` | (sesja, nie przedłuża jej) `ustawienia` (`pamietaj_rozmowy`, `retencja_dni`, `maks_rozmow`, `pamiec_modelu_dni`, `glos`, `tempo`, `czytaj_odpowiedzi`, `wypelniacz`, `koniec_po_ciszy_min`, `pasek_na_wierzchu_automatycznie`), `domyslne`, `zakresy`, `model` (`miejsce`, `model`, `wysilek`, `limit_czasu_s`, `maks_krokow`, `konto`, `pamiec_dni` (`cleanupPeriodDays`) z miejsca Code CLI; gdy miejsce jest niedostępne: `miejsce`, `konto` i `blad` z przyczyną; tylko do odczytu) |
| `POST /api/asystent/ustawienia` | (sesja z aktywnością, źródło strony) `{"ustawienia": {pole: wartość, …}}` — całość albo część; każde pole sprawdzane co do typu i zakresu → `ustawienia`, `zmienione[]`; 400 `zle-zadanie` z opisem pola; zmiana w dzienniku akcji (`asystent-ustawienia`) |
| `GET /api/asystent/rozmowy` | (sesja, nie przedłuża jej) `rozmowy[]` od najnowszej: `id`, `zmieniona` (sekundy epoki), `pierwsze_pytanie` (do 140 znaków), `wiadomosci`, `aktywna` |
| `POST /api/asystent/rozmowy/usun` | (sesja z aktywnością, źródło strony) `{"id"}` albo `{"wszystkie": true}` — historia, sesja Code CLI (do kosza serwera) i załączniki → `usuniete`; 404 `rozmowa-nieznana`, 409 `rozmowa-trwa` (asystent właśnie odpowiada); wpis w dzienniku akcji (`asystent-rozmowa-usun`, `asystent-rozmowy-usun`) |
| `GET /api/asystent/instrukcja` | (sesja, nie przedłuża jej) `tekst`, `wersja` (skrót treści), `domyslna`, `zmieniona`, `wersje[]` (`id`, `zapisana`, `znakow`, `domyslna`), `limit_znakow`, `znacznik`, `pola` |
| `GET /api/asystent/instrukcja/wersja?id=<id albo domyslna>` | (sesja, nie przedłuża jej) `tekst` poprzedniej wersji; 404 `wersja-nieznana`, 400 `zle-zadanie` |
| `POST /api/asystent/instrukcja` | (sesja z aktywnością, źródło strony) `{"tekst", "wersja"}` — zapis tylko, gdy `wersja` to skrót obecnej treści; walidacja: niepusta, do 24 000 znaków, bez znaków sterujących, dokładnie jeden znacznik `__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__` z treścią przed nim i pola `{konto}`, `{serwery}`, `{plik_stanu}`, `{lista_napraw}` → odczyt jak w GET; 422 `instrukcja-niepoprawna` (`bledy[]`), 409 `instrukcja-zmieniona`; w dzienniku akcji tylko skróty i rozmiar |
| `POST /api/asystent/instrukcja/przywroc` | (sesja z aktywnością, źródło strony) `{"id", "wersja"}` — przywrócenie poprzedniej wersji albo domyślnej (`domyslna`) tą samą drogą co zapis |
| `POST /api/terminal/otworz` | (sesja, przedłuża ją) `{"serwer", "kolumny", "wiersze", "katalog"?}` → `id`, `serwer`, `katalog` (ścieżka rzeczywista katalogu startowego albo `null`), `bezczynnosc_s`, `ponowne_polaczenie_s`, `maks_czas_s`; 404 `serwer-nieznany`, 409 `serwer-wylaczony`, 429 `terminal-limit`, 503 `terminal-niedostepny`; z `katalog`: 400 `sciezka-niepoprawna`, 404 `nie-ma`, 409 `nie-katalog`, 403 `kosz-tylko-odczyt` albo `brak-dostepu`, 502 `program-przestarzaly`; tylko na serwerze naprawczym |
| `POST /api/terminal/wyjscie` | (sesja, nie przedłuża jej) `{"id", "od"}` → `text/event-stream`: `start` (`od`, `luka`, `wejscie`), `dane` (`o`, `b` w base64, `luka`), `koniec` (`powod`, `kod`, `komunikat`), `zastapiony`; komentarz `: zycie` co 15 s; 404 `terminal-nieznany` |
| `POST /api/terminal/wejscie` | (sesja, przedłuża ją) `{"id", "o", "d"}` (`o` — liczba bajtów wejścia wysłanych wcześniej, `d` — base64, do 32 KiB) → `przyjete`; 410 `terminal-zamkniety`, 409 `terminal-zajety` |
| `POST /api/terminal/rozmiar` | (sesja, przedłuża ją) `{"id", "kolumny", "wiersze"}` (20–500 × 5–200) |
| `POST /api/terminal/zamknij` | (sesja, przedłuża ją) `{"id"}` |
| `GET /terminal.js`, `GET /terminal-licencje.txt` | jawny pakiet terminala i licencje (`ETag`, `no-cache`) |
| `POST /api/zadania/szczegoly` | `{"serwer", "zadanie"}` (wymaga sesji, nie przedłuża jej) → `przebiegi[]` (do 10, od najnowszego: `id`, `poczatek`, `koniec`, `czas_trwania_s`, `wynik` `sukces`/`blad`/`trwa`/`nieznany`, `opis`), `dziennik[]` (do 80 wierszy ostatniego przebiegu z maskowaniem sekretów: `czas`, `tekst`, `poziom`, `zrodlo`), `dziennik_przebieg`; na innym serwerze Danaco przez SSH: `sudo danaco-diagnostic zadania-szczegoly '{"zadanie": …}'` |
| `POST /api/zarzadzanie/odczyt` | `{"serwer", "odczyt", "parametry"}` (wymaga sesji, nie przedłuża jej) → dane obszaru zarządzania (`odczyt`: `konta`, `zapora`, `dziennik`, `kontener-dziennik`, `witryny`, `montowania`, `pomiar-start`, `pomiar-wynik`, `sesje-claude`, `sesja-opis`, `sesja-przebieg`, `caddy-sprawdzenie`, `strona-sprawdzenie` z `{"id"}`, `kopie-sesje`, `kopie-sesja-dziennik`, `aktualizacje-historia`, `procesy-lista` z `{"szukaj", "jadro", "limit"}`, `kontenery-montowania`, `alarmy-historia`, `config-raport` — raport miejsc Code CLI jednego serwera, `parametry` pomijane); na innym serwerze Danaco przez SSH: `sudo -n danaco-diagnostic zarzadzanie-odczyt -` ze zleceniem `{"odczyt": …, "parametry": …}` na standardowym wejściu (parametry, np. szukany tekst, nie trafiają do argumentów ani dziennika sudo); `pomiar-start` trafia do dziennika akcji |
| `GET /api/danaco-config/raport` | (sesja, nie przedłuża jej) raport miejsc wszystkich serwerów: `miejsca[]`, `podsumowanie`, `wersje` (po serwerze), `kod`, `przechwytywanie`, `wyjatki`, `naruszenia[]`, `niedostepne` (serwer, który nie odpowiedział, z powodem), `konta_claude`; opis w rozdziale „Danaco Config” |
| `GET /api/danaco-config/katalog` | (sesja) katalog opcji i opis pól miejsca: `opcje` (listy wyboru), `pola[]` (typ, granice, `edytowalne` z `powod`), `sekcje[]`, `limity` |
| `GET /api/danaco-config/miejsce?id=<projekt/miejsce>` | (sesja) pola, pełna treść sekcji, `wersja` (znacznik do kontroli równoczesnej zmiany), konfiguracja złożona na tym serwerze, `nieaktualne`, `historia` (10 zmian) |
| `GET /api/danaco-config/historia?miejsce=&limit=&po=` | (sesja) zmiany plików miejsc z gita: autor (`wlasciciel`, `agent`, `poza-panelem`), miejsca, pliki, `cofniete`, `mozna_cofnac`; `dalej` do stronicowania |
| `GET /api/danaco-config/zmiana?commit=<skrót>` | (sesja) jedna zmiana z różnicami plików (unified diff, do 64 KB) |
| `GET /api/danaco-config/wersje` | (sesja) dane aktualizacji Code CLI po serwerach (ze stanu automatu) |
| `POST /api/danaco-config/podglad` | (sesja z aktywnością, źródło strony, treść do 60 000 B) `{"miejsce", "pola"?, "poziomy"?, "tresc"?, "autor"?, "baza"?}` (pola `code-cli:<id>` to pozycje Code CLI, `poziomy` wskazuje plik podstawowy albo `polityka.json`) — sprawdza zmiany, składa konfigurację kandydata programem `danaco-code-cli` w nakładce (nic nie zapisuje w repozytorium) → `propozycja` (identyfikator ważny 30 min), `roznice_pol`, `roznice_tresci`, `ryzyko`, `zlozone` (pliki, które powstaną), `roznice_zlozone`; zapis robi akcja `zapisz-konfiguracje-miejsca` |
| `GET /` | ten sam `index.html` co w katalogu wyjścia (kroje i obrazy z `app/szablon/zasoby/` są w nim jako `data:`; polityka treści dopuszcza `img-src 'self' data:`, `font-src data:`, `manifest-src 'self'` i `worker-src 'self'`) |
| `GET /manifest.webmanifest`, `GET /service-worker.js`, `GET /ikony/<plik>.png` | jawne pliki aplikacji instalowanej z `app/szablon/aplikacja/` (bez sesji, `no-store`); `service-worker.js` ma w pierwszym wierszu wersję programu, więc każde wydanie instaluje go na nowo |
| `GET /api/profil/powiadomienia` | (sesja) `dostepne`, `klucz_publiczny` (VAPID), `urzadzenia[]` (`id`, `nazwa`, `dodano`, `ostatnio`) |
| `POST /api/profil/powiadomienia/subskrypcja` | (sesja) `{"subskrypcja": {endpoint, keys: {p256dh, auth}}, "nazwa"}` → `id`; adres musi należeć do usługi push Google, Mozilli, Apple albo Microsoft, urządzeń najwyżej 10 |
| `POST /api/profil/powiadomienia/usun`, `POST /api/profil/powiadomienia/proba` | (sesja) usunięcie urządzenia `{"id"}`; próbne powiadomienie na wszystkie urządzenia → `wyslano`, `usunieto`, `bledy` |
| `POST /api/akcje/przygotuj` | `{"serwer", "akcja", "cel"}` → `token`, `opis`, `skutek`, `ostrzezenia`, `ryzyko`, `ryzyko_opis`, `odwracalne` (`tak`/`nie`/`czesciowo`), `cofniecie`, `szczegoly`, `krytyczne` (tekst skutku, gdy czynność dotyczy obiektu krytycznego dla serwera; ten sam tekst jest pierwszym ostrzeżeniem), `wygasa_s` (żadna czynność nie wymaga wpisania słowa ani nazwy, więc pola `potwierdzenie_dodatkowe` nie ma; decyzja D-119) |
| `POST /api/akcje/wykonaj` | `{"token", "haslo"}` (zalogowana strona nie podaje hasła; pole `potwierdzenie` jest ignorowane) → `ok`, `komunikat`, `szczegoly` |
| `POST /api/wewnetrzne/akcja` | tylko inny serwer Danaco, treść podpisana HMAC; serwer naprawczy odmawia |
| `OPTIONS *` | preflight CORS |

CORS: dozwolone `Origin` to adresy z `adresy_strony` (dla 127.0.0.1 także `localhost`) oraz `null` (plik otwarty z dysku), przy czym żądanie
przez Caddy z `Origin: null` jest odrzucane (`zrodlo-niedozwolone`: `null` wysyła też obca strona w ramce z sandbox). `POST` wymaga
`Content-Type: application/json`, treści do 16 KiB (limity pojedynczych tras są w [wykazie tras](#wykaz-tras)) i dozwolonego `Origin` (bez `Origin` tylko z 127.0.0.1).
Na `GET /` nagłówek `Content-Security-Policy` niesie całą politykę strony (taką samą jak w `<meta>`, z skrótami skryptu i stylu) oraz
`frame-ancestors 'none'`, które działa tylko w nagłówku. Opis nagłówków odpowiedzi i kolejności sprawdzeń: [Bezpieczeństwo](bezpieczenstwo.md#odpowiedzi-i-żądania).

## Repozytorium konfiguracji (`/<serwer>/danaco-config`)
Podgląd całych plików z różnicami gita, historia, edycja z zatwierdzeniem, cofnięcie i wdrożenie dla repozytorium konfiguracji, które każdy serwer ma
w `/<serwer>/danaco-config` (jedno repozytorium z katalogami `danaco-server-config`, `danaco-code-cli-config`, `danaco-mcp-config` i `danaco-mcp-programs-config`; narzędzia wdrożenia i testów obsługuje `danaco-server-config` (wdrożenie z testami) oraz `danaco-code-cli-config` (wdrożenie i testy jednostkowe), a katalogi MCP tylko wdrożenie, bez testów). Interfejs to widok `#/serwer/<serwer>/konfiguracja` (opis w [Danaco Config](danaco-config.md), część „Interfejs”); moduły: `wspolne/git_repozytorium.py` (wspólne operacje git), `domeny/repozytorium_konfiguracji/operacje.py` (operacje),
`wspolne/kontrola_skladni.py`, `domeny/repozytorium_konfiguracji/wdrozenie.py`. Operacje działają jako root na wskazanym serwerze (`danaco-diagnostic pliki konfig-<operacja> -`), każdy serwer ma
własne repozytorium. Wszystkie żądania: `POST`, JSON, wymagają sesji, pole `serwer`; ścieżki plików są względne wobec katalogu repozytorium
(np. `danaco-server-config/rules/serwer.md`). `secrets/`, `.git/` i pliki ignorowane przez git są niedostępne; ścieżki przez dowiązania symboliczne są odrzucane.

| Trasa | Pola | Wynik |
|---|---|---|
| `/api/konfiguracja/stan` | | `galaz`, `glowa`, `zmiany` (niezatwierdzone, do 2000: `sciezka`, `rodzaj`, `w_indeksie`; `liczba_zmian`, `zmiany_obcieto`), `czysto`, `operacja_w_toku`, `przed_origin`, `za_origin`, `autor`, `katalogi` (z narzędziami wdrożenia i testów) |
| `/api/konfiguracja/pliki` | `rewizja` (skrót, nazwa albo `robocza`), `prefiks` | `pliki` (do 20 000), `obcieto` |
| `/api/konfiguracja/plik` | `sciezka`, `rewizja` (domyślnie `robocza`) | `tresc`, `rozmiar`, `zmieniono_ns` (dla `robocza`), `niezatwierdzony`, `rodzaj_kontroli`, `miejsca` (gdzie plik działa na serwerze według `deploy/manifest.tsv`: `dowiazanie` albo `kopia`), `ryzyka`, `katalog`, `wdrozenie`, `testy` (nazwy) |
| `/api/konfiguracja/historia` | `sciezka` (brak = całe repozytorium), `limit` (1–200, domyślnie 50), `pomin` | `wpisy` od najnowszej (`rewizja`, `rodzice`, `autor`, `email`, `czas`, `temat`, `sciezka` w tej rewizji, `zmiana`, `poprzednia_sciezka`, `przed_polaczeniem`), `wiecej`; śledzi zmianę nazwy i doklejanie historii sprzed scalenia poddrzewa |
| `/api/konfiguracja/zmiana` | `rewizja` | wpis zmiany z pełnym `komunikat` i `pliki` (zmiana, `dodane`, `usuniete`) |
| `/api/konfiguracja/roznica` | `sciezka`, `od` (domyślnie `HEAD`), `do` (domyślnie `robocza`), `od_sciezka`, `do_sciezka` (po zmianie nazwy), `kontekst` (brak = cały plik) | `rodzaj` (`zmieniony`, `bez-zmian`, `dodany`, `usuniety`, `binarny`), `dodane`, `usuniete`, `wiersze` (`t`: `=` bez zmiany, `+` dodany na zielono, `-` usunięty na czerwono, `~` ukryty przedział; `s` i `n` numery, `x` tekst), `bloki` (indeksy początków zmian), `od` i `do` (wersja zmiany, ścieżka, `zmieniono_ns` roboczego) |
| `/api/konfiguracja/sprawdz` | `sciezka`, `tresc` | podgląd zapisu bez zmian: `kontrola` (składnia), `miejsca`, `ryzyka`, `wymaga_potwierdzenia`, `roznica` względem pliku roboczego |
| `/api/konfiguracja/zapisz` | `sciezka`, `tresc`, `komunikat`, `zmieniono_ns` (brak dla nowego pliku), `testy` (`true` albo lista nazw), `wdroz`, `potwierdzam`, `pomin_kontrole` | `status`: `zapisano` (`rewizja`, `galaz`, `kontrola`, `testy`, `wdrozenie`), `wymaga-potwierdzenia` (`ryzyka`), `testy-nieudane` (plik przywrócony) |
| `/api/konfiguracja/usun` | `sciezka`, `komunikat`, `zmieniono_ns`, `potwierdzam` (ścieżka pliku, gdy usunięcie wiąże się z ryzykiem: plik dowiązany na żywo albo krytyczny) | `status`: `usunieto` (`rewizja`, `galaz`, `w_koszu`, `ryzyka`) albo `wymaga-potwierdzenia`; plik idzie do kosza serwera (poza zasięgiem nakładki kosza znika z dysku, a jego treść zostaje w historii gita); odmowa dla pliku z niezatwierdzonymi zmianami (`robocze-zmiany`), niezatwierdzonego i zmienionego po otwarciu (`plik-zmieniony`) |
| `/api/konfiguracja/cofnij` | `rewizja`, `komunikat`, `testy`, `wdroz`, `potwierdzam` (pełny skrót) | `status`: `cofnieto` (nowa `rewizja`, `cofnieta`, `pliki`), `wymaga-potwierdzenia`, `testy-nieudane` |
| `/api/konfiguracja/wdroz` | `katalog`, `tryb` (`sprawdz` albo `wdroz`), `obszary` | wynik narzędzia katalogu: `ok`, `kod`, `wyjscie` (koniec, do 16 KiB), `czas_s`, `przekroczono_czas` |
| `/api/konfiguracja/testy` | `katalog`, `nazwy` | `ok`, `uruchomienia` (każde z `kod` i `wyjscie`) |

Zapis: kontrola składni (JSON, YAML, TOML, Python, bash, sh; błąd to `walidacja-nieudana` z numerem wiersza, `pomin_kontrole` wymaga `potwierdzam`), ocena
ryzyka z wykazu wdrożenia katalogu (plik dowiązany na serwerze działa od razu; plik krytyczny — sudoers, sshd, fstab, Caddy, jednostki — przechodzi sprawdzenie
programem narzędziowym; wzorce kluczy dostępu i kluczy API w nowej treści) i potwierdzenie przez `potwierdzam` równe dokładnej ścieżce pliku, zapis względem deskryptora katalogu
(kontrola wersji `zmieniono_ns`), opcjonalne testy katalogu, zatwierdzenie jednego pliku (inne zmiany zostają) z autorem z ustawienia `konfiguracja_git`, opcjonalne wdrożenie
narzędziem katalogu (`danaco-config-wdroz --wdroz --obszar <plik>`, `deploy.sh`, `danaco-code-cli-wdroz --wdroz`). Niezaliczone testy albo błąd zatwierdzenia przywracają poprzednią
treść pliku; nieudane wdrożenie zostawia zatwierdzenie (wynik jest w odpowiedzi, a cofnięcie to osobne wywołanie). Cofnięcie to `git revert` jako nowe zatwierdzenie z tematem
„Cofnięcie rewizji <skrót>: …” i wierszem „Cofnięta rewizja: <skrót>” w treści (brzmienie zapisane w historii repozytoriów, bez zmian; w tekstach strony: „wersja zmiany”); odmowa dla scaleń, pierwszego zatwierdzenia, zatwierdzeń spoza gałęzi, zmian przygotowanych do zatwierdzenia i niezatwierdzonych zmian w cofanych plikach, a konflikt
(`konflikt-cofniecia`) niczego nie zostawia. Odmowy: `konfiguracja-niedostepna`, `rewizja-niepoprawna`, `rewizja-nieznana`, `operacja-git-w-toku`, `galaz-odlaczona`,
`robocze-zmiany`, `cofniecie-niemozliwe`, `zmiana-w-trakcie` (druga zmiana w toku), `narzedzie-niedostepne`, `git-blad`, `dowiazanie` oraz kody eksploratora. Zapis, cofnięcie
i wdrożenie trafiają do dziennika akcji jako `pliki-zapisz` z polami celu `rodzaj` (`zapis`, `cofniecie`, `wdrozenie`), `repozytorium`, `rewizja` i `wdrozenie`. Caddy ogranicza
treść żądań do 64 KB, więc zapis większego pliku wymaga wpisu `/api/konfiguracja/zapisz` obok `/api/pliki/zapisz` w `diagnostyka.caddy`. Git działa bez haków, monitora
systemu plików, zewnętrznych programów różnic i konfiguracji użytkownika, a repozytorium z filtrami plików, sterownikami scalania lub programami różnic w konfiguracji jest odrzucane (`katalog-niebezpieczny`); zatwierdzenia są lokalne (wysłanie do GitHuba to osobny krok).

## Kody błędów
<!-- generowane: kody-bledow -->

*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/kody-bledow.json` poleceniem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*

Odpowiedź błędu ma postać `{"ok": false, "kod", "komunikat"}`; kontrakt zawiera 144 kody. Liczba kodów według statusu HTTP — 400: 16, 401: 2, 403: 16, 404: 14, 405: 1, 409: 46, 410: 2, 413: 3, 415: 1, 422: 2, 423: 1, 429: 3, 500: 7, 502: 13, 503: 15, 504: 1, 507: 1.

| Kod błędu | Status HTTP |
|---|---|
| `acl-niedostepne` | 409 Conflict |
| `adres-niepoprawny` | 400 Bad Request |
| `agent-niedostepny` | 502 Bad Gateway |
| `akcja-nieznana` | 400 Bad Request |
| `akcje-niedostepne` | 503 Service Unavailable |
| `alias-nieznany` | 404 Not Found |
| `asystent-niedostepny` | 503 Service Unavailable |
| `asystent-zajety` | 409 Conflict |
| `bez-kosza` | 409 Conflict |
| `bilet-niewazny` | 410 Gone |
| `blad-montowania` | 502 Bad Gateway |
| `blad-systemu` | 500 Internal Server Error |
| `blad-wykonania` | 500 Internal Server Error |
| `brak-agenta` | 503 Service Unavailable |
| `brak-celu` | 400 Bad Request |
| `brak-dostepu` | 403 Forbidden |
| `brak-kont` | 503 Service Unavailable |
| `brak-kosza` | 409 Conflict |
| `brak-miejsca` | 507 Insufficient Storage |
| `brak-podgladu` | 409 Conflict |
| `brak-zmian` | 400 Bad Request |
| `caly-wolumin` | 400 Bad Request |
| `cel-niedozwolony` | 409 Conflict |
| `cel-w-zrodle` | 409 Conflict |
| `cel-zmienil-sie` | 409 Conflict |
| `cloudflare-blad` | 502 Bad Gateway |
| `cloudflare-brak-tokenu` | 503 Service Unavailable |
| `cloudflare-niedostepny` | 502 Bad Gateway |
| `cloudflare-odmowa` | 502 Bad Gateway |
| `cofniecie-niemozliwe` | 409 Conflict |
| `dane-niepoprawne` | 400 Bad Request |
| `dodawanie-trwa` | 409 Conflict |
| `dodawanie-wylaczone` | 409 Conflict |
| `domena-niepusta` | 409 Conflict |
| `domena-nieznana` | 404 Not Found |
| `dostepy-niedostepne` | 503 Service Unavailable |
| `dowiazanie` | 409 Conflict |
| `fuse-niezgodny` | 502 Bad Gateway |
| `galaz-odlaczona` | 409 Conflict |
| `git-blad` | 500 Internal Server Error |
| `haslo-nieustawione` | 409 Conflict |
| `haslo-wymagane` | 403 Forbidden |
| `haslo-za-krotkie` | 400 Bad Request |
| `haslo-zablokowane` | 423 Locked |
| `inny-dysk` | 409 Conflict |
| `inny-punkt-zamontowany` | 409 Conflict |
| `instrukcja-niepoprawna` | 422 Unprocessable Content |
| `instrukcja-zmieniona` | 409 Conflict |
| `istnieje` | 409 Conflict |
| `katalog-niebezpieczny` | 403 Forbidden |
| `klucz-niepoprawny` | 403 Forbidden |
| `kod-limit` | 429 Too Many Requests |
| `kod-niewazny` | 403 Forbidden |
| `kod-zly` | 403 Forbidden |
| `konfiguracja-niedostepna` | 503 Service Unavailable |
| `konflikt-cofniecia` | 409 Conflict |
| `konto-chronione` | 409 Conflict |
| `konto-niepoprawne` | 400 Bad Request |
| `konto-nieznane` | 404 Not Found |
| `kopia-tylko-odczyt` | 403 Forbidden |
| `kopiowanie-nieudane` | 500 Internal Server Error |
| `kosz-tylko-odczyt` | 403 Forbidden |
| `limit-czasu` | 504 Gateway Timeout |
| `limit-subskrypcji` | 409 Conflict |
| `limit-wpisow` | 413 Content Too Large |
| `logowanie-wygaslo` | 401 Unauthorized |
| `mowa-blad` | 502 Bad Gateway |
| `mowa-wylaczona` | 503 Service Unavailable |
| `mowa-zajeta` | 409 Conflict |
| `narzedzie-niedostepne` | 503 Service Unavailable |
| `nazwa-niepoprawna` | 400 Bad Request |
| `nazwa-zajeta` | 409 Conflict |
| `nie-katalog` | 409 Conflict |
| `nie-ma` | 404 Not Found |
| `nie-ma-punktu` | 404 Not Found |
| `nie-plik` | 409 Conflict |
| `numer-przejety` | 409 Conflict |
| `odinstalowanie-nieudane` | 502 Bad Gateway |
| `odmontowanie-nieudane` | 500 Internal Server Error |
| `operacja-git-w-toku` | 409 Conflict |
| `operacja-nieznana` | 400 Bad Request |
| `plik-binarny` | 409 Conflict |
| `plik-zmieniony` | 409 Conflict |
| `poczta-niedostepna` | 503 Service Unavailable |
| `poczta-nieskonfigurowana` | 503 Service Unavailable |
| `podglad-niedostepny` | 409 Conflict |
| `podglad-niewazny` | 409 Conflict |
| `polecenie-zabronione` | 403 Forbidden |
| `poza-koszem` | 400 Bad Request |
| `poza-punktem` | 403 Forbidden |
| `proces-zakonczony` | 409 Conflict |
| `program-przestarzaly` | 502 Bad Gateway |
| `przerwane` | 400 Bad Request |
| `przywrocenie-nieudane` | 500 Internal Server Error |
| `punkt-montowania` | 409 Conflict |
| `punkt-niezamontowany` | 409 Conflict |
| `punkt-uszkodzony` | 409 Conflict |
| `punkt-zajety` | 409 Conflict |
| `push-niedostepny` | 503 Service Unavailable |
| `rewizja-niepoprawna` | 400 Bad Request |
| `rewizja-nieznana` | 404 Not Found |
| `robocze-zmiany` | 409 Conflict |
| `rozmowa-nieznana` | 404 Not Found |
| `rozmowa-trwa` | 409 Conflict |
| `sciezka-chroniona` | 403 Forbidden |
| `sciezka-niepoprawna` | 400 Bad Request |
| `sciezka-w-koszu` | 409 Conflict |
| `serwer-niedostepny` | 502 Bad Gateway |
| `serwer-nieznany` | 404 Not Found |
| `serwer-wylaczony` | 409 Conflict |
| `sesja-wygasla` | 401 Unauthorized |
| `stalwart-blad` | 502 Bad Gateway |
| `stalwart-niedostepny` | 502 Bad Gateway |
| `stalwart-odmowa` | 502 Bad Gateway |
| `stan-niegotowy` | 503 Service Unavailable |
| `subskrypcja-niepoprawna` | 400 Bad Request |
| `terminal-limit` | 429 Too Many Requests |
| `terminal-niedostepny` | 503 Service Unavailable |
| `terminal-nieznany` | 404 Not Found |
| `terminal-zajety` | 409 Conflict |
| `terminal-zamkniety` | 410 Gone |
| `to-samo-miejsce` | 409 Conflict |
| `token-niewazny` | 403 Forbidden |
| `uprawnienia-dowiazanie` | 403 Forbidden |
| `uprawnienia-rodzaj` | 409 Conflict |
| `uprawnienia-twarde-dowiazanie` | 403 Forbidden |
| `usuwanie-nieudane` | 500 Internal Server Error |
| `walidacja-nieudana` | 422 Unprocessable Content |
| `walidator-niedostepny` | 503 Service Unavailable |
| `wersja-nieznana` | 404 Not Found |
| `wiadomosc-nieznana` | 404 Not Found |
| `wpis-zniknal` | 404 Not Found |
| `za-duzy` | 413 Content Too Large |
| `zadanie-nieznane` | 404 Not Found |
| `zalacznik-limit` | 429 Too Many Requests |
| `zalacznik-niedozwolony` | 415 Unsupported Media Type |
| `zalacznik-nieznany` | 404 Not Found |
| `zalacznik-za-duzy` | 413 Content Too Large |
| `zla-metoda` | 405 Method Not Allowed |
| `zle-haslo` | 403 Forbidden |
| `zle-zadanie` | 400 Bad Request |
| `zmiana-drzewa` | 409 Conflict |
| `zmiana-w-trakcie` | 409 Conflict |
| `zrodlo-niedozwolone` | 403 Forbidden |

<!-- koniec -->

### Kody według obszarów
Najczęstsze kody pogrupowane według tego, co je zgłasza; pełny wykaz ze statusami jest w tabeli wyżej (komunikat dla właściciela zawsze wyjaśnia przyczynę po polsku, bez śladu stosu).

`zle-haslo`, `haslo-nieustawione`, `haslo-zablokowane` (423), `bilet-niewazny` (410), `token-niewazny`, `cel-niedozwolony` (komunikat
= powód), `cel-zmienil-sie`, `proces-zakonczony` (proces z listy zakończył się sam: nie ma już procesu o tym numerze; okno zamiast błędu pokazuje informację i odświeża listę), `numer-przejety` (proces z listy zakończył się, a jego numer dostał inny program; ten sam sposób pokazania, komunikat nazywa nowy program, niczego nie kończy; tożsamość sprawdza świeży odczyt `/proc/<pid>/stat`, nie stan ze strony), `akcja-nieznana`, `serwer-nieznany`, `serwer-niedostepny`, `akcje-niedostepne`, `blad-wykonania`, `zle-zadanie`,
`zrodlo-niedozwolone`, `stan-niegotowy`, `sesja-wygasla` (401: brak, wygasła albo obca sesja logowania),
`logowanie-wygaslo` (401: minął czas na drugi krok), `kod-zly`, `kod-niewazny`, `kod-limit`, `klucz-niepoprawny`,
`poczta-niedostepna`, `dane-niepoprawne`, `nazwa-niepoprawna`, `adres-niepoprawny`, `konto-niepoprawne`,
`nazwa-zajeta`, `dodawanie-trwa`, `zadanie-nieznane`; eksplorator: `sciezka-niepoprawna`, `nazwa-niepoprawna`, `nie-ma`,
`nie-katalog`, `nie-plik`, `istnieje`, `plik-zmieniony`, `plik-binarny`, `za-duzy`, `brak-dostepu`, `sciezka-chroniona`,
`usuwanie-nieudane`, `przerwane`, `blad-systemu`, `to-samo-miejsce`, `cel-w-zrodle`, `limit-wpisow`, `limit-czasu`; kosz: `poza-koszem`, `kosz-tylko-odczyt`, `sciezka-w-koszu`, `wpis-zniknal`,
`brak-miejsca`, `kopiowanie-nieudane`; repozytorium konfiguracji: `konfiguracja-niedostepna` (503), `rewizja-niepoprawna`, `rewizja-nieznana` (404), `operacja-git-w-toku`, `galaz-odlaczona`, `robocze-zmiany`, `cofniecie-niemozliwe`, `konflikt-cofniecia`, `przywrocenie-nieudane`, `narzedzie-niedostepne` (503), `git-blad`, `dowiazanie`, `zmiana-w-trakcie`; powiadomienia: `push-niedostepny` (503), `subskrypcja-niepoprawna`, `limit-subskrypcji`.

## Podpolecenia programu
<!-- generowane: podpolecenia -->

*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/podpolecenia.json` poleceniem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*

Program `danaco-diagnostic` ma 15 podpoleceń. Opcja wspólna przed podpoleceniem: `--ustawienia` — plik ustawień (domyślnie ścieżka z programu).

| Podpolecenie | Opis | Argumenty i opcje |
|---|---|---|
| `usluga` | uruchamia usługę (zbieranie stanu, API HTTP, generowanie strony) | — |
| `stan` | jednorazowo wypisuje stan serwera jako JSON | `--zbiorczy` — dołącz stan pozostałych serwerów Danaco (stan zbiorczy) |
| `strona` | jednorazowo generuje index.html | `--do WARTOŚĆ` — zapisz stronę w podanym pliku zamiast w katalogu wyjścia |
| `wykonaj-podpisane` | wykonuje polecenie podpisane przez serwer naprawczy (JSON na stdin) | — |
| `sprawdz` | samokontrola instalacji | — |
| `code-cli-sessions-dry-run` | tryb próbny usuwania sesji Code CLI: co trafiłoby do kosza, co jest chronione; nic nie zmienia | `--json` — pełny wynik jako JSON<br>`--all` — wypisz także sesje z samym transkryptem |
| `koszty` | agregacja kosztów sesji i agentów (transkrypty, limity, alarmy); uruchamia ją timer co 5 minut | — |
| `pliki` | operacja eksploratora plików (JSON z parametrami; wynik JSON na stdout) | `operacja` ∈ {`katalog`, `katalog-terminala`, `konfig-cofnij`, `konfig-historia`, `konfig-plik`, `konfig-pliki`, `konfig-roznica`, `konfig-sprawdz`, `konfig-stan`, `konfig-testy`, `konfig-usun`, `konfig-wdroz`, `konfig-zapisz`, `konfig-zmiana`, `kopiuj`, `kosz-lista`, `kosz-oproznij`, `kosz-przywroc`, `kosz-rozmiar`, `kosz-usun`, `lista`, `nazwa`, `pobierz`, `przenies`, `punkt-montuj`, `punkt-odmontuj`, `punkt-porownaj`, `punkt-przywroc`, `punkt-przywroc-podglad`, `punkt-sprzatnij`, `punkt-stan`, `spakuj`, `szukaj`, `tekst`, `uprawnienia-odczyt`, `uprawnienia-podglad`, `uprawnienia-ustaw`, `usun`, `wlasciwosci-odczyt`, `wlasciwosci-rozmiar`, `wlasciwosci-suma`, `wyslij`, `zapisz`}<br>`parametry` ∈ {`-`} — myślnik: parametry operacji (obiekt JSON) są pierwszym wierszem standardowego wejścia |
| `poczta` | operacja zarządzania pocztą na serwerze pocztowym (JSON z parametrami; wynik JSON na stdout) | `operacja` ∈ {`alias-dodaj`, `alias-usun`, `domena-dns`, `domena-dodaj`, `domena-usun`, `foldery`, `konto-haslo`, `konto-limit`, `konto-usun`, `konto-utworz`, `konto-wlacz`, `przeglad`, `wiadomosc`, `wiadomosci`, `zalacznik`}<br>`parametry` ∈ {`-`} — myślnik: parametry operacji (obiekt JSON) są pierwszym wierszem standardowego wejścia |
| `zadania-szczegoly` | historia przebiegów i dziennik zadania zaplanowanego (JSON z polem zadanie) | `parametry` — parametry jako obiekt JSON: {"zadanie": "nazwa.timer"} |
| `zarzadzanie-odczyt` | odczyt obszaru zarządzania serwerem (JSON z polami odczyt i parametry) | `parametry` ∈ {`-`} — myślnik: zlecenie (obiekt JSON z polami odczyt i parametry) jest pierwszym wierszem standardowego wejścia |
| `aktualizuj` | zadanie aktualizacji systemu uruchamiane przez usługę (sprawdzenie listy albo instalacja) | `rodzaj` ∈ {`bezpieczenstwa`, `sprawdz`, `wszystkie`} |
| `odwiedziny` | zestawienie z bazy odwiedzin tego serwera (JSON z parametrami; wynik JSON na stdout) | `zestawienie` ∈ {`przeglad`, `teraz`, `witryny`, `wizyta`, `wizyty`}<br>`parametry` ∈ {`-`} — myślnik: parametry zestawienia (obiekt JSON) są pierwszym wierszem standardowego wejścia |
| `dostep-komputera` | ProxyCommand połączenia z komputerem właściciela: sprawdza pc-access.tsv, potem uruchamia trasę z modelu dostępów | `host`<br>`port` |
| `asystent` | proces asystenta AI (Claude Code na koncie właściciela); uruchamia go usługa przez systemd-run | `parametry` ∈ {`-`} — myślnik: parametry są pierwszym wierszem standardowego wejścia, token drugim |

<!-- koniec -->
