# app/danaco_diagnostic/polecenia

## Cel
Polecenia programu `danaco-diagnostic <polecenie>` (warstwa 7). Pakiet zastąpił jeden plik `__main__.py` z piętnastoma podpoleceniami: parser, tablica poleceń
i `main` leżą w `__init__.py`, a każde podpolecenie ma własny moduł (rejestracja w parserze i wykonanie). Nazwy podpoleceń, ich argumenty, wybory i flagi to kontrakt
zewnętrzny, zamrożony w `testy/kontraktowe/kontrakt/podpolecenia.json`: wołają je instalator, narzędzie wydań, jednostki systemd, hooki sudo i pozostałe serwery.
`danaco_diagnostic/__main__.py` jest cienkim wejściem `python3 -m danaco_diagnostic`.

## Kto korzysta
`python3 -m danaco_diagnostic` (jednostka `danaco-diagnostic.service`, polecenie `danaco-diagnostic` z instalatora, `ssh … sudo -n danaco-diagnostic …` na
pozostałych serwerach), testy `testy/jednostkowe/polecenia/test_main.py` i `testy/kontraktowe/test_podpolecenia.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | parser (`zbuduj_parser`), tablica poleceń (`POLECENIA`), `main` i wczytanie ustawień z kodem 78 przy błędzie (warstwa 7) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `sprawdzenie.py` | samokontrola instalacji (polecenie `sprawdz`): ustawienia, katalogi, prawa, klucz, hasło, katalog stanu, gniazdo Caddy, biblioteka `cryptography`, konto usługi, nasłuch i asystent; wiersze `OK`, `UWAGA`, `BŁĄD` (warstwa 7) | administrator | tak |

## Sprzątanie
Nic nie przyrasta: polecenia niczego nie zostawiają na dysku poza tym, co zlecił użytkownik (`strona --do`, wynik operacji `pliki`).
