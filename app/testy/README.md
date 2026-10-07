# app/testy

## Cel
Testy automatyczne programu: zbieracze na fałszywym drzewie `/proc` i na danych próbnych, oczyszczanie poleceń,
ocena i wykonanie akcji (także prawdziwe zakończenie procesu przez `pidfd`), hasło (na kopii skrótu w katalogu
tymczasowym), tokeny, limit prób i podpisy między serwerami, API HTTP, cała usługa i przepływ między dwiema usługami
na localhost, parser WireGuard (z prawdziwym interfejsem w osobnej przestrzeni sieci, gdy test działa jako root), zadania zaplanowane (opis
harmonogramu po polsku, wynik i zaległość, alarmy, akcje, przebiegi z dziennika systemd).

## Kto korzysta
Konto `admin` i weryfikacja przed commitem: `cd <danaco-diagnostic>/app && /usr/bin/python3 -m unittest discover -s testy -t .`
(jako root dochodzi test WireGuard w przestrzeni sieci: `sudo /usr/bin/python3 -s -m unittest discover -s testy -t .`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | admin | tak |
| `podstawa.py` | wspólne pomoce: ustawienia próbne, fałszywy `/proc`, fałszywy zegar, moduł hasła z katalogu testu | admin | tak |
| `stan_probny.py` | stan zbiorczy w kształcie kontraktu (z przypadkami brzegowymi) dla testów strony, bez zbierania z systemu | admin | tak |
| `pomoce_zarzadzania.py` | rozpakowanie poleceń poza piaskownicą i podstawa testów obszarów zarządzania z atrapą systemu | admin | tak |
| `test_*.py` | testy modułów pakietu `danaco_diagnostic` (jeden plik na moduł albo obszar) | admin | tak |
| `dane/` | dane próbne (szablon strony używany w testach usługi) — opis w `dane/README.md` | admin | tak |
| `pomiar/` | scenariusze skryptu pomiaru czasu na stronie w przeglądarce (Playwright) — opis w `pomiar/README.md` | admin | tak |
| `przegladarka/` | scenariusze testu strony w przeglądarce (Playwright), w tym makieta „sprawdź dostęp” `dostep-probny.json` — opis w `przegladarka/README.md` | admin | tak |
| `e2e/` | test od początku do końca na prawdziwych serwerach (przedsionek) — opis w `e2e/README.md` | admin | tak |

## Sprzątanie
Testy piszą wyłącznie do katalogów tymczasowych (`tempfile`), usuwanych po zakończeniu testu; procesy próbne są
kończone w sprzątaniu testu.
