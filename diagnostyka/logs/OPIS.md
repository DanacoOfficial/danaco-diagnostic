# logs

## Cel
Dziennik akcji naprawczych wykonywanych ze strony diagnostyki: kto, skąd, co i z jakim wynikiem. Druga kopia tych
wpisów jest w dzienniku systemowym (`journalctl -t danaco-diagnostyka`).

## Kto korzysta
- Usługa `danaco-diagnostyka.service` — dopisuje wiersze JSON do pliku bieżącego miesiąca.
- Strona diagnostyki — pokazuje ostatnie wpisy (`GET /api/akcje/dziennik`).
- Właściciel — czyta pliki, żeby sprawdzić, kto i kiedy zrestartował usługę albo zakończył proces.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `OPIS.md` | ten opis | admin | tak |
| `akcje-RRRR-MM.jsonl` | wiersze JSON: czas, zdarzenie (`przygotuj`, `haslo`, `wykonanie`), akcja, serwer, cel, źródło, wynik, komunikat; bez haseł i tokenów | usługa | tak (pliki starsze niż 400 dni usuwa usługa przy starcie) |

## Sprzątanie
Usługa przy starcie usuwa pliki `akcje-*.jsonl` starsze niż 400 dni. Wpis w pliku to kilkaset bajtów, więc
miesięczny plik zajmuje najwyżej kilkadziesiąt kilobajtów.
