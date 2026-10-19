# app/danaco_diagnostic/domeny/odwiedziny

## Cel
Domena odwiedzin witryn i usług firmy (warstwa 4): czytanie dzienników dostępu Caddy, składanie wizyt i agregatów w bazie SQLite,
rozpoznanie przeglądarek i robotów, geolokalizacja adresów z baz DB-IP Lite, pobieranie wyników wyszukiwania z Google Search Console
i zestawienia dla strony. Moduły przeniesione tu w etapie 1 migracji (P0 C.2); w dawnych ścieżkach korzenia pakietu zostały aliasy
zgodności (`odwiedziny.py`, `odwiedziny_baza.py`, …) usuwane w fali 3.

## Kto korzysta
- `usluga/kompozycja.py` tworzy `usluga.Odwiedziny` (wątek zbierania i zapytania wszystkich serwerów); `serwer.py` obsługuje trasy
  `/api/odwiedziny/*`; `polecenia/odwiedziny.py` podpolecenie `odwiedziny` (`usluga.wykonaj_na_bazie`).
- `adresy_wlasciciela.py` używa `klasyfikacja.adres` (przez alias; w fali 3 `rdzen/adresy_ip.py`).
- Testy: `testy/test_odwiedziny_*.py`, `test_agenci.py`, `test_zrodla_ruchu.py`, `test_mmdb.py`, `test_dzienniki_caddy.py`,
  `test_search_console.py`, `test_odwiedziny_api.py` z pomocami `testy/pomoce/odwiedziny.py` i `testy/pomoce/mmdb_probny.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | warstwa 4: docstring domeny, `KODY_BLEDOW` (puste — domena używa kodów wspólnych), `__all__` | administrator | tak |
| `usluga.py` | warstwa 4: klasa `Odwiedziny` (wątek zbierania, pętla geolokalizacji i Search Console, zapytania do bazy własnej i — przez wykonawcę zdalnego z `serwery/zdalne.py` — sąsiada), `wykonaj_na_bazie`, `pusty_wynik_dla` | administrator | tak |
| `zbieranie.py` | warstwa 4: `Zbieracz` — czytanie przyrostowe dzienników, składanie wizyt z odsłon, roboty, dowody przeglądarki, przebudowa po zmianie reguł | administrator | tak |
| `baza.py` | warstwa 4: baza SQLite odwiedzin (`Baza`), dni i agregaty, klasy wizyt, `polaczenie_odczytu` | administrator | tak |
| `zapytania.py` | warstwa 4: zestawienia dla strony (`przeglad`, `wizyty`, `teraz`, `witryny`, szereg czasowy), nazwy pozycji i opisy kodów HTTP | administrator | tak |
| `klasyfikacja.py` | warstwa 4: rodzaj ruchu wizyty (`ustal_robota`), zakresy niepubliczne, operatorzy komórkowi, wersja reguł | administrator | tak |
| `hierarchia_domen.py` | warstwa 4: grupy witryn (witryny, usługi, testowe, techniczne, zaparkowane) i nadrzędna witryna hosta | administrator | tak |
| `agenci.py` | warstwa 4: rozpoznanie nagłówka User-Agent przeglądarek i robotów (urządzenie, system, przeglądarka, rodzaj robota) | administrator | tak |
| `zrodla_ruchu.py` | warstwa 4: źródło wizyty z nagłówka Referer i parametrów kampanii, język przeglądarki | administrator | tak |
| `sieci_centrow_danych.py` | warstwa 4: sieci centrów danych rozpoznawane po adresie i dostawcy | administrator | tak |
| `weryfikacja_robotow.py` | warstwa 4: potwierdzenie robotów wyszukiwarek odwrotnym DNS | administrator | tak |
| `geolokalizacja.py` | warstwa 4: lokalizacja adresów z baz DB-IP Lite i ich miesięczna aktualizacja (`geo/`, `geo-stan.json`) | administrator | tak |
| `mmdb.py` | warstwa 4: czytnik plików MMDB na bibliotece standardowej | administrator | tak |
| `kraje.py` | warstwa 4: nazwy krajów, języków i miast po polsku | administrator | tak |
| `dzienniki_caddy.py` | warstwa 4: wpisy dzienników dostępu Caddy (JSON, także spakowane) i czytnik wierszy | administrator | tak |
| `search_console.py` | warstwa 4: konto usługi Google (podpis JWT), pobieranie wyników wyszukiwania do bazy, zestawienia | administrator | tak |

## Sprzątanie
Kod; nic nie przyrasta. Dane domeny (`data/odwiedziny/`: baza, `geo/`, stan) opisuje `data/README.md`.
