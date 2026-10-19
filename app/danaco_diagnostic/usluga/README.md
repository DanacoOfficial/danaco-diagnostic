# app/danaco_diagnostic/usluga

## Cel
Usługa (warstwa 7): proces `danaco-diagnostic usluga` — zbieranie stanu serwera, odpytywanie pozostałych serwerów Danaco, generowanie strony i serwery HTTP.
Ścieżka importu `danaco_diagnostic.usluga.Usluga` jest stała (korzystają z niej polecenie `usluga`, testy i próbna usługa testów od początku do końca).
Pakiet zastąpił dawny moduł `usluga.py`; kolejne pliki powstają przy jego rozbiciu (projekt architektury, rozdz. C.4).

## Kto korzysta
`polecenia/usluga.py` (`Usluga(...).uruchom()`), `app/testy/test_usluga.py`, `test_serwer_naprawczy.py`, `test_punkty_kopii.py`, `test_terminal_api.py`
i `app/testy/e2e/usluga_probna.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | klasa `Usluga`: współpracownicy, próbkowanie stanu, wątki i serwery HTTP, uruchomienie z watchdogiem systemd (warstwa 7) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `ustawienia_zywe.py` | `UstawieniaZywe`: bieżące `Ustawienia` usługi jako jedno źródło dla współpracowników (zamiast `lambda: self.ustawienia`): `aktualne`, `sekcja`, `wartosc`, `podmien`, `przeladuj`, `obserwuj`, `przypisuj_do` (warstwa 7) | administrator | tak |
| `watchdog.py` | współpraca z systemd: `powiadom_systemd` (`READY=1`, `WATCHDOG=1`, `STOPPING=1` na gniazdo `NOTIFY_SOCKET`), `NasluchSygnalow` (SIGTERM i SIGINT przez gniazdo) oraz `czekaj_do_konca` — pętla główna procesu z watchdogiem, który dostaje meldunek tylko przy postępie zbierania (warstwa 7) | administrator | tak |
| `watki.py` | `Petla` (jeden szablon pętli okresowej: krok, jedno miejsce obsługi błędów w dzienniku, okres z żywych ustawień, budzik, zatrzymanie) i `Watki` (rejestr wątków ze wspólnym zdarzeniem zatrzymania i łącznym limitem oczekiwania) (warstwa 7) | administrator | tak |

## Sprzątanie
Nic nie przyrasta: stan i strona leżą w katalogach ustawień (`katalog_stanu`, `wyjscie`), a ich zapisy są atomowe.
