<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# logs

## Cel
Dziennik akcji naprawczych wykonywanych ze strony diagnostyki: kto, skąd, co i z jakim wynikiem. Druga kopia tych
wpisów jest w dzienniku systemowym (`journalctl -t danaco-diagnostic`). Ten plik jest opisem dziennika: w repozytorium leży w `logs/`,
a instalator kopiuje go do katalogu dziennika akcji na serwerze (ustawienie `katalog_logow`):
`/<serwer>/danaco-services/logs/danaco-diagnostic/production/`, a w układzie bez katalogu usług do `<wyjscie>/logs/`.

## Kto korzysta
- Usługa `danaco-diagnostic.service` — dopisuje wiersze JSON do pliku bieżącego miesiąca.
- Strona diagnostyki — pokazuje ostatnie wpisy (`GET /api/akcje/dziennik`).
- Właściciel — czyta pliki, żeby sprawdzić, kto i kiedy zrestartował usługę albo zakończył proces.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `akcje-*.jsonl` | jeden plik na miesiąc (`akcje-RRRR-MM.jsonl`), wiersze JSON: czas, zdarzenie (np. `przygotuj`, `wykonanie`, `polecenie-podpisane`, `logowanie`, `wylogowanie`), akcja, serwer, cel, źródło, wynik, komunikat; bez haseł i tokenów | usługa | tak (pliki starsze niż 400 dni usuwa usługa przy starcie) |

## Sprzątanie
Usługa przy starcie usuwa pliki `akcje-*.jsonl` starsze niż 400 dni. Wpis w pliku to kilkaset bajtów, więc
miesięczny plik zajmuje najwyżej kilkadziesiąt kilobajtów.
