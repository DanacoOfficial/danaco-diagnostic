# program/diagnostyka

## Cel
Pakiet Pythona usługi `danaco-diagnostyka`: zbieranie stanu serwera, odpytywanie drugiego serwera, API HTTP,
akcje naprawcze z hasłem właściciela i generowanie `index.html`. Pola stanu, API i reguły akcji opisuje
rozdział „Stan i API” w `README.md` katalogu diagnostyki.

## Kto korzysta
`danaco-diagnostyka.service` (`python3 -m diagnostyka usluga`), polecenie `danaco-diagnostyka` (`stan`, `strona`,
`wykonaj-podpisane`, `sprawdz`), testy w `../testy/`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `OPIS.md` | ten opis | admin | tak |
| `__init__.py` | wersja programu i kontraktu | admin | tak |
| `__main__.py` | polecenia: `usluga`, `stan`, `strona`, `wykonaj-podpisane`, `sprawdz` | admin | tak |
| `ustawienia.py` | wczytanie i walidacja `/etc/danaco/diagnostyka/ustawienia.json` | admin | tak |
| `kontekst.py` | kontekst zbierania i uruchamianie poleceń bez powłoki | admin | tak |
| `system.py` | procesor, pamięć, swap, PSI, dyski | admin | tak |
| `procesy.py` | procesy, grupy pamięci, zombie, sieroty, wiszące, zapomniane, zatrzymane | admin | tak |
| `oczyszczanie.py` | maskowanie sekretów w poleceniach procesów | admin | tak |
| `uslugi.py` | jednostki systemd | admin | tak |
| `kontenery.py` | kontenery Docker (API przez gniazdo, pamięć z cgroup) | admin | tak |
| `maszyny.py` | strefy środowisk: stan i zatrzymanie gniazda | admin | tak |
| `siec.py` | interfejsy, WireGuard, osiągalność drugiego serwera, monitoring sieci | admin | tak |
| `sesje.py` | sesje Claude Code i agentów | admin | tak |
| `kosz.py` | rozmiar i wiek kosza | admin | tak |
| `alarmy.py` | alarmy z progów i dziennika powiadomień | admin | tak |
| `trend.py` | trend z ostatniej godziny | admin | tak |
| `stan.py` | złożenie stanu serwera i stanu zbiorczego | admin | tak |
| `sasiedzi.py` | stan drugiego serwera i przekazanie akcji z podpisem | admin | tak |
| `uwierzytelnianie.py` | hasło właściciela, limit prób, tokeny akcji, podpisy | admin | tak |
| `akcje.py` | zamknięta lista akcji: walidacja i wykonanie | admin | tak |
| `strona.py` | `index.html` z szablonu i stanu, zapis atomowy | admin | tak |
| `serwer.py` | serwer HTTP: trasy, CORS, nagłówki | admin | tak |
| `dziennik.py` | wpisy do dziennika systemowego (`danaco-diagnostyka`) | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; `__pycache__` nie powstaje (`PYTHONDONTWRITEBYTECODE=1`).
