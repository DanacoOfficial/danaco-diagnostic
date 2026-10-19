# app/systemd

## Cel
Szablony plików systemowych, które instalator renderuje ze ścieżki wyjścia (`@WYJSCIE@`): jednostka usługi i nakładka
polecenia.

## Kto korzysta
`../danaco-diagnostic-zainstaluj`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `danaco-diagnostic.service.szablon` | jednostka usługi → `/etc/systemd/system/danaco-diagnostic.service` | danaco-official | tak |
| `danaco-diagnostic-costs.service.szablon` | jednostka agregacji kosztów (F-B5; `danaco-diagnostic koszty`, MemoryMax 64M) → `/etc/systemd/system/danaco-diagnostic-costs.service` po zmianie instalatora | danaco-official | tak |
| `danaco-diagnostic-costs.timer.szablon` | timer agregacji co 5 minut (F-B5) → `/etc/systemd/system/danaco-diagnostic-costs.timer` po zmianie instalatora | danaco-official | tak |
| `danaco-diagnostic.nakladka.szablon` | polecenie `danaco-diagnostic` → `/usr/local/sbin/danaco-diagnostic` (uruchamia pakiet z `<wyjscie>/app`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Wartości startowe ustawień serwerów leżą w `../../diagnostic-config/` (w zainstalowanym
programie w `../diagnostic-config/`).
