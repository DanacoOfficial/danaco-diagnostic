# app/systemd

## Cel
Szablony plików systemowych, które instalator renderuje ze ścieżki wyjścia (`@WYJSCIE@`): jednostka usługi, nakładka
polecenia i reguła tmpfiles.

## Kto korzysta
`../danaco-diagnostyka-zainstaluj`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `OPIS.md` | ten opis | admin | tak |
| `danaco-diagnostyka.service.szablon` | jednostka usługi → `/etc/systemd/system/danaco-diagnostyka.service` | admin | tak |
| `danaco-diagnostyka.nakladka.szablon` | polecenie `danaco-diagnostyka` → `/usr/local/sbin/danaco-diagnostyka` (uruchamia pakiet z `<wyjscie>/app`) | admin | tak |
| `danaco-diagnostyka.tmpfiles.szablon` | reguła wyłączająca katalog wyjścia z czyszczenia `/danaco/wymiana` → `/etc/tmpfiles.d/danaco-diagnostyka.conf` (tylko gdy wyjście leży w `/danaco/wymiana`) | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Wartości startowe ustawień obu serwerów leżą w `../../diagnostic-config/`.
