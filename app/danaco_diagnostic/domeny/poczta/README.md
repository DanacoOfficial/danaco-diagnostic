# app/danaco_diagnostic/domeny/poczta

## Cel
Domena poczty (warstwa 4): rozmowa z serwerem pocztowym Stalwart przez JMAP (domeny, konta, aliasy, limity, hasła, podgląd skrzynek
i załączniki) oraz przekazywanie poczty w Cloudflare (strefy, reguły, adresy docelowe). Operacje na Stalwarcie działają na serwerze, na którym
on nasłuchuje (pętla zwrotna), uruchamiane poleceniem `danaco-diagnostic poczta <operacja> -`; serwer naprawczy zleca je przez `serwerow.py`.

## Kto korzysta
- `danaco_diagnostic/polecenia/poczta.py` — podpolecenie `poczta` (`zarzadzanie.main`, `stalwart.KlientStalwart`).
- `serwerow.py` tej domeny (`PocztaSerwerow`; dawna ścieżka `danaco_diagnostic/poczta_serwerow.py` to alias zgodności) — zlecanie operacji serwerowi
  pocztowemu i klient Cloudflare; tworzy go `usluga/kompozycja.py` (`usluga.zarzadzanie_poczta`).
- `danaco_diagnostic/http/trasy/poczta.py` — trasy `/api/poczta/*` (przez `usluga.zarzadzanie_poczta`).
- Komponent `szablon/komponenty/poczta/` czyta wyniki (pola `email`, `routing`, `catch_all`, `konto_id` są kontraktem pól JSON).
- Dawne ścieżki `danaco_diagnostic/{stalwart,zarzadzanie_poczta,cloudflare_poczta}.py` to aliasy zgodności (etap 1 migracji), usuwane w fali 3.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (kody odmów ze statusami HTTP), `__all__` — bez importów modułów (warstwa 4) | program (repozytorium) | tak |
| `stalwart.py` | klient API Stalwart 0.16: JMAP (`x:Domain`, `x:Account`, `Email`, `Mailbox`), pobieranie załączników; `TransportStalwart` do podstawienia w testach (warstwa 4) | program (repozytorium) | tak |
| `zarzadzanie.py` | operacje zarządzania pocztą (`OPERACJE`, `OPERACJE_ZMIENIAJACE`), walidacja parametrów, `main` podpolecenia `poczta` (warstwa 4) | program (repozytorium) | tak |
| `cloudflare.py` | przekazywanie poczty w Cloudflare: przegląd stref we wspólnej puli wątków, reguły, adresy; `TransportCloudflare` (warstwa 4) | program (repozytorium) | tak |
| `serwerow.py` | adapter poczty nad wykonawcą zdalnym (`serwery/zdalne.py`): operacje `poczta` na serwerze pocztowym (lokalnie albo przez SSH), tokeny pobrań załączników i przekazywanie w Cloudflare (warstwa 4) | program (repozytorium) | tak |
| `README.md` | ten opis | administrator | tak |

## Sprzątanie
Domena nie ma własnych plików danych: hasło administratora Stalwarta i klucz dostępu do Cloudflare leżą w katalogu sekretów usługi
(ustawienia `zarzadzanie_poczta.plik_hasla`, `zarzadzanie_poczta.plik_tokenu_cloudflare`) i nie są czyszczone automatycznie. Wątki puli
stref Cloudflare kończą się same po limicie czasu zapytań.
