# `danaco_diagnostic/rdzen/` — warstwa 0: rdzeń programu

## Cel
Podstawy, na których stoi cały program i które nie znają żadnej domeny: wyjątki z komunikatem po polsku, dziennik (systemowy i akcji),
zapis atomowy plików, kontekst jednej próbki stanu, czas, teksty polskie, uruchamianie poleceń bez powłoki, maskowanie sekretów,
uprawnienia i pamięć procesu, opis akcji dla okna potwierdzenia, adresy IP oraz wersja programu. Rdzeń importuje wyłącznie bibliotekę
standardową i własne moduły; typ `Ustawienia` pojawia się tylko pod `TYPE_CHECKING`.

## Kto korzysta
Wszystkie wyższe warstwy (`ustawienia/`, `wspolne/`, zbieracze, domeny, akcje, HTTP, usługa). Instalator i narzędzie wydań czytają wersję
programu przez `danaco_diagnostic.wersja_programu` (reeksport w `__init__.py` pakietu). Dawne importy (`from .kontekst import …`,
`from .dziennik import …`, `from .pliki import …`) działają przez aliasy w korzeniu pakietu do etapu 5 migracji.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | opis warstwy 0 | administrator | tak |
| `bledy.py` | warstwa 0: jedna hierarchia wyjątków — `BladProgramu` (komunikat, kod, pola dodatkowe), `BladZrodla`, `BladPolecenia`, `BladLimituCzasu`, `BladUstawien` oraz `BladAkcji` (kod, komunikat, pola dodatkowe: odmowa, którą strona dostaje w odpowiedzi) z podklasą `BladPliku`; wyjątki domen kończące się odpowiedzią dla strony (`BladKosztow`, `BladZlecen`, `BladWydania`, `BladMiejsca`) dziedziczą z `BladAkcji`; `domeny/wlasciciel/uwierzytelnianie.py` reeksportuje `BladAkcji` do fali 3 | administrator | tak |
| `dziennik.py` | warstwa 0: dziennik systemowy i dziennik akcji w plikach miesięcznych (`akcje-RRRR-MM.jsonl`, prawa 0640, odczyt od końca blokami), tłumienie powtórzeń błędu źródła | administrator | tak |
| `pliki.py` | warstwa 0: jedyne miejsce zapisu plików danych — plik tymczasowy, `fsync` pliku, podmiana nazwy, `fsync` katalogu (także katalogu otwartego jako `O_PATH`) | administrator | tak |
| `kontekst.py` | warstwa 0: `Kontekst` jednej próbki (pamięć między próbkami, wykonawca poleceń, wstrzyknięcia sekcji, które zbierają wyższe warstwy: `sekcja_stron` i `sekcja_konfiguracji_code_cli` ustawia kompozycja usługi), `bezpiecznie`, `niedostepne`; reeksportuje nazwy przeniesione do `czas`, `teksty`, `polecenia`, `bledy` | administrator | tak |
| `czas.py` | warstwa 0: `iso`, `czas_lokalny`, `unix_z_iso`, `STREFA_WYSWIETLANIA` | administrator | tak |
| `teksty.py` | warstwa 0: `liczba_z_nazwa`, `czas_trwania`, `zakoncz_zdanie`, `bajty_tekst`, `zaokraglij` | administrator | tak |
| `polecenia.py` | warstwa 0: `polecenie_systemowe` i `polecenie_systemowe_z_bledami` (bez powłoki, stałe środowisko, limit czasu) | administrator | tak |
| `oczyszczanie.py` | warstwa 0: maskowanie sekretów w poleceniach procesów, zanim trafią do stanu, dziennika albo strony | administrator | tak |
| `uprawnienia_uslugi.py` | warstwa 0: czy proces może zmienić właściciela pliku (root albo `CAP_CHOWN`) | administrator | tak |
| `pamiec_procesu.py` | warstwa 0: ograniczenie aren `malloc` i oddawanie nieużywanych stron systemowi | administrator | tak |
| `opis_akcji.py` | warstwa 0: `OpisAkcji`, rekord opisu akcji dla okna potwierdzenia | administrator | tak |
| `adresy_ip.py` | warstwa 0: `znormalizuj_adres` (kopia funkcji domeny odwiedzin do czasu jej przełączenia w fali 3) | administrator | tak |
| `wersja.py` | warstwa 0: `WERSJA_KONTRAKTU`, `NAZWA_USLUGI`, `wersja_programu` (plik `app/WERSJA`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Rdzeń nie importuje niczego spoza rdzenia (pilnuje tego `testy/architektura/test_warstwy.py`),
a pliki danych zapisuje się wyłącznie przez `pliki.py` (`test_zapis_atomowy.py`; własne kopie zapisu z `fsync` poza tym modułem są zamrożone i mają
tylko znikać). Nowa klasa wyjątku dziedziczy z `BladAkcji` (odmowa dla strony), `BladZrodla` albo `BladUstawien`; klasy poza hierarchią
`BladProgramu` zamraża `test_wyjatki.py`. Aliasy w korzeniu pakietu i reeksport nazw w `kontekst.py` znikają w etapie 5.
Testy: `testy/jednostkowe/rdzen/`, `testy/test_bledy.py`, `testy/test_kontekst.py`, `testy/test_pliki.py`, `testy/test_oczyszczanie.py`,
`testy/test_pamiec_procesu.py`, `testy/test_uprawnienia_uslugi.py`.
