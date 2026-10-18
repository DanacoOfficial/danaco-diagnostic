# app/danaco_diagnostic/domeny/wydania

## Cel
Domena wydań (warstwa 4): wydania programu `danaco-diagnostic` z panelu — stan projektu (wersje w magazynie `environments/production/releases`,
produkcja i staging), kontrola przed wydaniem, podgląd zmian, postęp zadań czytany z pliku zadania (`etap`, `procent`; zapasowo z dziennika) oraz
akcje `release-prepare`, `release-run`, `release-rollback` i `push-main`, które uruchamiają narzędzie wydań w osobnej jednostce systemd.

## Kto korzysta
`serwer.py` (odczyty `/api/releases/*`: `stan`, `kontrola`, `podglad`, `postep`, `zrzut`, `projekt`, `BladWydania`), `akcje_zarzadzania.py` (W04:
`releases_actions.AKCJE`), `opisy_uslug.py` (W02), `skladanie_interfejsu.py` (pakiet `narzedzia`), narzędzie `danaco-diagnostic-wydanie`
(`from danaco_diagnostic.releases import …`). Do fali 3 także przez aliasy w korzeniu pakietu (`danaco_diagnostic/releases.py`, `releases_actions.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (kody odmów tej domeny → status HTTP), `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `wydania.py` | układ projektu i magazyn wersji, stan, kontrola przed wydaniem (rozmiar strony, testy), podgląd, zadania wydań (`uruchom_zadanie` przez `systemd-run`, blokada `.release.lock`, postęp z pliku zadania) (warstwa 4) | administrator | tak |
| `akcje.py` | akcje wydań: cel, okno skutków i start zadania w osobnej jednostce systemd (warstwa 4) | administrator | tak |

## Sprzątanie
Zadania wydań zapisują w katalogu danych usługi (`data/releases/`) plik kontroli `kontrola.json` oraz pliki zadań `<id>.json` z dziennikiem obciętym
do `MAKS_ROZMIAR_LOGU_B` (256 KB); pliki zadań zostają jako historia wydań — nic ich nie usuwa automatycznie. Blokadę `.release.lock` zwalnia
zakończenie zadania (`fcntl`), zadanie bez blokady starsze niż 3 h jest pokazywane jako przerwane.
