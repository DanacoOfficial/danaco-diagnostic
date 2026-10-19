# Akcje
Akcje to zamknięta lista napraw i zmian, które strona i polecenia podpisane między serwerami mogą wykonać; każda przechodzi przygotowanie
(opis skutków) i wykonanie (hasło). Wykaz wszystkich akcji jest generowany z `app/testy/kontraktowe/kontrakt/akcje.json`.

## Wykaz akcji
<!-- generowane: akcje -->

*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/akcje.json` poleceniem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*

Lista jest zamknięta: strona i polecenia podpisane między serwerami znają tylko te 85 akcji (4 odczyty bez klucza akcji, 7 wykonywanych jedna naraz, 6 tylko na serwerze strony, 3 z sekretem, który nie trafia do dziennika). Akcje „tylko na serwerze strony” sprawdzają hasło właściciela na serwerze, który obsłużył stronę, więc nie przechodzą kanałem podpisanym do innych serwerów.

### Zarządzanie serwerem (`zarzadzanie`)

| Akcja | Cechy | Opis |
|---|---|---|
| `dodaj-klucz-ssh` | — | Dopisuje wklejony klucz publiczny SSH do pliku kluczy konta. |
| `dodaj-konto-do-grupy` | — | Dodaje konto do grupy systemowej. |
| `dodaj-regule-zapory` | — | Dodaje regułę zapory UFW. |
| `odblokuj-konto` | — | Odblokowuje zablokowane konto. |
| `porzadek-procesow` | odczyt | Odczyt: grupy procesów z powiązaniem z sesjami; także dla innego serwera. |
| `przeladuj-caddy` | jedna naraz | Przeładowuje konfigurację Caddy po sprawdzeniu jej poprawności. |
| `przywroc-dostep` | jedna naraz | Przywraca całość dostępu do wzorca: klucze, ustawienia sshd i tunel. |
| `przywroc-klucze-ssh` | — | Przywraca klucze SSH kont do zapamiętanego wzorca dostępu. |
| `restart-serwera` | jedna naraz | Ponownie uruchamia cały serwer. |
| `restart-uslugi` | — | Ponownie uruchamia usługę systemd. |
| `restartuj-kontener` | — | Ponownie uruchamia kontener Dockera. |
| `sprawdz-dostep` | odczyt | Odczyt: porównuje klucze SSH, ustawienia sshd i tunel z zapamiętanym wzorcem dostępu. |
| `uruchom-kontener` | — | Uruchamia zatrzymany kontener. |
| `uruchom-maszyne` | — | Uruchamia maszynę wirtualną w wolnym gnieździe strefy. |
| `uruchom-usluge` | — | Uruchamia zatrzymaną usługę systemd albo usługę w awarii. |
| `uruchom-zadanie-teraz` | — | Uruchamia zadanie zaplanowane od razu, poza harmonogramem. |
| `ustaw-haslo-konta` | z sekretem | Ustawia hasło konta (hasło nie trafia do dziennika). |
| `usun-katalog` | — | Przenosi do kosza zmierzony katalog razem z zawartością (obszar Dyski). |
| `usun-kontener` | — | Usuwa kontener (działający najpierw zatrzymuje); bez woluminów i bez wymuszenia. |
| `usun-konto` | — | Usuwa konto systemowe. |
| `usun-konto-z-grupy` | — | Usuwa konto z grupy systemowej. |
| `usun-obcy-klucz` | — | Usuwa z pliku kluczy konta klucz spoza zapamiętanego wzorca dostępu. |
| `usun-regule-zapory` | — | Usuwa regułę zapory UFW. |
| `usun-sesje-claude` | — | Przenosi do kosza zapisaną sesję Claude Code. |
| `utworz-konto` | — | Tworzy konto systemowe. |
| `wlacz-usluge-przy-starcie` | — | Włącza uruchamianie usługi przy starcie serwera (nie uruchamia jej od razu). |
| `wlacz-zadanie` | — | Włącza harmonogram zadania zaplanowanego (timer systemd); zadanie zacznie się uruchamiać samo. |
| `wstrzymaj-kontener` | — | Wstrzymuje procesy kontenera bez zatrzymywania go. |
| `wylacz-usluge-przy-starcie` | — | Wyłącza uruchamianie usługi przy starcie serwera (nie zatrzymuje jej). |
| `wylacz-zadanie` | — | Wyłącza harmonogram zadania zaplanowanego (timer systemd); zadanie przestanie się uruchamiać samo. |
| `wznow-kontener` | — | Wznawia wstrzymany kontener. |
| `zablokuj-adres-w-zaporze` | — | Blokuje adres w zaporze UFW. |
| `zablokuj-konto` | — | Blokuje logowanie na koncie. |
| `zakoncz-pozostalosci` | jedna naraz | Kończy grupy procesów pozostawionych po sesjach (pozostałości), tylko te, które wolno zakończyć. |
| `zakoncz-proces` | — | Kończy jeden proces z listy: prośba o zamknięcie, po 10 sekundach zakończenie siłą; trafia dokładnie w ten proces. |
| `zakoncz-sesje-claude` | — | Kończy proces działającej sesji Claude Code. |
| `zapamietaj-wzorzec-dostepu` | — | Zapamiętuje obecny dostęp jako wzorzec do późniejszego porównania i przywracania. |
| `zatrzymaj-kontener` | — | Zatrzymuje działający kontener. |
| `zatrzymaj-maszyne` | — | Zatrzymuje maszynę wirtualną uruchomioną z tej strony. |
| `zatrzymaj-usluge` | — | Zatrzymuje działającą usługę systemd; okno pokazuje, co zatrzyma się razem z nią. |
| `zdejmij-blokade-fail2ban` | — | Zdejmuje blokadę adresu nałożoną przez regułę Fail2ban. |
| `zwolnij-pamiec-podreczna` | jedna naraz | Zwalnia pamięć podręczną plików systemu i pokazuje pamięć przed i po. |

### Serwery i połączenia (`serwery`)

| Akcja | Cechy | Opis |
|---|---|---|
| `napraw-polaczenia` | jedna naraz | Wykonuje naprawę z listy dla zepsutego połączenia i testuje je ponownie. |
| `testuj-polaczenia` | odczyt | Odczyt: sprawdza połączenia serwera (SSH, sieć prywatna, tunel, nazwy, GitHub, Caddy). |
| `uruchom-ponownie-tunel` | jedna naraz | Ponownie uruchamia tunel sieci prywatnej. |

### Pliki i kosz (`pliki`)

| Akcja | Cechy | Opis |
|---|---|---|
| `odswiez-stan-kosza` | odczyt | Odczyt: odświeża pomiar kosza serwera. |

### Aktualizacje systemu (`aktualizacje`)

| Akcja | Cechy | Opis |
|---|---|---|
| `aktualizuj-bezpieczenstwa` | — | Instaluje poprawki bezpieczeństwa. |
| `aktualizuj-wszystkie` | — | Instaluje wszystkie dostępne aktualizacje. |
| `sprawdz-aktualizacje` | — | Sprawdza listę dostępnych aktualizacji systemu (apt). |
| `wstrzymaj-pakiet` | — | Wstrzymuje aktualizację jednego pakietu. |
| `zdejmij-wstrzymanie-pakietu` | — | Zdejmuje wstrzymanie aktualizacji pakietu. |

### Alarmy (`alarmy`)

| Akcja | Cechy | Opis |
|---|---|---|
| `wycisz-alarm` | — | Wycisza alarm na czas: nie wysyła e-maila ani powiadomienia na telefon, ale zostaje na liście z dopiskiem. |
| `zdejmij-wyciszenie-alarmu` | — | Zdejmuje wyciszenie alarmu. |

### Danaco Config (`konfiguracja_code_cli`)

| Akcja | Cechy | Opis |
|---|---|---|
| `cofnij-zmiane-konfiguracji` | — | Cofa zatwierdzoną zmianę konfiguracji jako nowe zatwierdzenie. |
| `opublikuj-konfiguracje` | — | Wysyła zatwierdzone zmiany konfiguracji do GitHuba (tylko serwer naprawczy). |
| `przypnij-wersje-code-cli` | — | Ręcznie przypina wersję Code CLI przetestowaną w staging, gdy automat tego nie zrobił. |
| `rule-resume` | — | Wznawia regułę hooków wyłączoną samoczynnie. |
| `rules-kill-switch` | — | Wyłącznik awaryjny reguł hooków: program reguł zwraca pusty wynik, a stałe zabezpieczenia hooków działają dalej. |
| `synchronizuj-konfiguracje` | — | Synchronizuje danaco-config między serwerem, GitHubem i pozostałymi serwerami oraz składa miejsca Code CLI. |
| `wdroz-konfiguracje-miejsca` | — | Wdraża opublikowaną zmianę konfiguracji miejsca na innym serwerze Danaco. |
| `wdroz-polityke-serwera` | — | Wdraża politykę serwera (pliki polityki Code CLI) po zapisie w repozytorium. |
| `wroc-wersje-code-cli` | — | Przywraca poprzednią wersję Code CLI na produkcji. |
| `zapisz-konfiguracje-miejsca` | — | Zapisuje zmianę konfiguracji miejsca Code CLI w repozytorium danaco-config (tylko serwer naprawczy). |
| `zapisz-zasob-konfiguracji` | — | Zapisuje zasób konfiguracji spoza katalogu miejsca (instrukcję, blok, MCP, politykę). |
| `zastosuj-zmienne-danaco` | — | Stosuje na serwerze zmienne Danaco z repozytorium konfiguracji. |

### Konta modelu (`konta_modelu`)

| Akcja | Cechy | Opis |
|---|---|---|
| `model-account-check` | — | Sprawdza konta modelu na żądanie (pomiar użycia). |
| `model-account-oauth-finish` | tylko na serwerze strony, z sekretem | Kończy logowanie do subskrypcji kodem i zapisuje nowy klucz dostępu (tylko na serwerze strony). |
| `model-account-oauth-start` | tylko na serwerze strony | Rozpoczyna logowanie do subskrypcji, które wystawia nowy klucz dostępu (tylko na serwerze strony). |
| `model-account-reveal` | tylko na serwerze strony | Odsłania klucz dostępu konta modelu (po haśle, tylko na serwerze strony). |
| `model-account-token-set` | tylko na serwerze strony, z sekretem | Zapisuje nowy klucz dostępu konta modelu (po haśle, tylko na serwerze strony). |

### Centrum zleceń (`zlecenia`)

| Akcja | Cechy | Opis |
|---|---|---|
| `message-agent` | — | Wysyła wiadomość do agenta zlecenia. |
| `pause-order` | — | Wstrzymuje zlecenie (polecenie programu zespołu agentów). |
| `resume-order` | — | Wznawia wstrzymane zlecenie. |
| `run-order` | — | Dodaje zlecenie do kolejki programu zespołu agentów (start zlecenia). |
| `stop-all-agents` | — | Zatrzymuje wszystkich agentów naraz. |
| `stop-order` | — | Zatrzymuje zlecenie. |
| `takeover-order` | — | Przejmuje zlecenie z rąk agenta. |

### Wydania (`wydania`)

| Akcja | Cechy | Opis |
|---|---|---|
| `push-main` | — | Wysyła gałąź main do GitHuba po wydaniu i potwierdzeniu. |
| `release-prepare` | — | Przygotowuje wersję (walidator, testy, staging) bez instalacji; tylko na serwerze z projektem. |
| `release-rollback` | — | Cofa produkcję do poprzedniej wersji. |
| `release-run` | — | Instaluje przygotowaną wersję na produkcji i kontroluje ją (jak `install-version`). |

### Dostępy (`dostepy`)

| Akcja | Cechy | Opis |
|---|---|---|
| `dostepy-klucze` | — | Odczyt: klucze SSH modelu na serwerze źródłowym. |
| `wdroz-dostepy` | — | Wdraża skutki modelu dostępów na serwerze. |
| `zapisz-dostepy` | tylko na serwerze strony | Zapisuje model dostępów ze skutkami w danaco-config (po haśle, tylko na serwerze strony). |
| `zastosuj-dostepy` | tylko na serwerze strony | Stosuje zapisany model dostępów na serwerze (po haśle, tylko na serwerze strony). |

<!-- koniec -->

## Przepływ wykonania akcji

Dwa kroki: `przygotuj` (walidacja i opis z żywych danych, jednorazowy klucz akcji (pole `token`) ważny 120 s i związany z serwerem, akcją, celem i adresem; najwyżej
20 aktywnych) → `wykonaj` (klucz zużywa się przy pierwszej próbie niezależnie od wyniku; sprawdzenie hasła, ponowna
walidacja celu) → wpis w dzienniku (`akcja=… serwer=… cel=… zrodlo=… wynik=… zdarzenie=…`; błędne hasło `LOG_WARNING`,
wykonanie `LOG_NOTICE`). Zdarzenia: `przygotuj`, `wykonanie` i `polecenie-podpisane` (polecenie między serwerami). Odmowy
zapisuje się także wtedy, gdy żądanie odpada przed walidacją celu (`wynik=odmowa:<kod>`; pola akcji i celu tylko wtedy, gdy
żądanie je zawierało). Przy zablokowanym haśle `wykonaj` z hasłem zwraca 423 `haslo-zablokowane`; zalogowana strona naprawia dalej.

## Reguły i wykonanie najważniejszych akcji
| Akcja | Cel | Reguły | Wykonanie |
|---|---|---|---|
| `zakoncz-proces` | `{"pid", "start"}` | proces istnieje, `start` się zgadza; nie jest wątkiem jądra ani zombie (akcja na rodzicu); żadna lista chronionych nie odmawia, a proces krytyczny (PID 1, usługa diagnostyki, nasłuch SSH, główny proces usługi krytycznej, aktywna sesja Claude Code; definicja aktywności wyżej, w „Naprawy”) dostaje w odpowiedzi przygotowania pole `krytyczne` i pierwsze ostrzeżenie „Obiekt krytyczny dla serwera…”, bez drugiego potwierdzenia | `SIGTERM`, po 10 s `SIGKILL`, przez `pidfd` (numer i czas startu muszą się zgadzać, więc sygnał nie trafi w inny program); proces usługi diagnostyki dostaje sygnał po 2 s, żeby odpowiedź zdążyła wrócić |
| `restart-uslugi` | `{"jednostka"}` | `*.service`, załadowana, nie szablon bez instancji; usługa krytyczna: ostrzeżenie z opisem skutku i wysokie ryzyko, bez wpisywania słów; przed Caddy sprawdzenie pliku ustawień (`caddy validate`) jako ostrzeżenie | `systemctl restart --no-block`, do 30 s czekania na nowe wywołanie i stan `active`; usługa diagnostyki i Caddy przez `systemd-run` za 2 s (restart zerwałby odpowiedź strony) |
| `zatrzymaj-usluge` | `{"jednostka"}` | `*.service`, załadowana, działająca; usługa krytyczna: ostrzeżenie z opisem skutku, bez odmowy | `systemctl stop`; okno pokazuje usługi zatrzymywane razem z nią (`RequiredBy`, `BoundBy`, `ConsistsOf`), usługi z niej korzystające (`list-dependencies --reverse`) i witryny Caddy kierujące ruch na jej port (z `ss` i `/etc/caddy`) |
| `uruchom-usluge` | `{"jednostka"}` | `*.service`, załadowana (także zamaskowana → odmowa z powodem), zatrzymana albo w awarii; usługi groźne przy uruchomieniu (np. powłoka roota, tryby ratunkowe, wyłączenie lub restart serwera) mają ostrzeżenie w oknie, bez odmowy | `systemctl start --no-block`, do 30 s czekania na `active` (usługa jednorazowa: `inactive` z wynikiem `success`); przy błędzie 12 ostatnich wierszy dziennika (`journalctl`, zamaskowane hasła) |
| `wlacz-usluge-przy-starcie` | `{"jednostka"}` | plik jednostki w stanie `disabled`; `static`, `indirect`, `generated`, `transient`, `alias`, `linked`, zamaskowane → odmowa z powodem technicznym | `systemctl enable` (nie uruchamia usługi); sprawdzenie stanu pliku po zmianie |
| `wylacz-usluge-przy-starcie` | `{"jednostka"}` | plik jednostki w stanie `enabled` albo `enabled-runtime`; usługa krytyczna: ostrzeżenie z opisem skutku | `systemctl disable` (`--runtime` dla `enabled-runtime`; nie zatrzymuje usługi); sprawdzenie stanu pliku po zmianie |
| `zakoncz-pozostalosci` | `{"grupa"}` albo `{"wszystkie": true}` | jak w „Opis usług i porządek procesów”: tylko grupy-pozostałości i procesy, które wolno zakończyć; jedna naraz | `SIGTERM` wszystkim naraz, po 10 s `SIGKILL`, przez `pidfd`, tylko część wspólna z podglądem |
| `porzadek-procesow` | `{}` | tylko odczyt, bez klucza akcji; polecenie podpisane do innego serwera Danaco | grupy procesów z powiązaniem z sesjami (jak `POST /api/procesy/porzadek`) |
| `zwolnij-pamiec-podreczna` | `{}` | jedna naraz | `sync`, `3` do `/proc/sys/vm/drop_caches`; wynik: pamięć przed i po |
| `zatrzymaj-maszyne` | `{"strefa", "gniazdo"}` | tylko serwer z maszynami; strefa i gniazdo istnieją; gniazdo ma sesję (broker kończy tylko sesje — maszynę działającą bez sesji wyłącza restart usługi `danaco-srodowiska`) | broker stref: koniec sesji z wymuszeniem; odpowiedź bez zakończonej sesji jest błędem |
| `uruchom-zadanie-teraz` | `{"jednostka"}` (nazwa `*.timer`) | jednostka `*.timer` istnieje, ma załadowaną usługę, usługa nie trwa teraz; zadanie groźne (`danaco-diagnostic-restart*`, `*reboot*`, `*poweroff*`, `*shutdown*`: uruchomi ponownie albo wyłączy serwer) dostaje ostrzeżenie z opisem skutku i ryzyko wysokie, bez odmowy | `systemctl start --no-block <usługa>` (albo `restart` dla `active (exited)`), do 6 s czekania na wynik; błąd krótkiego zadania wraca jako odmowa z przyczyną |
| `wlacz-zadanie`, `wylacz-zadanie` | `{"jednostka"}` | jednostka `*.timer` ma plik w stanie `enabled`/`disabled` (nie tymczasowy, nie wbudowany); wyłączenie zadania krytycznego: ostrzeżenie z opisem skutku, bez odmowy; nie wykonuje, gdy stan już jest taki | `systemd-run … systemctl enable\|disable --now <jednostka>` poza sandboxem usługi (zapis w `/etc/systemd`), potem sprawdzenie stanu |
| `utworz-konto` | `{"konto", "powloka"}` | nazwa wolna (konto, grupa i katalog domowy), bez prefiksów `danaco-` i `nexus-`, powłoka z `/etc/shells` | `useradd --create-home --home-dir <katalog domów>/<konto> --user-group --shell` poza sandboxem, sprawdzenie w `/etc/passwd`; odmowa, gdy w katalogu domów (`HOME` z `/etc/default/useradd`, domyślnie `/home`) jest już wpis o tej nazwie |
| `zablokuj-konto`, `odblokuj-konto` | `{"konto"}` | konto istnieje; konto krytyczne (root, danaco-official, danaco-agent, każde konto z UID 0, konta usług, konto łączące serwery) ma w oknie ostrzeżenie z opisem skutku, bez odmowy; stan jeszcze się nie zgadza | `chage --expiredate 0` albo `-1` poza sandboxem, sprawdzenie daty wygaśnięcia w `/etc/shadow` |
| `dodaj-konto-do-grupy`, `usun-konto-z-grupy` | `{"konto", "grupa"}` | konto istnieje (krytyczne: ostrzeżenie w oknie), grupa istnieje (grupy z wpisem w sudoers, np. `sudo`, `admin`, `wheel`, i konto krytyczne: ostrzeżenie o skutku, bez odmowy); dodanie: konto nie jest jeszcze członkiem i to nie jego grupa główna; usunięcie: konto jest członkiem dodatkowym; pozostałe grupy wrażliwe: wysokie ryzyko | `gpasswd --add` albo `--delete` poza sandboxem, sprawdzenie w `/etc/group` |
| `dodaj-regule-zapory` | `{"port", "protokol", "zrodlo", "interfejs", "komentarz"}` | zapora włączona; port 1–65535 albo zakres (z protokołem); źródło puste albo adres IP lub sieć; komentarz do 80 znaków bez apostrofu i znaków sterujących; interfejs nie zaczyna się od myślnika; źródło `0.0.0.0/0` albo `::/0` to „cały internet” (ryzyko wysokie) | `ufw allow in [on interfejs] from źródło to any port port [proto protokół] [comment …]` poza sandboxem; „taka reguła już istnieje” to odmowa |
| `usun-regule-zapory` | `{"numery", "regula"}` | numery i opis reguły zgadzają się z bieżącą listą (zmiana listy: „stan się zmienił”); reguła krytyczna (zakres albo lista portów z portem SSH z `sshd -T` lub diagnostyki, reguła bez portu, reguła na łączu `wg*`, łączu sieci prywatnej i WireGuard z ustawień) ma w oknie ostrzeżenie o skutku, bez odmowy | `ufw --force delete` dla każdego numeru od najwyższego, sprawdzenie, że reguły nie ma na liście |
| `usun-kontener` | `{"kontener"}` | jak niżej; kontener zatrzymany (`exited`, `created`, `dead`) albo działający, restartujący się lub wstrzymany (najpierw wznowienie wstrzymanego i `stop?t=10`), także krytyczny (ostrzeżenie z opisem skutku) | Docker przez gniazdo: `DELETE /containers/<identyfikator z inspekcji>?v=0&force=0&link=0` (bez woluminów i bez wymuszenia), potem sprawdzenie, że `GET /containers/<identyfikator>/json` daje 404 |
| `wstrzymaj-kontener`, `wznow-kontener` | `{"kontener"}` | jak niżej; wstrzymanie: kontener działa i nie jest wstrzymany; wznowienie: kontener jest wstrzymany; kontener krytyczny ma ostrzeżenie z opisem skutku | Docker przez gniazdo: `POST /containers/<identyfikator>/pause` albo `/unpause` (204; 304 oznacza, że stan już taki był), do 20 s czekania na stan |
| `uruchom-maszyne` | `{"strefa"}` | tylko serwer z maszynami; strefa istnieje, ma wolne gniazdo i nie działa w niej maszyna uruchomiona z tej strony; jeden start naraz na strefę | broker stref: `start` (tryb `praca`, czekanie na gniazdo do 2 s) w wątku w tle; odpowiedź od razu, wynik w dzienniku akcji (`wykonanie` z błędem albo `maszyna-gotowa`) |
| `uruchom-kontener`, `zatrzymaj-kontener`, `restartuj-kontener` | `{"kontener"}` | nazwa `[A-Za-z0-9][A-Za-z0-9_.-]{0,127}`; kontener istnieje; uruchomienie: nie działa; zatrzymanie i restart: działa; kontener krytyczny (bazy danych, poczta, serwer HTTPS) ma ostrzeżenie z opisem skutku, wysokie ryzyko i restart bez wpisywania nazwy; ryzyko wysokie także, gdy działają inne kontenery tego samego projektu Compose; kontener z etykietą Compose dostaje ostrzeżenie o projekcie | Docker przez gniazdo: `POST /containers/<nazwa>/start`, `stop?t=10`, `restart?t=10`, do 20 s czekania na stan (przy restarcie na nowy czas startu) |
| `przeladuj-caddy` | `{}` | usługa `danaco-caddy.service` albo `caddy.service` działa i ma plik ustawień w poleceniu; `caddy validate --config` na koncie usługi Caddy (nie roota) kończy się powodzeniem, przed opisem i jeszcze raz przed wykonaniem | `systemctl reload`, sprawdzenie, że usługa nadal jest aktywna |
| `restart-serwera` | `{}` | brak zaplanowanego ponownego uruchomienia serwera; nie trwa instalacja aktualizacji ani inny program nie trzyma blokady apt | `systemd-run --unit=danaco-diagnostic-restart --on-active=15 systemctl reboot` |
| `sprawdz-aktualizacje` | `{}` | nie trwa instalacja, apt nie jest zajęty | zadanie `danaco-diagnostic-aktualizacja`: `apt-get -q update` |
| `aktualizuj-bezpieczenstwa` | `{}` | jak wyżej; są poprawki bezpieczeństwa do zainstalowania | to samo zadanie: `unattended-upgrade -v` |
| `aktualizuj-wszystkie` | `{}` | jak wyżej; są aktualizacje do zainstalowania | to samo zadanie: `apt-get -y -q --with-new-pkgs -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade` |
| `zapisz-konfiguracje-miejsca` | `{"miejsce", "propozycja"}` | tylko serwer naprawczy; propozycja z podglądu (30 min, jednorazowa), znacznik wersji miejsca bez zmian od podglądu, repozytorium na gałęzi `publikacja.galaz`, bez trwającej operacji git i bez ręcznych zmian w katalogu miejsca, jeden zapis naraz (blokada) | ponowne złożenie kandydata, zapis `profile.json` i `tresc/*.md`, zatwierdzenie z autorem w stopce, `danaco-code-cli render <miejsce>` z próbą Code CLI (bez próby: `render <miejsce> --no-trial`); nieudana próba cofa zmianę zatwierdzeniem odwracającym, poprzednia konfiguracja złożona zostaje; potem wysłanie do GitHuba (`git push`), gdy `publikacja.wlaczona` |
| `cofnij-zmiane-konfiguracji` | `{"commit"}` | tylko serwer naprawczy; zwykłe zatwierdzenie zmieniające wyłącznie pliki jednego miejsca (`profile.json` i `tresc/*.md` w układzie dawnym, dziewięć plików JSON w nowym), jeszcze niecofnięte i nie będące cofnięciem | odwrócenie zmiany na bieżących plikach (konflikt z późniejszymi zmianami: odmowa), nowe zatwierdzenie ze stopką `Cofnieto`, złożenie z próbą jak przy zapisie; plik, który cofana zmiana utworzyła (np. pierwszy zapis `polityka.json`), jest usuwany w tym samym zatwierdzeniu (nowy układ, każdy plik poza `profile.json`; jego treść zostaje w cofanym zatwierdzeniu), a okno potwierdzenia o tym uprzedza |
| `opublikuj-konfiguracje` | `{}` | tylko serwer naprawczy; `publikacja.wlaczona` | `git push <zdalne> HEAD:<galaz>` (bez wymuszania) |
| `wdroz-konfiguracje-miejsca` | `{"miejsce"}` | dowolny serwer (inny serwer Danaco dostaje zmianę po publikacji); repozytorium na właściwej gałęzi, bez trwającej operacji git | `git pull --ff-only`, potem `danaco-code-cli render <miejsce>` z próbą; przy niepowodzeniu poprzednia konfiguracja złożona zostaje |
| `wroc-wersje-code-cli` | `{}` albo `{"etap": "produkcja"}` | stan automatu ma poprzednią wersję produkcji | `danaco-code-cli wroc produkcja`, potem obowiązkowe `sprawdz produkcja` |
| `przypnij-wersje-code-cli` | `{"wersja"}` | wersja jest tą, którą stan automatu ocenia jako przetestowaną i niewdrożoną (`przetestowana-mozna-wdrozyc`) | `danaco-code-cli przypnij produkcja <wersja>`, potem `sprawdz produkcja` (ręczne przypięcie, gdy automat tego nie zrobił) |

## Hasło, logowanie i profil

### Hasło

Funkcje `wczytaj()` i `zgodne(haslo, zapis)` modułu `haslo.py` ładowanego przy każdym sprawdzeniu (zmiany działają bez ponownego uruchomienia usługi;
plik nie jest zmieniany). Limit (decyzja D-109): 5 błędnych haseł z rzędu, z dowolnych adresów (sprawdzenia idą po
kolei, po błędzie 2 s zwłoki), blokuje logowanie hasłem i `wykonaj` z hasłem — 423 `haslo-zablokowane` — aż hasło się zmieni
(stroną, linkiem z e-maila albo `/haslo-ustaw`; zmianę wykrywa odcisk zapisu hasła). Poprawne hasło zeruje licznik. Kolejki logowań wstępnych i resetów hasła są osobne (po 10, najstarsze wypierane), e-mail o resecie idzie najwyżej raz na 10 minut na jeden adres, a poczta, pochodzenie i odstęp są sprawdzane przed zużyciem limitu resetu (decyzja D-17). Licznik,
blokada i skrót biletu są w `<sekrety>/blokada-hasla.json` (0600), więc ponowne uruchomienie usługi ich nie zeruje. Przy blokadzie
właściciel dostaje e-mail z adresami prób i linkiem `<adres_publiczny>/?reset=<bilet>` (jednorazowy, 24 h). Hasła nie widać
w dzienniku, plikach ani poleceniach do innego serwera Danaco.

### Logowanie

Dwa kroki. `POST /api/sesja/zaloguj {"haslo"}` (limity prób jak wyżej) zwraca `{"krok": "drugi",
"logowanie", "klucz_dostepu", "kod_email", "email"}` — klucz logowania wstępnego (5 min, związany z adresem), opcje
WebAuthn (tylko gdy żądanie przyszło z `adres_publiczny` i profil ma urządzenia), czy działa kod e-mailem i
zamaskowany adres. Drugi krok: `POST /api/sesja/klucz {"logowanie", "odpowiedz"}` (WebAuthn: ES256/RS256, atestacja
`none`, wymagana weryfikacja użytkownika, kontrola pochodzenia, rpId i licznika) albo `POST /api/sesja/kod/wyslij
{"logowanie"}` (6 cyfr, ważny 10 min, najwyżej 5 wysyłek co 30 s) i `POST /api/sesja/kod {"logowanie", "kod"}` (5 prób,
po błędzie 2 s zwłoki). Wynik: `{"sesja", "bezczynnosc_s": 3600}` — klucz w pamięci
usługi, związany z adresem, najwyżej 10 aktywnych (jedenasta wypiera najstarszą; bezwzględnego limitu czasu życia nie ma, [bezpieczeństwo](bezpieczenstwo.md#zasady)). Strona wysyła go w nagłówku `Authorization: Bearer …` i trzyma
w `sessionStorage` karty. Bez ważnej sesji `GET /api/stan`, `GET /api/akcje/dziennik`, `przygotuj` i `wykonaj`
zwracają 401 `sesja-wygasla`; wyjątek: narzędzia lokalne (127.0.0.1 bez nagłówka `Origin`, nie przez Caddy) czytają stan i
dziennik napraw bez sesji, a w `wykonaj` podają hasło właściciela. Profil, serwery, pliki, kosz, asystent i terminal zawsze wymagają sesji. Ważność przedłużają `przygotuj`, `wykonaj`, `POST /api/sesja/aktywnosc` (strona wysyła go
najwyżej co minutę po kliknięciu albo klawiszu) i każda inna czynność strony z sesją (pliki, kosz, terminal, poczta, profil, asystent; w [wykazie tras](kontrakt-api.md#wykaz-tras) „przedłuża sesję”); `POST /api/sesja/wyloguj` kończy sesję. Urządzenia: zalogowana
strona pod adresem publicznym — `POST /api/profil/urzadzenie/opcje`, potem `POST /api/profil/urzadzenie
{"odpowiedz", "nazwa"}`. Logowanie kodem i dodanie urządzenia wysyłają właścicielowi powiadomienie e-mailem. Zdarzenia dziennika: `logowanie`, `kod-email`, `urzadzenie`, `wylogowanie`; kluczy,
kodów i haseł nie widać w dzienniku. Odrzucone potwierdzenie tożsamości (`odmowa:klucz-niepoprawny`) zapisuje flagi uwierzytelniacza
(`0x01` to sama obecność, `0x05` obecność i weryfikacja) oraz jego rodzaj (`platform`, `cross-platform` albo `nieznany`).

### Profil i poczta

Profil właściciela (`profil`, domyślnie `<sekrety>/wlasciciel.json`, root
0600): adres e-mail (na start z `email_wlasciciela`) i urządzenia z kluczami publicznymi. Widok strony `#/profil`
(zalogowany): `GET /api/profil` (adres, urządzenia bez kluczy, zalogowane sesje — identyfikator to skrót klucza),
`POST /api/profil/haslo {"obecne","nowe"}` (zapis przez moduł `haslo.py`: `zapisz` i w tle `rozeslij` do innego
serwera Danaco; obowiązuje też w sesjach Claude; pozostałe sesje strony wylogowane), `POST /api/profil/email/kod {"email"}`
i `POST /api/profil/email {"kod"}` (kod na nowy adres, powiadomienie na stary), `POST /api/profil/urzadzenie/usun
{"id"}`, `POST /api/profil/sesja/wyloguj {"id"}`. Zapomniane hasło: `POST /api/sesja/reset/kod` (kod na adres z profilu,
najwyżej 3 na godzinę; gdy profil ma urządzenia — tylko pod adresem publicznym i z opcjami WebAuthn), `POST
/api/sesja/reset {"logowanie","kod","nowe","odpowiedz"}` (kod, a przy urządzeniach także twarz/odcisk) → nowe hasło
i sesja. Link z e-maila o blokadzie: `POST /api/sesja/reset/bilet {"bilet"}` (410 `bilet-niewazny`, gdy zużyty albo
po 24 h) daje logowanie wstępne zmiany hasła bez kodu. Logowanie wstępne zmiany hasła daje sesję wyłącznie przez
`/api/sesja/reset` z nowym hasłem, nigdy samym kodem albo kluczem dostępu. Poczta (`poczta`): poczta firmowa `mail.danaco-group.pl:587`, STARTTLS, konto `noreply@danaco-group.pl`,
hasło w `plik_hasla` (root 0600); wiadomości w wersji tekstowej i HTML z logo (`wspolne/wiadomosci_email.py`). Poczty Nexusa
(danaco-nexus.pl) program nie używa. Jednostka ma `ReadWritePaths=-/etc/danaco/danaco-diagnostic -/etc/danaco/haslo -/etc/ssh/sshd_config.d` (hasło i ustawienia SSH przywracane ze wzorca; katalog sekretów pod katalogiem głównym serwera leży poza `/etc` i jest zapisywalny).

## Serwery: wejście z Caddy, dodawanie i kanał między serwerami

### Wejście z Caddy

`gniazdo_caddy` (`/run/danaco-diagnostic/caddy.sock`, 0660 root:`grupa_caddy` = caddy) — nasłuch
przez gniazdo uniksowe, do którego łączy się tylko Caddy (witryna `diagnostyka.danaco-group.pl`, `reverse_proxy
unix//run/danaco-diagnostic/caddy.sock`); inne procesy tego serwera nie podadzą fałszywego `X-Forwarded-For`.
Dawny nasłuch `port_caddy` (127.0.0.1:9182) jest wycofany: ustawienia przyjmują już tylko `null`. Adres klienta z `X-Forwarded-For` (Caddy podmienia go na adres połączenia), wymagany
`Origin` (przez Caddy bez `null`), bez wyjątku dla narzędzi lokalnych; `/api/stan/lokalny` i `/api/wewnetrzne/akcja` zamknięte. Rekord DNS
`diagnostyka A 5.39.69.152` w strefie OVH danaco-group.pl.

### Dodawanie serwerów

(widok `#/dodaj-serwer`, przycisk „Dodaj serwer” na pulpicie; tylko serwer naprawczy):
`POST /api/serwery/dodaj {"nazwa","adres","konto"}` (`konto` to konto na nowym serwerze, domyślnie `danaco-official`) uruchamia w tle: sprawdzenie SSH kontem z ustawienia `konto_dodawania_serwerow`
(bez niego dodawanie i usuwanie serwerów ze strony jest wyłączone, kod `dodawanie-wylaczone`; `StrictHostKeyChecking=accept-new`, sudo bez hasła, systemd, Python 3.10+), instalację
`danaco-diagnostic-zainstaluj --tylko-zdalnie --zdalnie <nazwa>=<konto>@<adres>` (ustawienia startowe
`ustawienia-nowy-serwer.json`, interfejs publiczny z trasy domyślnej), pierwszy odczyt stanu przez SSH i dopisanie sąsiada
do żywego `ustawienia.json` oraz do działającej usługi (bez ponownego uruchomienia). Postęp: `GET /api/serwery/dodawanie`
(`etap`: `dostep`, `instalacja`, `polaczenie`, `gotowe`; `wynik`: `trwa`, `ok`, `blad`; przy braku dostępu SSH
`klucz_publiczny` konta SSH tego serwera do dopisania w `authorized_keys` konta na nowym serwerze). `POST /api/serwery/usun {"nazwa", "tylko_lista"}` odinstalowuje
program z serwera przez SSH (`danaco-diagnostic-zainstaluj --odinstaluj --z-katalogiem`: usługa, pliki systemowe, klucz,
katalog programu do kosza) i zdejmuje sąsiada z listy; z `tylko_lista: true` tylko zdejmuje z listy (gdy serwer nie
odpowiada). Serwera naprawczego nie można usunąć. Oba zdarzenia trafiają do dziennika
akcji (`dodanie-serwera`, `usuniecie-serwera`).

### Akcje na innym serwerze

Hasło sprawdza tylko serwer naprawczy, a naprawy własnego serwera wykonuje on lokalnie. Po sprawdzeniu wysyła polecenie `{"akcja", "cel", "tryb": "przygotuj"|"wykonaj",
"zlecil", "czas", "nonce"}` (JSON z posortowanymi kluczami) z nagłówkiem `X-Danaco-Diagnostic-Podpis: HMAC-SHA256(klucz, treść)` — HTTP przez
tunel danaco-vrack, a gdy nie działa, zapasową drogą SSH (opis niżej) jako `sudo danaco-diagnostic wykonaj-podpisane`. Odbiorca sprawdza podpis, okno ±30 s, jednorazowość
`nonce` (plik z blokadą) i nadawcę (tylko serwer naprawczy), po czym waliduje cel na własnych danych. Serwer naprawczy nie przyjmuje poleceń od innych.

### Zapasowa droga SSH

Gdy HTTP przez tunel danaco-vrack nie przechodzi, usługa czyta stan sąsiada i wysyła polecenia przez SSH. Tożsamość konta
z `ssh_konto` nadaje `setpriv --reuid … --regid … --init-groups` (nie `runuser`, który co próbę otwierałby sesję PAM i zaśmiecał dziennik
wpisami `pam_unix(runuser) session opened/closed`). Wszystkie wywołania idą przez jedno trwałe połączenie: proces `ssh -N` z
`ControlMaster=yes` jest dzieckiem usługi, a jego gniazdo leży w `/run/danaco-diagnostic/ssh-<konto>/<serwer>` (katalog 0700, właściciel
konta SSH); pojedyncze polecenia dołączają się z `ControlMaster=no`. Jednostka wymaga więc `setpriv` (util-linux), zachowania
`CAP_SETUID`/`CAP_SETGID` (bez `NoNewPrivileges=yes`) i dostępu do katalogu domowego konta (bez `ProtectHome`), bo `ssh` czyta `~/.ssh`.

### Serwer wyłączony

Pole `wylaczony` sąsiada w ustawieniach, `POST /api/serwery/wylacz {"nazwa","wylaczony"}` (przyciski
„Oznacz jako wyłączony” i „Włącz kontrolę” na stronie serwera); wyłączony serwer nie jest odpytywany, nie daje alarmów ani
e-maili, na pulpicie ma kafelek „Wyłączony”.

Serwer, który nie jest serwerem naprawczym (dziś danaco-nexus), nie loguje i nie pokazuje stanu przeglądarce (odmowa `zrodlo-niedozwolone`). Plik `index.html` nie zawiera danych serwerów — tylko adresy
usługi.

## Pliki, kosz i kopie

### Eksplorator plików

(widoki `#/serwer/<serwer>/pliki/<ścieżka>` i `#/serwer/<serwer>/edycja/<ścieżka>`, przycisk
„Pliki” na stronie serwera; wymaga sesji, także od narzędzi lokalnych): `POST /api/pliki/lista|tekst|zapisz|katalog|nazwa|usun
{"serwer","sciezka",…}`, `POST /api/pliki/pobierz` → jednorazowy klucz pobrania (60 s, ten sam adres) → `GET /api/pliki/plik?t=…`
(strumień z `Content-Disposition`), `POST /api/pliki/wyslij?serwer=&katalog=&nazwa=&nadpisz=0|1` (surowa treść, do 4 GB).
Operacje wykonuje `danaco-diagnostic pliki <operacja> -` (parametry JSON w pierwszym wierszu standardowego wejścia, nie w argumentach) (moduł `domeny/pliki/eksplorator.py`) jako root: na serwerze naprawczym
przez `systemd-run --pipe` (poza sandboxem usługi), na pozostałych przez SSH i `sudo -n`. Edycja: pliki UTF-8 do 2 MiB,
zapis nadpisuje tylko plik niezmieniony od odczytu (`zmieniono_ns` to wersja pliku: `mtime`-`ctime`-`i-węzeł`-`rozmiar`, jako tekst), zachowuje prawa, właściciela, ACL i atrybuty rozszerzone (kolejność `fchown` przed `fchmod`, żeby nie zgubić setuid i setgid); plik z kilkoma twardymi dowiązaniami jest zapisywany w miejscu, żeby wszystkie nazwy widziały nową treść. Usuwanie przez
nakładkę rm serwera (`rm_kosz` w ustawieniach; bez niej każde usunięcie jest trwałe i wymaga „Usuń trwale”); gdzie nakładka naprawdę
przenosi do kosza, program odczytuje z samej nakładki (tablice `WYJATKI`, `ZAKRES` i wzorce `case … POMIN=1`; nakładki
nie da się odczytać — każde usunięcie wymaga potwierdzenia trwałego) — poza koszem
lista oznacza wpis `poza_koszem`, a strona od razu pokazuje ostrzeżenie o trwałym usunięciu i przycisk „Usuń trwale” (`trwale: true`); bez `trwale` usunięcie
poza koszem daje pytanie `bez-kosza`, które nie trafia do dziennika akcji jako odmowa; `/`, `/etc`, `/usr`, `/danaco` i inne
katalogi główne, katalogi w katalogu głównym serwera (`/danaco-nexus/danaco-services`, `/danaco-server/danaco-trash`…) i
katalogi usług (`/danaco-nexus/danaco-services/<usługa>`, w tym katalog tej usługi) są krytyczne dla serwera: usunięcie i zmiana nazwy
nie są blokowane, a okno pokazuje ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku (pole `krytyczny` wpisu i planu).
Rozpoznanie krytyczności działa po obiekcie, nie po tekście ścieżki: porównywana jest tożsamość (urządzenie i i-węzeł) wpisu i jego przodków, więc ten sam
katalog pod aliasem (`/danaco` obok `/danaco-nexus`, dowiązanie symboliczne, montowanie wiązane) jest krytyczny tak samo, a kosz jest tylko do odczytu
pod każdą ścieżką. Sprawdzenie i operacja idą przez ten sam otwarty katalog nadrzędny (`O_PATH|O_NOFOLLOW`, `/proc/<pid>/fd/…`), więc podmiana
składnika ścieżki w trakcie niczego nie przekieruje. Nie obejmuje to aliasów podkatalogów `/usr` ani kosza utworzonych osobnym montowaniem wiązanym
w głębi drzewa (na danaco-nexus i danaco-server takich montowań nie ma).

### Edytor plików

(widok `#/serwer/<serwer>/edycja/<ścieżka>`): w liście eksploratora każdy plik tekstowy ma przycisk „Edytuj” (w koszu „Podgląd”),
a zaznaczony pojedynczy plik ma go także na pasku zaznaczonych; „Nowy plik” pyta o nazwę i prowadzi od razu do edytora („Utwórz i edytuj”).
Kliknięcie nazwy pliku też go otwiera. Pliki binarne, obrazy i pliki powyżej 2 MiB nie mają „Edytuj” (strona proponuje pobranie).
Edytor to CodeMirror 6 (MIT), zbudowany lokalnie do `app/szablon/edytor/edytor.js` (źródło, przypięte wersje i licencje obok; budowa
`app/szablon/edytor/zrodlo/zbuduj.sh` w `$TMPDIR`) i podawany przez usługę pod `GET /edytor.js` (jawny, `ETag`, `Cache-Control: no-cache`).
Strona ładuje go dopiero przy otwarciu pliku i wstawia jako skrypt; polityka treści zawiera jego skrót SHA-256, liczony przy generowaniu
strony (`interfejs/strona.py`), więc `script-src` nadal przepuszcza wyłącznie dwa znane skróty, bez zewnętrznych CDN. Edytor działa w cieniu DOM
(style trafiają do arkuszy konstruowanych, bo `style-src` ze skrótem nie przepuszcza elementów `style`). Gdy pakiet się nie wczyta,
strona pokazuje komunikat i prosty edytor tekstu (dawne pole `textarea`) z tym samym zapisem, konfliktem i ostrzeżeniem.
Możliwości: kolorowanie składni (Python, JavaScript, TypeScript, JSON, YAML, TOML, INI i conf, Bash, Caddyfile, Markdown, HTML, CSS, SQL, XML, nginx,
Dockerfile, jednostki systemd; język z nazwy pliku lub pierwszego wiersza z `#!`), numery wierszy, zwijanie bloków, szukaj (Ctrl+F) i zamień
(Ctrl+H) z polskimi napisami, przejdź do wiersza (Ctrl+G), cofnij i ponów, Tab wcina, zawijanie wierszy (pamiętane w przeglądarce), Ctrl+S zapis,
pasek stanu (wiersz, kolumna, wierszy, język, UTF-8). Zapis nadpisuje tylko plik niezmieniony od odczytu (`zmieniono_ns`); przy konflikcie strona
wstrzymuje zapis, zostawia zmiany w edytorze i proponuje „Nadpisz plik moją wersją”, „Wczytaj wersję z serwera” albo „Zapisz kopię na
komputerze”. Tekst powyżej 2 MiB nie jest wysyłany, a komunikat podaje kopię na komputerze albo skrócenie treści. Przy niezapisanych
zmianach przycisk „Zamknij”, odnośniki aplikacji, „Wstecz” i zamknięcie karty pytają: „Zapisz i wyjdź”, „Odrzuć zmiany” albo „Wróć do edycji”.
Kosz otwiera plik tylko do odczytu (bez wpisywania i zapisu); sprawdzany jest pełny `realpath` celu, więc dowiązanie do pliku w koszu też jest tylko do odczytu.
Zakończenia wierszy: pliki z samymi CRLF albo samymi CR wracają z zapisu bajt w bajt (edytor kodu przez `lineSeparator`, prosty edytor przez przywrócenie
rozpoznanego separatora); plik z mieszanymi zakończeniami ma ostrzeżenie, a zapis (ujednolicony do LF) wymaga potwierdzenia.
Pliki krytyczne (`/etc/sudoers`, `/etc/sudoers.d/*`, `/etc/ssh/sshd_config` i `sshd_config.d/*`, `/etc/fstab`, `/etc/caddy/**`,
`/etc/systemd/system/*.service|timer|socket|mount|path|target`, także przez dowiązanie): odpowiedź `tekst` ma `krytyczny: true`, strona ostrzega i przy zapisie otwiera okno
potwierdzenia opisującego skutek (przycisk, bez wpisywania i bez dodatkowego parametru, decyzja D-119, tak samo jak przywracanie z kopii), a serwer przed podmianą sprawdza treść
w katalogu tymczasowym: `visudo -cf`, `sshd -t -f` (dla `.d` pełna konfiguracja z podmienionym plikiem), `findmnt --verify --tab-file` (kod 64, same ostrzeżenia, przechodzi),
`caddy validate` na kopii drzewa `/etc/caddy`, `systemd-analyze verify`. Błąd to `walidacja-nieudana` z wynikiem programu (zmiany zostają w edytorze), brak programu
to `walidator-niedostepny` i zapis jest wstrzymany. Wysłanie pliku z przeglądarki (`wyslij`) na plik krytyczny przechodzi to samo sprawdzenie: jego treść jest
najpierw buforowana w całości (do 2 MiB), a większy plik krytyczny jest odrzucany kodem `za-duzy` z radą, by zmienić go w terminalu. Odpowiedź `lista` oznacza
plik krytyczny (i dowiązanie do niego) polem `krytyczny`, więc okno „Zastąp” przy wysyłaniu pliku opisuje skutek jak przy usuwaniu. Nowe pliki w `/etc/danaco/**`
i `*.env`, `*.token`, `*.key` dostają prawa 0600. Drop-iny jednostek (`*.service.d/*.conf`) nie są jeszcze plikami krytycznymi.
Szkic: przy ukryciu karty (`visibilitychange`, `pagehide`) niezapisane zmiany trafiają do `sessionStorage` (klucz na serwer i ścieżkę), a po ponownym otwarciu
pliku strona proponuje „Przywróć szkic”; gdy plik zmienił się od zapisania szkicu, ostrzega, a zapis przywróconego szkicu zgłasza konflikt zamiast nadpisać cudze zmiany.
Wyjście z edytora przez „Wstecz” i „Odrzuć zmiany” albo „Zapisz i wyjdź” podmienia adres bieżącego wpisu historii zamiast dodawać nowy.
Licencje bibliotek pakietu: `GET /edytor-licencje.txt`; pierwszy wiersz pakietu ma na nie odnośnik.

### Kosz w eksploratorze

(obszar `#/serwer/<serwer>/kosz`, blok „Usunięte wpisy”, moduł `domeny/pliki/kosz_wpisy.py`; przycisk „Kosz” w pasku eksploratora):
lista wpisów kosza serwera z nazwą, katalogiem źródłowym, czasem usunięcia (czas Polski), rozmiarem (katalogi liczone osobno,
w ograniczonym czasie), terminem zniknięcia i filtrami (nazwa lub ścieżka, katalog źródłowy, daty), sortowaniem i zaznaczaniem
wielu wpisów. „Przywróć” przenosi wpis na miejsce źródłowe: tym samym dyskiem bez kopiowania (także między montowaniami
wiązanymi jednego dysku, jak widoki /danaco-trash i /danaco-projects na danaco-server, przez wspólne montowanie z /proc/self/mountinfo),
przy innym dysku kopią z kontrolą miejsca i porównaniem drzewa, dopiero potem usunięciem z kosza; brakujące katalogi
nadrzędne należą do właściciela wpisu (grupa i jej prawa z najbliższego istniejącego katalogu, gdy ma bit setgid, inaczej 0755),
właściciel i prawa wpisu zostają. Wiele zaznaczonych wpisów strona wysyła paczkami (do 100 wpisów i 12 kB na żądanie).
Kosz zapisuje ścieżki w „widoku” nakładki rm (na danaco-server `/danaco-users` to montowanie wiązane `/danaco-server/danaco-users`, według
tablicy `ZAKRES`); gdy takiego widoku nie ma jako działającego montowania (po restarcie, odmontowaniu `danaco-users.mount`), przywrócenie
idzie pod odpowiadającą ścieżkę na dysku, a nie pod pusty katalog `/danaco-users` na dysku systemowym, dzięki czemu konflikty z istniejącymi
wpisami są wykrywane.
Gdy na miejscu coś już jest, strona pyta: „Przywróć pod nową nazwą” (`nazwa (przywrócone RRRR-MM-DD gg-mm).rozszerzenie`),
„Zamień — obecny trafi do kosza” (tylko gdy nakładka rm naprawdę przeniesie obecny plik do kosza) albo
„Anuluj”. „Usuń z kosza na stałe” wymaga osobnego potwierdzenia przyciskiem. „Opróżnij cały kosz” otwiera okno z ostrzeżeniem (liczba wpisów, także ukrytych przez filtry,
i brak cofnięcia) oraz przyciskami „Opróżnij kosz na stałe” i „Anuluj”; słowa ani niczego innego nie trzeba przepisywać, a `POST /api/kosz/oproznij {"serwer"}` niczego takiego nie sprawdza.
API: `POST /api/kosz/lista|rozmiar|przywroc|usun {"serwer",…}` (`przywroc`: `wpisy`, `konflikt` = `zapytaj`|`nowa-nazwa`|`zamien`;
odpowiedź ma wynik osobno dla każdego wpisu: `przywrocono`, `konflikt`, `zniknal`, `blad`, `usunieto`); każda paczka to jeden wpis
dziennika akcji (`kosz-przywroc`, `kosz-usun`) z liczbami `liczba`, `udane`, `nieudane` i listą `elementy` (wpis kosza, źródło, miejsce
po przywróceniu, wynik i komunikat błędu każdego elementu; wpisy w konflikcie nazw niczego nie zmieniły i są pomijane). Wpisem jest wyłącznie element o nazwie `RRRR-MM-DDTgg-mm-ss-PID-LOS_<nazwa>`
leżący bezpośrednio w koszu (ustawienie `kosz`: `/danaco-nexus/danaco-trash`, `/danaco-server/danaco-trash`, albo `<punkt montowania>/.danaco-kosz`); ścieżki spoza kosza,
z `..` albo z dowiązaniem w drodze są odrzucane (`poza-koszem`), a kosz jest dla zwykłych operacji eksploratora tylko do odczytu
(`kosz-tylko-odczyt`; podgląd katalogów i plików z kosza działa, bez zapisu). Wpis, który zniknął w trakcie (czyszczenie o
21:45 UTC), daje komunikat `wpis-zniknal`, a niepełna kopia jest odrzucana. Termin zniknięcia to pierwsze czyszczenie po dobie
od wrzucenia (wiek ze skryptu `danaco-kosz-czysc`, godzina z `danaco-kosz-czysc.timer`). Kto usunął — nie da się ustalić,
bo nakładka nie zapisuje metadanych, więc strony tego nie pokazuje.
Szukanie w katalogu (`POST /api/pliki/szukaj`), zaznaczanie kilku plików (pobranie albo usunięcie), podgląd obrazów i PDF. Każda zmiana i pobranie trafiają do dziennika akcji (`pliki-<operacja>`). Na serwerze dodanym
przyciskiem „Dodaj serwer” nie ma pola `rm_kosz`, więc usuwanie jest tam zawsze trwałe, po osobnym potwierdzeniu. Caddy przepuszcza większą treść tylko dla `/api/pliki/wyslij` (4 GB) i `/api/pliki/zapisz` (12 MB = 12 000 000 B); limit usługi dla zapisu to 11 000 000 B, więc odmowę zawsze daje usługa z czytelnym komunikatem.

### Uprawnienia plików i katalogów

(przycisk „Uprawnienia” przy wpisie eksploratora i „Uprawnienia zaznaczonych”, okno na
stronie, moduły `domeny/pliki/uprawnienia.py`, `wspolne/acl_posix.py` i `domeny/pliki/podglady_uprawnien.py`): zmiana właściciela (konto), grupy, praw (odczyt, zapis,
wykonanie dla właściciela, grupy i pozostałych z podglądem ósemkowym, bit grupy setgid dla katalogów), wpisów ACL dla kont i grup
oraz domyślnych ACL katalogu, także dla zawartości katalogu. API (wymaga sesji): `POST /api/pliki/uprawnienia/odczyt
{"serwer","sciezki":[…]}` → `wpisy[]` (`typ`, `wlasciciel`, `grupa`, `prawa`, `oktalnie`, `setuid`, `setgid`, `sticky`, `acl`; wpis
niemożliwy do otwarcia bezpiecznie ma `odmowa`, a wpis poza zwykłym miejscem pracy ma `ostrzezenia`) oraz listy `konta` i `grupy` do wyboru; `POST …/podglad` i `POST …/ustaw` z polami `sciezka`,
`wlasciciel`, `grupa`, `prawa` (trzy cyfry ósemkowe), `setgid`, `rekurencja`, `zawartosc` (`prawa_plikow`, `prawa_katalogow`,
`setgid_katalogow`) i `acl` (lista `{"dzialanie":"ustaw"|"usun","rodzaj":"konto"|"grupa","nazwa","prawa":0–7,"domyslne"}`). Pole
pominięte oznacza „bez zmian”; wymagana jest co najmniej jedna zmiana. Wykonuje je `danaco-diagnostic pliki
uprawnienia-odczyt|uprawnienia-podglad|uprawnienia-ustaw '<JSON>'` jako root, na innym serwerze Danaco przez ten sam SSH co reszta
eksploratora (serwer docelowy musi mieć wersję programu z tą funkcją).
- Zakres: zwykłym miejscem pracy są drzewa danych: `/danaco-*/danaco-projects/*`, `/danaco-*/danaco-cloud/*`, `/danaco-*/danaco-users/<konto>/*`,
`/home/<konto>/*`, `/srv/*`, `/tmp/*` i `/var/www/*` (strony WWW mają tam własnych właścicieli, a to dane, nie system). Zmiana poza nimi
nie jest blokowana (decyzja D-119): odczyt i podgląd zwracają `ostrzezenia` ze skutkami, a strona pokazuje je w oknie przed
zatwierdzeniem. Ostrzeżenie dostają: system (`/`, `/etc`, `/usr`, `/bin`, `/sbin`, `/lib*`, `/boot`, `/proc`, `/sys`, `/dev`, `/run`,
`/var` poza `/var/www`, `/root`, `/snap`, `/opt`, `/danaco-*/danaco-services`, `-programs`, `-cache`, `-trash`, `-config`, `-mail`…), katalogi
główne drzew, katalogi krytyczne eksploratora (`sciezka_krytyczna`), katalog usługi diagnostyki (`wyjscie` z ustawień), kosze,
`.ssh` i `authorized_keys*`. W katalogu konta (`danaco-users/<konto>`, `/home/<konto>`) zwykłe są katalogi projektów (nazwa
zaczyna się od litery lub cyfry, poza `klucze`, `sekrety`, `secrets` i `CLAUDE.md`) oraz `danaco-users/sessions`; wpis z kropką na
dowolnej głębokości (`.claude`, `.config`, `.bashrc`, `.profile`, `.erlang.cookie`, `.env`, `.git`…) dostaje ostrzeżenie. W `/tmp` ostrzega
wpis z kropką na najwyższym poziomie (`.X11-unix`, `.ICE-unix`) i `systemd-private-*` na każdej głębokości, w `/var/www` katalog `acme`.
Rekurencja po drzewie danych pomija takie wpisy (liczone jako `pominiete.chronione`); gdy sam cel leży poza drzewami danych, obejmuje całą
zawartość, bo właściciel potwierdził ostrzeżenie.
- Ścieżka jest otwierana składnik po składniku bez podążania za dowiązaniami (`O_NOFOLLOW`, kontrola `st_dev`/`st_ino`): dowiązanie
w drodze albo na końcu to odmowa `uprawnienia-dowiazanie`, pliki specjalne to `uprawnienia-rodzaj`, a zwykły plik z `st_nlink > 1`
(twarde dowiązanie, np. pliki współdzielone z `danaco-programs`) to odmowa `uprawnienia-twarde-dowiazanie`. Zmiany idą na
deskryptorze (`fchown`, `fchmod`, atrybuty `system.posix_acl_access` i `system.posix_acl_default`), więc `getfacl` i `setfacl` nie są
potrzebne. Rekurencja nie wchodzi w dowiązania, pomija pliki z twardymi dowiązaniami (`pominiete.twarde_dowiazania`), wpisy na innym
systemie plików i na innym montowaniu (porównanie `mnt_id` z `/proc/self/fdinfo`, więc także montowania wiązane tego samego dysku),
`.ssh`, kosze i katalog usługi; działa do 300 000 wpisów i 15 minut, a błędy pojedynczych wpisów w środku trafiają do `bledy` (ścieżka,
kod, komunikat) bez przerywania pracy.
- Bity specjalne: setuid i sticky nie są ustawiane ze strony (zostają, jak były), setgid tylko dla katalogów. Plik, który po zmianie
ma zapis dla grupy, pozostałych albo wpis ACL z zapisem, traci setuid i setgid (wynik: `uwagi` z kodem `bity-specjalne-zdjete`);
podgląd ostrzega też, gdy plik wykonywalny trafia do roota i jest zapisywalny dla innych (`root-wykonywalny-zapisywalny`). Maska ACL
jest przeliczana tylko po zmianie praw albo wpisów; w plikach z zawartości katalogu prawo wykonania we wpisie ACL zostaje tylko tam, gdzie
plik jest wykonywalny (jak `X` w `chmod`).
- Konta i grupy do wyboru: `root`, konta od UID 1000 i konta `danaco-…` poniżej 1000 (bez `danaco-nexus`, konta sandboxu
klientów), grupy od GID 1000, grupy `danaco-…` oraz grupy poniżej 1000, do których należy konto zwykłe (na danaco-nexus wspólne grupy
pracy mają GID poniżej 1000), bez grup uprzywilejowanych i technicznych (`sudo`, `docker`, `adm`, `disk`, `kvm`, `systemd-journal`…).
Odczyt podaje też listy `konta_pozostale` i `grupy_pozostale` (pozostałe istniejące konta i grupy): można je przypisać, a podgląd ostrzega o skutku. Nazwa, której nie ma w systemie, daje `konto-nieznane`.
- Podgląd jest warunkiem każdej zmiany, także bez rekurencji: `podglad` zwraca `bylo` i `bedzie` celu, przy rekurencji `wpisy`,
`do_zmiany` i `pominiete`, oraz jednorazowy klucz podglądu `token_podgladu` (ważny 5 minut, `wazny_s`). Usługa wiąże klucz (HMAC kluczem losowanym przy
starcie) z serwerem, ścieżką, i-węzłem celu, parametrami zmiany i liczbą wpisów; `ustaw` wymaga pola `token_podgladu`, zużywa klucz przy
pierwszej próbie, a zmiana któregokolwiek parametru, serwera albo wygaśnięcie to odmowa `podglad-niewazny`. Usługa przekazuje na serwer
docelowy `oczekiwany_ino`/`oczekiwany_dev` (podmiana wpisu po podglądzie to `zmiana-w-trakcie`) i `podglad_wpisow` (zmiana, gdy drzewo
urosło o ponad 25% i 50 wpisów: `zmiana-drzewa`). Strona pokazuje „było → będzie” i przy rekurencji „Zmienisz N wpisów”; podgląd
większy od limitu jest niepełny i zmiany nie da się potwierdzić. Zamknięcie okna w trakcie pracy wymaga potwierdzenia.
- Dziennik akcji: wpis `pliki-uprawnienia-ustaw` z `zdarzenie=start` (przed wykonaniem, z identyfikatorem operacji), potem wynik osobno dla
każdego wpisu z `bylo` i `jest` (właściciel, grupa, prawa ósemkowo, ACL jako tekst `u:agent:rw-`), liczbą zmienionych plików i
katalogów, uwagami, listą błędów (ścieżka i kod) i nazwą pliku cofania; odmowy też trafiają do dziennika. Plik cofania
`uprawnienia-cofanie-RRRR-MM-DD-<id>.jsonl` (0600, w katalogu dziennika serwera docelowego, rotowany: do 300 plików i 90 dni) dostaje
polecenie, a przed każdą zmianą wpisu jego ścieżkę, i-węzeł i stan sprzed zmiany (właściciel, grupa, prawa, ACL w postaci szesnastkowej);
przerwana praca (czas, awaria) zostawia więc listę już zmienionych wpisów. Gdy pliku nie da się zapisać, nic nie jest zmieniane
(`dziennik-cofania`).

### Właściwości plików i katalogów

(przycisk „Właściwości” w wierszu eksploratora, na pasku jednego zaznaczonego wpisu i w widoku edycji
pliku; moduły `domeny/pliki/wlasciwosci.py`, `domeny/pliki/kopiowanie.py`, `domeny/pliki/archiwum_zip.py`, `domeny/pliki/historia_sciezki.py`): okno z zakładkami Ogólne, Uprawnienia, Operacje
i Historia (klawiatura: strzałki, Home i End; Esc zamyka okno; wpis z kosza ma tylko Ogólne, Operacje z samym pobraniem i Historię).
Link „Uprawnienia” i „Uprawnienia zaznaczonych” otwierają to samo okno: pierwszy od razu na zakładce uprawnień, drugi (kilka wpisów)
tylko z uprawnieniami. Zakładka Uprawnienia to dotychczasowa funkcja bez zmian logiki; niezapisane zmiany zostają po przełączeniu zakładek.
- Ogólne: nazwa, ścieżka z przyciskiem „Kopiuj”, typ (plik, katalog, dowiązanie z celem, plik specjalny), rozmiar i miejsce na dysku, daty
  zmiany, dostępu i zmiany i-węzła, właściciel i grupa, prawa tekstem i ósemkowo, typ zawartości (MIME rozpoznany po początku pliku, obok typu
  z rozszerzenia), liczba nazw twardych dowiązań, i-węzeł, system plików z punktem montowania i wolnym miejscem. Dla katalogu liczba wpisów
  bezpośrednich jest od razu (do 100 000 wpisów i 5 s), a rozmiar całego drzewa dopiero po „Policz rozmiar” (limit 30 s i 2 000 000 wpisów;
  przerwane liczenie daje wynik częściowy oznaczony powodem, bez dowiązań i bez wchodzenia na inne systemy plików). „Policz sumę SHA-256”
  dotyczy tylko zwykłych plików do 4 GiB (limit 240 s); plik zmieniony w trakcie liczenia jest oznaczony ostrzeżeniem.
- Operacje: zmiana nazwy, przeniesienie i kopiowanie do wskazanego katalogu na tym samym serwerze (z własną nazwą w miejscu docelowym),
  pobranie pliku, spakowanie do ZIP obok źródła albo do wskazanego katalogu (z linkiem „Pobierz archiwum” do powstałego pliku) i usunięcie
  do kosza z potwierdzeniem (poza koszem ostrzeżenie i „Usuń trwale”, jak w liście). Wpis krytyczny ma te same działania, a okno
  zmiany nazwy, przeniesienia i usunięcia ostrzega o skutku. Konflikt nazwy w katalogu docelowym rozwiązuje się jak przy przywracaniu z kosza:
  odpowiedź `status: konflikt` z proponowaną nazwą, potem „Zapisz jako…” (`nowa-nazwa`, dopisek `(przeniesione|kopia|spakowane RRRR-MM-DD gg-mm)`)
  albo „Zastąp” (`zamien`: obecny wpis trafia do kosza; gdy nakładka rm nie przeniesie go do kosza, nic nie jest zamieniane).
  Zamknięcie okna w trakcie operacji pyta o potwierdzenie.
- Historia: zmiany tej ścieżki zapisane przez stronę w dzienniku akcji (zapis, nazwa, uprawnienia, usunięcie, przywrócenie z kosza,
  przeniesienie, kopiowanie, pakowanie, wysłanie, nowy katalog), od najnowszej, z miejscem przed i po, stanem uprawnień i błędami. Dziennik
  prowadzi ta usługa, więc zmiany zrobione w terminalu nie są w nim widoczne; wpis „start” zmiany uprawnień bez wyniku oznacza zmianę
  trwającą albo przerwaną.

API (wymaga sesji; `serwer` w każdym żądaniu): `POST /api/pliki/wlasciwosci`, `…/wlasciwosci/rozmiar`, `…/wlasciwosci/suma` z polem `sciezka`;
`POST /api/pliki/przenies`, `…/kopiuj`, `…/spakuj` z polami `sciezka`, `katalog`, `nazwa` (opcjonalna) i `konflikt` (`zapytaj` domyślnie,
`nowa-nazwa`, `zamien`) → `status` `przeniesiono`, `skopiowano`, `spakowano` albo `konflikt`; `POST /api/pliki/historia` z polem `sciezka`.
`…/spakuj` z polem `nazwy` (lista do 1000 nazw wpisów katalogu `sciezka`) pakuje je do jednego archiwum (domyślna nazwa: nazwa katalogu `.zip`;
limity 2 GiB i 100 000 wpisów liczą się łącznie; wynik ma też `nazwy`); w dzienniku akcji wpis ma `nazwy` (pierwsze 50) i `liczba`.

### Operacje na wielu zaznaczonych

(pasek zaznaczonych w eksploratorze, poza koszem i kopią): „Kopiuj zaznaczone…” i „Przenieś zaznaczone…” wysyłają
`…/kopiuj` i `…/przenies` wpis po wpisie (każdy ma swój wpis w dzienniku akcji, odmowa jednego, np. `kosz-tylko-odczyt`, nie
zatrzymuje pozostałych; zajęta nazwa: „Pomiń ten wpis” albo „Zapisz pod nową nazwą”), przeniesienie wymaga drugiego potwierdzenia z liczbą wpisów i
katalogami; „Spakuj zaznaczone do ZIP…” to jedno żądanie `…/spakuj` z `nazwy` (zajęta nazwa archiwum: „Zapisz jako …”). Wynik to komunikat z liczbą
udanych, pominiętych i odrzuconych wpisów.
Operacje wykonuje `danaco-diagnostic pliki wlasciwosci-odczyt|wlasciwosci-rozmiar|wlasciwosci-suma|przenies|kopiuj|spakuj -` jak reszta
eksploratora (lokalnie `systemd-run`, na innych serwerach SSH, parametry na standardowym wejściu); serwer docelowy musi mieć wersję programu
z tą funkcją. Zmiany trafiają do dziennika akcji jako `pliki-przenies`, `pliki-kopiuj`, `pliki-spakuj` (z miejscem docelowym w polu `do`);
odczyty właściwości i konflikty nazw nie są zapisywane.
- Katalogi bez wyścigu: katalog źródła i katalog docelowy są otwierane raz (`O_PATH|O_DIRECTORY|O_NOFOLLOW` po rozwinięciu dowiązań), a
  sprawdzenia (chronione, kosz, cel w źródle) i operacje (`renameat2`, `cp`, liczenie rozmiaru) idą przez `/proc/<pid>/fd/<fd>/…`, więc
  podmiana katalogu na dowiązanie po otwarciu nie przekieruje operacji. Pakowanie czyta drzewo przez `openat` z `O_NOFOLLOW` na każdym
  członie; podmiana podkatalogu w trakcie to odmowa. Przed zastąpieniem (wysłaniem obecnego wpisu do kosza przez nakładkę rm, która
  dostaje ścieżkę nazwaną) program sprawdza, że ścieżka katalogu nadal prowadzi do otwartego katalogu (`plik-zmieniony` w razie różnicy).
  Kopia nie ma bitów SUID i SGID (zdejmowane z plików i katalogów kopii); przeniesienie zachowuje je, bo to ten sam wpis. Punkt montowania
  nie jest przenoszony (`punkt-montowania`).
- Termin: jeden `time.monotonic()` na całą operację (1800 s dla kopiowania i przenoszenia, 900 s dla ZIP) obejmuje liczenie rozmiaru, `cp` i
  porównanie drzew; po przekroczeniu plik tymczasowy jest usuwany, a odmowa ma kod `limit-czasu`. Na tym serwerze jednostka `systemd-run`
  dla operacji `przenies`, `kopiuj`, `spakuj`, `wlasciwosci-rozmiar` i `wlasciwosci-suma` dostaje `RuntimeMaxSec` równe limitowi usługi
  (zabicie klienta `systemd-run` nie zatrzymuje jednostki); na innych serwerach operacja kończy się po własnym terminie.
- Starsza wersja programu na serwerze docelowym, która nie zna operacji (argparse `invalid choice`), daje odmowę `program-przestarzaly` z
  komunikatem „Na serwerze X jest starsza wersja programu, która nie zna tej operacji.” Dotyczy to wszystkich podpoleceń wykonywanych na sąsiedzie
  przez wykonawcę zdalnego (`pliki`, `poczta`, `zadania-szczegoly`, `odwiedziny`), nie tylko eksploratora plików.
- Ograniczenia techniczne: wpisy krytyczne eksploratora przenosi się i zastępuje z ostrzeżeniem w oknie, bez odmowy; kosz jest tylko do odczytu w obie
  strony (`kosz-tylko-odczyt`, także przez dowiązanie do kosza); katalogu nie da się przenieść ani skopiować do jego wnętrza ani zastąpić
  katalogu, w którym leży (`cel-w-zrodle`); wpis nie zastąpi sam siebie (`to-samo-miejsce`); systemy `/proc`, `/sys`, `/dev` i `/run` nie są
  kopiowane, pakowane ani sumowane. Dowiązania są przenoszone, kopiowane (`cp -a`) i pakowane jako dowiązania, bez rozwijania. Ścieżki i
  nazwy przechodzą tę samą walidację co reszta eksploratora (`..` jest normalizowane, nazwa bez ukośnika).
- Przeniesienie: `renameat2` bez nadpisania. Między dwoma montowaniami wiązanymi jednego dysku (np. `/danaco-server` i osobno
  `/danaco-projects` na danaco-server) zwykłe przemianowanie daje `EXDEV`, więc program otwiera montowanie obejmujące oba katalogi
  (`O_PATH`), schodzi do ich odpowiedników przez `openat` z `O_NOFOLLOW`, sprawdza `samestat` z już otwartymi katalogami źródła i celu i
  dopiero wtedy przemianowuje (ten sam i-węzeł, bez kopiowania). Gdy takiego montowania nie ma albo coś się nie zgadza, a także na inny
  dysk, przeniesienie to kopia z porównaniem drzewa i dopiero potem usunięcie źródła (rozbieżność przerywa bez kasowania).
- Kopiowanie (`cp -a --reflink=auto --one-file-system`, więc zawartość innych montowań wewnątrz katalogu nie jest kopiowana), przeniesienie
  na inny dysk i przywracanie z kosza kopiują do prywatnego katalogu roboczego `.danaco-diagnostic-robocze` (0700, właściciel proces,
  zakładany przez deskryptor). Kopia leży więc poza katalogiem docelowym, do którego mogą zapisywać inne konta i w którym podmieniłyby
  w trakcie `cp` katalog tymczasowy na dowiązanie. Po kopii sprawdzany jest jej typ, zdejmowane są SUID i SGID (każdy błąd, także `ELOOP`,
  przerywa operację i usuwa kopię), a dopiero potem następuje `renameat2` przez deskryptory do celu (między montowaniami jednego dysku
  przez wspólne montowanie, jak przy przeniesieniu). Katalog roboczy:
  - **gdzie:** w korzeniu systemu plików celu, czyli w montowaniu, którego korzeń w mountinfo to `/` danego urządzenia (np. `/danaco-server`,
    `/danaco-nexus`), a nie w montowaniu wiązanym (katalogi `_data` wolumenów Dockera, `/danaco-projects` itp.); gdy korzeń jest
    zamontowany kilka razy, wybierany jest ten zawierający cel;
  - **kiedy znika:** po zakończeniu operacji (udanej i nieudanej) program usuwa go, jeśli jest pusty (`rmdir` względem deskryptora korzenia);
    niepusty (trwa inna operacja albo zostały pozostałości po zabitym procesie) zostaje do ręcznego usunięcia;
  - **kiedy nie powstaje:** na systemie plików `/` (dysk systemowy), na tmpfs, ramfs i overlay, w korzeniu zapisywalnym dla grupy lub
    innych kont (np. `/tmp`, `/var/tmp`) ani gdy istniejący `.danaco-diagnostic-robocze` jest dowiązaniem, ma inne prawa niż 0700
    albo innego właściciela. Wtedy kopia powstaje wprost w katalogu docelowym, ale tylko jeśli ani on, ani żaden jego przodek nie jest
    zapisywalny dla nikogo poza rootem i kontem procesu; inaczej odmowa `katalog-niebezpieczny`.
  Limit czasu kopiowania 30 min, miejsce sprawdzane z zapasem 1 GiB.
- „Zastąp” (`zamien`) zostaje oparte na ścieżce nazwanej: nakładka rm ocenia, czy wpis trafi do kosza, po ścieżce, więc program tuż przed
  wysłaniem obecnego wpisu do kosza sprawdza, że ścieżka katalogu nadal prowadzi do otwartego katalogu (`plik-zmieniony` w razie różnicy).
  Wąskie okno między tym sprawdzeniem a `rm` zostaje i jest zaakceptowane; sama kopia i jej przemianowanie na miejsce idą przez deskryptory.
- ZIP: tylko pliki i katalogi (nie dowiązania), do 2 GiB danych źródłowych, 100 000 wpisów i 15 min; limit przekroczony to odmowa (`za-duzy`,
  `limit-wpisow`, `limit-czasu`), nie archiwum obcięte. Pliki specjalne są pomijane, katalogi z innych systemów plików trafiają jako puste
  (liczone w `pominiete`). Archiwum powstaje jako `.<nazwa>.danaco-pakowanie-*` i dopiero gotowe dostaje nazwę (rozszerzenie `.zip` jest
  dopisywane); archiwum zawsze należy do konta polecenia pomocniczego (root), z prawami 0600, bo zawiera treść plików niezależnie od ich praw; pobranie przez stronę działa, bo usługa odczytuje je dzięki uprawnieniom nadanym jednostce (`AmbientCapabilities`).

### Kopie zapasowe

(obszar `#/serwer/<serwer>/kopie`, moduł `zbieracze/kopie.py`): co 10 min odczyt `veeamconfig` (zadania, ostatnie
sesje, punkty przywracania) przez `systemd-run`, bo usługa ma `PrivateTmp`. Alarm krytyczny, gdy nie ma udanej kopii typu
Backup od ponad 36 h; nieudana ostatnia próba daje ostrzeżenie z opisem błędu po polsku.

### Przywracanie plików z kopii

(ten sam obszar, moduł `domeny/pliki/punkty_kopii.py`, operacje `punkt-*` eksploratora):
- Lista punktów przywracania (`backup list`, `point list`) jest w sekcji kopii każdego serwera; strona pokazuje datę, rodzaj, stan
  (uszkodzony punkt nie da się zamontować) i uwagę o retencji („dziś dostępny 1 punkt; po 14 dniach będzie ich 14”, retencja z `job info`).
- „Przeglądaj” montuje punkt (`veeamconfig point mount`) w katalogu `data/punkty-kopii/montaz` i otwiera go w zwykłym eksploratorze,
  oznaczonym jako „kopia z <data>”. Agent montuje całe drzewo systemu jak `/` (plik `/etc/hostname` jest w `montaz/etc/hostname`),
  z woluminami `boot`, `danaco` itd. jako podmontowaniami i z prawem zapisu, więc program przemontowuje każde z nich tylko do odczytu
  (`mount -o remount,bind,ro`, sprawdzane w mountinfo) zanim udostępni punkt. Tylko odczyt (zapis, zmiana nazwy, usunięcie, wysyłanie, przenoszenie i zmiana uprawnień są odrzucane
  w `punkty_kopii.wykonawca`), dowiązania wskazujące poza punkt nie są otwierane. Na serwer najwyżej jeden punkt; kolejny wymaga odmontowania.
  Punkt odmontowuje się przyciskiem, sam po 15 minutach bez czynności (stała `BEZCZYNNOSC_S`; pętla usługi sprawdza co minutę,
  także po restarcie usługi) i przy zatrzymaniu usługi. Ochrona obejmuje też ścieżki prowadzące do punktu przez dowiązanie spoza niego. Katalog montażu jest własnym, prywatnym montowaniem, żeby punkt nie propagował się pod inną nazwą tego samego
  dysku (`/danaco` obok `/danaco-nexus`). Montowanie, odmontowanie (także automatyczne) i przywrócenie są w dzienniku akcji.
- „Przywróć” (przy wpisie w podglądzie kopii, w widoku pliku i w oknie Właściwości, zakładka Operacje) otwiera okno: co, skąd (data
  kopii), dokąd (domyślnie dawne miejsce: ta sama ścieżka bezwzględna, a dla dysku zamontowanego pod kilkoma nazwami dłuższa z nich,
  np. `/danaco-nexus` zamiast `/danaco`; można wskazać inny katalog) i co stanie się z obecną wersją.
  Obecna wersja nigdy nie jest nadpisywana: „Zastąp” wysyła ją do kosza serwera (gdy nakładka `rm` nie przeniosłaby jej do kosza,
  zastąpienie jest odrzucane), „Zachowaj obie” zapisuje wersję z kopii pod nową nazwą. Pliki krytyczne (sudoers, sshd,
  fstab, Caddy, jednostki systemd) i katalogi, w których leżą, wymagają osobnego potwierdzenia, także przy „Zachowaj obie”. Kopiowanie idzie przez `kopiowanie.kopiuj` (deskryptory katalogów,
  zdjęcie bitów SUID i SGID z kopii). „Porównaj z obecną wersją” pokazuje różnicę wiersz po wierszu (plik tekstowy do 2 MiB).
- Z agenta Veeam strona używa wyłącznie `backup list`, `point list`, `point mount`, `session list` i `session stop --id` sesji typu Mount
  (decyzja D-115; typ sprawdzany w `session list` tuż przed zatrzymaniem). `wywolaj_veeamconfig` odrzuca każde inne polecenie
  (`point restore`, `backup restore`, `job start`, `backup delete`, `mode reset`, zatrzymanie sesji kopii), zanim cokolwiek uruchomi.
  Samo `umount` nie kończy sesji montowania (zostaje FUSE w `/tmp/veeamflr` i urządzenia pętli), więc odmontowanie (przycisk, po
  bezczynności, przy zatrzymaniu usługi) zamyka też sesję montowania zapisaną w rejestrze; po przerwanym montowaniu sprzątanie zamyka
  tylko sesję montowania, której nie było przed nim.
- Montowanie wymaga na serwerze biblioteki FUSE zgodnej z agentem: Veeam 13.1.1.4 oczekuje libfuse3 3.16, a Ubuntu 26.04 ma 3.18.2.
  Obie maszyny mają libfuse 3.16.2 (decyzja D-115) w `/opt/veeam/transport/libfuse3.so` (zwykły plik; dowiązania poza `/opt/veeam` agent
  odrzuca). Bez niej agent zgłasza „FUSE version mismatch: got 318, expected 316”, a strona pokazuje to jako „serwer ma bibliotekę FUSE
  w wersji 3.18, a agent oczekuje 3.16”. Aktualizacja agenta Veeam może zmienić oczekiwaną wersję.

## Strony i usługi firmy

(widok `#/strony`, moduły `domeny/strony/monitor.py`, `domeny/strony/cele.py`, `domeny/strony/sondy.py`, `domeny/strony/historia.py`,
`wspolne/caddy_odczyt.py`, `wspolne/dns_publiczny.py`; ustawienie `strony`, domyślnie wyłączone, włączone w plikach startowych danaco-nexus
i danaco-server):
- Cele powstają same: strony z konfiguracji Caddy tego serwera (`/etc/caddy/Caddyfile` i importy), porty poczty z rekordów MX
  domen (host MX wskazujący na ten serwer, porty 25, 465, 587, 993 plus `poczta_porty_dodatkowe`), domeny wskazujące na serwer
  bez witryny w Caddy (poziom informacji). Oczekiwany stan wynika z konfiguracji (przekierowanie całej witryny, hasło dla wszystkich,
  odpowiedź stała, domyślnie 200); wyjątki daje `nadpisania` (np. aplikacja za logowaniem odpowiadająca 302 albo 401). Ręcznie:
  `dodatkowe` (strona https, port tcp albo poczty), `wylaczone` (wzorce nazw). Grupy: `grupy` (wzorce nazw; domyślnie testowe
  `test.*`, `test-*`, `*.test.*` i poczta `mail.*`, `mta-sts.*`, `autoconfig.*`, `autodiscover.*`).
- Droga sprawdzania: każdy serwer sprawdza cele drugiego „z zewnątrz” (publiczny DNS z `1.1.1.1` i `8.8.8.8`, połączenie z
  publicznym adresem, bez 127.0.0.1) — ta droga decyduje o alarmach. Własne cele „lokalnie” (ten sam publiczny adres) są
  sprawdzane tylko wtedy, gdy inny serwer Danaco nie ma ich świeżych wyników z zewnątrz (nie działa albo jego sprawdzanie utknęło) —
  inaczej wszystkie serwery podwajałyby ruch w dziennikach Caddy i poczty — i wtedy dopiero dają alarm. Lista celów innego serwera Danaco
  idzie w jego stanie (sekcja `strony.cele`) i jest zapisywana w `data/`. Cykl co `co_ile_s` (120 s), do `rownolegle` (6) zapytań naraz.
- „Sprawdź teraz” (`domeny/strony/na_zadanie.py`, odczyt zarządzania `strona-sprawdzenie` z `{"id"}`): strona wysyła je do innego serwera Danaco (jak droga z zewnątrz), a gdy ten
  nie odpowiada, do serwera celu. Serwer bierze cel z własnego ostatniego stanu (`strony.cele` w `stan.json`), więc sprawdza tylko to, co i tak sprawdza w cyklu, i ocenia
  wynik tą samą sondą (`domeny/strony/sondy.py`), jednorazowo i bez powtórek; wynik nie zmienia historii dostępności, liczników potwierdzeń ani alarmów.
- Strona: GET `/` z User-Agent `danaco-diagnostic`, bez podążania za przekierowaniami, treść czytana tylko przy oczekiwanym
  fragmencie (`tresc`); kod, czas, certyfikat (dni, nazwa, zaufanie), zgodność DNS z adresami serwera (`dopuszczone_sieci_dns`
  dla sieci pośredniczących). Poczta: połączenie, powitanie, TLS albo STARTTLS z ważnym certyfikatem; połączenia z jednym serwerem
  poczty co `odstep_poczty_s` (0,3 s), bo Stalwart przyjmuje z jednego adresu najwyżej 5 połączeń na sekundę.
- Alarm: nieudane sprawdzenie jest powtarzane (`ponowienia`), awaria wymaga `potwierdzenia` (2) kolejnych cykli, uwaga —
  `potwierdzenia_uwagi` (3). Krytyczny: strona albo usługa nie działa; ostrzeżenie: certyfikat poniżej 14 dni, odpowiedź wolniejsza
  niż 8 s, inny kod niż oczekiwany; informacja: cele testowe, zaparkowane i domeny bez witryny. Od `prog_skupienia` (4) krytycznych
  alarmów jednego serwera powstaje jeden zbiorczy. Alarm znika sam po powrocie, a e-mail o krytycznym wysyła `domeny/alarmy/powiadomienia.py`
  z serwera naprawczego (dziś danaco-server); danaco-nexus tylko odczytuje własny stan i niczego nie wysyła.
- Historia: `data/strony-historia.json` (liczniki godzinowe, przerwy z czasem trwania, szereg czasów odpowiedzi do wykresu).
  Zapis atomowy co 10 min (`INTERWAL_ZAPISU_S`), od razu po zmianie stanu celu (otwarcie i zamknięcie przerwy) oraz przy
  zatrzymaniu usługi, więc ponowne uruchomienie usługi nie gubi przerw.
- Stan: sekcja `strony` w `/api/stan` jest zwięzła (cele i bieżący stan wyników z dostępnością); szereg czasów odpowiedzi i przerwy
  niesie osobna trasa `/api/strony/szczegoly`, bo wykres i lista przerw zwiększały odpowiedź `/api/stan` o połowę.

## Dostęp i zadania zaplanowane

### Dostęp

(obszar `#/serwer/<serwer>/dostep`, moduły `domeny/zarzadzanie/dostep.py`, `domeny/zarzadzanie/klucze_ssh.py`, `domeny/serwery/dostep_tunel.py`): przywracanie dostępu do serwerów
jednym przyciskiem. Stan: klucze `authorized_keys` kont root, danaco-official i danaco-agent (odciski i opcje, bez treści kluczy), ustawienia sshd
(`sshd -t`, nasłuch na porcie 22, jednostki `ssh.socket`/`ssh.service`, pliki `sshd_config.d` z „danaco” w nazwie), tunel `danaco-vrack`
(uzgodnienia z innym serwerem Danaco, odpowiedź SSH komputera właściciela w tunelu), ostatnie połączenie roota po SFTP z dziennika sshd
(dyski sieciowe komputera) i liczba odblokowanych sesji Claude. Wzorzec zapisuje właściciel przyciskiem „Zapamiętaj obecny dostęp jako
wzorzec” (plik `<sekrety>/wzorzec-dostepu.json`, root 0600, osobny na każdym serwerze; tylko klucze publiczne i
ustawienia; podgląd skutków przed zapisem). `POST /api/dostep/sprawdz {"serwer"}` pokazuje różnice (tylko odczyt, bez wpisu w
dzienniku napraw); akcje `zapamietaj-wzorzec-dostepu`, `przywroc-dostep`, `przywroc-klucze-ssh`, `uruchom-ponownie-tunel` i
`usun-obcy-klucz` idą zwykłym trybem napraw (klucz akcji, opis skutków, dziennik). Akcja `dodaj-klucz-ssh` dopisuje wklejony klucz publiczny na koniec pliku
`authorized_keys` konta root, danaco-official albo danaco-agent: jeden wiersz (do 4096 znaków, bez znaków sterujących), rozbiór własny i `ssh-keygen -l -f` na tej samej treści (odcisk musi być zgodny), odmowa dla
klucza już obecnego; zapis atomowy z zachowaniem właściciela i praw, po zapisie sprawdzenie, że klucz jest w pliku (inaczej plik wraca do poprzedniej treści); wysokie ryzyko w oknie potwierdzenia.
Klucz jest poza wzorcem, więc „Sprawdź dostęp” pokazuje go jako obcy do czasu zapamiętania wzorca. Stan niesie ścieżki (`plik`, `katalog_ssh` kont i `sshd.katalog`), z których strona robi elementy
ścieżki: plik kluczy, katalog `.ssh`, katalog `sshd_config.d` i jego pliki otwierają się w eksploratorze i podglądzie. Przywracanie naprawia tylko różnice, zapisuje pliki
atomowo (właściciel i prawa 600/700, 644 dla sshd), przed przeładowaniem sshd sprawdza `sshd -t`, używa `reload`, a przy błędzie
przywraca poprzednią treść z pamięci operacji (bez kopii na dysku). Obcych kluczy nie usuwa; usuwa je wyłącznie `usun-obcy-klucz`
(z własnym oknem o wysokim ryzyku; odmawia dla klucza ze wzorca, dla jedynego klucza konta, gdy po usunięciu nie zostałby żaden klucz ze wzorca
i dla klucza użytego przy ostatnim logowaniu roota). Pliki kont są otwierane bez podążania za dowiązaniami symbolicznymi (katalog domowy, `.ssh`
i `authorized_keys`, operacje względem deskryptora katalogu); dowiązanie kończy się czytelną odmową, bo usługa ma szerokie uprawnienia do plików kont i nie może podążać za cudzym dowiązaniem. Tunel: `networkctl reload`, a gdy brak uzgodnienia —
`ip link del` i ponowny `reload`; systemd-networkd nie jest restartowany. „Odblokuj Claude” nie istnieje celowo: odblokowanie sesji wymaga
hasła wpisanego przez właściciela w czacie (`/haslo`); strona pokazuje tylko, czy hasło jest ustawione i ile sesji jest odblokowanych.
Jednostka ma dodatkowo `ReadWritePaths=-/etc/ssh/sshd_config.d`.

### Zadania zaplanowane

(obszar `#/serwer/<serwer>/zadania`, moduły `zbieracze/zadania.py`, `wspolne/harmonogram.py`, `domeny/zarzadzanie/zadania_szczegoly.py`, `domeny/zarzadzanie/zadania_akcje.py`): każda próbka czyta `systemctl show` jednostek `*.timer` (załadowanych i zainstalowanych, także wyłączonych, bo po `disable` znikają z pamięci systemd) i ich usług oraz `list-timers`. Harmonogram z `OnCalendar` i `On…USec` jest opisany po polsku („codziennie o 21:45 UTC (23:45 w Polsce)”, „co 10 minut”, „w pierwszą niedzielę miesiąca”); wyrażenia spoza obsługi wracają jako „według harmonogramu: …”. Zadania Danaco są na stronie od razu, systemowe zwinięte. Historia przebiegów i dziennik ostatniego przebiegu idą z `journalctl` na żądanie (wpisy menedżera systemd po `MESSAGE_ID`, `INVOCATION_ID`, `UNIT_RESULT`), z maskowaniem sekretów. Zadania krytyczne (wyłączenie ma w oknie opis skutku, bez blokady): kosz (bez niego dysk zapełnia się usuniętymi plikami), kopie zapasowe, certyfikaty, rotacja dzienników, aktualizacje i sprzątanie systemu, kontrole i monitory Danaco, sama diagnostyka — wyłączenie któregokolwiek po cichu pogarsza bezpieczeństwo lub grozi utratą danych, a właściciel nie przywróci go sam.

## Aktualizacje systemu

(obszar `#/serwer/<serwer>/aktualizacje`, moduł `zbieracze/aktualizacje.py`): liczby „Bezpieczeństwa”, „Wszystkie” i
„Restart”, tabela pakietów, przyciski „Zainstaluj poprawki bezpieczeństwa”, „Zainstaluj wszystkie”, „Sprawdź teraz” i „Uruchom
ponownie serwer”, postęp i wynik ostatniej instalacji (ostatnie 12 wierszy dziennika), wynik ostatniego przebiegu automatycznych
aktualizacji. Źródła danych:
- lista: symulacja `apt-get -s upgrade --with-new-pkgs` (wiersze `Inst`; format opisany w apt-get(8), w odróżnieniu od `apt list`,
  którego wyjście apt uznaje za niestabilne) uruchamiana przez `systemd-run`, poza sandboxem usługi: pod `ProtectSystem`
  i `PrivateTmp` apt przestaje stosować etapowe wydawanie i pokazałby 23 pakiety zamiast 17. Druga symulacja z
  `APT::Get::Always-Include-Phased-Updates=true` daje wersje pakietów wstrzymanych (`etapowe`); pakiety zatrzymane z powodu zależności
  (sekcja „kept back”) mają `zaleznosci` i nie mają wersji. Poprawka jest „bezpieczeństwa”, gdy jej wersja jest w archiwum `*-security`
  (także ESM). Odczyt co 30 min i od razu po zmianie `/var/lib/dpkg/status` albo `update-success-stamp`;
- ponowne uruchomienie serwera: plik `/var/run/reboot-required` (data pliku = od kiedy) i `.pkgs` (powody);
- zajęty apt: `/proc/locks` porównany z plikami blokad dpkg i apt, bez zakładania własnej blokady (która mogłaby przerwać instalację);
- automatyczne aktualizacje: `/var/log/unattended-upgrades/unattended-upgrades.log` — przebieg zaczyna wiersz „Initial blacklist”, wynik
  wynika z poziomu `ERROR` i wierszy „Packages that will be upgraded” oraz „No packages found that can be upgraded unattended”, bo te
  wiersze są po angielsku także przy polskim języku systemu, a komunikaty końcowe są tłumaczone; przebieg bez żadnego z nich (pobieranie
  paczek na zapas przez `apt-daily`, przebieg w toku) nie jest liczony;
- `pierwsza_poprawka_od`: apt nie zna daty publikacji, więc usługa zapisuje, kiedy po raz pierwszy zobaczyła każdą poprawkę
  bezpieczeństwa (`<sekrety>/aktualizacje-widziane.json`; wpisy zainstalowanych znikają).

Instalacja to osobne zadanie systemd `danaco-diagnostic-aktualizacja` (`systemd-run --collect`, polecenie `danaco-diagnostic aktualizuj
<sprawdz|bezpieczenstwa|wszystkie>`, które wykonuje `domeny/aktualizacje/zadanie.py` (`wykonaj_zadanie`)), więc nie przerywa jej ani ponowne uruchomienie usługi diagnostyki, ani zamknięcie strony. Zadanie działa nieinteraktywnie
(`DEBIAN_FRONTEND=noninteractive`, zachowanie bieżących plików konfiguracyjnych), z `NEEDRESTART_MODE=l`: instalator tylko wypisuje usługi do
ponownego uruchomienia i nie restartuje ich w ciągu dnia (pakiety, których skrypty instalacyjne same restartują swoje usługi, robią to nadal).
Dziennik i wynik (`aktualizacja.log`, `aktualizacja.json`) leżą w `katalog_stanu`; po restarcie serwera znikają razem z `/run`.
Stan „trwa” bez aktywnej jednostki (np. po restarcie) jest błędem „przerwana”. Naraz działa jedno zadanie (nazwa jednostki, blokada w usłudze,
sprawdzenie blokad apt); gdy apt jest zajęty, odpowiedź to `cel-niedozwolony` z komunikatem „Trwa inna instalacja, spróbuj za kilka minut.”
Dlaczego `upgrade --with-new-pkgs`, a nie `dist-upgrade`/`full-upgrade`: metapakiet jądra (`linux-generic`) wymaga nowego pakietu
`linux-image-*`, więc zwykły `upgrade` zostawiłby jądro bez zmian, a `--with-new-pkgs` nie usuwa żadnych pakietów. Poprawki
bezpieczeństwa instaluje `unattended-upgrade`, bo respektuje te same ustawienia i źródła (`Allowed-Origins`) co nocny przebieg,
w tym pakiety zależne (może też usunąć stare jądra, jak co noc). Na danaco-nexus package-guard przepuszcza nowe pakiety
instalowane przez `unattended-upgrade` i `apt-get upgrade` bez nazw pakietów (oba polecenia zadania); gdyby jednak odmówiła, zadanie kończy się
błędem z przyczyną „Package-guard serwera nie pozwolił zainstalować nowych pakietów: …”. Po restarcie serwera, na którym działa strona
(danaco-server), sesje logowania znikają (leżą w `/run`) i trzeba zalogować się ponownie.

## Alarmy i powiadomienia

### Powiadomienia o alarmach

(`domeny/alarmy/powiadomienia.py`, tylko serwer naprawczy): alarm krytyczny albo
brak łączności z serwerem po 3 min trwania daje e-mail do właściciela i push na jego urządzenia, przypomnienie co 24 h. Każdy
kanał ma własny stan wysyłek (`powiadomienia-alarmow.json` dla poczty, `powiadomienia-alarmow-push.json` dla push, oba w
`<sekrety>/`), więc ponowne uruchomienie usługi nie powtarza powiadomień, a awaria jednego kanału nie wstrzymuje
drugiego. Trwające wyciszenia alarmów są zapisane w `powiadomienia-alarmow-wyciszone.json` (też w `<sekrety>/`), żeby alarm, który zniknął
w czasie wyciszenia, nie dał po restarcie usługi wiadomości „Wróciło do normy”. Nowy rodzaj alarmu krytycznego dodaje się tylko w `_aktualne`; trafia wtedy do obu kanałów.

### Powiadomienia push

(`domeny/wlasciciel/powiadomienia_push.py`): Web Push z biblioteką `cryptography` i biblioteką standardową — szyfrowanie
treści `aes128gcm` (RFC 8291, wektor testowy z dodatku A RFC jest w testach), podpis VAPID (RFC 8292, JWT ES256 ważny
12 h), żądanie HTTPS z serwera naprawczego do usługi push przeglądarki (Google FCM, Apple, Mozilla, Microsoft; inne adresy są
odrzucane, połączenie tylko z publicznym adresem IP, bez przekierowań i proxy). Odpowiedź 404 albo 410 oznacza wygasłą subskrypcję i usuwa urządzenie z profilu. Treści push nie ma w
dzienniku; w dzienniku akcji są wpisy `powiadomienia-push` (dodano, usunięto, próba).
