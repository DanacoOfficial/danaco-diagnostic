# app/danaco_diagnostic/usluga

## Cel
Usługa (warstwa 7): proces `danaco-diagnostic usluga` — zbieranie stanu serwera, odpytywanie pozostałych serwerów Danaco, generowanie strony, serwery HTTP
i pętle okresowe. Pakiet zastąpił jeden moduł z ponad tysiącem wierszy (projekt architektury, rozdz. C.4): `Usluga` jest cienką fasadą, a to, co
wiedziała naraz o wszystkim, rozdzielono na kompozycję współpracowników, próbkowanie stanu, wątki, watchdog i żywe ustawienia. Ścieżka importu
`danaco_diagnostic.usluga.Usluga` jest stała (korzystają z niej polecenie `usluga`, testy i próbna usługa testów od początku do końca).

`Usluga.start()` i `Usluga.zatrzymaj()` to jawne listy kroków (`_kroki_startu`, `_kroki_zatrzymania`) w kolejności zależności, z komentarzem przy każdym
kroku. Pętle okresowe (zbieranie, sąsiedzi, strona, nadzór zleceń, sprzątanie prób hooków) są danymi w `Usluga.petle` — jedna klasa `Petla`, jedno
miejsce obsługi błędów. Współpracownicy powstają w `kompozycja.zbuduj`; tam też rejestruje się rodzaj zasobu `dostepy` w potoku zapisu Danaco Config
i wstrzykuje do `Kontekst` próbki sekcje domen (`sekcja_stron`, `sekcja_konfiguracji_code_cli`), żeby zbieracze stanu nie importowali domen.

## Kto korzysta
`polecenia/usluga.py` (`Usluga(...).uruchom()`), warstwa HTTP (`serwer.py`, a po rozbiciu `http/`) przez atrybuty fasady, `app/testy/test_usluga.py`,
`test_serwer_naprawczy.py`, `test_ustawienia_zywe.py`, `test_watki.py`, `test_punkty_kopii.py`, `test_terminal_api.py` i `app/testy/e2e/usluga_probna.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | klasa `Usluga`: fasada z atrybutami dla warstwy HTTP, jawne kroki startu i zatrzymania, pętle okresowe, uruchomienie procesu z watchdogiem; reeksport stałych dawnego modułu (warstwa 7) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `kompozycja.py` | `Wspolpracownicy` (obiekty, z których usługa jest zbudowana), `zbuduj` (jedyne miejsce, które je tworzy, w kolejności zależności), `KontekstSkladania` (co usługa daje kompozycji), kontekst próbki ze wstrzykniętymi sekcjami domen, rejestracja rodzaju `dostepy`, sprzątanie prób hooków (warstwa 7) | administrator | tak |
| `probka.py` | `Probkowanie`: zbieranie próbki i zapis `stan.json`, pamięć podręczna odpowiedzi stanu i strony, odświeżenie po akcji i po zmianie kosza, wiek bez postępu dla watchdoga, oczekiwanie na pierwszą próbkę (warstwa 7) | administrator | tak |
| `ustawienia_zywe.py` | `UstawieniaZywe`: bieżące `Ustawienia` usługi jako jedno źródło dla współpracowników (zamiast dawnych lambd): `aktualne`, `sekcja`, `wartosc`, `podmien`, `przeladuj`, `obserwuj`, `przypisuj_do` (warstwa 7) | administrator | tak |
| `watki.py` | `Petla` (jeden szablon pętli okresowej: krok, jedno miejsce obsługi błędów w dzienniku, okres z żywych ustawień, budzik, zatrzymanie) i `Watki` (rejestr wątków ze wspólnym zdarzeniem zatrzymania i łącznym limitem oczekiwania) (warstwa 7) | administrator | tak |
| `watchdog.py` | współpraca z systemd: `powiadom_systemd` (`READY=1`, `WATCHDOG=1`, `STOPPING=1` na gniazdo `NOTIFY_SOCKET`), `NasluchSygnalow` (SIGTERM i SIGINT przez gniazdo) oraz `czekaj_do_konca` — pętla główna procesu z watchdogiem, który dostaje meldunek tylko przy postępie zbierania (warstwa 7) | administrator | tak |

## Sprzątanie
Nic nie przyrasta: stan i strona leżą w katalogach ustawień (`katalog_stanu`, `wyjscie`), a ich zapisy są atomowe. Pliki prób reguł hooków w
`data/danaco-config/hooki-proba` usuwa wątek `sprzatanie-prob` (raz na godzinę, pliki starsze niż doba).
