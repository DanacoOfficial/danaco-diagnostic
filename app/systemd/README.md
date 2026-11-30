<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# app/systemd

## Cel
Szablony plików systemowych, które instalator renderuje ze ścieżki wyjścia (`@WYJSCIE@`): jednostka usługi i nakładka
polecenia.

## Kto korzysta
`../danaco-diagnostic-install`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `danaco-diagnostic.service.template` | jednostka usługi → `/etc/systemd/system/danaco-diagnostic.service` | danaco-official | tak |
| `danaco-diagnostic-costs.service.template` | jednostka agregacji kosztów modeli (polecenie `danaco-diagnostic koszty`, MemoryMax 64M) → `/etc/systemd/system/danaco-diagnostic-costs.service` po zmianie instalatora | danaco-official | tak |
| `danaco-diagnostic-costs.timer.template` | timer agregacji kosztów modeli co 5 minut → `/etc/systemd/system/danaco-diagnostic-costs.timer` po zmianie instalatora | danaco-official | tak |
| `danaco-diagnostic.overlay.template` | polecenie `danaco-diagnostic` → `/usr/local/sbin/danaco-diagnostic` (uruchamia pakiet z `<wyjscie>/app`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Wartości startowe ustawień serwerów leżą w `../../diagnostic-config/` (w zainstalowanym
programie w `../diagnostic-config/`).
