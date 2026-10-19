# app/danaco_diagnostic/domeny/zarzadzanie

## Cel
Domena zarządzania serwerem (warstwa 4): zaplecze obszarów Konta, Zapora, Kontenery, Witryny, Dzienniki, Dyski, Procesy, Usługi, Zadania,
Dostęp, Sesje Claude i Uwierzytelnienia — odczyty na żądanie (`/api/zarzadzanie/odczyt`, podpolecenie `zarzadzanie-odczyt`), akcje z oknem
skutków (`przygotuj` → okno → `wykonaj`) oraz logika dostępu do serwera (klucze SSH, sshd, tunel, wzorzec). Moduły akcji spełniają protokół `ModulAkcji`
(`akcje/rejestr.py`): `AKCJE`, `waliduj_cel`, `przygotuj` zwracające `OpisAkcji` i `wykonaj`; obiekty instancji `Akcje` (dostęp, sąsiedzi, blokady) dostają przez
`k.wspolpracownicy`, więc domena nie importuje warstwy wyżej. Moduły wydzielone w fali 2 importują rdzeń i moduły wspólne nowymi ścieżkami, starsze nadal z korzenia
pakietu (`from ... import kontekst`, etap 1 migracji); siebie nawzajem — jedną kropką (`from . import klucze_ssh`).
`KODY_BLEDOW` w `__init__.py` to kody `BladAkcji` tej domeny z wartościami HTTP; `__init__` nie importuje modułów domeny.

## Kto korzysta
- `akcje/rejestr.py` (rejestr `REJESTR` modułów akcji, po nowych ścieżkach), `akcje/odczyty.py` (rejestr `ODCZYTY`), `akcje/wykonanie.py` (`Akcje`: kontekst akcji,
  `procesy_akcje.porzadek_procesow`, `uslugi_akcje.wykonaj_na_jednostce` dla napraw połączeń), `usluga/kompozycja.py` (`WynikiMaszyn`), `usluga/probka.py` (`dyski_szczegoly.sprzatnij_okresowo`),
  `zbieracze/uslugi.py` (ocena akcji usług jest tam; zbieracz nie importuje tej domeny), `polecenia/sesje_code_cli_proba.py` (podpolecenie `code-cli-sessions-dry-run`) — część przez aliasy
  zgodności w dawnych ścieżkach korzenia pakietu (usuwa je fala 3, W21).
- Testy `app/testy/test_*.py` tej domeny (wykaz w `app/testy/jednostkowe/domeny/zarzadzanie/README.md`) i pomoce `app/testy/pomoce/zarzadzanie.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW`, `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `konta_serwera.py` | konta użytkowników serwera: odczyt z /etc, zakładanie, blokowanie, grupy (warstwa 4) | administrator | tak |
| `konta_bezpieczenstwo.py` | hasła kont, klucze SSH kont, usuwanie kont do kosza (warstwa 4) | administrator | tak |
| `zapora.py` | reguły UFW, blokady adresów, odczyt obszaru Zapora (warstwa 4) | administrator | tak |
| `fail2ban.py` | blokady Fail2ban (reguły i adresy) i ich zdejmowanie (warstwa 4) | administrator | tak |
| `porty_dockera.py` | porty opublikowane przez Docker i ich zasięg w zaporze (warstwa 4) | administrator | tak |
| `ochrona_adresow.py` | adresy właściciela i serwerów Danaco chronione przed blokadą (warstwa 4) | administrator | tak |
| `kontenery_akcje.py` | akcje na kontenerach Docker, dziennik i montowania kontenera (warstwa 4) | administrator | tak |
| `witryny_caddy.py` | witryny z plików Caddy, certyfikaty, sprawdzenie i przeładowanie Caddy (warstwa 4) | administrator | tak |
| `dziennik_systemowy.py` | przeglądarka dziennika `journalctl` z filtrami i stronicowaniem (warstwa 4) | administrator | tak |
| `dyski_szczegoly.py` | montowania, pomiar katalogów, usuwanie katalogu do kosza (warstwa 4) | administrator | tak |
| `procesy_lista.py` | pełna lista procesów na żądanie i odczyt `procesy-zywe` (warstwa 4) | administrator | tak |
| `procesy_akcje.py` | akcje na procesach: `zakoncz-proces`, `zakoncz-pozostalosci`, `porzadek-procesow` (moduł akcji; warstwa 4) | administrator | tak |
| `maszyny_akcje.py` | akcje na maszynach wirtualnych: `zatrzymaj-maszyne`, `uruchom-maszyne` (moduł akcji; warstwa 4) | administrator | tak |
| `serwer_akcje.py` | akcje na całym serwerze: `zwolnij-pamiec-podreczna`, `restart-serwera` (moduł akcji; warstwa 4) | administrator | tak |
| `dostep_akcje.py` | akcje na dostępie: `sprawdz-dostep`, wzorzec, przywracanie, tunel, klucze SSH (moduł akcji nad `dostep.py`; warstwa 4) | administrator | tak |
| `uslugi_akcje.py` | akcje na usługach systemd: stan, zależności, skutki, dziennik, wykonanie z blokadą jednej akcji na jednostkę (moduł akcji; dawne `zarzadzanie_uslugami.py`; warstwa 4) | administrator | tak |
| `zadania_akcje.py` | akcje na zadaniach zaplanowanych: uruchom teraz, włącz, wyłącz (moduł akcji; dawne `akcje_zadan.py`; warstwa 4) | administrator | tak |
| `zadania_szczegoly.py` | historia przebiegów i dziennik zadania z `journalctl`; odczyt na innym serwerze zleca wykonawcy zdalnemu (`serwery/zdalne.py`, podpolecenie `zadania-szczegoly`) — `ZadaniaSerwerow` (warstwa 4) | administrator | tak |
| `klucze_ssh.py` | rozbiór i bezpieczny zapis plików `authorized_keys` (warstwa 4) | administrator | tak |
| `dostep.py` | stan dostępu: klucze kont, sshd, tunel, sesje Claude; przywracanie całości (warstwa 4) | administrator | tak |
| `dostep_wzorzec.py` | wzorzec dostępu: wczytanie, różnice, podgląd i zapis, przywracanie kluczy i sshd do wzorca (warstwa 4) | administrator | tak |
| `zakonczenie_grup.py` | zakończenie pozostałości po sesjach: plan, podgląd, wykonanie (warstwa 4) | administrator | tak |
| `wyniki_maszyn.py` | pobranie wyników z maszyny wirtualnej jako archiwum (warstwa 4) | administrator | tak |
| `sesje_code_cli.py` | sesje Code CLI na dysku: wykaz, ochrona katalogów, odczyty, usuwanie do kosza, zakończenie procesu (dawne `danaco_code_cli_sessions.py`; warstwa 4) | administrator | tak |
| `sesje_code_cli_przebieg.py` | opis sesji z plików, metadane transkryptu, przebieg rozmowy stronami, maskowanie (warstwa 4) | administrator | tak |
| `tokeny_github.py` | klucze dostępu i klucze SSH GitHuba z katalogu sekretów, sprawdzenie ważności, klucze hostów GitHuba (warstwa 4) | administrator | tak |

Akcje połączeń (`testuj-polaczenia`, `napraw-polaczenia`) są w `domeny/serwery/polaczenia.py`, akcje aktualizacji systemu w `domeny/aktualizacje/akcje.py` (P0 C.2, C.6).

## Sprzątanie
Katalog nie przyrasta sam. Moduły piszą tylko do katalogów stanu i danych usługi (`katalog_stanu`: plany zakończenia grup, `github-known-hosts`;
profil: `wzorzec-dostepu.json`); sprzątanie tych plików opisują ich moduły (`zakonczenie_grup`, `dyski_szczegoly.sprzatnij_okresowo`).
Aliasy zgodności w korzeniu pakietu usuwa fala 3 (W21) razem z przepisaniem importów na nowe ścieżki.
