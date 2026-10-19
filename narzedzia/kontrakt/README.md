# narzedzia/kontrakt

## Cel
Narzędzia deweloperskie kontraktu zewnętrznego API (nieinstalowane na serwerach): odczytują z kodu to, co zamrażają pliki
`app/testy/kontraktowe/kontrakt/*.json`, i pozwalają porównać kod z kontraktem bez uruchamiania usługi. Zmiana kontraktu jest możliwa
tylko razem ze zmianą pliku `kontrakt/*.json` w tym samym commicie — testy `app/testy/kontraktowe/` pilnują zgodności.

## Kto korzysta
Testy `app/testy/kontraktowe/test_trasy_api.py` (wczytują narzędzie po ścieżce pliku), wykonawcy zmieniający trasy w `app/danaco_diagnostic/http/trasy/`
(`python3 narzedzia/kontrakt/trasy_api.py --zapisz` po świadomej zmianie), dokumentacja (tabele tras i kodów błędów w `dokumentacja/` powstają z plików kontraktu).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `trasy_api.py` | odpis tablicy tras z rejestru `danaco_diagnostic.http.rejestr_tras.TRASY` (importuje pakiet z `app/`; trasy deklarują wymagania dekoratorem `@trasa`): dla każdej trasy wymaganie sesji, kontrola źródła, rodzaj i limit treści, dostęp konta próbnego, trasy tylko dla sąsiadów; `--zapisz` nadpisuje `kontrakt/trasy-api.json`, `--sprawdz` porównuje (kod wyjścia 1 przy różnicy), bez opcji wypisuje JSON | administrator | tak |

## Format plików kontraktu
### `trasy-api.json` (lista posortowana po ścieżce i metodzie)
| Klucz | Wartość |
|---|---|
| `metoda` | `GET` albo `POST` |
| `sciezka` | ścieżka adresu (kontrakt zewnętrzny, bez zmian w tej iteracji — decyzja D-04) |
| `obsluga` | nazwa funkcji trasy w `http/trasy/` (informacyjnie; dla tras Danaco Too z przedrostkiem `danaco_too.`, jak w poprzedniej postaci kontraktu) |
| `sesja` | `BRAK` — bez sprawdzenia sesji; `WYMAGANA` — ważna sesja, żądanie przedłuża jej ważność; `WYMAGANA_BEZ_PRZEDLUZENIA` — ważna sesja, sam odczyt; `ZALOGOWANY_OPCJONALNIE` / `ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA` — ważna sesja albo narzędzie lokalne (127.0.0.1 bez `Origin` i bez sesji, nie przez Caddy) |
| `zrodlo_strony` | `true`, gdy trasa sprawdza nagłówek `Origin` (`Trasa.zrodlo_strony`) |
| `tresc` | `json` — treść czytana i parsowana przed wywołaniem trasy (`z.json()`); `surowa` — bajty czytane przez trasę z limitem; `strumien` — treść przekazywana dalej bez limitu w usłudze; `brak` — treść nieczytana |
| `maks_tresci_b` | limit długości treści w bajtach (dla `json` i `surowa`), inaczej `null` |
| `dowody` | `true`, gdy konto próbne (rola „dowody”) może wywołać trasę (`Trasa.dowody`, `trasa_dla_dowodow`) |
| `tylko_z_sasiada` | `true`, gdy trasa przyjmuje żądania wyłącznie z adresów sąsiadów (`adresy_sasiadow`) i nigdy przez Caddy |

### `kody-bledow.json`
Słownik kod błędu (`kod` w odpowiedzi `{"ok": false, "kod": …}`) → nazwa statusu HTTP z `http.HTTPStatus` (`BAD_REQUEST`, `CONFLICT`, …), klucze posortowane; źródło: `http.bledy.KODY_BLEDOW` (suma tabel `KODY_BLEDOW` domen, kodów warstwy HTTP i kodów jeszcze bez domeny).

### `kaskada.json`
Kolejność arkuszy i modułów interfejsu (nazwy komponentów) — kopia pól `arkusze` i `moduly` z `app/szablon/manifest.json` (opis w `narzedzia/interfejs/README.md`).

## Sprzątanie
Nic nie jest tworzone poza plikami kontraktu zapisywanymi świadomie opcją `--zapisz`.
