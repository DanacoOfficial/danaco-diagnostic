# app/danaco_diagnostic/domeny/koszty

## Cel
Domena kosztów (warstwa 4): zużycie kont modelu liczone z zapisów rozmów Code CLI (sesja, agent, projekt, konto, dzień) stawkami z cennika części A,
porównanie z limitami z `limits.json`, alarmy 80 % / 100 % do pliku kontroli oraz edytor limitów zbudowany ze schematu `limits.schema.json`.
Panel niczego nie egzekwuje: skutek przekroczenia limitu należy do programu hooków części A.

## Kto korzysta
`serwer.py` (odczyty `/api/costs/*`: `konta`, `zuzycie`, `limity`, `BladKosztow`), `polecenia/koszty.py` (podpolecenie agregacji: `agreguj`, `wczytaj_cennik`,
`odczytaj_limity`), `config_usluga.py` i `config_zasoby.py` (W07: `odczytaj_limity`, `zbuduj_limity`), domeny `konta_modelu` (stan kont i katalog
serwera) i `konfiguracja_code_cli/hooki` (`plik_startowy` kopii schematu), `skladanie_interfejsu.py` (pakiet `narzedzia`). Do fali 3 także przez aliasy
w korzeniu pakietu (`danaco_diagnostic/costs.py`, `config_limits.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (kody odmów tej domeny → status HTTP), `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `koszty.py` | cennik (danaco-config → plik startowy → wbudowany), agregacja zapisów rozmów (`Agregator`, przyrostowo), zużycie wobec limitów ze znacznikiem stawki szacunkowej, kontrole alarmów, stan kont modelu, `plik_startowy()` dla plików `diagnostic-config/` (warstwa 4) | administrator | tak |
| `limity.py` | edytor limitów pracy agentów: formularz i walidacja ze schematu części A, zmiana dla potoku `zapisz-zasob-konfiguracji` (warstwa 4) | administrator | tak |

## Sprzątanie
Agregacja pisze `data/costs/current.json`, `data/costs/day-<data>.json` i `data/costs/stan-agregacji.json` (nadpisywane atomowo; `Agregator.przytnij`
usuwa z pamięci sesje spoza okna i przebudowuje stan po zmianie cennika) oraz plik kontroli `data/kontrole/koszty.json` (nadpisywany co przejście).
Nic innego nie przyrasta na dysku; zapisy rozmów Code CLI należą do kont, nie do panelu.
