# program/systemd

## Cel
Szablony plików systemowych, które instalator renderuje z ustawień (ścieżka wyjścia, port, adresy nasłuchu), oraz
startowe ustawienia obu serwerów.

## Kto korzysta
`../danaco-diagnostyka-zainstaluj`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `OPIS.md` | ten opis | admin | tak |
| `danaco-diagnostyka.service.szablon` | jednostka usługi → `/etc/systemd/system/danaco-diagnostyka.service` | admin | tak |
| `danaco-diagnostyka.tmpfiles.szablon` | reguła wyłączająca katalog wyjścia z czyszczenia → `/etc/tmpfiles.d/danaco-diagnostyka.conf` | admin | tak |
| `ustawienia-danaco-nexus.json` | ustawienia startowe danaco-nexus → `/etc/danaco/diagnostyka/ustawienia.json` | admin | tak |
| `ustawienia-danaco-server.json` | ustawienia startowe danaco-server → `/etc/danaco/diagnostyka/ustawienia.json` | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
