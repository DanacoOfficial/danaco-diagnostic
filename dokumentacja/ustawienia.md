# Ustawienia (`ustawienia.json`)
Brak pola = wartość domyślna; nieznane pole albo błąd wartości = usługa nie startuje (powód w dzienniku). Lista pól i sekcji jest generowana
z `app/testy/kontraktowe/kontrakt/ustawienia-pola.json`.

## Pola i sekcje
<!-- generowane: ustawienia-pola -->

*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/ustawienia-pola.json` poleceniem `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*

Plik `ustawienia.json` zna 35 pól najwyższego poziomu. Pole spoza tej listy w pliku ustawień zatrzymuje start usługi (powód w dzienniku); pola wycofane są przyjmowane i ignorowane, a instalator usuwa je z żywych ustawień.

### Pola najwyższego poziomu

| Pole | Rodzaj |
|---|---|
| `adres_publiczny` | wartość |
| `adresy_strony` | wartość |
| `asystent` | sekcja |
| `co_ile_s` | sekcja |
| `danaco_config` | sekcja |
| `email_wlasciciela` | wartość |
| `gniazdo_caddy` | wartość |
| `grupa_caddy` | wartość |
| `haslo_modul` | wartość |
| `katalog_logow` | wartość |
| `katalog_stanu` | wartość |
| `klucz_serwerow` | wartość |
| `konfiguracja_git` | sekcja |
| `konfiguracje_claude` | wartość |
| `konto_dodawania_serwerow` | wartość |
| `kosz` | wartość |
| `nasluch` | wartość |
| `odwiedziny` | sekcja |
| `poczta` | sekcja |
| `port` | wartość |
| `port_caddy` | wartość |
| `profil` | wartość |
| `progi` | sekcja |
| `rm_kosz` | wartość |
| `sasiedzi` | sekcja |
| `serwer` | wartość |
| `serwer_akcji` | wartość |
| `sesje` | wartość |
| `siec` | sekcja |
| `srodowiska_kod` | wartość |
| `strony` | sekcja |
| `uslugi_restart` | wartość |
| `wyjscie` | wartość |
| `zapomniane` | sekcja |
| `zarzadzanie_poczta` | sekcja |

### Pola sekcji
Zapis `[]` po nazwie oznacza listę obiektów, a kropka — sekcję w sekcji.

| Sekcja | Pola |
|---|---|
| `asystent` | `code_cli`, `katalog_roboczy`, `miejsce`, `mowa`, `program`, `tokeny`, `uzytkownik`, `wlaczony` |
| `asystent.mowa` | `ffmpeg`, `ffmpeg_serwer`, `glos`, `glos_domyslny`, `google_klucz`, `limit_czasu_s`, `model_rozpoznawania`, `mowa_serwer`, `piper`, `python_rozpoznawania`, `ukryte`, `uzytkownik`, `wlaczona` |
| `co_ile_s` | `kosz`, `probka`, `sasiedzi`, `strona` |
| `danaco_config` | `co_ile_skanu_kodu_s`, `katalogi_kodu`, `korzen`, `magazyn`, `poziom_alarmow`, `program`, `przechwytywanie`, `publikacja`, `retencja_dni`, `znaczniki_prob` |
| `danaco_config.publikacja` | `galaz`, `gh_config_dir`, `klucz_ssh`, `wlaczona`, `zdalne` |
| `konfiguracja_git` | `autor_email`, `autor_nazwa`, `katalog` |
| `odwiedziny` | `adresy_wewnetrzne`, `aliasy`, `co_ile_s`, `etapy_testowe`, `geolokalizacja`, `katalog_danych`, `katalogi_dziennikow`, `konfiguracje_caddy`, `pomijaj_adresy_logowania`, `przerwa_wizyty_min`, `retencja_dni`, `search_console`, `techniczne`, `testowe`, `uslugi`, `witryny`, `wlaczone`, `zaparkowane`, `zmiany_zrodla` |
| `odwiedziny.search_console` | `klucz`, `opoznienie_dni`, `uzupelnienie_dni`, `wlasciwosci` |
| `poczta` | `nadawca`, `plik_hasla`, `port`, `serwer` |
| `progi` | `dysk_proc`, `inody_proc`, `obciazenie_na_watek`, `pamiec_dostepna_proc`, `psi_cpu_some10`, `psi_io_full10`, `psi_pamiec_full10`, `sasiad_brak_s`, `swap_proc`, `wg_uzgodnienie_s`, `wymiana_strony_na_s` |
| `sasiedzi[]` | `adresy`, `serwer`, `ssh`, `ssh_konfiguracja`, `ssh_konto`, `wylaczony` |
| `siec` | `monitoring_json`, `nazwy_peerow`, `publiczny`, `vrack`, `wireguard` |
| `strony` | `adresy_wlasne`, `agent`, `certyfikat_dni_ostrzezenie`, `co_ile_s`, `dodatkowe`, `dopuszczone_sieci_dns`, `grupy`, `limit_czasu_s`, `nadpisania`, `nazwa_ehlo`, `odstep_poczty_s`, `odstep_ponowien_s`, `odswiezanie_celow_s`, `pliki_caddy`, `poczta_porty_dodatkowe`, `poczta_porty_oczekiwane`, `ponowienia`, `potwierdzenia`, `potwierdzenia_uwagi`, `prog_skupienia`, `resolwery`, `rownolegle`, `wlaczone`, `wolna_odpowiedz_ms`, `wylaczone` |
| `strony.dodatkowe[]` | `adres`, `grupa`, `host`, `kody`, `nazwa`, `port`, `protokol`, `przekierowanie`, `tresc`, `typ` |
| `strony.nadpisania[]` | `grupa`, `host`, `kody`, `nazwa`, `poziom_maks`, `przekierowanie`, `tresc` |
| `zapomniane` | `cpu_maks_proc`, `wiek_min_h`, `wzorce` |
| `zarzadzanie_poczta` | `adres_api`, `plik_hasla`, `plik_tokenu_cloudflare`, `serwer`, `uzytkownik` |

### Pola wycofane

| Sekcja | Pola |
|---|---|
| najwyższy poziom | `kosz_zakres`, `kosz_wyjatki`, `uslugi_chronione`, `uslugi_bez_zatrzymania`, `uslugi_bez_uruchomienia`, `kontenery_chronione`, `zadania_chronione` |
| `asystent` | `claude`, `mcp_programy`, `model`, `wysilek`, `limit_czasu_s`, `maks_krokow` |

<!-- koniec -->

## Znaczenie pól
| Pole | Znaczenie |
|---|---|
| `serwer`, `serwer_akcji` | nazwa tego serwera i serwera przyjmującego hasło (serwer naprawczy; wartości startowe wskazują danaco-server; ten sam serwer na wszystkich) |
| `adres_publiczny` | publiczny adres strony (np. `https://diagnostyka.danaco-group.pl`): z niego wynika nazwa hosta dla kluczy dostępu (WebAuthn działa tylko pod tym adresem) i link w e-mailach (`<adres_publiczny>/?reset=<bilet>`); bez pola logowanie kluczem dostępu jest niedostępne |
| `email_wlasciciela` | adres e-mail właściciela na start (profil `wlasciciel.json` może go zmienić): dostaje kody logowania, alarmy i wiadomości o resecie hasła; jest też domyślnym adresem autora zatwierdzeń w `konfiguracja_git` |
| `gniazdo_caddy`, `grupa_caddy` | wejście Caddy przez gniazdo uniksowe (`/run/danaco-diagnostic/caddy.sock`, prawa 0660, grupa `grupa_caddy`, domyślnie `caddy`): łączy się z nim tylko Caddy, więc inne procesy serwera nie podadzą fałszywego `X-Forwarded-For`; bez `gniazdo_caddy` usługa nie ma wejścia z Caddy |
| `port_caddy` | dawne wejście TCP Caddy (127.0.0.1:9182) jest wycofane: ustawienia przyjmują już tylko `null` |
| `katalog_stanu` | katalog stanu bieżącego (`stan.json`, `trend.json`, `nonce`, gniazda trwałego połączenia SSH); domyślnie `/run/danaco-diagnostic` |
| `klucz_serwerow` | plik wspólnego klucza serwerów do podpisów poleceń między serwerami (64 znaki szesnastkowe, prawa 0600); domyślnie `<sekrety>/servers-key` |
| `konto_dodawania_serwerow` | konto tego serwera, którym program łączy się z dodawanym serwerem (instalacja zdalna); bez pola dodawanie serwerów ze strony jest wyłączone |
| `poczta` | wysyłka e-maili przez pocztę firmową: `serwer`, `port`, `nadawca` (`noreply@danaco-group.pl`), `plik_hasla` (prawa 0600); bez sekcji program nie wysyła wiadomości |
| `zarzadzanie_poczta` | zarządzanie pocztą przez API serwera pocztowego Stalwart: `serwer`, `adres_api` (domyślnie `http://127.0.0.1:2580`), `uzytkownik` (użytkownik API Stalwarta, nie konto systemu), `plik_hasla`, `plik_tokenu_cloudflare` (klucz dostępu do Cloudflare dla przekazywania poczty) |
| `profil` | plik profilu właściciela (adres e-mail, urządzenia z kluczami publicznymi, subskrypcje powiadomień push); domyślnie `<sekrety>/wlasciciel.json` (prawa 0600) |
| `rm_kosz` | nakładka `rm` tego serwera, która przenosi do kosza; eksplorator plików usuwa tylko przez nią, a bez niej każde usunięcie jest trwałe i wymaga osobnego potwierdzenia |
| `strony` | sprawdzanie stron i usług firmy z zewnątrz; bez sekcji sprawdzanie jest wyłączone (`wlaczone`, domyślnie `false`). Cele pochodzą z konfiguracji Caddy (`pliki_caddy`) oraz z `dodatkowe` i `nadpisania`; rytm i odporność na chwilowe błędy: `co_ile_s` (120), `odswiezanie_celow_s`, `limit_czasu_s`, `rownolegle`, `ponowienia`, `odstep_ponowien_s`, `wolna_odpowiedz_ms`; alarmy: `potwierdzenia`, `potwierdzenia_uwagi`, `certyfikat_dni_ostrzezenie`, `prog_skupienia`; poczta: `poczta_porty_oczekiwane`, `poczta_porty_dodatkowe`, `nazwa_ehlo`, `odstep_poczty_s`; reszta: `grupy`, `wylaczone`, `resolwery`, `dopuszczone_sieci_dns`, `adresy_wlasne`, `agent`. Pełna lista pól sekcji jest w tabeli „Pola sekcji” wyżej, a opis działania w [Odwiedzinach i stronach](kontrole-i-powiadomienia.md) |
| `wyjscie` | jedyne miejsce ścieżki katalogu wyjścia (program `app/`, dane `data/`, strona, opis); w układzie danaco-services `/<serwer>/danaco-services/danaco-diagnostic` |
| `katalog_logow` | dziennik akcji naprawczych poza katalogiem wyjścia (domyślnie brak = `<wyjscie>/logs`); instalator wpisuje `/<serwer>/danaco-services/logs/danaco-diagnostic/production` i przenosi tam dotychczasowe pliki `akcje-*.jsonl`; starsza wersja programu nie zna tego pola (narzędzie wydań usuwa je przed cofnięciem) |
| `port`, `nasluch` | port (9180; 8960 należy do Nexus One) i adresy IPv4 nasłuchu |
| `adresy_strony` | adresy, pod którymi strona szuka usługi (kolejność: lokalny, nexus, server); są też dozwolonymi źródłami CORS |
| `sasiedzi` | pozostałe serwery Danaco: `serwer`, `adresy` (HTTP przez tunel danaco-vrack), `ssh` (alias zapasowy), `ssh_konto`; serwer naprawczy ma na liście wszystkie pozostałe, bez listy w kodzie programu |
| `haslo_modul` | plik `haslo.py` (tylko serwer naprawczy; `null` na pozostałych serwerach) |
| `srodowiska_kod` | kod brokera maszyn wirtualnych (`null` tam, gdzie nie ma stref) |
| `kosz`, `sesje` | katalogi kosza i sesji Claude |
| `konfiguracje_claude` | wzorce glob katalogów konfiguracji Claude Code poza domami kont (profile Code CLI aplikacji); domyślnie `<katalog serwera>/danaco-projects/*/environments/*/*/data/claude-profil[/konta/*]` (etapy Nexusa 1.0 i 2.0) oraz `<katalog serwera>/danaco-projects/*/*/*/*/dane/claude-profil[/konta/*]` |
| `konfiguracja_git` | repozytorium konfiguracji pokazywane i zmieniane ze strony: `katalog` (domyślnie `/<serwer>/danaco-config`), `autor_nazwa` (domyślnie „Danaco Admin”) i `autor_email` (domyślnie `email_wlasciciela`, a bez niego `noreply@danaco-group.pl`) — autor każdego zatwierdzenia zrobionego ze strony |
| `siec` | `publiczny`, `vrack`, `wireguard` (nazwy interfejsów), `monitoring_json` (opcjonalna ścieżka pliku stanu zewnętrznego monitoringu sieci; domyślnie brak, bo żaden program Danaco go nie tworzy; nieistniejący plik nie daje alarmu ani błędu, sekcja `monitoring_sieci` jest wtedy `null`), `nazwy_peerow` (adres → nazwa) |
| `uslugi_restart` | wzorce `fnmatch` usług własnych (np. `danaco-*.service`): pokazywane na liście także wtedy, gdy są zatrzymane |
| `kosz_zakres`, `kosz_wyjatki`, `uslugi_chronione`, `uslugi_bez_zatrzymania`, `uslugi_bez_uruchomienia`, `kontenery_chronione`, `zadania_chronione` | wycofane (decyzja D-117): program nie blokuje akcji z żadnej listy, a krytyczność (ostrzeżenie w oknie) wynika z wbudowanej listy w `wspolne/krytyczne.py`. Klucze w pliku ustawień są martwe (przyjmowane i ignorowane); `danaco-diagnostic-zainstaluj` usuwa je z żywych ustawień |
| `zapomniane` | `wiek_min_h`, `cpu_maks_proc`, `wzorce` (wyrażenia regularne) procesów prób |
| `progi` | pary [ostrzeżenie, krytyczny] dla alarmów (`dysk_proc`, `inody_proc`, `pamiec_dostepna_proc`, `swap_proc`, `psi_*`, `obciazenie_na_watek`, `wymiana_strony_na_s`, `sasiad_brak_s`, `wg_uzgodnienie_s`) |
| `co_ile_s` | `probka`, `strona`, `sasiedzi`, `kosz` |
| `asystent` | asystent AI (domyślnie wyłączony; tylko serwer naprawczy): `wlaczony`, `uzytkownik` (konto, na którym działa asystent; bez wartości domyślnej — wybiera je ekran Dostępy, a włączony asystent bez konta zatrzymuje start usługi; `root` jest dopuszczalne; ścieżki domowe, klucze, `sudo` i SSH pochodzą z tego konta), `code_cli` (polecenie miejsc Code CLI, domyślnie `/usr/local/sbin/danaco-code-cli`), `miejsce` (miejsce Code CLI asystenta, domyślnie `danaco-official/asystent`; program, model, wysiłek, limit kroków, MCP, zmienne, konto i limit czasu jednostki pochodzą z niego), `tokeny` (katalog plików z kluczami dostępu kont Claude właściciela, po jednym na plik; usługa czyta tylko ich nazwy i treść wybranego), `katalog_roboczy` (`/run/danaco-diagnostic/asystent`), `program` (nakładka uruchamiana na koncie asystenta), `mowa` (`wlaczona`, `uzytkownik` konto lokalnych programów mowy bez uprawnień administratora, `google_klucz` plik klucza API Google Cloud z Nexusa, `glos_domyslny`, `ffmpeg` (polecenie programu), `ffmpeg_serwer` (nazwa sąsiada z listy `sasiedzi` z kluczem `ssh`, na którym działa `ffmpeg`; pusta = lokalnie; na serwerze bez narzędzi programy są tylko na danaco-nexus), `mowa_serwer` (nazwa sąsiada jak wyżej, na którym działa zapasowa mowa lokalna: rozpoznawanie i Piper; pusta = na tym serwerze; ścieżki poniżej dotyczą wtedy sąsiada), `python_rozpoznawania`, `model_rozpoznawania`, `piper`, `glos`, `ukryte`, `limit_czasu_s` 90) |
| `odwiedziny` | statystyki odwiedzin (domyślnie wyłączone): `wlaczone`, `katalog_danych` (domyślnie `<wyjscie>/data/odwiedziny`), `katalogi_dziennikow` (`/<serwer>/danaco-services/logs`), `konfiguracje_caddy` (`/etc/caddy/Caddyfile`), hierarchia domen: `witryny` (wzorce hostów grupy „witryny”: www.danaco-group.pl, e-kancelaria.app, danaco-lex.pl, danaco-nexus.pl, nexus.danaco-nexus.pl), `aliasy` (obiekt alias → host docelowy: przekierowania `www` i dawne domeny), `uslugi` (obiekt host → domena nadrzędna dla usług, których domeny nie widać w nazwie, np. nexus.mail.pl), `techniczne` (wzorce: autoconfig, autodiscover, mta-sts, api, mcp, diagnostyka), `zaparkowane`, `testowe` (wzorce adresów) i `etapy_testowe` (nazwy etapów dzienników) dla grupy „testowe”; host spoza tych list to usługa, `zmiany_zrodla` (lista obiektów `witryna`, `od`, `opis`: zmiany sposobu zbierania danych, np. Cloudflare przed e-kancelaria.app od 2026-10-07, pokazywane jako uwaga przy porównaniu okresów przez tę datę; wartości domyślne są w kodzie, a pliki startowe serwerów tych pól nie powtarzają, bo starsza wersja programu odrzuca nieznane pola), `przerwa_wizyty_min` (30), `retencja_dni` (90), `co_ile_s` (120), `geolokalizacja` (true), `search_console` (`klucz`, `wlasciwosci`, `uzupelnienie_dni` 486, `opoznienie_dni` 3; tylko serwer naprawczy), `adresy_wewnetrzne` (sieci i adresy ruchu własnego: domyślnie tunel 10.77.0.0/24 oraz publiczne IPv4 i IPv6 serwerów Danaco; zakresy prywatne i pętli zwrotnej są rozpoznawane zawsze), `pomijaj_adresy_logowania` (domyślnie true: adresy, z których właściciel zalogował się do diagnostyki w ostatnich 30 dniach, to ruch własny) |
| `danaco_config` | zakładka Danaco Config ([opis](danaco-config.md)): `korzen` (repozytorium `danaco-config`, domyślnie `/<serwer>/danaco-config`), `magazyn` (magazyn Code CLI, `/<serwer>/danaco-services/code-cli`), `program` (`/usr/local/sbin/danaco-code-cli`), `katalogi_kodu` (katalogi z projektami do przeszukania, domyślnie `/<serwer>/danaco-projects`), `przechwytywanie` (wątek wychwytywania uruchomień Claude, domyślnie `true`), `co_ile_skanu_kodu_s` (6 h; 600 s – 7 dni), `retencja_dni` (dziennik uruchomień, 30; 1–365), `poziom_alarmow` (`krytyczny`, `ostrzezenie` — domyślnie, `informacja`, `wylaczone`: poziom alarmów zgodności i kodu; alarmy wersji Code CLI zostają krytyczne), `znaczniki_prob` (przedrostki katalogów konfiguracji prób `danaco-code-cli`), `publikacja` (`wlaczona` — domyślnie `false`, `zdalne` `origin`, `galaz` `main`, `gh_config_dir` — katalog konfiguracji `gh` z poświadczeniami do `git push`/`git pull` przez HTTPS, `klucz_ssh` — klucz wdrożeniowy repozytorium dla zdalnego adresu ssh, czytelny dla konta usługi; `GIT_SSH_COMMAND` ma pierwszeństwo przed `core.sshCommand` z repozytorium) |
