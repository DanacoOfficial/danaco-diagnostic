# app/danaco_diagnostic

## Cel
Pakiet Pythona usługi `danaco-diagnostic`: zbieranie stanu serwera, odpytywanie drugiego serwera, API HTTP, akcje
naprawcze z hasłem właściciela i generowanie `index.html`. Pola stanu, API i reguły akcji opisuje rozdział „Stan i API”
w `README.md` katalogu diagnostyki.

Kod ma układ warstwowy: `rdzen/` (warstwa 0) → `ustawienia/` (1) → `wspolne/` i `interfejs/` (2) → `zbieracze/` (3) → `domeny/<domena>/` (4)
→ `akcje/` (5) → `http/` (6) → `usluga/` i `polecenia/` (7); import idzie tylko w dół, a inną domenę importuje się wyłącznie przez jej
`__init__.py` (pilnują tego `testy/architektura/test_warstwy.py` i `test_cykle.py`; zamrożone w nich naruszenia i cykle mają tylko znikać).
Projekt docelowy i miejsce każdego modułu: `docs/audyt-2026-10-18/P0-projekt-architektury.md` (rozdz. B i C). Po fali 1 gotowe są
podpakiety `rdzen/`, `ustawienia/`, `wspolne/`, `interfejs/`, `zbieracze/` i `domeny/` (19 domen). W korzeniu pakietu zostały aliasy zgodności
dawnych adresów modułów (172 pliki) oraz siedem modułów, które rozbija fala 2: `serwer.py` na `http/`, `usluga.py` na `usluga/`,
`akcje.py` z `akcje_zarzadzania.py`, `odczyty_zarzadzania.py` i `historia_napraw.py` na `akcje/` oraz `sprawdzenie.py` razem z poleceniami
z `__main__.py` na `polecenia/`.

## Kto korzysta
`danaco-diagnostic.service` (`python3 -m danaco_diagnostic usluga`), polecenie `danaco-diagnostic` z 15 podpoleceniami:
`usluga`, `stan`, `strona`, `wykonaj-podpisane`, `sprawdz`, `code-cli-sessions-dry-run`, `koszty`, `pliki`, `poczta`, `zadania-szczegoly`, `zarzadzanie-odczyt`, `aktualizuj`, `odwiedziny`, `dostep-komputera`, `asystent`
(opis każdego: `danaco-diagnostic <podpolecenie> --help`), testy w `../testy/`.

## Wykaz
Podpakiety mają własne README z wykazem plików i tam leży opis każdego modułu. W korzeniu pakietu zostają pliki startowe, moduły czekające na
rozbicie w fali 2 i aliasy zgodności dawnych adresów (tabele niżej).

### Pliki startowe i podpakiety
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | opis pakietu i reeksport wersji programu, wersji kontraktu i nazwy usługi z `rdzen/wersja.py` | administrator | tak |
| `__main__.py` | polecenia `danaco-diagnostic`: `usluga`, `stan`, `strona`, `wykonaj-podpisane`, `sprawdz`, `code-cli-sessions-dry-run`, `koszty`, `pliki`, `poczta`, `zadania-szczegoly`, `zarzadzanie-odczyt`, `aktualizuj`, `odwiedziny`, `dostep-komputera`, `asystent`; w fali 2 podpolecenia przechodzą do `polecenia/`, a plik zostaje wejściem `python3 -m danaco_diagnostic` | administrator | tak |
| `rdzen/` | warstwa 0: hierarchia wyjątków (`BladProgramu`, `BladAkcji` i `BladPliku` jako odmowy dla strony, `BladZrodla`, `BladPolecenia`, `BladLimituCzasu`, `BladUstawien`), dziennik, zapis atomowy plików, kontekst próbki stanu (z wstrzykniętymi sekcjami stron i konfiguracji Code CLI), czas, teksty, polecenia bez powłoki, maskowanie sekretów, uprawnienia i pamięć procesu, opis akcji, adresy IP, wersja — opis w `rdzen/README.md` | administrator | tak |
| `ustawienia/` | warstwa 1: model pliku `ustawienia.json`, wartości domyślne i kontrakt pól, walidacja, wczytanie, scalanie przy instalacji — opis w `ustawienia/README.md` | administrator | tak |
| `wspolne/` | warstwa 2: dostęp do systemu (systemd, Caddy, DNS, WireGuard, ACL, git, SMTP, polecenia poza sandboxem), ścieżki i zasady kosza eksploratora plików oraz wiedza o Danaco niezależna od domeny (obiekty krytyczne, opisy usług, harmonogramy, konta kluczy dostępu) — opis w `wspolne/README.md` | administrator | tak |
| `interfejs/` | warstwa 2: składanie strony z `szablon/` według manifestu (`skladanie.py`, `manifest.py`, `katalog_komponentow.py`), generator `index.html` z osadzonym stanem i polityką treści (`strona.py`), pliki aplikacji instalowanej i pakiety edytora oraz terminala (`aplikacja.py`) — opis w `interfejs/README.md` | administrator | tak |
| `zbieracze/` | warstwa 3: zbieracze stanu serwera — jedna sekcja stanu na moduł (`SEKCJE` w `__init__.py` wylicza kolejność), złożenie stanu serwera i stanu zbiorczego (`stan.py`), trend, alarmy z historią i wyciszeniami, kontrole aplikacji — opis w `zbieracze/README.md` | administrator | tak |
| `domeny/` | warstwa 4: 19 domen — `wlasciciel`, `serwery`, `pliki`, `terminal`, `zarzadzanie`, `aktualizacje`, `alarmy`, `strony`, `odwiedziny`, `poczta`, `asystent`, `repozytorium_konfiguracji`, `konfiguracja_code_cli`, `konta_modelu`, `koszty`, `zlecenia`, `wydania`, `dostepy`, `danaco_too`; każda ma własne README z wykazem modułów — opis w `domeny/README.md` | administrator | tak |
| `akcje/` | warstwa 5, powstaje w fali 2 przez rozbicie `akcje.py`: rejestr modułów akcji (`rejestr.py`), walidatory celu (`cele.py`), przygotowanie i wykonanie akcji z blokadami i dziennikiem (`wykonanie.py`), wykonanie na drugim serwerze (`zdalnie.py`), odczyty zarządzania (`odczyty.py`) i historia napraw (`historia_napraw.py`); logika akcji leży w modułach domen — opis w `akcje/README.md` | administrator | tak |
| `http/` | warstwa 6, powstaje w fali 2 przez rozbicie `serwer.py`: gniazdo i limity połączeń (`serwer.py`, `limity.py`), obsługa żądania (`obsluga.py`, `zadanie.py`), kody błędów (`bledy.py`), rejestr tras z deklaracją sesji, źródła i limitu treści (`rejestr_tras.py`) oraz trasy po domenach (`trasy/`) — opis w `http/README.md` | administrator | tak |
| `usluga/` | warstwa 7, powstaje w fali 2 przez rozbicie `usluga.py`: klasa `Usluga` (`__init__.py`), kompozycja współpracowników (`kompozycja.py`), żywe ustawienia (`ustawienia_zywe.py`), pętle wątków (`watki.py`), próbka stanu (`probka.py`) i watchdog systemd (`watchdog.py`) — opis w `usluga/README.md` | administrator | tak |
| `polecenia/` | warstwa 7, powstaje w fali 2: parser i 15 podpoleceń (jeden moduł na podpolecenie) oraz samokontrola instalacji (`sprawdzenie.py`) — opis w `polecenia/README.md` | administrator | tak |

### Moduły czekające na rozbicie w fali 2
Do czasu scalenia fali 2 leżą w korzeniu pakietu; po rozbiciu dawny plik zostaje aliasem zgodności.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `akcje.py` | zamknięta lista akcji: walidacja, opis dla okna potwierdzenia, wykonanie — docelowo `akcje/` (`wykonanie.py`, `cele.py`, `zdalnie.py`; ścieżka `danaco_diagnostic.akcje` zostaje) | administrator | do fali 2 |
| `akcje_zarzadzania.py` | rejestr akcji zarządzania serwerem (konta, zapora, kontenery, Caddy, sesje Claude, katalogi dysku) dla modułu `akcje` — docelowo `akcje/rejestr.py` | administrator | do fali 2 |
| `historia_napraw.py` | historia napraw z dziennika akcji: wybór napraw, filtr akcji, serwera i wyniku, łączenie serii operacji kosza w jeden wpis (`GET /api/akcje/dziennik`) — docelowo `akcje/historia_napraw.py` | administrator | do fali 2 |
| `odczyty_zarzadzania.py` | rejestr odczytów obszarów zarządzania na żądanie; lokalnie albo przez SSH (`zarzadzanie-odczyt -`, zlecenie na stdin) — docelowo `akcje/odczyty.py` | administrator | do fali 2 |
| `serwer.py` | serwer HTTP: trasy, CORS, nagłówki, ograniczenie połączeń — docelowo `http/` (`serwer.py`, `obsluga.py`, `trasy/`; ścieżka `danaco_diagnostic.serwer` zostaje aliasem) | administrator | do fali 2 |
| `sprawdzenie.py` | samokontrola instalacji (`sprawdz`) — docelowo `polecenia/sprawdzenie.py` | administrator | do fali 2 |
| `usluga.py` | wątki zbierania, sąsiadów i strony, serwery HTTP, watchdog systemd (zgłasza się, dopóki zbieranie robi postęp) — docelowo `usluga/__init__.py` (ścieżka `danaco_diagnostic.usluga.Usluga` zostaje) | administrator | do fali 2 |

### Aliasy zgodności
Dawny adres modułu przeniesionego do podpakietu zostaje plikiem o stałej treści: jego docstring zaczyna się od „Alias zgodności…”, a plik podmienia się
w `sys.modules` na moduł przeniesiony, więc `from . import eksplorator` i `mock.patch("danaco_diagnostic.eksplorator.x")` wskazują ten sam
obiekt co nowy adres (pilnuje tego `testy/architektura/test_aliasy.py`). Aliasy znikają w etapie 5 migracji, gdy importy przejdą na nowe adresy.
Alias `kosz_wpisy.py` dokłada do modułu wpisów jeszcze nazwy z `domeny/pliki/kosz_operacje.py`, bo dawny moduł obejmował też operacje kosza.

| Alias w korzeniu pakietu | Moduł (nowy adres) |
|---|---|
| `acl_posix.py` | `wspolne/acl_posix.py` |
| `adresy_wlasciciela.py` | `domeny/wlasciciel/adresy_wlasciciela.py` |
| `agenci.py` | `domeny/odwiedziny/agenci.py` |
| `akcje_zadan.py` | `domeny/zarzadzanie/zadania_akcje.py` |
| `aktualizacje.py` | `zbieracze/aktualizacje.py` |
| `alarmy.py` | `zbieracze/alarmy.py` |
| `aplikacja.py` | `interfejs/aplikacja.py` |
| `archiwum_zip.py` | `domeny/pliki/archiwum_zip.py` |
| `asystent.py` | `domeny/asystent/usluga.py` |
| `asystent_miejsce.py` | `domeny/asystent/miejsce.py` |
| `asystent_mowa.py` | `domeny/asystent/mowa.py` |
| `asystent_polecenia.py` | `domeny/asystent/polecenia.py` |
| `asystent_proces.py` | `domeny/asystent/proces.py` |
| `asystent_rozmowy.py` | `domeny/asystent/rozmowy.py` |
| `asystent_ustawienia.py` | `domeny/asystent/ustawienia.py` |
| `asystent_zalaczniki.py` | `domeny/asystent/zalaczniki.py` |
| `caddy_odczyt.py` | `wspolne/caddy_odczyt.py` |
| `caddy_walidacja.py` | `wspolne/caddy_walidacja.py` |
| `cbor.py` | `domeny/wlasciciel/cbor.py` |
| `cloudflare_poczta.py` | `domeny/poczta/cloudflare.py` |
| `config_accounts.py` | `domeny/konta_modelu/konta.py` |
| `config_accounts_akcje.py` | `domeny/konta_modelu/akcje.py` |
| `config_accounts_oauth.py` | `domeny/konta_modelu/oauth.py` |
| `config_akcje.py` | `domeny/konfiguracja_code_cli/akcje.py` |
| `config_git.py` | `domeny/konfiguracja_code_cli/git_zapis.py` |
| `config_historia.py` | `domeny/konfiguracja_code_cli/miejsca/historia.py` |
| `config_hooki_zainstalowane.py` | `domeny/konfiguracja_code_cli/hooki/zainstalowane.py` |
| `config_hooks.py` | `domeny/konfiguracja_code_cli/hooki/reguly.py` |
| `config_hooks_akcje.py` | `domeny/konfiguracja_code_cli/hooki/akcje.py` |
| `config_instrukcje.py` | `domeny/konfiguracja_code_cli/zasoby/instrukcje.py` |
| `config_katalog.py` | `domeny/konfiguracja_code_cli/miejsca/katalog.py` |
| `config_kod.py` | `domeny/konfiguracja_code_cli/uruchomienia/kod.py` |
| `config_limits.py` | `domeny/koszty/limity.py` |
| `config_mcp.py` | `domeny/konfiguracja_code_cli/zasoby/mcp.py` |
| `config_nakladka.py` | `domeny/konfiguracja_code_cli/miejsca/nakladka.py` |
| `config_nowe_miejsce.py` | `domeny/konfiguracja_code_cli/miejsca/nowe_miejsce.py` |
| `config_podagenci.py` | `domeny/konfiguracja_code_cli/zasoby/podagenci.py` |
| `config_polityka.py` | `domeny/konfiguracja_code_cli/zasoby/polityka.py` |
| `config_proba.py` | `domeny/konfiguracja_code_cli/zasoby/proba.py` |
| `config_przechwytywanie.py` | `domeny/konfiguracja_code_cli/uruchomienia/przechwytywanie.py` |
| `config_raport.py` | `domeny/konfiguracja_code_cli/uruchomienia/raport.py` |
| `config_rejestr.py` | `domeny/konfiguracja_code_cli/miejsca/rejestr.py` |
| `config_rozpoznanie.py` | `domeny/konfiguracja_code_cli/uruchomienia/rozpoznanie.py` |
| `config_uruchomienia.py` | `domeny/konfiguracja_code_cli/uruchomienia/dziennik_uruchomien.py` |
| `config_usluga.py` | `domeny/konfiguracja_code_cli/serwis.py` |
| `config_wersje.py` | `domeny/konfiguracja_code_cli/uruchomienia/wersje.py` |
| `config_zakres.py` | `domeny/konfiguracja_code_cli/zasoby/zakres.py` |
| `config_zapis.py` | `domeny/konfiguracja_code_cli/miejsca/zapis.py` |
| `config_zasoby.py` | `domeny/konfiguracja_code_cli/zasoby/potok.py` |
| `config_zgodnosc.py` | `domeny/konfiguracja_code_cli/uruchomienia/zgodnosc.py` |
| `config_zmiany.py` | `domeny/konfiguracja_code_cli/miejsca/zmiany.py` |
| `config_zmienne_danaco.py` | `domeny/konfiguracja_code_cli/zasoby/zmienne_danaco.py` |
| `costs.py` | `domeny/koszty/koszty.py` |
| `danaco_code_cli_sessions.py` | `domeny/zarzadzanie/sesje_code_cli.py` |
| `danaco_too.py` | `domeny/danaco_too/danaco_too.py` |
| `dns_publiczny.py` | `wspolne/dns_publiczny.py` |
| `dodawanie_serwerow.py` | `domeny/serwery/dodawanie_serwerow.py` |
| `dostep.py` | `domeny/zarzadzanie/dostep.py` |
| `dostep_tunel.py` | `domeny/serwery/dostep_tunel.py` |
| `dostepy.py` | `domeny/dostepy/model.py` |
| `dostepy_akcje.py` | `domeny/dostepy/akcje.py` |
| `dostepy_klucze.py` | `domeny/dostepy/klucze.py` |
| `dostepy_skutki.py` | `domeny/dostepy/skutki.py` |
| `dyski_szczegoly.py` | `domeny/zarzadzanie/dyski_szczegoly.py` |
| `dziennik.py` | `rdzen/dziennik.py` |
| `dziennik_systemowy.py` | `domeny/zarzadzanie/dziennik_systemowy.py` |
| `dzienniki_caddy.py` | `domeny/odwiedziny/dzienniki_caddy.py` |
| `eksplorator.py` | `domeny/pliki/eksplorator.py` |
| `etapy_code_cli.py` | `domeny/konfiguracja_code_cli/etapy.py` |
| `fail2ban.py` | `domeny/zarzadzanie/fail2ban.py` |
| `geolokalizacja.py` | `domeny/odwiedziny/geolokalizacja.py` |
| `git_repozytorium.py` | `wspolne/git_repozytorium.py` |
| `harmonogram.py` | `wspolne/harmonogram.py` |
| `historia_alarmow.py` | `zbieracze/historia_alarmow.py` |
| `historia_sciezki.py` | `domeny/pliki/historia_sciezki.py` |
| `hook_engine.py` | `domeny/konfiguracja_code_cli/hooki/adapter.py` |
| `jednostki.py` | `wspolne/jednostki_systemd.py` |
| `katalog_terminala.py` | `domeny/pliki/katalog_terminala.py` |
| `klucze_dostepu.py` | `domeny/wlasciciel/klucze_dostepu.py` |
| `klucze_ssh.py` | `domeny/zarzadzanie/klucze_ssh.py` |
| `konta_bezpieczenstwo.py` | `domeny/zarzadzanie/konta_bezpieczenstwo.py` |
| `konta_serwera.py` | `domeny/zarzadzanie/konta_serwera.py` |
| `kontekst.py` | `rdzen/kontekst.py` |
| `kontenery.py` | `zbieracze/kontenery.py` |
| `kontenery_akcje.py` | `domeny/zarzadzanie/kontenery_akcje.py` |
| `kontrola_skladni.py` | `wspolne/kontrola_skladni.py` |
| `kontrole_zewnetrzne.py` | `zbieracze/kontrole_zewnetrzne.py` |
| `kopie.py` | `zbieracze/kopie.py` |
| `kopiowanie.py` | `domeny/pliki/kopiowanie.py` |
| `kosz.py` | `zbieracze/kosz.py` |
| `kosz_wpisy.py` | `domeny/pliki/kosz_wpisy.py` |
| `kraje.py` | `domeny/odwiedziny/kraje.py` |
| `krytyczne.py` | `wspolne/krytyczne.py` |
| `logowanie.py` | `domeny/wlasciciel/logowanie.py` |
| `maszyny.py` | `zbieracze/maszyny.py` |
| `mmdb.py` | `domeny/odwiedziny/mmdb.py` |
| `mowa_google.py` | `domeny/asystent/mowa_google.py` |
| `mowa_rozpoznawanie.py` | `domeny/asystent/mowa_rozpoznawanie.py` |
| `mowa_zdalna.py` | `domeny/asystent/mowa_zdalna.py` |
| `ochrona_adresow.py` | `domeny/zarzadzanie/ochrona_adresow.py` |
| `oczyszczanie.py` | `rdzen/oczyszczanie.py` |
| `odwiedziny.py` | `domeny/odwiedziny/usluga.py` |
| `odwiedziny_baza.py` | `domeny/odwiedziny/baza.py` |
| `odwiedziny_domeny.py` | `domeny/odwiedziny/hierarchia_domen.py` |
| `odwiedziny_klasyfikacja.py` | `domeny/odwiedziny/klasyfikacja.py` |
| `odwiedziny_zapytania.py` | `domeny/odwiedziny/zapytania.py` |
| `odwiedziny_zbieranie.py` | `domeny/odwiedziny/zbieranie.py` |
| `opis_akcji.py` | `rdzen/opis_akcji.py` |
| `opisy_uslug.py` | `wspolne/opisy_uslug.py` |
| `orders.py` | `domeny/zlecenia/zlecenia.py` |
| `orders_actions.py` | `domeny/zlecenia/akcje.py` |
| `orders_supervision.py` | `domeny/zlecenia/nadzor.py` |
| `pamiec_procesu.py` | `rdzen/pamiec_procesu.py` |
| `pliki.py` | `rdzen/pliki.py` |
| `pliki_serwerow.py` | `domeny/pliki/serwerow.py` |
| `poczta.py` | `wspolne/email_smtp.py` |
| `poczta_serwerow.py` | `domeny/poczta/serwerow.py` |
| `podglady_uprawnien.py` | `domeny/pliki/podglady_uprawnien.py` |
| `polaczenia.py` | `domeny/serwery/polaczenia.py` |
| `porty_dockera.py` | `domeny/zarzadzanie/porty_dockera.py` |
| `porzadek.py` | `zbieracze/porzadek.py` |
| `powiadomienia_alarmow.py` | `domeny/alarmy/powiadomienia.py` |
| `powiadomienia_push.py` | `domeny/wlasciciel/powiadomienia_push.py` |
| `poza_sandbox.py` | `wspolne/poza_sandbox.py` |
| `procesy.py` | `zbieracze/procesy.py` |
| `procesy_lista.py` | `domeny/zarzadzanie/procesy_lista.py` |
| `profil.py` | `domeny/wlasciciel/profil.py` |
| `punkty_kopii.py` | `domeny/pliki/punkty_kopii.py` |
| `releases.py` | `domeny/wydania/wydania.py` |
| `releases_actions.py` | `domeny/wydania/akcje.py` |
| `repozytorium_konfiguracji.py` | `domeny/repozytorium_konfiguracji/operacje.py` |
| `sasiedzi.py` | `domeny/serwery/sasiedzi.py` |
| `search_console.py` | `domeny/odwiedziny/search_console.py` |
| `sesje.py` | `zbieracze/sesje.py` |
| `siec.py` | `zbieracze/siec.py` |
| `sieci_centrow_danych.py` | `domeny/odwiedziny/sieci_centrow_danych.py` |
| `skladanie_interfejsu.py` | `interfejs/skladanie.py` |
| `stalwart.py` | `domeny/poczta/stalwart.py` |
| `stan.py` | `zbieracze/stan.py` |
| `strona.py` | `interfejs/strona.py` |
| `strony.py` | `domeny/strony/monitor.py` |
| `strony_cele.py` | `domeny/strony/cele.py` |
| `strony_historia.py` | `domeny/strony/historia.py` |
| `strony_na_zadanie.py` | `domeny/strony/na_zadanie.py` |
| `strony_sondy.py` | `domeny/strony/sondy.py` |
| `synchronizacja.py` | `domeny/konfiguracja_code_cli/synchronizacja.py` |
| `system.py` | `zbieracze/zasoby.py` |
| `terminal.py` | `domeny/terminal/terminal.py` |
| `tokeny_github.py` | `domeny/zarzadzanie/tokeny_github.py` |
| `tokeny_kont.py` | `wspolne/tokeny_kont.py` |
| `trend.py` | `zbieracze/trend.py` |
| `uprawnienia.py` | `domeny/pliki/uprawnienia.py` |
| `uprawnienia_uslugi.py` | `rdzen/uprawnienia_uslugi.py` |
| `uslugi.py` | `zbieracze/uslugi.py` |
| `uwierzytelnianie.py` | `domeny/wlasciciel/uwierzytelnianie.py` |
| `wdrozenie_konfiguracji.py` | `domeny/repozytorium_konfiguracji/wdrozenie.py` |
| `weryfikacja_robotow.py` | `domeny/odwiedziny/weryfikacja_robotow.py` |
| `wiadomosci.py` | `wspolne/wiadomosci_email.py` |
| `wireguard.py` | `wspolne/wireguard.py` |
| `witryny_caddy.py` | `domeny/zarzadzanie/witryny_caddy.py` |
| `wlasciwosci.py` | `domeny/pliki/wlasciwosci.py` |
| `wstrzymanie_pakietow.py` | `domeny/aktualizacje/wstrzymanie_pakietow.py` |
| `wyciszenia_alarmow.py` | `zbieracze/wyciszenia_alarmow.py` |
| `wyniki_maszyn.py` | `domeny/zarzadzanie/wyniki_maszyn.py` |
| `zadania.py` | `zbieracze/zadania.py` |
| `zadania_szczegoly.py` | `domeny/zarzadzanie/zadania_szczegoly.py` |
| `zakonczenie_grup.py` | `domeny/zarzadzanie/zakonczenie_grup.py` |
| `zapora.py` | `domeny/zarzadzanie/zapora.py` |
| `zarzadzanie_poczta.py` | `domeny/poczta/zarzadzanie.py` |
| `zarzadzanie_uslugami.py` | `domeny/zarzadzanie/uslugi_akcje.py` |
| `zdrowie_dyskow.py` | `zbieracze/zdrowie_dyskow.py` |
| `zrodla_ruchu.py` | `domeny/odwiedziny/zrodla_ruchu.py` |

## Sprzątanie
Nic nie jest czyszczone automatycznie; `__pycache__` nie powstaje (`PYTHONDONTWRITEBYTECODE=1`). Aliasy zgodności i wiersze „docelowo” w wykazie
znikają razem z korzeniem pakietu, gdy fala 2 rozbije moduły czekające na przeniesienie, a etap 5 migracji usunie aliasy. Nowy moduł w korzeniu
pakietu jest błędem (`testy/architektura/test_aliasy.py`): nowa logika trafia do podpakietu według warstw.
