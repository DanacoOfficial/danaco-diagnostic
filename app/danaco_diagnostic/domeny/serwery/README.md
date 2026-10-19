# app/danaco_diagnostic/domeny/serwery

## Cel
Domena serwerów Danaco (warstwa 4): sąsiedzi — pozostałe serwery (stan przez sieć prywatną i zapasowo SSH, polecenia podpisane z adresatem `dla`),
dodawanie i usuwanie serwerów ze strony, test i naprawa połączeń z zamkniętej listy, tunel WireGuard (danaco-vrack). W fali 2 dochodzi `zdalne.py`
(jeden wykonawca poleceń na tym serwerze i przez SSH — W17), a `StanSasiada` przechodzi do zbieraczy stanu.

## Kto korzysta
`usluga.py` (`Sasiedzi`, `DodawanieSerwerow`), `akcje.py` (`polaczenia`, `Sasiedzi`), `serwer.py` (`DodawanieSerwerow`, adresy sąsiadów), `dostep.py`
(`Tunel`), `stan.py` (`StanSasiada`), adaptery `domeny/pliki/serwerow.py`, `domeny/poczta/serwerow.py`, `domeny/zarzadzanie/zadania_szczegoly.py`,
`odczyty_zarzadzania.py`, `sprawdzenie.py`, `mowa_zdalna.py`, `mowa_google.py`, `odwiedziny.py`, `zarzadzanie_uslugami.py` (`dziala_jako_root`).
Do fali 3 także przez aliasy w korzeniu pakietu (`danaco_diagnostic/sasiedzi.py`, `dodawanie_serwerow.py`, `polaczenia.py`, `dostep_tunel.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (kody odmów tej domeny → status HTTP), `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `sasiedzi.py` | stan sąsiadów (HTTP przez WireGuard, zapasowo SSH kanałami trwałego połączenia), polecenia podpisane z polem `dla`, przełącznik root/sudo `dziala_jako_root`, `ssh_do`/`ssh_jako` (warstwa 4) | administrator | tak |
| `dodawanie_serwerow.py` | dodanie serwera ze strony (sprawdzenie SSH, instalacja zdalna, pierwszy stan, dopisanie do żywych ustawień), usunięcie i oznaczenie jako wyłączony (warstwa 4) | administrator | tak |
| `polaczenia.py` | test połączeń serwera (sondy do podmiany w testach) i zamknięta lista napraw `NAPRAWY` wykonywanych przez `akcje.py` (warstwa 4) | administrator | tak |
| `dostep_tunel.py` | tunel danaco-vrack (WireGuard przez systemd-networkd): stan połączeń z sąsiadami i komputerem właściciela, ponowne uruchomienie (warstwa 4) | administrator | tak |

## Sprzątanie
Nic nie przyrasta na dysku. Gniazda trwałych połączeń SSH (`<katalog_stanu>/ssh-<konto>/<serwer>`) usuwa usługa przy zatrzymaniu i przy ponownym
zestawieniu połączenia.
