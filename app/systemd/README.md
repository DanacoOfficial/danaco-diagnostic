# app/systemd

## Cel
Szablony plików systemowych, które instalator renderuje ze ścieżki wyjścia (`@WYJSCIE@`): jednostka usługi, nakładka
polecenia i reguła tmpfiles.

## Kto korzysta
`../danaco-diagnostic-zainstaluj`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `danaco-diagnostic.service.szablon` | jednostka usługi → `/etc/systemd/system/danaco-diagnostic.service` | admin | tak |
| `danaco-diagnostic.nakladka.szablon` | polecenie `danaco-diagnostic` → `/usr/local/sbin/danaco-diagnostic` (uruchamia pakiet z `<wyjscie>/app`) | admin | tak |
| `danaco-diagnostic.tmpfiles.szablon` | reguła wyłączająca katalog wyjścia z czyszczenia `/danaco/wymiana` → `/etc/tmpfiles.d/danaco-diagnostic.conf` (tylko gdy wyjście leży w `/danaco/wymiana`) | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Wartości startowe ustawień obu serwerów leżą w `../../diagnostic-config/`.
