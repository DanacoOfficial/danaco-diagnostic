# Zarządzanie serwerem
Obszary `konta`, `zapora`, `dzienniki`, `kontenery`, `witryny` i `dyski` pokazują dane pobierane na żądanie (`POST /api/zarzadzanie/odczyt`, osobno od
stanu głównego, z sesją, bez przedłużania jej), a zmiany idą przez te same okna potwierdzenia co inne naprawy i trafiają do dziennika akcji. Na innym
serwerze Danaco odczyt idzie przez SSH poleceniem `danaco-diagnostic zarzadzanie-odczyt -` (zlecenie JSON na standardowym wejściu), a akcja jako polecenie podpisane na standardowym wejściu `wykonaj-podpisane`; żadne parametry (szukany tekst, nazwa konta, komentarz reguły) nie trafiają do argumentów polecenia ani opisu jednostki `systemd-run`, który jest stały. Logika leży w osobnych modułach
(`domeny/zarzadzanie/konta_serwera.py`, `domeny/zarzadzanie/konta_bezpieczenstwo.py`, `domeny/zarzadzanie/zapora.py`, `domeny/zarzadzanie/ochrona_adresow.py`, `domeny/zarzadzanie/fail2ban.py`, `domeny/zarzadzanie/porty_dockera.py`, `domeny/zarzadzanie/dziennik_systemowy.py`, `domeny/zarzadzanie/kontenery_akcje.py`, `domeny/zarzadzanie/witryny_caddy.py`, `domeny/zarzadzanie/dyski_szczegoly.py`); rejestr odczytów to
`akcje/odczyty.py`, a akcji `akcje/rejestr.py`. Zmiany zapisujące /etc idą przez `systemd-run` poza sandboxem usługi (`wspolne/poza_sandbox.py`).

**Polecenia programu na innych serwerach.** Operacje podpoleceń `pliki`, `poczta`, `zadania-szczegoly` i `odwiedziny` (po fali 3 także `zarzadzanie-odczyt`) wykonuje jeden wykonawca zdalny
(`domeny/serwery/zdalne.py`). Na serwerze usługi idą przez `systemd-run --pipe` poza piaskownicą jednostki (`ProtectSystem=full` zablokowałby zapis w /etc i /usr), na innym serwerze osobnym
połączeniem SSH z konta `ssh_konto` sąsiada i `sudo -n /usr/local/sbin/danaco-diagnostic <podpolecenie>` (nie trwałym połączeniem, którym usługa czyta stan sąsiadów). Parametry — hasła, treść plików,
adresy — idą na standardowe wejście (argument `-`), bo argumenty trafiają do dziennika sudo i systemd i są widoczne na liście procesów. Odmowa programu to kod wyjścia 2 i JSON na stderr (do 4096 B),
starsza wersja programu na sąsiedzie daje `program-przestarzaly`, kod 255 daje `serwer-niedostepny`, a odczyty są po nim ponawiane raz.

## Konta
- Lista: konto root i konta od UID 1000 z `/etc/passwd`: UID, grupa główna i dodatkowe, powłoka, stan (aktywne, zablokowane: data wygaśnięcia w
  przeszłości w `/etc/shadow`), ostatnie logowanie i jego źródło (`/var/log/lastlog`), liczba kluczy w `~/.ssh/authorized_keys`.
- Konta krytyczne (bez blokady; okno opisuje skutek): root, danaco-official, danaco-agent, każde konto z UID 0 (także o innej nazwie), konta usług (`danaco-*`, `nexus-*`) i konto, przez które serwery
  łączą się ze sobą (`ssh_konto` sąsiada). Wiersz konta nie pokazuje już „Chronione”; zablokowanie, hasło, grupy i usunięcie są dostępne dla każdego konta. Klucze kont root, danaco-official i danaco-agent zostają w obszarze Dostęp; wiersz konta kieruje do niego.
- Usunięcie konta (`usun-konto`, `domeny/zarzadzanie/konta_bezpieczenstwo.py`): `userdel` bez `-r`, a katalog domowy przenosi do kosza nakładka rm serwera (ta sama ścieżka co usuwanie plików;
  bez kosza na serwerze konta się nie usuwa). Okno wysokiego ryzyka. Konta krytyczne (`root`, `danaco-official`, `danaco-agent`, `danaco-nexus-agent`, `danaco-diagnostic`, konta usług Danaco `danaco-*`, `nexus-*`,
  konto łączące serwery, konta systemowe poniżej UID 1000, konto usługi diagnostyki) można usunąć: okno ma ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku, bez wpisywania słów.
  Techniczne odmowy zostają: konto z uruchomionymi procesami (najpierw zakończ je w obszarze Procesy), katalog domowy, który nie należy do konta, jest dowiązaniem albo
  nie trafiłby do kosza. Lista kont niesie `krytyczne` i `krytyczne_usuniecie` (teksty skutku).
- Hasło (`ustaw-haslo-konta`): nowe hasło (12–128 znaków, bez nazwy konta) przychodzi w polu `sekret` żądania przygotowania, nigdy w `cel`, i czeka w tokenie akcji
  (`repr` ukryty) do wykonania; nie trafia do dziennika akcji, adresu, odpowiedzi ani komunikatów błędów (wystąpienia w wyniku `chpasswd` są zasłaniane). Do systemu idzie plikiem 0600 w katalogu
  stanu usługi (`chpasswd` czyta go z wejścia, nie z argumentów polecenia), usuwanym zaraz po użyciu. Konta krytyczne jak przy blokowaniu (ostrzeżenie w oknie, bez odmowy). Na innym serwerze Danaco hasło dochodzi dopiero w poleceniu
  wykonania, podpisanym i wysłanym siecią prywatną (tunel danaco-vrack albo SSH).
- Zakładanie konta: nazwa `[a-z_][a-z0-9_-]{0,30}`, bez prefiksów `danaco-` i `nexus-`, powłoka z `/etc/shells` (`useradd --create-home --home-dir
  <katalog domów>/<konto> --user-group`); katalog domów to `HOME` z `/etc/default/useradd` (domyślnie `/home`), a nazwa, która jest już wpisem w tym katalogu
  (np. `sessions`), jest odrzucana, żeby nowe konto nie przejęło cudzych plików; konto nie dostaje hasła ani kluczy. Blokada to `chage --expiredate 0` (nie zaloguje się hasłem ani kluczem; trwające sesje
  zostają), odblokowanie `chage --expiredate -1`. Grupy: `gpasswd --add` i `--delete`. Wrażliwość grup jest liczona na żywo, a nie z samej listy
  nazw. Grupy z wpisem `%grupa` (albo `%#gid`) w `/etc/sudoers` i `/etc/sudoers.d/*`, także przez `User_Alias` i dyrektywy `include`, dają roota, więc zmiana ich członkostwa
  ma w oknie ostrzeżenie o pełnych uprawnieniach, bez odmowy (`sudo`, `admin`, `wheel` i każda inna z wpisem w sudoers). Pozostałe grupy wrażliwe: grupa główna konta krytycznego, każda o GID poniżej 1000
  oraz `docker`, `adm`, `disk`, `shadow`, `kvm`, `libvirt`, `programy-zapis`, `ekran`, `srodowiska-klienci` i podobne; mają wysokie ryzyko w oknie potwierdzenia, bez wpisywania nazwy konta.

## Zapora
- Lista z `ufw status numbered` i domyślną polityką z `ufw status verbose`; wiersz IPv4 i jego odpowiednik IPv6 to jedna pozycja z numerami obu wierszy.
- Krytyczne (przycisk usunięcia jest, okno ma ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku) są reguły wybrane po tym, czego dotyczą, a nie po komentarzu: zakres albo lista portów (`22,80`, `20:30`) zawierająca port SSH
  (z `sshd -T`, nie stałe 22; przy awarii polecenia 22) albo port diagnostyki z ustawień; reguły bez portu („Każdy port na łączu …”, tylko źródło); reguły na łączu `wg*`,
  łączu sieci prywatnej i łączu WireGuard z ustawień `siec` oraz port 51820. Komentarz „ssh” przy innym porcie nie czyni reguły krytyczną.
- Dodanie: przepuszczanie ruchu przychodzącego z portem (lub zakresem z protokołem), protokołem (TCP, UDP, dowolny), źródłem (puste: każdy adres), interfejsem
  i komentarzem do 80 znaków bez apostrofu i znaków sterujących (nazwa interfejsu nie może zaczynać się od myślnika). Potwierdzenie: okno z ryzykiem;
  port otwarty dla każdego adresu i interfejsu, także ze źródłem `0.0.0.0/0` albo `::/0` („cały internet”), ma wysokie ryzyko. Usunięcie: okno z ryzykiem; przed wykonaniem usługa porównuje numery i opis
  reguły z bieżącą listą, więc zmiana listy w tym czasie kończy się odmową „stan się zmienił”.
- Blokada adresu (`zablokuj-adres-w-zaporze`): `ufw insert … deny in from <adres> to any` na początku listy swojej rodziny adresów (IPv4 przed IPv6; numer pozycji liczony jak w ufw),
  więc wyprzedza reguły przepuszczające. Adres IP albo sieć nie szersza niż /16 (IPv4) i /48 (IPv6), komentarz do 80 znaków. Wysokie ryzyko dla sieci, średnie dla adresu; okno potwierdzenia bez wpisywania adresu.
  Reguły blokujące (DENY, REJECT) są zawsze usuwalne („Zdejmij blokadę”). Po zmianie strona pobiera listę od razu. Adres krytyczny (`domeny/zarzadzanie/ochrona_adresow.py`) można zablokować, a okno ostrzega o skutku: adres, z którego łączy się
  właściciel (źródło żądania i logowania z ostatniej doby), adresów serwerów Danaco (sąsiedzi, adresy strony, nasłuch, węzły tunelu, adresy interfejsów tego serwera, także nazwy
  domenowe i aliasy SSH rozwiązane na IPv4 i IPv6), sieci prywatnej (vRack i tunel) ani pętli zwrotnej. Gdy nazwy serwera nie da się rozwiązać w 3 s, okno ostrzega, że adresu nie sprawdzono. Blokada UFW nie obejmuje portów opublikowanych przez Docker.
- Blokady Fail2ban (`domeny/zarzadzanie/fail2ban.py`): odczyt `fail2ban-client status` i `status <reguła>` (adresy IPv4 i IPv6, liczniki; reguła Fail2ban to np. `sshd`); brak programu albo usługi to stan z powodem, nie błąd. Zdjęcie blokady
  (`zdejmij-blokade-fail2ban`, `set <reguła> unbanip <adres>`) idzie przez zwykłe okno potwierdzenia i sprawdza, że adres zniknął z listy. Przy adresie także „Zablokuj w zaporze”.
- Porty Dockera (`domeny/zarzadzanie/porty_dockera.py`): porty działających kontenerów opublikowane na serwerze z zasięgiem (cały internet, sieć prywatna, jeden adres, tylko serwer); porty na `0.0.0.0` i `::`
  omijają UFW. Zasięg uwzględnia reguły łańcucha DOCKER-USER (na serwerach Danaco zakłada je `danaco-zapora-docker`: odrzuca nowy ruch z interfejsu
  publicznego): port na `0.0.0.0` albo `::` za takim odrzuceniem ma zasięg „sieć prywatna”, a wiersz podaje też `zasieg_opublikowany` (wynikający z samego adresu),
  `odciety_przez_zapore_docker` i `omija_zapore` (fałsz dla portu odciętego od internetu). Reguły są czytane (`iptables -S`, `ip6tables -S`), gdy jakikolwiek port
  wychodzi poza serwer; odrzucenie bezwarunkowe interfejsu przed którąkolwiek regułą przepuszczającą liczy się jako odcięcie, wszystko inne (wyjątki, warunki,
  skoki do innych łańcuchów, nieodczytane reguły) zostawia zasięg z adresu publikacji. Sekcja `zapora_docker` odczytu mówi, czy reguły odczytano (`odczytano`, `powod`,
  `interfejs_publiczny`, `interfejsy` osobno dla `ipv4` i `ipv6`). Odczyt `zapora` niesie sekcje `fail2ban` i `docker`, więc wszystko odświeża się razem z regułami.

## Dzienniki
- Przeglądarka `journalctl -o json -r`: jednostka (puste: cały system), przedział (15 minut, godzina, 6 godzin, doba, 7 dni albo dowolny z datą początku i końca),
  poziom (priorytet 0–7: wpisy o wybranej ważności i ważniejsze), szukany tekst (bez rozróżniania wielkości liter, filtrowany w programie po treści już zamaskowanej, a nie przez `journalctl -g`: filtr po surowej treści pozwalałby odgadywać zamaskowane sekrety znak po znaku; przy szukaniu przeglądane jest 5000 najnowszych wpisów przedziału i strona o tym informuje).
- Strony po 100 wpisów, najwyżej 20. Pierwsza odpowiedź ustala kotwicę czasu (`kotwica`), a kolejne strony ją powtarzają, więc nowe wpisy nie przesuwają stron.
  Treść wpisów przechodzi przez `oczysc_tekst` (hasła, klucze dostępu i klucze API zasłonięte, wiersz najwyżej 700 znaków). Odczyt `dziennik`.
- Filtr z adresu: `#/serwer/<serwer>/dzienniki?jednostka=<nazwa>` wpisuje jednostkę w pole i pobiera jej wpisy (także przy kolejnym wejściu z inną
  jednostką); wysłany formularz zapisuje jednostkę w adresie (puste pole usuwa parametr), więc link prowadzi do tego samego widoku. Wpisana, a niewysłana
  jednostka nie jest nadpisywana przy odświeżaniu stanu. Źródło wpisu, które jest usługą z listy, prowadzi do jej strony.

## Kontenery
- Obsługiwany jest Docker (przez gniazdo `/var/run/docker.sock`, jak lista kontenerów w stanie). Podman nie działa na serwerach jako usługa systemowa, więc jego
  kontenerów ta usługa nie widzi.
- Lista kontenerów i strona kontenera mają przyciski Uruchom, Zatrzymaj, Uruchom ponownie, Wstrzymaj, Wznów i Usuń zależnie od stanu (działający kontener można wstrzymać — programy w kontenerze zostają zamrożone bez zamykania, pamięć zostaje zajęta — a wstrzymany wznowić). Zatrzymanie każdego
  kontenera idzie przez okno potwierdzenia z ryzykiem. Kontenery krytyczne (nazwy `*postgres*`, `*mariadb*`, `*mysql*`, `*valkey*`, `*redis*`,
  `*stalwart*`, `*caddy*`, `*clamav*`, wbudowane w `wspolne/krytyczne.py`) mają wszystkie te same przyciski, a okno pokazuje ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku, wysokim ryzykiem; kontener z etykietą
  Compose dostaje ostrzeżenie o projekcie, bo ręczna zmiana jego stanu nie zmienia konfiguracji projektu. Okno
  potwierdzenia pokazuje obraz, politykę ponownego uruchamiania, porty i inne kontenery projektu Compose, które mogą zależeć od wybranego. Przycisk „Zakończ główny proces”
  na stronie kontenera zastąpiły te działania.
- Dziennik kontenera na jego stronie: ostatnie 50, 200, 500 albo 1000 wierszy z `GET /containers/<nazwa>/logs` (strumienie stdout i stderr rozdzielone,
  kontenery z TTY obsługiwane), szukanie w ostatnich 3000 wierszach, maskowanie sekretów `oczysc_tekst`. Odczyt `kontener-dziennik`.
- Usunięcie kontenera (`usun-kontener`, `DELETE /containers/<identyfikator>?v=0&force=0&link=0`): kontener zatrzymany (`exited`, `created`, `dead`) od razu, a działający,
  restartujący się i wstrzymany po zatrzymaniu (wstrzymany najpierw wznowiony), po potwierdzeniu w oknie (kontener krytyczny też; okno opisuje skutek). Polecenia idą po identyfikatorze z inspekcji, nie po nazwie. Woluminy i podłączone
  katalogi zostają na dysku (`v=0`), a po usunięciu usługa sprawdza, że Docker nie zna już kontenera. Kontenery nie idą do kosza serwera, bo nie są plikami: okno mówi
  wprost, że usunięcia nie da się cofnąć (kontener można utworzyć od nowa z obrazu).
- Widok „Według projektów” na liście kontenerów (przełącznik obok filtrów): osobna karta dla każdego projektu Docker Compose (etykieta `com.docker.compose.project`,
  pole `projekt` stanu) z liczbą kontenerów, działających, zatrzymanych i wymagających uwagi; kontenery bez projektu są w ostatniej karcie. Filtry i szukanie działają w obu widokach.
- Woluminy i katalogi kontenerów: odczyt na żądanie `kontenery-montowania` (osobno od stanu, który ich nie niesie) zwraca dla każdego kontenera `montowania[]` z `Mounts`
  inspekcji Dockera: `rodzaj` (`wolumin`, `katalog`, `pamiec`, `inne`), `nazwa` (tylko wolumin), `zrodlo` (ścieżka na serwerze, `null` dla pamięci), `cel` (miejsce w kontenerze),
  `zapis`, `plik` (podłączony zasób to pojedynczy plik, sprawdzone na serwerze kontenera: strona otwiera go wtedy jak plik, z podglądem). Lista kontenerów ma blok „Woluminy i katalogi kontenerów” (filtr grupy i szukanie obejmują kontener, ścieżkę i miejsce), strona kontenera sekcję „Woluminy
  i katalogi”; ścieżka każdego woluminu i katalogu ma element ścieżki z „Otwórz w eksploratorze”.

## Maszyny wirtualne
- Strefy i gniazda czyta usługa od brokera `danaco-srodowiska` (ten sam protokół gniazda uniksowego, którego używa polecenie `danaco-srodowisko`; żadnych maszyn nie stawia
  się obok brokera). Sesje założone z tej strony mają identyfikator zadania `danaco-diagnostic` i należą do konta usługi; tylko ich właściciel może
  na nich wykonywać operacje brokera, więc tylko takie maszyny usługa uruchamia, obsługuje i pobiera z nich wyniki. Zatrzymanie (`koniec` z wymuszeniem i numerem
  gniazda) idzie pod identyfikatorem `danaco-diagnostic-zatrzymanie`: broker najpierw kończy sesję pytającego właściciela bez względu na gniazdo, więc pod
  `danaco-diagnostic` zatrzymanie cudzej maszyny trafiłoby w maszynę uruchomioną z tej strony.
- Uruchomienie (`uruchom-maszyne`, przycisk „Uruchom maszynę” w nagłówku strefy i na stronie zatrzymanej maszyny): `start` w trybie `praca` z czekaniem na gniazdo najwyżej
  2 s (zajęta strefa daje odmowę zamiast kolejki). Start trwa do kilku minut, więc usługa odpowiada od razu, a brokera pyta wątek w tle (jeden naraz na strefę); maszyna
  pojawia się na liście jako „Uruchamia się”, a potem „Działa”. Nieudany start trafia do dziennika akcji jako błąd (`wykonanie`), udany jako wpis `maszyna-gotowa`. Pracę
  w uruchomionej maszynie prowadzi się z terminala: `sudo danaco-srodowisko --zadanie danaco-diagnostic <strefa> shell|ssh '…'` (strona podaje polecenie na karcie maszyny).
- Wyniki przed zatrzymaniem: dla maszyny uruchomionej z tej strony (`uruchomiona_stad`, `mozna_pobrac_wyniki`) przyciski „Zatrzymaj maszynę” i „Pobierz wyniki”.
  Zatrzymanie najpierw otwiera okno „Zanim zatrzymasz maszynę” z ostrzeżeniem, że maszyny są jednorazowe, polem ścieżek (względem katalogu pracy; w Androidzie bezwzględne) i
  przyciskami „Pobierz wyniki”, „Zatrzymaj bez pobierania” i „Anuluj”; po pobraniu przycisk zatrzymania zmienia nazwę na „Zatrzymaj maszynę” i prowadzi do zwykłego
  potwierdzenia zatrzymania. Maszyna cudzej sesji zatrzymuje się od razu, a okno potwierdzenia podaje polecenie, którym jej właściciel pobierze wyniki
  (`danaco-srodowisko <strefa> pobierz <ścieżki> --do <katalog>`).
- Pobranie: `POST /api/maszyny/wyniki` (`{"serwer","strefa","gniazdo","sciezki"}`, sesja wymagana) prosi brokera o `pobierz` i zapisuje archiwum tar.gz na chwilę w
  `data/wyniki-maszyn/`; odpowiedź niesie jednorazowy klucz pobrania (120 s, ten sam adres) do `GET /api/maszyny/wyniki/plik?t=…`, po którym plik znika. Do 4 niepobranych archiwów
  naraz, jedno zbieranie naraz; osierocone pliki starsze niż 10 minut usuwa kolejne pobranie. Ścieżki: 1–20, bez ścieżek bezwzględnych (poza Androidem), `..` i znaków
  specjalnych powłoki. Każde pobranie, także odmowa, trafia do dziennika akcji (`pobierz-wyniki-maszyny`).

## Witryny
- Lista z plików z ustawienia `strony.pliki_caddy` (tych samych, z których `strony` ustala cele sprawdzania; `wspolne/caddy_odczyt.py` rozwija `import` i snippety): adresy, plik, cel
  (usługa, pliki, stała odpowiedź, przekierowanie). Odczyt niesie też `sciezka_pliku` (pełna ścieżka pliku konfiguracji) i `katalog` (ostatni argument dyrektywy `root`
  witryny z `file_server`, gdy jest ścieżką bez symboli zastępczych); oba są elementami ścieżki z podglądem pliku i eksploratorem. Plik ustawień dla walidacji bierze jednostka Caddy (`danaco-caddy.service` albo `caddy.service`), więc różnice
  między serwerami (ścieżka programu, konto Caddy) nie mają znaczenia.
- Ważność certyfikatu bierze się z wyniku sprawdzania stron tego serwera (`strony`), a gdy go nie ma (inny serwer Danaco, host spoza celów) z połączenia TLS z `127.0.0.1:443` z nazwą
  witryny; witryny `http://`, z adresem IP, wildcardem albo nietypowym portem nie mają sprawdzenia. Próg ostrzeżenia to `strony.certyfikat_dni_ostrzezenie`. Stan serwera nie ma
  sekcji witryn i nie ma osobnego alarmu o certyfikatach: alarm zgłasza wyłącznie `strony`, więc jeden certyfikat to jeden alarm.
- „Przeładuj Caddy”: `caddy validate` na koncie usługi Caddy (to samo sprawdzenie, co przed ponownym uruchomieniem w obszarze Usługi), dopiero potem `systemctl reload`. Gdy programu nie da się
  rozpoznać jako Caddy albo w poleceniu jednostki nie ma pliku ustawień, sprawdzenie nie może się odbyć i przeładowanie jest odrzucone (nie uznaje się go za poprawne).
  Błąd walidacji opisuje `wspolne/caddy_walidacja.py`: plik i wiersz z błędem (z `plik:wiersz` albo `line N` w komunikacie Caddy; względna nazwa głównego pliku zamieniana na pełną
  ścieżkę, `host:port` nie jest miejscem w pliku), opis po polsku znanych komunikatów (brzmienie sprawdzone na Caddy 2.11) i oryginalny komunikat bez dziennika JSON i łańcucha
  importów. Ten sam opis dostaje odmowa przeładowania i odmowa ponownego uruchomienia Caddy w obszarze Usługi.
- „Sprawdź ustawienia”: to samo `caddy validate` bez przeładowania (odczyt `caddy-sprawdzenie`, także na innym serwerze Danaco), wynik pod przyciskami: „Poprawne” z plikiem
  ustawień i czasem albo błąd z wierszem, opisem, elementem ścieżki pliku z błędem (podgląd, eksplorator) i komunikatem Caddy.
- Przejścia przy witrynie (pole odczytu `domeny`: nazwy z adresów bez IP, wildcardów, nazw lokalnych i symboli zastępczych; `adres_strony`: pierwszy taki adres z
  jego schematem i nietypowym portem): „Otwórz stronę” (nowa karta), „Monitoring” (szczegóły celu strony o tym hoście, gdy jest sprawdzany; przy kilku celach cel strony
  głównej) i „Odwiedziny” (przegląd odwiedzin zawężony do domeny).

## Procesy: pełna lista na żądanie
- Blok „Wyszukiwanie procesów” w obszarze Procesy pobiera pełną listę osobnym odczytem `procesy-lista` (`domeny/zarzadzanie/procesy_lista.py`; stan niesie tylko procesy do przejrzenia i największe). Parametry:
  `szukaj` (do 100 znaków; proces musi zawierać każde słowo w nazwie, koncie, poleceniu albo numerze PID, bez rozróżniania wielkości liter), `jadro` (dołącza wątki jądra) i `limit` (do 500 wierszy,
  domyślnie 300). Odpowiedź ma `razem`, `pasuje`, `pokazano`, `ucieto` i wiersze w kształcie procesów ze stanu (ocena zakończenia, grupa, katalog roboczy), od największej pamięci.
- Polecenia są zasłaniane przez `oczysc_polecenie`, potem przez te same wzorce co teksty asystenta (`maskuj_tekst`) i regułę długich ciągów liter i cyfr; szukanie działa na tekście już zasłoniętym,
  więc fragment sekretu niczego nie znajduje. Samo `-p` w poleceniach MySQL zasłania następny argument, o ile nie jest opcją.
- „Zakończ” przy wierszu to ta sama akcja `zakoncz-proces` (liczy `/proc` od nowa, więc działa dla każdego procesu, nie tylko ze stanu); nazwa prowadzi do strony procesu (dla procesu spoza stanu
  dane bierze z pobranej listy), a katalog roboczy ma element ścieżki. Po każdej naprawie lista pobiera się sama z tymi samymi parametrami.

## Dyski
- Punkty montowania (tabela zajętości i Montowania, bez systemów wirtualnych jądra) i katalogi z pomiaru mają element ścieżki z eksploratorem i terminalem.
- Do tabeli zajętości doszły „Montowania” (`findmnt`: punkt, źródło, system plików, opcje z oznaczeniem „Tylko odczyt” i „Bez uruchamiania”, miejsce; domyślnie bez
  systemów wirtualnych jądra, montowania kontenerów i sesji są pominięte i policzone) oraz „Największe katalogi”.
- Pomiar katalogu (`du -x -B1 --max-depth=1`) działa w tle jako osobna jednostka `danaco-diagnostic-du-<id>` (stały opis, bez ścieżki) z `Nice=19`, `IOSchedulingClass=idle`, limitem 90 s (`timeout`)
  i `RuntimeMaxSec`; wynik zapisuje do `/run/danaco-diagnostic/du/<id>.txt`, a strona odpytuje o niego co 2,5 s (`pomiar-start`, `pomiar-wynik`). Katalog wyników ma prawa 0700 (zawiera ścieżki katalogów serwera). Naraz trwa jeden pomiar
  na serwer: sprawdzenie i zapis opisu idą pod wspólnym zamkiem (`flock`), więc dwa jednoczesne starty nie uruchomią dwóch pomiarów. Pliki starsze niż godzina są
  sprzątane przy starcie pomiaru, przy pierwszej próbce stanu po starcie usługi i co 10 minut. Przerwany pomiar jest oznaczony jako niepełny. Start pomiaru trafia do dziennika akcji (`pomiar-katalogu`).
- Pomiar w głąb: przy każdym wierszu wyniku „Zmierz głębiej” (mierzy podkatalog tym samym pomiarem i wpisuje go w pole katalogu), „Otwórz” (eksplorator plików) i „Usuń do kosza”
  (akcja `usun-katalog`, okno potwierdzenia z ryzykiem wysokim, wpis w dzienniku akcji z celem `{"sciezka"}`; po usunięciu pomiar rusza ponownie sam). Nad tabelą
  „Wyżej: <katalog nadrzędny>” i „Otwórz ten katalog”.
- Macierze RAID i zdrowie dysków (blok „Macierze i dyski”, tylko odczyt): sekcja stanu `zdrowie_dyskow` (moduł `zbieracze/zdrowie_dyskow.py`). Macierze z `/proc/mdstat` przy każdej próbce (poziom, członkowie,
  `[n/m] [UU]`, trwająca odbudowa z postępem, ocena `ok`/`uwaga`/`krytyczne`); dyski z `smartctl -j -a` (NVMe: zużycie, zapas bloków, błędy nośnika, ostrzeżenie krytyczne, temperatura z progami; ATA: sektory
  przeniesione i oczekujące), odświeżane co 10 minut, a cały odczyt mieści się w 45 s (dyski, na które zabrakło czasu, są oznaczone jako niesprawdzone z podaną przyczyną i zachowują ostatnią znaną ocenę, tak samo jak dyski z przekroczonym czasem odczytu, więc alarm krytyczny nie znika, ale tylko przez 3 kolejne odczyty i tylko wtedy, gdy sysfs nie pokazuje innego modelu ani numeru seryjnego niż w ostatnim udanym odczycie; w następnym odczycie dyski niesprawne w poprzednim idą na koniec kolejki, a najdawniej badane na początek; odczyt przerwany tylko wyczerpaniem budżetu nie liczy się jako niepowodzenie dysku badanego wcześniej bez zarzutu). Bez programu `smartctl` (danaco-server) strona dostaje z sysfs model, wersję oprogramowania i temperaturę, bez oceny. Alarmy (obszar `dysk`): macierz
  zdegradowana, nieaktywna albo z uszkodzonym dyskiem i dysk w stanie krytycznym (SMART nie przeszedł, ostrzeżenie krytyczne, zapas bloków przy progu, zużycie 100%, temperatura krytyczna) to alarm krytyczny;
  odbudowa sprawnej macierzy to informacja, a dysk z zastrzeżeniami (zużycie od 80%, błędy nośnika, temperatura ponad próg) to ostrzeżenie. Obszar Dyski dostaje znacznik oceny, a przy macierzach RAID 0
  strona przypomina, że nie mają nadmiarowości. Strona niczego nie zmienia na dyskach ani w macierzach.

## Uwierzytelnienia
Obszar „Uwierzytelnienia” (`#/serwer/<serwer>/uwierzytelnienia`, moduł `domeny/zarzadzanie/tokeny_github.py`, odczyt `tokeny-github`, także dla innego serwera Danaco) pokazuje klucze dostępu GitHuba i klucze wdrożeniowe SSH
z katalogu sekretów serwera oraz logowanie `gh` konta Danaco Official: nazwę wpisu, ścieżkę pliku, rodzaj (klucz klasyczny, drobnoziarnisty, aplikacji, logowanie `gh`, klucz SSH), czas zmiany pliku i — na żądanie — wynik sprawdzenia
(ważny albo nie, login konta, zakresy, data wygaśnięcia z nagłówków GitHuba). Wartości kluczy nie trafiają do odpowiedzi, dziennika ani argumentów procesów.
- **Co jest sprawdzane.** Do `api.github.com` idą tylko wartości, które wyglądają na klucz GitHuba (przedrostki `ghp_`, `github_pat_`, `gho_`, `ghs_`, `ghu_`) albo stoją w zmiennej o nazwie klucza GitHuba
  (`GH_TOKEN`, `GITHUB_TOKEN`, `GITHUB_PAT`, `GH_ENTERPRISE_TOKEN`). Inny sekret z tych samych plików ma wynik „Nie sprawdzono” i nie opuszcza serwera.
- **Połączenie SSH z GitHubem** ufa tylko opublikowanym kluczom jego hostów (plik `github-known-hosts` w katalogu stanu) i działa z `StrictHostKeyChecking=yes`.
- **Odnowienie** robi się poza stroną (GitHub, `gh auth refresh` w terminalu serwera): strona nie przechowuje sekretów GitHuba. Klucze dostępu kont modelu i ich przełączanie są w widoku Konta modelu ([opis](obsluga-strony.md#konta-modelu)).

Mapa modułów domeny zarządzania serwerem: `app/danaco_diagnostic/domeny/zarzadzanie/README.md`.
