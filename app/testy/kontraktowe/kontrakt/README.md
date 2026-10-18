# `testy/kontraktowe/kontrakt/` — pliki zamrożonego kontraktu

## Cel
Obraz kontraktu zewnętrznego programu zapisany w plikach JSON: to, co czytają instalator, narzędzie wydań, jednostki systemd i właściciel
w pliku ustawień. Testy z katalogu wyżej porównują z nimi kod. Pliki są generowane z kodu (klucze posortowane, wcięcie 2, UTF-8 bez ucieczek),
więc ręczna edycja nie ma sensu: zmienia się kod i odświeża plik.

## Kto korzysta
Testy kontraktowe (`../test_*.py`), dokumentacja (tabela pól ustawień) i przegląd zmian — różnica w tych plikach to różnica kontraktu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `ustawienia-pola.json` | pola najwyższego poziomu, pola każdej sekcji (klucz to ścieżka sekcji, `[]` oznacza listę obiektów) i pola wycofane; odświeżenie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_ustawienia_pola --zapisz` | administrator | tak |
| `jednostki-systemd.json` | szablony jednostek: nazwa, `ExecStart`, `SyslogIdentifier`, `WatchdogSec`, `TimeoutStopSec`, `MemoryMax`; odświeżenie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_jednostki_systemd --zapisz` | administrator | tak |
| `narzedzia.json` | podpolecenia i opcje `danaco-diagnostic-wydanie`, opcje instalatora, pola pliku zadania `release-job`; odświeżenie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_narzedzia --zapisz` | administrator | tak |

## Sprzątanie
Pole albo podpolecenie wycofane z kodu znika z pliku przy odświeżeniu; wiersz w tabeli wyżej zostaje, dopóki istnieje plik.
