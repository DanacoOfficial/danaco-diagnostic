# app/danaco_diagnostic/akcje

## Cel
Warstwa 5: zamknięta lista akcji naprawczych strony. Każda akcja przechodzi trzy kroki: przygotowanie (opis, skutki, ryzyko i jednorazowy token),
wykonanie (token, hasło bez zalogowania, ponowna walidacja celu) i wpis w dzienniku akcji. Akcje na innym serwerze Danaco wykonuje on sam, na
polecenie podpisane przez serwer naprawczy. Pakiet zastąpił dawny moduł `akcje.py`; ścieżka importu `danaco_diagnostic.akcje` zostaje.

Treść akcji nie leży tu, tylko w modułach domen (`domeny/<domena>/…`), które spełniają protokół `ModulAkcji` z `rejestr.py`: krotka `AKCJE`, `waliduj_cel(akcja, cel)`,
`przygotuj(k, ustawienia, akcja, cel) -> OpisAkcji` i `wykonaj(k, ustawienia, akcja, cel) -> dict`; opcjonalnie `ODCZYTU`, `POJEDYNCZO`, `LOKALNE`, `wymaga_hasla`.
Nowa akcja to więc: moduł domeny w protokole, wpis w `REJESTR`, nazwa w `testy/kontraktowe/kontrakt/akcje.json` (świadoma zmiana kontraktu) i test. `Akcje` nie ma
metod dla poszczególnych akcji: woła moduł przez rejestr i podaje mu `KontekstAkcji` z obiektami swojej instancji (`k.wspolpracownicy`: dostęp, sąsiedzi, sondy połączeń,
blokady, oczekiwanie). Opis akcji ma jedną reprezentację, `OpisAkcji`; odpowiedź dla okna potwierdzenia składa wyłącznie `cele.opis_odpowiedzi`.

## Kto korzysta
- `usluga.py` i `__main__.py` (budują `Akcje`), trasy HTTP (`serwer.py`, od fali 2 `http/trasy/*`), `domeny/asystent/usluga.py` (`AKCJE`,
  `WALIDATORY_CELU`);
- testy `testy/test_akcje*.py`, `testy/test_rejestr_akcji.py`, `testy/test_nazwy_akcji.py`, `testy/kontraktowe/test_lista_akcji.py` (lista akcji zamrożona w `kontrakt/akcje.json`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | warstwa 5; fasada: `Akcje`, `AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `WALIDATORY_CELU`, `SEKRETY`, `TYLKO_LOKALNIE` oraz nazwy podmieniane w testach (`dziennik`, `time`, `kontenery`, `maszyny`) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `wykonanie.py` | warstwa 5; klasa `Akcje` (do 400 wierszy): przygotowanie, wykonanie, polecenia podpisane, blokady, odświeżenie stanu po akcji, wpisy dziennika; wywołuje moduły akcji przez `rejestr` | administrator | tak |
| `rejestr.py` | warstwa 5; protokół `ModulAkcji` i `REJESTR`: jawna lista modułów akcji domen (nowe ścieżki `domeny/…`), z której powstają `AKCJE`, `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `WALIDATORY_CELU`, `SEKRETY`, `TYLKO_LOKALNIE`; `KontekstAkcji` i `Wspolpracownicy` (obiekty instancji `Akcje` wstrzykiwane modułom domen); dawny `akcje_zarzadzania.py` | administrator | tak |
| `cele.py` | warstwa 5; wspólne dla akcji: źródło i sekret zlecenia na czas wywołania (`dane_zadania`), skracanie wartości do dziennika, `cel_pusty`, `opis_odpowiedzi` (jedyne miejsce, które zamienia `OpisAkcji` na odpowiedź dla okna potwierdzenia) | administrator | tak |
| `zdalnie.py` | warstwa 5; akcje na innym serwerze Danaco: polecenia podpisane przez `Sasiedzi`, limity czasu, sprawdzenie odpowiedzi, odczyty tylko do wglądu (przełączenie na wspólnego wykonawcę zdalnego: fala 3) | administrator | tak |
| `odczyty.py` | warstwa 5; odczyty obszarów zarządzania pobierane na żądanie: `ODCZYTY`, `odczytaj`, `LIMIT_ZDALNY_S`, `OdczytySerwerow` (na innym serwerze przez SSH); dawny `odczyty_zarzadzania.py` | administrator | tak |
| `historia_napraw.py` | warstwa 5; historia napraw z dziennika akcji: wybór wpisów, filtry, łączenie serii kosza; dawny `historia_napraw.py` z korzenia pakietu | administrator | tak |

Moduły akcji (poza tym katalogiem, w protokole `ModulAkcji`) wydzielone z dawnej klasy `Akcje`: `domeny/zarzadzanie/{procesy_akcje,maszyny_akcje,serwer_akcje,dostep_akcje,uslugi_akcje,zadania_akcje}.py`,
`domeny/aktualizacje/akcje.py`, `domeny/serwery/polaczenia.py` (akcje `testuj-polaczenia` i `napraw-polaczenia` obok testów połączeń).

## Sprzątanie
Pakiet nie tworzy plików: dziennik akcji zapisuje `rdzen/dziennik.py`, a stan akcji (tokeny) trzyma `Uwierzytelnianie` w pamięci.
