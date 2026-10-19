# `testy/pomoce/` — pomoce wspólne dla testów

## Cel
Podstawa przypadków z katalogiem tymczasowym i ustawieniami próbnymi, łatki środowiska włączane przy imporcie pakietu `testy` oraz atrapa kont
Danaco, których nie ma na maszynie testów (właściciel `danaco-official`, asystent panelu `danaco-diagnostic-agent`, agent `danaco-agent`).
Dzięki atrapie testy nie zależą od kont w `/etc/passwd`: `PrzypadekZKatalogiem` podstawia `pwd.getpwnam` i `grp.getgrnam` dla tych trzech
nazw (UID i GID bieżącego procesu, katalogi domowe w osobnym katalogu tymczasowym `self.domy_kont`).

## Kto korzysta
Każdy moduł `test_*.py` (`from .pomoce.podstawa import …`; dawny import `from .podstawa import …` działa przez alias `testy/podstawa.py` do fali 3),
`testy/__init__.py` (`srodowisko.przygotuj()`) oraz usługa próbna `e2e/usluga_probna.py`.

## Wykaz
<!-- Wiersze poniżej generuje `python3 -m testy.rownolegle --wykaz-readme --zapisz` z pierwszego zdania docstringu każdego modułu; opis zmienia się w docstringu, nie tutaj. -->
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | Pomoce testów: podstawy przypadków, atrapy, dane próbne. | administrator | tak |
| `atrapa_regul.py` | Atrapa programu reguł hooków dla testów panelu (zamiast `hook_rules.py` z `danaco-config`). | administrator | tak |
| `atrapa_stalwart.py` | Atrapa API serwera pocztowego Stalwart do testów: JMAP w pamięci (domeny, konta, foldery, wiadomości) bez prawdziwego serwera. | administrator | tak |
| `atrapy.py` | Atrapy i podstawy przypadków wspólne dla wielu testów: dawniej leżały w pierwszym z testów, który ich potrzebował, a inne testy importowały je z cudzego modułu testowego (`from .test_uwierzytelnianie import PodstawaUwierzytelniania`). | administrator | tak |
| `dane_config.py` | Dane próbne widoków Danaco Config i repozytorium konfiguracji w kształcie odpowiedzi usługi, liczone prawdziwym kodem zaplecza na próbnych repozytoriach git, magazynach Code CLI i dziennikach uruchomień (mock `danaco-code-cli` jak w testach zaplecza). | administrator | tak |
| `konfiguracja_code_cli.py` | Pomoce testów zakładki Danaco Config: próbne repozytorium konfiguracji z git, próbny magazyn Code CLI i mock polecenia `danaco-code-cli`. | administrator | tak |
| `konta_systemowe.py` | Atrapa kont systemowych, których nie ma na maszynie testów (A10-02): ustawienia i dane próbne wpisują konta Danaco, a kod woła `pwd.getpwnam(...)` i `grp.getgrnam(...)`, więc bez kont w `/etc/passwd` dziesiątki testów kończyły się `KeyError`. | administrator | tak |
| `mmdb_probny.py` | Zapis małej bazy MMDB na potrzeby testów (drzewo bitów, sekcja danych, metadane) — odwrotność czytnika `danaco_diagnostic.mmdb`. | administrator | tak |
| `odwiedziny.py` | Wspólne pomoce testów odwiedzin: wpisy dziennika Caddy, katalogi dzienników, baza lokalizacji i zbieracz na bazie w katalogu testu. | administrator | tak |
| `podstawa.py` | Wspólne pomoce testów: ustawienia próbne, fałszywe drzewo /proc, fałszywy zegar i moduł hasła w katalogu tymczasowym. | administrator | tak |
| `przegladarka.py` | Wspólny kod testów przeglądarkowych: scenariusze Playwright (Node.js) w Chromium na serwerze próbnym API (`przegladarka/stub-api.cjs`). | administrator | tak |
| `repozytorium_probne.py` | Repozytorium konfiguracji w katalogu testu (prawdziwy git) z katalogiem narzędzi jak w `danaco-config`: wykaz wdrożenia, skrypt wdrożenia i skrypt testów zapisujące swoje argumenty na standardowe wyjście. | administrator | tak |
| `srodowisko.py` | Łatki środowiska wspólne dla całego pakietu testów. | administrator | tak |
| `stan_probny.py` | Stan zbiorczy w kształcie kontraktu, z przypadkami brzegowymi, do testów strony w przeglądarce (bez zbierania z systemu). | administrator | tak |
| `test_konta_systemowe.py` | Atrapa kont systemowych z `pomoce/konta_systemowe.py`: wpisy kont Danaco bez `/etc/passwd`, inne konta bez zmian, konta istniejące nie zasłaniane. | administrator | tak |
| `zarzadzanie.py` | Wspólne pomoce testów obszarów zarządzania: rozpakowanie poleceń uruchamianych poza sandboxem i podstawa z mockiem systemu. | administrator | tak |
<!-- koniec wykazu -->

## Sprzątanie
Nic nie jest czyszczone automatycznie; pomoce zapisują tylko w katalogach tymczasowych testów, usuwanych po teście.
