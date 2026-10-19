# app/danaco_diagnostic/domeny/strony

## Cel
Domena sprawdzania stron i usług firmy (warstwa 4): cele ustalane z konfiguracji Caddy, rekordów MX i ustawień, sondy HTTPS i poczty,
krzyżowe sprawdzanie między serwerami z potwierdzaniem awarii, historia dostępności i alarmy oraz sprawdzenie jednego celu na żądanie.
Moduły przeniesione tu w etapie 1 migracji (P0 C.2); w dawnych ścieżkach korzenia pakietu zostały aliasy zgodności (`strony.py`,
`strony_cele.py`, `strony_historia.py`, `strony_sondy.py`, `strony_na_zadanie.py`) usuwane w fali 3.

## Kto korzysta
- `usluga/kompozycja.py` tworzy `monitor.MonitorStron` i `monitor.SekcjeSasiadow` (pętlę sprawdzania uruchamia `usluga/__init__.py`); `serwer.py` obsługuje `/api/strony/szczegoly*`;
  `odczyty_zarzadzania.py` rejestruje odczyt `strona-sprawdzenie` (`na_zadanie.sprawdz_teraz`).
- Testy: `testy/test_strony.py`, `test_strony_cele.py`, `test_strony_historia.py`, `test_strony_sondy.py`, `test_strony_na_zadanie.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | warstwa 4: docstring domeny, `KODY_BLEDOW` (puste — domena używa kodów wspólnych), `__all__` | administrator | tak |
| `monitor.py` | warstwa 4: `MonitorStron` (cykl sprawdzania, cele sąsiadów, potwierdzanie awarii, alarmy, sekcja `strony` stanu, szczegóły celu), `SekcjeSasiadow`, `nazwa_ehlo` | administrator | tak |
| `cele.py` | warstwa 4: `Cel` i wyliczanie celów z Caddy, celów dodatkowych oraz celów poczty i domen z MX (bez sufiksów publicznych) | administrator | tak |
| `sondy.py` | warstwa 4: sondy HTTPS i poczty (`sprawdz`, `WynikSondy`), ocena wyniku (`ocen`, `Ocena`), opisy błędów dla właściciela | administrator | tak |
| `historia.py` | warstwa 4: historia dostępności celów (`Historia`): wyniki, przerwy, czasy odpowiedzi, zapis w `strony-historia.json` | administrator | tak |
| `na_zadanie.py` | warstwa 4: sprawdzenie jednego celu na żądanie (odczyt `strona-sprawdzenie`, „Sprawdź teraz”) bez wpływu na historię i alarmy | administrator | tak |

## Sprzątanie
Kod; nic nie przyrasta. Pliki domeny w katalogu stanu (`strony-historia.json`, `strony-cele-sasiadow.json`) opisuje `data/README.md`.
