# app/danaco_diagnostic/http

## Cel
Warstwa 6 (HTTP): serwery HTTP usługi, obsługa żądania, rejestr tras, kody błędów API i limity; trasy po domenach leżą w `trasy/`. Zamiast jednej klasy
z ok. 200 metodami tras jest tablica `TRASY` (jedno miejsce prawdy): każda trasa to funkcja `(Zadanie) -> Odpowiedz` z deklaracją `@trasa(...)` — wymaganie
sesji, kontrola źródła strony, rodzaj i limit treści, dostęp konta próbnego, trasa tylko dla innych serwerów Danaco. `Obsluga` stosuje te deklaracje przed
wywołaniem trasy (kolejność: konto próbne → adresy sąsiadów → źródło strony → sesja → treść), więc treść trasy zawiera tylko jej własną logikę. Zamrożony
odpis tablicy to `app/testy/kontraktowe/kontrakt/trasy-api.json`, a kodów błędów — `kody-bledow.json` (zmiana kontraktu = zmiana pliku w tym samym commicie).

## Kto korzysta
`usluga/__init__.py` (przez plik zgodności `serwer.py` w korzeniu pakietu: `SerwerHTTP`, `SerwerHTTPGniazdo`), testy `testy/test_serwer.py`, `testy/test_*_api.py`, `testy/test_http_rejestr.py`,
`testy/kontraktowe/test_trasy_api.py` i `test_kody_bledow.py`, narzędzie `narzedzia/kontrakt/trasy_api.py` (odpis rejestru do kontraktu). Dawna ścieżka
`danaco_diagnostic/serwer.py` to plik zgodności (etap 2 migracji, do fali 3): reeksportuje `Obsluga`, `SerwerHTTP`, `SerwerHTTPGniazdo`, `adresy_sasiadow`,
`dozwolone_zrodla`, `STATUSY_BLEDOW`, `trasa_dla_dowodow`, stałe limitów i `OPERACJE_*` poczty.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | opis warstwy 6 | administrator | tak |
| `serwer.py` | warstwa 6: `SerwerHTTP` (jeden adres IPv4, `IP_FREEBIND`) i `SerwerHTTPGniazdo` (wejście Caddy przez gniazdo uniksowe z prawami 0660 i grupą Caddy); domieszka `OgraniczenieLiczbyPolaczen` | administrator | tak |
| `obsluga.py` | warstwa 6: `Obsluga` — rozdzielenie żądania do trasy z rejestru, zastosowanie jej deklaracji, odmowa konta próbnego, nagłówki bezpieczeństwa i CORS, wysyłanie odpowiedzi i strumieni, jedyne szerokie `except Exception` w HTTP (≤ 300 wierszy) | administrator | tak |
| `zadanie.py` | warstwa 6: `Zadanie` (widok żądania dla trasy: adres, nagłówki, źródło, sesja, treść), `Odpowiedz`, `Strumien`, `Usluga` (to, czego trasy potrzebują od usługi), `dozwolone_zrodla`, `adresy_sasiadow`; nie zna domen | administrator | tak |
| `rejestr_tras.py` | warstwa 6: `Trasa`, `Sesja`, `Tresc`, dekorator `trasa(...)`, tablica `TRASY`, `znajdz`, `sciezka_istnieje`, `trasa_dla_dowodow`; druga rejestracja tej samej pary (metoda, ścieżka) to błąd importu | administrator | tak |
| `bledy.py` | warstwa 6: `KODY_BLEDOW` = suma tabel `KODY_BLEDOW` domen, `KODY_HTTP` (kody samej warstwy) i `KODY_BEZ_DOMENY` (kody, których żadna domena jeszcze nie deklaruje, z podaną domeną docelową); `blad_json`; reeksport `BladAkcji`. Jedyny moduł poza `trasy/`, który zna domeny | administrator | tak |
| `limity.py` | warstwa 6: rozmiary treści żądań (z uwagami o limitach Caddy), czasy operacji, liczba połączeń, długości wpisów dziennika; bez importów domen — zgodność z limitami domen pilnuje `testy/test_http_rejestr.py` | administrator | tak |
| `trasy/` | warstwa 6: moduły tras po domenach; opis: `trasy/README.md` | administrator | tak |

## Sprzątanie
Nic nie jest tworzone na dysku. Nowa trasa: funkcja z `@trasa(...)` w module odpowiedniej domeny (nowa domena — nowy moduł dopisany w `trasy/__init__.py`),
a potem `python3 narzedzia/kontrakt/trasy_api.py --zapisz` i wpis w `kody-bledow.json`, jeśli trasa zgłasza nowy kod błędu (po jego zadeklarowaniu w `KODY_BLEDOW` domeny).
