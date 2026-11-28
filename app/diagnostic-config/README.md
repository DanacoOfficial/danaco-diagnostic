<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# diagnostic-config

## Cel
Wartości startowe ustawień programu diagnostycznego dla serwerów (danaco-nexus, danaco-server, wyłączone VPS i nowy serwer),
z których instalator tworzy żywe ustawienia serwera przy pierwszej instalacji i dopisuje do nich pola nowych wersji.

## Kto korzysta
- Instalator `app/danaco-diagnostic-zainstaluj` — kopiuje ten katalog do `<wyjscie>/app/diagnostic-config/` (stamtąd korzysta
  dodawanie serwera ze strony), tworzy z pliku serwera żywe `settings.json` w katalogu sekretów
  (`/etc/danaco/secrets/danaco-diagnostic/`, na serwerze bez katalogu sekretów `/etc/danaco/danaco-diagnostic/`)
  i ustawia w nim pola `wyjscie`, `katalog_logow` (dziennik akcji w `/<serwer>/danaco-services/logs/danaco-diagnostic/production`) i `serwer`.
- Usługa `danaco-diagnostic.service` — czyta żywe `settings.json` przy starcie. Błąd w pliku wyłącza start usługi, a powód
  trafia do dziennika (`journalctl -t danaco-diagnostic`).
- Właściciel — zmienia żywe ustawienia (progi alarmów, listy usług, adresy) przez repozytorium `danaco-server-config`
  (`diagnostic/<serwer>/settings.json`, wdrożenie `deploy/danaco-config-wdroz`); zmiana działa po restarcie usługi.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `ustawienia-danaco-nexus.json` | wartości startowe danaco-nexus (serwer odczytu stanu: bez strony publicznej, hasła, asystenta, poczty i powiadomień; maszyny wirtualne; polecenia napraw przyjmuje od serwera naprawczego) | danaco-official | tak |
| `ustawienia-danaco-server.json` | wartości startowe danaco-server (serwer naprawczy: strona publiczna, hasło, asystent, poczta, powiadomienia, Search Console; naprawy własne lokalnie, polecenia podpisane dla pozostałych serwerów, wszystkie one na liście sąsiadów) | danaco-official | tak |
| `ustawienia-danaco-system.json` | wartości startowe danaco-system (VPS bez sieci prywatnej; stan i naprawy przez SSH z serwera naprawczego) | danaco-official | tak |
| `cost-rates.json` | KOPIA ROBOCZA cennika kosztów; plik źródłowy prowadzi danaco-config (`hooks/work-mode/cost-rates.json`), panel czyta ją tylko, gdy tamtego pliku jeszcze nie ma | danaco-official | tak |
| `limits.schema.json` | KOPIA ROBOCZA schematu limitów pracy; plik źródłowy prowadzi danaco-config (`hooks/work-mode/contracts/limits.schema.json`), z niej panel buduje formularz limitów | danaco-official | tak |
| `access.json` | wartości startowe modelu dostępów (ekran „Dostępy”): terminal i asystent jako Danaco Official (root), konsole, konta techniczne automatów i ich połączenia (pomocnik komputera czyta plik pochodny `/etc/danaco/diagnostic/danaco-official-access.json`, pole `ustawienia_pomocnika`), kroki wdrożenia; docelowo plik `danaco-server-config/diagnostic/access.json` w danaco-config — tę kopię ekran pokazuje, dopóki tamtego nie ma | danaco-official | tak |
| `ustawienia-danaco-web.json` | wartości startowe danaco-web (VPS bez sieci prywatnej; stan i naprawy przez SSH z serwera naprawczego) | danaco-official | tak |
| `ustawienia-danaco-data.json` | wartości startowe danaco-data (VPS bez sieci prywatnej; stan i naprawy przez SSH z serwera naprawczego) | danaco-official | tak |
| `ustawienia-nowy-serwer.json` | wartości startowe serwera dodanego ze strony (przycisk „Dodaj serwer”; serwer naprawczy dostaje od instalatora opcją `--serwer-akcji`); interfejs publiczny wykrywa instalator, kosz i sesje program wyznacza z katalogu głównego serwera (`/<serwer>/danaco-trash`, `/<serwer>/danaco-users/sessions`) | danaco-official | tak |
| `code-cli-config-variables.json` | specyfikacja 92 zmiennych Code CLI 2.1.296 z wynikami pomiarów (pierwsza wersja; część opisów poprawiona w wykazie) | danaco-official | tak |
| `hook-rules.schema.json` | kopia schematu reguł hooków (draft 2020-12) ze specyfikacji reguł hooków, używana przez edytor hooków, gdy `danaco-config` nie ma jeszcze własnego pliku `hooks/work-mode/hook-rules.schema.json`; panel czyta najpierw plik z `danaco-config` | danaco-official | tak |
| `code-cli-config-index.json` | pełny wykaz konfiguracji Code CLI 2.1.296 (1178 pozycji: zmienne, klucze ustawień, flagi, hooki, narzędzia, pola profilu i miejsca) z obecnymi wartościami obu serwerów i zaleceniami Danaco; źródło interfejsu zmiennych w panelu | `dokumentacja/danaco-code-cli-config/zrodla/buduj-wykaz.py` | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Instalator nigdy nie nadpisuje żywego `settings.json` (dopisuje tylko brakujące
pola i zmienia `wyjscie`, `katalog_logow` oraz `serwer`); kopia wartości startowych w `<wyjscie>/app/diagnostic-config/` jest nadpisywana
wersją z repozytorium przy każdej instalacji.
