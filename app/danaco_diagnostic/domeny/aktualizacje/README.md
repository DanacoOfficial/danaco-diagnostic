# app/danaco_diagnostic/domeny/aktualizacje

## Cel
Domena aktualizacji systemu (warstwa 4): zadanie instalacji uruchamiane poza piaskownicą usługi diagnostyki (zlecenie jednostki systemd
i przebieg podpolecenia `danaco-diagnostic aktualizuj <rodzaj>`) oraz wstrzymywanie pakietów (`apt-mark hold`/`unhold`). Lista poprawek,
blokada apt, stan zadania i historia instalacji to zbieracz `zbieracze/aktualizacje.py`, który domena importuje (nigdy odwrotnie).

## Kto korzysta
- `__main__.polecenie_aktualizuj` (`wykonaj_zadanie`, `RODZAJE_ZADAN`) — przez alias `danaco_diagnostic.aktualizacje`, który reeksportuje API zadania ze zbieracza
  (leniwie, dopóki `__main__` nie sięgnie po `domeny.aktualizacje.zadanie`; przepina go W12);
- rejestr akcji `akcje/rejestr.py` (`REJESTR`): moduły `akcje.py` (`sprawdz-aktualizacje`, `aktualizuj-bezpieczenstwa`, `aktualizuj-wszystkie`) i `wstrzymanie_pakietow.py`
  (`wstrzymaj-pakiet`, `zdejmij-wstrzymanie-pakietu`) po nowych ścieżkach;
- testy `testy/test_aktualizacje.py` (klasy zadania), `testy/test_wstrzymanie_pakietow.py` (do fali 3 w `app/testy/`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | warstwa 4; docstring, `KODY_BLEDOW = {}` (domena odpowiada kodami ogólnymi), `__all__` | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `akcje.py` | warstwa 4; moduł akcji w protokole `ModulAkcji`: `sprawdz-aktualizacje`, `aktualizuj-bezpieczenstwa`, `aktualizuj-wszystkie` (opis z listy pakietów zbieracza, start zadania pod blokadą wspólną z restartem serwera) | administrator | tak |
| `zadanie.py` | warstwa 4; `RODZAJE_ZADAN`, `POLECENIA_ZADAN`, `sprawdz_czy_mozna_zaczac`, `uruchom_zadanie` (`systemd-run`), `wykonaj_zadanie` (przebieg, plik stanu, dziennik, wpis akcji) | administrator | tak |
| `wstrzymanie_pakietow.py` | warstwa 4; akcje `wstrzymaj-pakiet`, `zdejmij-wstrzymanie-pakietu` (`apt-mark` poza piaskownicą) | administrator | tak |

Pliki danych (katalog stanu usługi): `aktualizacja.json` (stan zadania) i `aktualizacja.log` (dziennik ostatniego przebiegu) — zapisuje `zadanie.py`,
czyta zbieracz.

## Sprzątanie
`aktualizacja.log` jest nadpisywany przy każdym zadaniu; `aktualizacja.json` zawsze opisuje ostatnie zadanie. Aliasy w korzeniu pakietu usuwa W21 (fala 3).
