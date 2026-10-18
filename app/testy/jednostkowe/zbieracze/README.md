# app/testy/jednostkowe/zbieracze

## Cel
Testy jednostkowe warstwy zbieraczy (`app/danaco_diagnostic/zbieracze/`): tablica `SEKCJE`, składanie stanu serwera i nowe testy zbieraczy.
Odbicie układu pakietu: jeden katalog na warstwę.

## Kto korzysta
- `cd app && /usr/bin/python3 -m unittest testy.jednostkowe.zbieracze -q` (wykonawca, orkiestrator po scaleniu);
- `testy.rownolegle jednostkowe` (odkrywa klasy testów także w podkatalogach);
- `testy.kontraktowe.test_stan_ksztalt` dostarcza plik kontraktu, z którym `test_sekcje` porównuje nazwy sekcji.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów (docstring) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `test_sekcje.py` | tablica `SEKCJE`: nazwy = klucze stanu z kontraktu, kolejność topologiczna, `stan.zbierz_sekcje` (błąd zbieracza i brak dostawcy → sekcja `niedostepne`), rozkład sekcji `zasoby` | administrator | tak |

Testy 17 zbieraczy (`testy/test_system.py`, `test_procesy.py`, `test_uslugi.py`, `test_kontenery.py`, `test_maszyny.py`, `test_siec.py`, `test_sesje.py`,
`test_kosz.py`, `test_kopie.py`, `test_zadania.py`, `test_aktualizacje.py`, `test_zdrowie_dyskow.py`, `test_kontrole_zewnetrzne.py`, `test_porzadek.py`,
`test_alarmy.py`, `test_alarmy_zadan.py`, `test_trend_i_stanu.py`) zostają w `app/testy/` i są **przenoszone w fali 3** (W21, relokacja testów);
nowe testy zbieraczy powstają od razu tutaj.

## Sprzątanie
Nic nie przyrasta: testy używają katalogów tymczasowych usuwanych po każdym przypadku.
