# app/danaco_diagnostic/domeny/serwery

## Cel
Domena serwerów Danaco (warstwa 4): sąsiedzi — pozostałe serwery (stan przez sieć prywatną i zapasowo SSH, polecenia podpisane z adresatem `dla`),
wykonawca zdalny (`zdalne.py`: jedno miejsce, które uruchamia polecenia programu na tym serwerze i przez SSH), dodawanie i usuwanie serwerów ze strony,
test i naprawa połączeń z zamkniętej listy, tunel WireGuard (danaco-vrack). `StanSasiada` przechodzi do zbieraczy stanu w fali 3.

## Kto korzysta
`usluga/kompozycja.py` (`Sasiedzi`, `DodawanieSerwerow`), `akcje/rejestr.py` (`polaczenia` jako moduł akcji), `akcje/wykonanie.py` (`polaczenia.Sondy`, `Sasiedzi`),
`http/trasy/serwery.py` (przez `usluga.dodawanie`, adresy sąsiadów), `domeny/zarzadzanie/dostep.py` (`Tunel`), `zbieracze/stan.py` (`StanSasiada`),
`akcje/odczyty.py` i `polecenia/sprawdzenie.py` (`ssh_do`), `domeny/zarzadzanie/uslugi_akcje.py` (`dziala_jako_root`).
Wykonawcę zdalnego (`zdalne.py`) wołają adaptery: `domeny/pliki/serwerow.py` i `domeny/poczta/serwerow.py` (przez `OperacjeSerwerow`),
`domeny/zarzadzanie/zadania_szczegoly.py`, `domeny/odwiedziny/usluga.py` i `domeny/asystent/mowa_zdalna.py`; `OdczytySerwerow` (`akcje/odczyty.py`)
przechodzi na niego w fali 3. Do fali 3 także przez aliasy w korzeniu pakietu (`danaco_diagnostic/sasiedzi.py`, `dodawanie_serwerow.py`, `polaczenia.py`, `dostep_tunel.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (kody odmów tej domeny → status HTTP), `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `sasiedzi.py` | stan sąsiadów (HTTP przez WireGuard, zapasowo SSH kanałami trwałego połączenia), polecenia podpisane z polem `dla`; publiczne: `Sasiedzi`, `StanSasiada`, `ssh_do`, `ssh_jako`, `jako_konto`, `dziala_jako_root` (przełącznik root/sudo), `POLECENIE_STANU_SSH` (warstwa 4) | administrator | tak |
| `zdalne.py` | wykonawca zdalny: `WykonawcaZdalny` uruchamia polecenie programu na tym serwerze (`systemd-run --pipe` poza sandboxem) albo na innym (`ssh … sudo -n`), parametry na wejściu, odmowy (kod 2, starsza wersja programu, brak SSH) jako `BladAkcji`, ponawianie odczytów, strumienie; `OperacjeSerwerow` — podstawa adapterów jednego podpolecenia z tokenami pobrań; wspólne stałe protokołu (warstwa 4) | administrator | tak |
| `dodawanie_serwerow.py` | dodanie serwera ze strony (sprawdzenie SSH, instalacja zdalna, pierwszy stan, dopisanie do żywych ustawień), usunięcie i oznaczenie jako wyłączony (warstwa 4) | administrator | tak |
| `polaczenia.py` | test połączeń serwera (sondy do podmiany w testach), zamknięta lista napraw `NAPRAWY` i moduł akcji `testuj-polaczenia` / `napraw-polaczenia` w protokole `ModulAkcji` (warstwa 4) | administrator | tak |
| `dostep_tunel.py` | tunel danaco-vrack (WireGuard przez systemd-networkd): stan połączeń z sąsiadami i komputerem właściciela, ponowne uruchomienie (warstwa 4) | administrator | tak |

## Sprzątanie
Nic nie przyrasta na dysku. Gniazda trwałych połączeń SSH (`<katalog_stanu>/ssh-<konto>/<serwer>`) usuwa usługa przy zatrzymaniu i przy ponownym
zestawieniu połączenia.
