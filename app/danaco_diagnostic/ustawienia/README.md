# `danaco_diagnostic/ustawienia/` — warstwa 1: ustawienia usługi

## Cel
Model pliku `ustawienia.json` (sekcje jako klasy niezmienne), wartości domyślne i zbiory znanych pól (kontrakt pliku), walidacja
wartości z czytelnym komunikatem o polu, wczytanie pliku oraz scalanie żywych ustawień z plikiem startowym przy instalacji.
Pakiet importuje wyłącznie `rdzen/` i bibliotekę standardową; nie zna domen programu.

## Kto korzysta
Każdy moduł, który potrzebuje `Ustawienia` (przez `from .ustawienia import …` — pakiet reeksportuje wszystko, co importowano z dawnego
modułu `ustawienia.py`), `usluga.py` i `__main__.py` (`wczytaj`, `SCIEZKA_USTAWIEN`), instalator `danaco-diagnostic-zainstaluj`
(`python3 -m danaco_diagnostic.ustawienia.scalanie`), narzędzie wydań `danaco-diagnostic-wydanie` (zbiory `*_POLA` i
`POLA_NAJWYZSZEGO_POZIOMU` przy cofaniu wersji) oraz test kontraktowy `testy/kontraktowe/test_ustawienia_pola.py`.

## Wykaz
| Plik | Treść |
| --- | --- |
| `__init__.py` | reeksport nazw dawnego modułu (`Ustawienia`, klasy sekcji, stałe `*_DOMYSLNE` i `*_POLA`, `wczytaj`, `z_slownika`, `BladUstawien`, ścieżki) |
| `model.py` | klasy sekcji (`Ustawienia`, `Sasiad`, `Siec`, `Strony`, `Odwiedziny`, `Asystent`, `Mowa`, `DanacoConfig`, …) z właściwościami pochodnymi |
| `domyslne.py` | wzorce nazw, wartości domyślne, zbiory pól każdej sekcji, `POLA_WYCOFANE`, katalogi serwera (`domyslny_katalog_serwera()`, `domyslny_katalog_sekretow()`), `sciezka_ustawien()` |
| `wartosci.py` | odczyt pojedynczej wartości z danych pliku (`_tekst`, `_liczba`, `_calkowita`, `_sciezka`, `_lista_tekstow`, `_adres_url`, `_adres_ip`, …) |
| `podstawa.py` | sekcje `siec`, `zapomniane`, `konfiguracja_git`, `progi`, `co_ile_s`, `sasiedzi`, `poczta` i pola proste najwyższego poziomu |
| `strony.py` | sekcja `strony` (grupy, nadpisania celów, cele dodatkowe, porty poczty) |
| `odwiedziny.py` | sekcja `odwiedziny` (witryny, aliasy, zmiany źródła, Search Console, adresy wewnętrzne) |
| `asystent.py` | sekcja `asystent` z podsekcją `mowa` |
| `konfiguracja_code_cli.py` | sekcja `danaco_config` z podsekcją `publikacja` |
| `poczta.py` | sekcja `zarzadzanie_poczta` |
| `wczytanie.py` | `z_slownika` (złożenie `Ustawienia` ze słownika) i `wczytaj` (plik JSON) |
| `scalanie.py` | `scal()` i `main()`: scalanie żywych ustawień z plikiem startowym przy instalacji (dawny heredoc instalatora) |

## Sprzątanie
Nowa sekcja pliku ustawień to: klasa w `model.py`, zbiór pól i wartości domyślne w `domyslne.py`, funkcja walidująca w module sekcji,
wywołanie w `wczytanie.z_slownika`, reeksport w `__init__.py` oraz odświeżony plik `testy/kontraktowe/kontrakt/ustawienia-pola.json`
(test kontraktowy mówi, jak go wygenerować). Pole wycofane trafia do `POLA_WYCOFANE` (instalator usuwa je z żywych ustawień), a po
potwierdzeniu, że żaden serwer go nie ma, znika stamtąd. Testy: `testy/test_ustawienia.py`, `testy/test_config_ustawienia.py`,
`testy/jednostkowe/ustawienia/`.
