# P3 — Konta: zniknięcie konta `admin` (decyzja Danaco Official z 18.10.2026)

Konto systemowe `admin` już nie istnieje. Program, testy i dokumentacja mają używać kont, które istnieją. Ten dokument jest jedynym
źródłem zasad zamiany; stosują go wszyscy wykonawcy w swoich plikach i orkiestrator w pozostałych.

## 1. Mapa ról

| Rola, którą pełnił `admin` | Konto teraz | Przykłady miejsc |
|---|---|---|
| Właściciel i operator serwera: instalacja, narzędzie wydań, terminal panelu, połączenia SSH między serwerami, `gh` do wdrożeń, klucze logowania | `danaco-official` | `install -o admin` w instalatorze, „połączenie SSH idzie z konta admin”, `ssh_konto` w ustawieniach serwerów, domyślne konto w formularzu dodawania serwera, „logowanie gh konta admin”, teksty „kont root, admin i agent” → „kont root, danaco-official i danaco-agent” |
| Konto, na którym pracują agenci i proces asystenta w testach i przykładach | `danaco-agent` | atrapa konta asystenta w testach (`uzytkownik`, `konto`), przykłady w dokumentacji, domyślny użytkownik w testowych ustawieniach |
| Program diagnostyki | `danaco-diagnostic` | bez zmian |
| Asystent panelu na własnym koncie | `danaco-diagnostic-agent` | tylko tam, gdzie dokument `dokumentacja/ekran-dostepy.md` tak mówi; w testach wystarczy `danaco-agent` |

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
3. Testy: konto próbne asystenta, UID właściciela katalogu i podobne to `danaco-agent`; test nie może zakładać, że konto istnieje w systemie
   (atrapa `pwd`/`grp` z `testy/pomoce/konta_systemowe.py`, wprowadzana w W01). Zadaniem tej zamiany jest też usunięcie błędów `getpwnam(): name not found: 'admin'`.
4. Nie zmieniaj kontraktu zewnętrznego: pola JSON, ścieżki i nazwy akcji zostają. Zmienia się wartość konta w ustawieniach startowych
   (`ssh_konto` → `danaco-official`) i w tekstach.
5. Wykonawca zgłasza w raporcie, ile miejsc zamienił, i wymienia te, które zostawił z powodem z tabeli 2 albo z nowym powodem.
