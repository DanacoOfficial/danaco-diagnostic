# app/systemd

## Cel
Szablony plików systemowych, które instalator renderuje ze ścieżki wyjścia (`@WYJSCIE@`) i punktów montowania: jednostka usługi, jednostka
i timer agregacji kosztów oraz nakładka polecenia `danaco-diagnostic`.

## Kto korzysta
`../danaco-diagnostic-zainstaluj` (krok plików systemowych) oraz test kontraktowy `../testy/kontraktowe/test_jednostki_systemd.py`, który porównuje
nazwy szablonów, `ExecStart`, `SyslogIdentifier`, `WatchdogSec`, `TimeoutStopSec` i `MemoryMax` z `kontrakt/jednostki-systemd.json`. Na serwerze
z klonem danaco-config plik wpisany do wykazu `deploy/manifest.tsv` jest tam zarządzany i instalator go nie nadpisuje — wtedy źródłem prawdy jest
danaco-config, a zmiana szablonu musi trafić także tam.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `danaco-diagnostic.service.szablon` | jednostka usługi → `/etc/systemd/system/danaco-diagnostic.service` (watchdog 90 s, pamięć do 768 MB) | administrator | tak |
| `danaco-diagnostic-costs.service.szablon` | jednostka agregacji kosztów (`danaco-diagnostic koszty`, pamięć do 64 MB) → `/etc/systemd/system/danaco-diagnostic-costs.service` | administrator | tak |
| `danaco-diagnostic-costs.timer.szablon` | timer agregacji co 5 minut → `/etc/systemd/system/danaco-diagnostic-costs.timer` | administrator | tak |
| `danaco-diagnostic.nakladka.szablon` | polecenie `danaco-diagnostic` → `/usr/local/sbin/danaco-diagnostic` (uruchamia pakiet z `<wyjscie>/app`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Wartości startowe ustawień serwerów leżą w `../../diagnostic-config/` (w zainstalowanym programie
w `../diagnostic-config/`).
