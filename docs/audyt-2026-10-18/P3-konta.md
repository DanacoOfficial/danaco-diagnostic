# P3 — Konta: zniknięcie konta `admin` (decyzja Danaco Official z 18.10.2026)

Konto systemowe `admin` już nie istnieje. Program, testy i dokumentacja mają używać kont, które istnieją. Ten dokument jest jedynym
źródłem zasad zamiany; stosują go wszyscy wykonawcy w swoich plikach i orkiestrator w pozostałych.

## 1. Mapa ról: trzy konta użytkowników

Konta użytkowników są trzy. Program diagnostyki (usługa) nie jest użytkownikiem, więc `danaco-diagnostic` nie służy jako konto
w danych próbnych, testach ani tekstach o kontach.

| Rola, którą pełnił `admin` | Konto użytkownika | Przykłady miejsc |
|---|---|---|
| Właściciel (Danaco Official): instalacja i narzędzie wydań uruchamiane przez właściciela, terminal panelu, połączenia SSH właściciela, klucze logowania właściciela, `gh` do wdrożeń | `danaco-official` | `install -o admin` w instalatorze, „połączenie SSH idzie z konta admin”, `ssh_konto` w ustawieniach serwerów, domyślne konto w formularzu dodawania serwera, „logowanie gh konta admin”, teksty „kont root, admin i agent” → „kont root, danaco-official i danaco-agent” |
| Asystent panelu diagnostic (własne konto, pełne `sudo` bez hasła) | `danaco-diagnostic-agent` | konto asystenta w ustawieniach i w testach (`uzytkownik`, `konto`, `asystent={"uzytkownik": ...}`), domyślny użytkownik w testowych ustawieniach, `polecenie_miejsca_probne(konto=...)`, „proces asystenta na koncie …”, `Requested-By` w danych próbnych instalacji pakietów wykonanych przez asystenta |
| Sesje agentów (agenci Claude Code uruchamiani przez właściciela, podagenci, sesje w `danaco-users/sessions/<konto>`) | `danaco-agent` | dane próbne sesji, katalogi domowe kont, procesy `claude` w testach procesów i sesji, konta w tabelach sesji |

Wybieraj rolę po tym, KTO wykonuje czynność w danych próbnych: człowiek-właściciel → `danaco-official`, asystent panelu →
`danaco-diagnostic-agent`, agent w sesji → `danaco-agent`. Wątpliwość odnotuj w raporcie.

`danaco-diagnostic` zostaje wyłącznie jako nazwa programu i usługi (jednostka systemd, katalogi i pliki usługi, `danaco-diagnostic.service`, nazwa pakietu).

### Katalogi kont (decyzja właściciela 18.10.2026)

Katalog konta nazywa się tak jak użytkownik. Dla każdego konta są dwa osobne katalogi:

| Katalog | Zawartość | Przykład dla asystenta panelu |
|---|---|---|
| `danaco-users/<konto>` | dane użytkownika: dom, sesje, transkrypty, podprofile | `danaco-users/danaco-diagnostic-agent` |
| `danaco-users-config/<konto>-config` | konfiguracja konta w danaco-config (zastosowania w podkatalogach) | `danaco-users-config/danaco-diagnostic-agent-config` |

Skoro program nie jest użytkownikiem, to nazwa `danaco-diagnostic` użyta dziś w roli katalogu konta (`KONTA_TRANSKRYPTOW` w costs.py, `KONTA`,
`WZOR_AGENTA` i `WZOR_PLIKU_ZLECEN` w orders.py, `KOLEJNOSC_KONT` w config-miejsce.js, wzorce `danaco-official|danaco-agent|danaco-diagnostic`,
przykłady ścieżek `…/accounts/danaco-diagnostic/…`) zmienia się na `danaco-diagnostic-agent`. W wzorcach, którymi program odczytuje istniejące
identyfikatory (zlecenia, pliki zleceń), przyjmuj tymczasowo obie nazwy (starą tylko do odczytu) i odnotuj to w raporcie; nowe wpisy powstają pod nową nazwą.
Nie zmieniaj nazw projektów w danaco-config (`danaco-official`, `danaco-too`, `lex-pl` itd.) ani miejsc typu `danaco-official/asystent`: to projekty i miejsca,
nie konta; ewentualną zmianę miejsca asystenta zgłoś do „Do potwierdzenia”.

## 2. Co zostaje bez zmian (to nie jest konto systemowe `admin`)

| Miejsce | Powód |
|---|---|
| `ZarzadzaniePoczta.uzytkownik = "admin"` i plik `.../hotmail/admin.password` w `ustawienia.py` oraz `ustawienia-danaco-server.json` | Użytkownik API serwera pocztowego Stalwart, nie konto systemu |
| domena `admin.danaco-group.pl`, usługi `admin.*`, ścieżki `wp-admin`, `phpmyadmin`, `mariadb-admin` | adresy i wzorce, nie konta |
| grupa systemowa `admin` na liście grup zastrzeżonych (`konta_serwera.py`) | nazwa grupy Ubuntu, którą program ma nadal chronić |
| `ZAKRESY_GENERATORA = "konta,admin,agent,diagnostic"` w `config_instrukcje.py` | nazwy zakresów cudzego generatora zasad; zmienia się razem z generatorem |
| `limity_roli(..., "admin")` w `akcje.py`; klucze ról maszyn | nazwa roli w konfiguracji maszyn spoza repozytorium; wymaga potwierdzenia po stronie danaco-config |
| nazwy plików sekretów `admin-danaco-nexus`, `admin-danaco-server` w `tokeny_github.py`, `root:admin 0640` w plikach kont modelu | istniejące nazwy plików i grup na serwerach; zmiana nazwy pliku wymaga migracji na serwerze |
| `code-cli-config-index.json`, `code-cli-config-variables.json` (słowo „admin” w cudzych danych Code CLI) | cudze dane, nie edytujemy |
| `docs/audyt/`, `dokumentacja/rozbudowa.md`, `dokumentacja/danaco-code-cli-config/audyt-*` | dokumenty historyczne |

Pozycje z drugiej tabeli, które wymagają potwierdzenia na serwerze (nazwy plików z `admin-…`, rola maszyn, grupa pliku kont modelu),
trafiają do raportu wykonawcy w sekcji „Odłożone”.

## 3. Zasady zamiany

1. Zamieniaj rolę, nie słowo: przeczytaj kontekst. Tekst widoczny dla właściciela mówi „konto danaco-official”, nie „admin”.
2. Dokumentacja opisująca stan bieżący nie używa „dawne admin” ani „admin (dawne danaco-official)”; wzmianka o historii zmiany nazwy
   zostaje tylko w dokumentach historycznych.
3. Testy: konto próbne asystenta to `danaco-diagnostic-agent`, konto próbne sesji agenta to `danaco-agent`, właściciela `danaco-official`, UID właściciela katalogu zależnie od roli; test nie może zakładać, że konto istnieje w systemie
   (atrapa `pwd`/`grp` z `testy/pomoce/konta_systemowe.py`, wprowadzana w W01, udaje trzy konta: `danaco-official`, `danaco-agent`, `danaco-diagnostic-agent`). Zadaniem tej zamiany jest też usunięcie błędów `getpwnam(): name not found: 'admin'`.
4. Nie zmieniaj kontraktu zewnętrznego: pola JSON, ścieżki i nazwy akcji zostają. Zmienia się wartość konta w ustawieniach startowych
   (`ssh_konto` → `danaco-official`) i w tekstach.
5. Wykonawca zgłasza w raporcie, ile miejsc zamienił, i wymienia te, które zostawił z powodem z tabeli 2 albo z nowym powodem.
