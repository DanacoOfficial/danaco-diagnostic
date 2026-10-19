# `danaco_diagnostic/wspolne/` — warstwa 2: dostęp do systemu i wiedza o Danaco bez znajomości domen

## Cel
Moduły, które rozmawiają z systemem (systemd, Caddy, DNS, WireGuard, listy ACL, git, SMTP, polecenia poza sandboxem usługi) albo znają
obiekty Danaco niezależnie od domeny (obiekty krytyczne, opisy usług, harmonogramy, konta kluczy dostępu), a także prymitywy plików wydzielone
z domeny plików (bezpieczne ścieżki, zasady kosza). Importują `rdzen/` i `ustawienia/` oraz siebie nawzajem; nie znają domen, zbieraczy ani akcji.

## Kto korzysta
Zbieracze, domeny, akcje i usługa. Dawne ścieżki (`jednostki`, `poczta`, `wiadomosci`, `kontrola_skladni`, …) działają przez aliasy w korzeniu
pakietu do etapu 5. Trzy moduły zmieniły nazwę przy przeniesieniu: `jednostki` → `jednostki_systemd`, `poczta` → `email_smtp`,
`wiadomosci` → `wiadomosci_email`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | opis warstwy 2 | administrator | tak |
| `jednostki_systemd.py` | warstwa 2: odczyt właściwości jednostek `systemctl show`, czekanie na stan | administrator | tak |
| `poza_sandbox.py` | warstwa 2: polecenia uruchamiane poza sandboxem usługi (`systemd-run`), wynik ze stderr | administrator | tak |
| `wireguard.py` | warstwa 2: odczyt interfejsu WireGuard przez netlink (bez programu `wg`) | administrator | tak |
| `caddy_odczyt.py` | warstwa 2: parser Caddyfile (witryny, fragmenty, importy, adresy w kilku wierszach) | administrator | tak |
| `caddy_walidacja.py` | warstwa 2: czytelny opis wyniku `caddy validate` (plik, wiersz, opis po polsku) | administrator | tak |
| `dns_publiczny.py` | warstwa 2: klient DNS (A, AAAA, MX) z pamięcią podręczną i odpowiedzią tylko od zapytanego resolwera | administrator | tak |
| `acl_posix.py` | warstwa 2: listy ACL POSIX jako atrybuty rozszerzone | administrator | tak |
| `git_repozytorium.py` | warstwa 2: wspólne operacje git bez powłoki — stan, historia pliku, treść w wersji, różnica, zatwierdzenie jednego pliku, cofnięcie zatwierdzenia, blokada zapisu | administrator | tak |
| `kontrola_skladni.py` | warstwa 2: kontrola składni treści przed zapisem (JSON, YAML, TOML, Python, bash, sh) | administrator | tak |
| `email_smtp.py` | warstwa 2: wysyłka wiadomości do właściciela przez pocztę firmową — SMTP z STARTTLS (dawne `poczta.py`) | administrator | tak |
| `wiadomosci_email.py` | warstwa 2: treść wiadomości e-mail do właściciela, tekst i HTML (dawne `wiadomosci.py`) | administrator | tak |
| `krytyczne.py` | warstwa 2: wiedza o obiektach krytycznych dla serwera — opis skutku w oknie potwierdzenia (niczego nie blokuje) | administrator | tak |
| `opisy_uslug.py` | warstwa 2: opis usług, procesów i kontenerów prostym językiem — do czego służą, projekt, ważność | administrator | tak |
| `harmonogram.py` | warstwa 2: harmonogram timera systemd prostym językiem (z `OnCalendar` i `On…USec`) oraz okres między uruchomieniami | administrator | tak |
| `tokeny_kont.py` | warstwa 2: nazwy kont Claude właściciela z katalogu plików z kluczami dostępu | administrator | tak |
| `sciezki.py` | warstwa 2: bezpieczne ścieżki i obiekty krytyczne — normalizacja ścieżek i nazw, katalogi otwierane bez podążania za dowiązaniami, tożsamości wpisów, rozpoznanie wpisów krytycznych, polskie odmowy z błędów systemu (`odmowa_systemu`), zapis obok z podmianą; `BladPliku` leży w `rdzen/bledy.py` i jest tu reeksportowany | administrator | tak |
| `zasady_kosza.py` | warstwa 2: zasady kosza serwera — jak nakładka rm traktuje ścieżki (`ZasadyKosza`) i odmowa zmian w koszu; reguły czyta z samej nakładki, a tożsamości koszy wstrzykuje domena plików | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Do tej warstwy trafiają kolejne moduły bez wiedzy o domenach; moduł, który zaczyna znać domenę,
przenosi się do niej. `git_repozytorium` importuje jeszcze `eksplorator` z korzenia pakietu (alias): operacje zapisu i usuwania do kosza
czekają na przeniesienie z domeny plików do tej warstwy w fali 3, a import jest zamrożony w `testy/architektura/test_warstwy.py`.
Testy: `testy/jednostkowe/wspolne/` oraz `testy/test_jednostki.py`, `test_caddy_*`, `test_dns_publiczny`, `test_harmonogram`, `test_opisy_uslug`,
`test_kontrola_skladni`, `test_wireguard`, `test_git_repozytorium`.
