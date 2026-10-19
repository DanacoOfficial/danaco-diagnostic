# danaco-diagnostic — diagnostyka serwerów Danaco

## Cel
Stan serwerów Danaco na jednej stronie, `https://diagnostyka.danaco-group.pl`: procesor, pamięć, dyski, usługi, kontenery, procesy wymagające uwagi, maszyny wirtualne, sieć prywatna, sesje Claude Code,
kosz, kopie zapasowe Veeam, zadania zaplanowane, aktualizacje systemu i alarmy, z wykresami ostatniej godziny. Po zalogowaniu (hasło właściciela i drugi krok) strona daje naprawy z zamkniętej listy,
eksplorator plików, zarządzanie serwerem (konta, zapora, kontenery, witryny Caddy, dyski), terminal, pocztę, statystyki odwiedzin witryn, asystenta AI i zaplecze Danaco Config (konfiguracja miejsc
Code CLI z zapisem w repozytorium `danaco-config`). Alarmy krytyczne przychodzą e-mailem i powiadomieniem push. Program działa na każdym serwerze jako usługa `danaco-diagnostic.service`;
hasło sprawdza i naprawy przyjmuje wyłącznie serwer naprawczy (dziś danaco-server), a serwery rozmawiają ze sobą poleceniami podpisanymi kluczem serwerów.

## Kto korzysta
- Właściciel: strona `https://diagnostyka.danaco-group.pl` z każdego urządzenia.
- Usługa `danaco-diagnostic.service` na każdym serwerze: zbiera stan co 10 s, odpowiada stronie i innemu serwerowi Danaco.
- Agenci i programy na danaco-nexus: odczyt stanu i dziennika napraw bez logowania (`GET /api/stan`, `GET /api/akcje/dziennik` na `127.0.0.1:9180`, decyzja D-110); zmiany wymagają logowania.
- Konto `danaco-official`: instalacja i aktualizacja (`app/danaco-diagnostic-zainstaluj`), wydania (`app/danaco-diagnostic-wydanie`), testy.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis: cel, wykaz katalogów i mapa dokumentów | administrator | tak |
| `index.html` | strona diagnostyki z adresami usługi (tylko w katalogu usługi na serwerze, nie w repozytorium) | `danaco-diagnostic.service` | nie (odtwarzany co minutę) |
| `app/` | program: pakiet Pythona, szablon strony, skrypt pomiaru witryn, szablony plików systemowych, instalator, narzędzie wydań, testy (opis: `app/README.md`) | administrator | tak |
| `data/` | dane usługi poza `app/`: historia dostępności stron i usług z 30 dni, lista celów innego serwera Danaco, baza statystyk odwiedzin i bazy lokalizacji IP (prawa 0700, tylko konto usługi; opis: `data/README.md`) | instalator (katalogi), usługa (zawartość) | tak |
| `diagnostic-config/` | wartości startowe ustawień serwerów, cennik, schematy, model dostępów; instalator kopiuje je do `app/diagnostic-config/` (opis: `diagnostic-config/README.md`) | administrator | tak |
| `dokumentacja/` | dokumentacja w dokumentach tematycznych, rejestr decyzji i materiał historyczny (opis: `dokumentacja/README.md`); instalator kopiuje na serwer dokumenty tematyczne (`dokumentacja/*.md`), bez materiału historycznego i danych Code CLI | administrator | tak |
| `docs/` | archiwum audytów i raportów napraw (`docs/audyt-2026-10-18/`, `docs/audyt/`, `docs/zmiana-nazw-e1.md`) | administrator | tak |
| `logs/` | opis dziennika akcji naprawczych `akcje-RRRR-MM.jsonl` (`logs/README.md`); na serwerze dziennik leży w `/<serwer>/danaco-services/logs/danaco-diagnostic/production/` (ustawienie `katalog_logow`), poza katalogiem wyjścia | usługa | tak |
| `narzedzia/` | narzędzia pracy nad repozytorium, nieinstalowane na serwerach: przenoszenie modułów, graf importów, generator strony z manifestu, kontrakt tras, dokumentacja (opis: `narzedzia/README.md`) | administrator | tak |
| `pyproject.toml` | metadane projektu i reguły lintera ruff | administrator | tak |
| `.gitignore` | pamięć podręczna Pythona i narzędzi | administrator | tak |
| `.gitleaksignore` | wyjątki skanera sekretów: fałszywe trafienia w danych testowych (decyzja D-130) | administrator | tak |

Żywe ustawienia, klucze i profil właściciela leżą poza katalogiem wyjścia, w katalogu sekretów serwera `/etc/danaco/secrets/danaco-diagnostic` (prawa 0711, pliki 0600; na serwerze bez katalogu głównego Danaco
`/etc/danaco/danaco-diagnostic`). Kopia ustawień wszystkich serwerów jest w repozytorium `danaco-server-config` (`diagnostic/<serwer>/`).

## Mapa dokumentów
Opis działania programu jest w [dokumentacji](dokumentacja/README.md); każdy dokument zaczyna się od tego, co opisuje.

| Dokument | O czym |
|---|---|
| [Obsługa strony](dokumentacja/obsluga-strony.md) | jak korzystać ze strony: logowanie, pulpit, naprawy i ryzyko, historia napraw, sesje Claude, usługi, zlecenia, wydania, koszty, konta modelu, dostępy i słowniczek nazw |
| [Zarządzanie serwerem](dokumentacja/zarzadzanie-serwerem.md) | konta, zapora, Fail2ban, dzienniki, kontenery, maszyny wirtualne, witryny Caddy, procesy, dyski i uwierzytelnienia |
| [Poczta](dokumentacja/poczta.md) | zakładka „Poczta”: konta, domeny i skrzynki serwera Stalwart oraz przekazywanie w Cloudflare |
| [Odwiedziny](dokumentacja/odwiedziny.md) | statystyki odwiedzin witryn: zbieranie z dzienników Caddy, klasyfikacja ruchu, źródła i baza |
| [Kontrole i powiadomienia](dokumentacja/kontrole-i-powiadomienia.md) | kontrole aplikacji, alarmy, powiadomienia push i pomiar czasu na stronie witryn |
| [Terminal](dokumentacja/terminal.md) | terminal w przeglądarce: transport, limity, dziennik i samouczek poleceń |
| [Asystent](dokumentacja/asystent.md) | asystent AI: pytanie, konto i uprawnienia, Code CLI, mowa i załączniki |
| [Danaco Config](dokumentacja/danaco-config.md) | zaplecze zakładki Danaco Config: miejsca Code CLI, uruchomienia, zgodność, wersje i zapis konfiguracji |
| [Code CLI w zakładce](dokumentacja/code-cli-panel-kontrakt.md) | umowa między modułami pozycji Code CLI: katalog opcji, pliki miejsca i nazewnictwo |
| [Ekran „Dostępy”](dokumentacja/ekran-dostepy.md) | model dostępów kont i kluczy, skutki w danaco-config, zapis i wdrożenie |
| [Kontrakt API](dokumentacja/kontrakt-api.md) | kontrakt zewnętrzny: usługa i pliki, stan serwera, wykaz tras HTTP, kody błędów i podpolecenia programu |
| [Akcje](dokumentacja/akcje.md) | wykaz akcji według domen, przepływ wykonania, reguły najważniejszych akcji, hasło, pliki, kopie i aktualizacje |
| [Ustawienia](dokumentacja/ustawienia.md) | pola pliku `ustawienia.json`: sekcje, pola wycofane i znaczenie pól |
| [Instalacja i wydania](dokumentacja/instalacja-i-wydania.md) | wydania, instalator, samokontrola, zależności opcjonalne, jednostki systemd i nadzór watchdog |
| [Bezpieczeństwo](dokumentacja/bezpieczenstwo.md) | zasady bezpieczeństwa, nagłówki odpowiedzi oraz znane ryzyka z wariantami naprawy |
| [Rozwiązywanie problemów](dokumentacja/rozwiazywanie-problemow.md) | objawy i pierwsze kroki diagnozy |
| [Architektura](dokumentacja/architektura.md) | warstwy i zależności, domeny, zasady kodu, język i nazwy oraz instrukcje „jak dodać…” |
| [Decyzje właściciela](dokumentacja/decyzje-wlasciciela.md) | rejestr decyzji z datą, skutkiem i miejscem w kodzie, w tym decyzje przyjęte domyślnie do potwierdzenia |
| [Zaległości](dokumentacja/zaleglosci.md) | zadłużenie po naprawie z 18.10.2026 i zestawienie zaległości z 14.10.2026 |
| [Dziennik rozbudowy](dokumentacja/dziennik-rozbudowy.md) | materiał historyczny: plan, stan i dziennik rozbudowy z 06–12.10.2026 |
| [Zamknięcie zaległości](dokumentacja/zamkniecie-zaleglosci-2026-10.md) | materiał historyczny: diagnozy i dowody zamknięcia zaległości Z01–Z43 z października 2026 |
| [Konfiguracja Code CLI](dokumentacja/danaco-code-cli-config/README.md) | materiał historyczny i dane: plan, schematy, źródła wykazu i raporty audytu konfiguracji Code CLI z 11.10.2026 |

## Sprzątanie
W repozytorium nic nie jest czyszczone automatycznie. W katalogu wyjścia usługa nadpisuje tylko `index.html`, a dopisuje do dziennika akcji (pliki starsze niż 400 dni usuwa przy starcie). Katalog wyjścia
`/<serwer>/danaco-services/danaco-diagnostic` (danaco-nexus: `/danaco-nexus/…`, danaco-server: `/danaco-server/…`) to działająca usługa serwera: program w `app/`, stan i dane w `data/`, strona `index.html`
i ten opis; leży w katalogu usług serwera, nie w katalogu projektu (projekt, repozytorium i wydania są na danaco-server w `/danaco-server/danaco-projects/danaco-diagnostic`). Dziennik akcji leży osobno,
w katalogu dzienników aplikacji: `/<serwer>/danaco-services/logs/danaco-diagnostic/production/`. Nikt tych katalogów nie czyści. Instalator usuwa starą regułę tmpfiles z czasów wyjścia w `/danaco/wymiana`.
Odinstalowanie: `app/danaco-diagnostic-zainstaluj --odinstaluj` (pliki systemowe trafiają do kosza, katalog wyjścia zostaje).
