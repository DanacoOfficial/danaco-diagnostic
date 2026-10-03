# program/testy

## Cel
Testy automatyczne programu: zbieracze na danych próbnych `/proc` i na żywym serwerze, oczyszczanie poleceń,
walidacja akcji, hasło (na kopii skrótu w katalogu tymczasowym), tokeny i limit prób, podpisy między serwerami,
API HTTP, generowanie strony.

## Kto korzysta
Konto `admin` i weryfikacja przed commitem: `cd <diagnostyka>/program && /usr/bin/python3 -m unittest discover -s testy -t .`

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `OPIS.md` | ten opis | admin | tak |
| `test_*.py` | testy modułów pakietu `diagnostyka` (jeden plik na moduł albo obszar) | admin | tak |
| `dane/` | dane próbne (fragmenty `/proc`, odpowiedzi `systemctl`, API Dockera i pośrednika stref) | admin | tak |

## Sprzątanie
Testy piszą wyłącznie do katalogów tymczasowych (`tempfile`), usuwanych po zakończeniu testu.
