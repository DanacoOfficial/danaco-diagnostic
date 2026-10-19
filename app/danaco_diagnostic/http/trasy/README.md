# app/danaco_diagnostic/http/trasy

## Cel
Trasy API po domenach (warstwa 6). Moduł tras to funkcje `(Zadanie) -> Odpowiedz` z deklaracją `@trasa(metoda, ścieżka, sesja=…, zrodlo_strony=…,
maks_tresci_b=…, dowody=…, zdarzenie=…)`; sesję, źródło strony i treść JSON sprawdza `Obsluga` przed wywołaniem funkcji, a trasa czyta gotową treść przez `z.json()`.
Trasa jest jedynym wołającym swoich wpisów dziennika akcji (przeniesienie do serwisów domen: zgłoszenie do właścicieli domen). Funkcje tras mają nazwy
dawnych metod obsługi (`_pliki_lista`, `_dziennik_akcji`…), bo `trasy-api.json` wskazuje funkcję po nazwie; ten sam kod dla kilku adresów rejestruje się
przez `partial` (np. 24 odczyty Danaco Config to słownik `ODCZYTY`). Moduł tras ma najwyżej 300 wierszy (pilnuje `testy/test_http_rejestr.py`).

## Kto korzysta
`Obsluga` (przez import tego pakietu, który wypełnia `rejestr_tras.TRASY`), narzędzie `narzedzia/kontrakt/trasy_api.py`, testy `testy/test_*_api.py`,
`testy/test_serwer.py`, `testy/test_http_rejestr.py`. Moduły tras to jedyne miejsca warstwy HTTP (obok `../bledy.py`), które importują domeny.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | warstwa 6: importuje wszystkie moduły tras (jedyne miejsce znające wszystkie) i wystawia `TRASY`, `MODULY`, `znajdz`, `sciezka_istnieje`, `trasa_dla_dowodow` | administrator | tak |
| `pomocnicze.py` | warstwa 6: części wspólne kilku modułów — `serwer_z_tresci`, `zmiana_pliku` (zmiana pliku z wpisem dziennika akcji), `przeslij_pobranie` (pobranie linkiem jednorazowym); nie rejestruje tras | administrator | tak |
| `podstawowe.py` | warstwa 6 (18 tras): zdrowie, stan zbiorczy i lokalny, szczegóły stron, strona główna, pliki aplikacji, pakiety edytora i terminala, `/api/pakiet` | administrator | tak |
| `sesja.py` | warstwa 6 (9 tras): `/api/sesja/*` — hasło, kod z e-maila, klucz dostępu, reset hasła, wylogowanie, podtrzymanie sesji | administrator | tak |
| `profil.py` | warstwa 6 (12 tras): `/api/profil/*` — profil, hasło, e-mail, urządzenia z kluczami dostępu, powiadomienia push | administrator | tak |
| `akcje.py` | warstwa 6 (4 trasy): `/api/akcje/*` (przygotowanie, wykonanie, historia napraw) i `/api/wewnetrzne/akcja` (polecenia podpisane od innego serwera Danaco) | administrator | tak |
| `serwery.py` | warstwa 6 (5 tras): `/api/serwery/*` (dodawanie, usuwanie, wyłączanie) i `/api/polaczenia/testuj` | administrator | tak |
| `zarzadzanie.py` | warstwa 6 (4 trasy): odczyty zarządzania serwerem, szczegóły zadań, porządek procesów, sprawdzenie dostępu | administrator | tak |
| `maszyny.py` | warstwa 6 (2 trasy): wyniki maszyn wirtualnych — zebranie i pobranie linkiem jednorazowym | administrator | tak |
| `pliki.py` | warstwa 6 (18 tras): `/api/pliki/*` — eksplorator (lista, tekst, zapis, kontrola składni, katalogi, nazwy, usuwanie, właściwości, przenoszenie, kopiowanie, pakowanie, szukanie, historia, pobieranie, wysyłanie) | administrator | tak |
| `kosz.py` | warstwa 6 (5 tras): `/api/kosz/*` — lista, rozmiary, przywracanie, usuwanie, opróżnianie | administrator | tak |
| `kopie.py` | warstwa 6 (6 tras): `/api/kopie/punkt/*` — punkty przywracania (stan, montowanie, odmontowanie, przywrócenie, porównanie) | administrator | tak |
| `uprawnienia.py` | warstwa 6 (3 trasy): `/api/pliki/uprawnienia/*` — odczyt, podgląd z tokenem, zmiana po podglądzie | administrator | tak |
| `konfiguracja.py` | warstwa 6 (12 tras): `/api/konfiguracja/*` — repozytorium konfiguracji serwera (podgląd, historia, różnice, kontrola, zapis, cofnięcie, wdrożenie, testy) | administrator | tak |
| `poczta.py` | warstwa 6 (21 tras): `/api/poczta/*` — odczyty, konta, aliasy, domeny, załączniki, reguły Cloudflare | administrator | tak |
| `odwiedziny.py` | warstwa 6 (6 tras): `/api/odwiedziny/*` — zestawienia odwiedzin | administrator | tak |
| `asystent.py` | warstwa 6 (17 tras): `/api/asystent/*` — pytanie jako strumień zdarzeń, rozmowy, załączniki, mowa, ustawienia, instrukcja | administrator | tak |
| `terminal.py` | warstwa 6 (5 tras): `/api/terminal/*` — otwarcie, wyjście jako strumień zdarzeń, wejście, rozmiar, zamknięcie | administrator | tak |
| `konfiguracja_code_cli.py` | warstwa 6 (29 tras): `/api/danaco-config/*` — 24 odczyty (słownik `ODCZYTY`), podgląd zmian, walidacja i próby reguł hooków | administrator | tak |
| `narzedzia.py` | warstwa 6 (14 tras): wydania (`/api/releases/*`), Centrum zleceń (`/api/orders/*`), koszty (`/api/costs/*`), konta modelu (`/api/model-accounts`) | administrator | tak |
| `dostepy.py` | warstwa 6 (1 trasa): `/api/dostepy` — model dostępów | administrator | tak |
| `danaco_too.py` | warstwa 6 (3 trasy): `/api/danaco-too/*` — stan rdzenia, działania, rozmowa (dawniej `danaco_too.trasy()` w module domeny) | administrator | tak |

## Sprzątanie
Nic nie jest tworzone na dysku. Moduł tras bez żadnej trasy albo spoza `MODULY` w `__init__.py` wykrywa `testy/test_http_rejestr.py`.
