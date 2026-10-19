# app/danaco_diagnostic/polecenia

## Cel
Polecenia programu `danaco-diagnostic <polecenie>` (warstwa 7). Pakiet zastąpił jeden plik `__main__.py` z piętnastoma podpoleceniami: parser, tablica poleceń
i `main` leżą w `__init__.py`, a każde podpolecenie ma własny moduł z nazwą (`NAZWA`), znacznikiem `WYMAGA_USTAWIEN`, funkcją `zarejestruj(podparsery)`
(dopisuje je do parsera) i funkcją `wykonaj(ustawienia, argumenty)` (zwraca kod wyjścia). Nazwy podpoleceń, ich argumenty, wybory, flagi i teksty pomocy
to kontrakt zewnętrzny, zamrożony w `testy/kontraktowe/kontrakt/podpolecenia.json`: wołają je instalator, narzędzie wydań, jednostki systemd, hooki sudo
i pozostałe serwery (`ssh … sudo -n danaco-diagnostic …`). Kolejność modułów w `MODULY` jest kolejnością w pomocy i w komunikacie o braku podpolecenia.
`danaco_diagnostic/__main__.py` jest cienkim wejściem `python3 -m danaco_diagnostic` (z reeksportem kilku nazw dla testów innych pakietów do fali 3).

Operacja `pliki` składa łańcuch wykonawców w domenie plików (`domeny/pliki/lancuch.py`); polecenie dokłada do niego tylko operacje repozytorium konfiguracji,
bo domena plików nie importuje innej domeny.

## Kto korzysta
`python3 -m danaco_diagnostic` (jednostka `danaco-diagnostic.service`, polecenie `danaco-diagnostic` z instalatora, `ssh … sudo -n danaco-diagnostic …` na
pozostałych serwerach, timery kosztów i aktualizacji), testy `testy/jednostkowe/polecenia/test_main.py` i `testy/kontraktowe/test_podpolecenia.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | parser (`zbuduj_parser`), tablica poleceń (`POLECENIA`: nazwa → moduł), `main` i wczytanie ustawień z kodem 78 przy ich błędzie (warstwa 7) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `wejscie.py` | parametry operacji z pierwszego wiersza standardowego wejścia (nie z argumentów, bo te widać na liście procesów) (warstwa 7) | administrator | tak |
| `sprawdzenie.py` | samokontrola instalacji: ustawienia, katalogi, prawa, klucz, hasło, katalog stanu, gniazdo Caddy, biblioteki `cryptography` i PyYAML (ich brak to `UWAGA`), konto usługi, nasłuch i asystent; wiersze `OK`, `UWAGA`, `BŁĄD` (warstwa 7) | administrator | tak |
| `usluga.py` | podpolecenie `usluga`: uruchamia `Usluga` (warstwa 7) | administrator | tak |
| `stan.py` | podpolecenie `stan [--zbiorczy]`: dwie próbki w odstępie sekundy, wynik JSON; `stan_lokalny` dla `strona` (warstwa 7) | administrator | tak |
| `strona.py` | podpolecenie `strona [--do plik]`: jednorazowe wygenerowanie `index.html` (zapis atomowy) (warstwa 7) | administrator | tak |
| `wykonaj_podpisane.py` | podpolecenie `wykonaj-podpisane`: polecenie podpisane przez serwer naprawczy, droga SSH (warstwa 7) | administrator | tak |
| `sprawdz.py` | podpolecenie `sprawdz`: wypisuje wiersze samokontroli, kod 1 przy błędzie (warstwa 7) | administrator | tak |
| `sesje_code_cli_proba.py` | podpolecenie `code-cli-sessions-dry-run [--json] [--all]`: tryb próbny usuwania sesji Code CLI (warstwa 7) | administrator | tak |
| `koszty.py` | podpolecenie `koszty`: agregacja kosztów z limitami (timer co 5 minut) (warstwa 7) | administrator | tak |
| `pliki.py` | podpolecenie `pliki <operacja> -`: operacje eksploratora plików i repozytorium konfiguracji (warstwa 7) | administrator | tak |
| `poczta.py` | podpolecenie `poczta <operacja> -`: zarządzanie pocztą na serwerze ze Stalwart (warstwa 7) | administrator | tak |
| `zadania_szczegoly.py` | podpolecenie `zadania-szczegoly`: przebiegi i dziennik zadania zaplanowanego (warstwa 7) | administrator | tak |
| `zarzadzanie_odczyt.py` | podpolecenie `zarzadzanie-odczyt -`: odczyt obszaru zarządzania zlecony przez serwer naprawczy (warstwa 7) | administrator | tak |
| `aktualizuj.py` | podpolecenie `aktualizuj <rodzaj>`: zadanie instalacji aktualizacji uruchamiane przez usługę (warstwa 7) | administrator | tak |
| `odwiedziny.py` | podpolecenie `odwiedziny <zestawienie> -`: zestawienie z bazy odwiedzin tego serwera (warstwa 7) | administrator | tak |
| `dostep_komputera.py` | podpolecenie `dostep-komputera <host> <port>`: ProxyCommand połączenia z komputerem właściciela (warstwa 7) | administrator | tak |
| `asystent.py` | podpolecenie `asystent -`: proces asystenta AI uruchamiany przez usługę, bez ustawień usługi (warstwa 7) | administrator | tak |

## Sprzątanie
Nic nie przyrasta: polecenia niczego nie zostawiają na dysku poza tym, co zlecił użytkownik (`strona --do`, wynik operacji `pliki`).
