# app/danaco_diagnostic/domeny/konta_modelu

## Cel
Domena kont modelu (warstwa 4): widok „Konta modelu” Danaco Official — konta, maski ich kluczy dostępu, stan z pomiaru i reguły przełączania
(`danaco-server-config/model-accounts/*.json`), akcje odsłonięcia i zapisu klucza, pomiaru kont na żądanie oraz logowanie OAuth po nowy klucz
bez wychodzenia z panelu. Wartości kluczy nie przechodzą przez panel poza odsłonięciem na żądanie: zapis, sprawdzenie w API i rozesłanie kopii
wykonuje pomocnik roota `danaco-official-accounts` przez `sudo -n`.

## Kto korzysta
`serwer.py` (odczyt `/api/danaco-config/...` kont: `read_accounts`), `config_zasoby.py` (W07: `build_accounts`), `config_akcje.py` (W07: `RODZAJ`,
`IDENTYFIKATOR`), `akcje_zarzadzania.py` (W04: `AKCJE`, `LOKALNE`, `SET`, `OAUTH_FINISH`, `waliduj_sekret`, `waliduj_kod_logowania`). Do fali 3 także
przez aliasy w korzeniu pakietu (`danaco_diagnostic/config_accounts.py`, `config_accounts_akcje.py`, `config_accounts_oauth.py`) i aliasy nazw
(`read_accounts`, `build_accounts`, `SET`, `OAUTH_FINISH`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (kody odmów tej domeny → status HTTP), `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `konta.py` | odczyt widoku (`wczytaj_konta`: dokumenty z danaco-config, stan kont z pomiaru, metadane plików kluczy z pomocnika, agenci na kontach), maski (`zamaskuj`), sprawdzenie reguł ze schematu, zmiana dla potoku zapisu (`zbuduj_zmiane_kont`), `pomocnik(..., uruchom=…)` (warstwa 4) | administrator | tak |
| `akcje.py` | akcje `model-account-reveal`, `-token-set`, `-check`, `-oauth-start`, `-oauth-finish`: cel, okno skutków, wykonanie przez pomocnika, wynik z kopiami (warstwa 4) | administrator | tak |
| `oauth.py` | przebiegi logowania OAuth (PKCE) w pamięci procesu: start, sprawdzenie, zużycie, postać kodu, dane dla pomocnika (warstwa 4) | administrator | tak |

## Sprzątanie
Domena nie zapisuje plików: przebiegi OAuth żyją w pamięci usługi, wygasają po `CZAS_PRZEBIEGU_S` (15 min) i jest ich najwyżej `MAKS_PRZEBIEGOW` (8);
nowy start dla tego samego konta zastępuje poprzedni. Pliki kluczy i ich kopie prowadzi pomocnik roota poza panelem.
