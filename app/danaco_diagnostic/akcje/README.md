# app/danaco_diagnostic/akcje

## Cel
Warstwa 5: zamknięta lista akcji naprawczych strony. Każda akcja przechodzi trzy kroki: przygotowanie (opis, skutki, ryzyko i jednorazowy token),
wykonanie (token, hasło bez zalogowania, ponowna walidacja celu) i wpis w dzienniku akcji. Akcje na innym serwerze Danaco wykonuje on sam, na
polecenie podpisane przez serwer naprawczy. Pakiet zastąpił dawny moduł `akcje.py`; ścieżka importu `danaco_diagnostic.akcje` zostaje.

## Kto korzysta
- `usluga.py` i `__main__.py` (budują `Akcje`), trasy HTTP (`serwer.py`, od fali 2 `http/trasy/*`), `domeny/asystent/usluga.py` (`AKCJE`,
  `WALIDATORY_CELU`);
- testy `testy/test_akcje*.py`, `testy/test_nazwy_akcji.py`, `testy/kontraktowe/test_lista_akcji.py` (lista akcji zamrożona w `kontrakt/akcje.json`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | warstwa 5; fasada: `Akcje`, `AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `WALIDATORY_CELU` oraz nazwy podmieniane w testach (`dziennik`, `time`, `kontenery`, `maszyny`) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `wykonanie.py` | warstwa 5; klasa `Akcje`: przygotowanie, wykonanie, polecenia podpisane, odświeżenie stanu po akcji, wpisy dziennika | administrator | tak |
| `cele.py` | warstwa 5; wspólne dla akcji: źródło i sekret zlecenia na czas wywołania (`dane_zadania`), skracanie wartości do dziennika, `opis_odpowiedzi` (jedyne miejsce, które zamienia `OpisAkcji` na odpowiedź dla okna potwierdzenia) | administrator | tak |
| `zdalnie.py` | warstwa 5; akcje na innym serwerze Danaco: polecenia podpisane przez `Sasiedzi`, limity czasu, sprawdzenie odpowiedzi, odczyty tylko do wglądu | administrator | tak |
| `rejestr.py` | warstwa 5; protokół `ModulAkcji` i `REJESTR`: jawna lista modułów akcji domen (nowe ścieżki `domeny/…`), z której powstają `AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `WALIDATORY_CELU`, `SEKRETY`, `TYLKO_LOKALNIE`; `KontekstAkcji` i `Wspolpracownicy` (obiekty instancji `Akcje` wstrzykiwane modułom domen); dawny `akcje_zarzadzania.py` | administrator | tak |
| `odczyty.py` | warstwa 5; odczyty obszarów zarządzania pobierane na żądanie: `ODCZYTY`, `odczytaj`, `LIMIT_ZDALNY_S`, `OdczytySerwerow` (na innym serwerze przez SSH); dawny `odczyty_zarzadzania.py` | administrator | tak |
| `historia_napraw.py` | warstwa 5; historia napraw z dziennika akcji: wybór wpisów, filtry, łączenie serii kosza; dawny `historia_napraw.py` z korzenia pakietu | administrator | tak |

## Sprzątanie
Pakiet nie tworzy plików: dziennik akcji zapisuje `rdzen/dziennik.py`, a stan akcji (tokeny) trzyma `Uwierzytelnianie` w pamięci.
