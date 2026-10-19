# `testy/jednostkowe/interfejs/` — testy warstwy 2, `danaco_diagnostic/interfejs/` i narzędzi interfejsu

## Cel
Testy jednostkowe składania strony z komponentów: manifest i jego grupy, katalog komponentów, aplikacja instalowana, kaskada arkuszy, rejestracje blokad przeładowania oraz narzędzia
`narzedzia/interfejs/` (zmiana nazwy komponentu i części zmienne README). Testy, które składają całą stronę i pakiety na żądanie, leżą jeszcze w płaskich plikach `testy/test_skladanie_interfejsu.py`,
`test_strona.py`, `test_szablon_funkcje.py` i `test_pakiety_na_zadanie.py` (właściciel: pakiet interfejsu); przenosi je relokacja w fali 3.

## Kto korzysta
Pełny zestaw testów (`testy/rownolegle.py` odkrywa podkatalogi samodzielnie) oraz wykonawcy zmieniający moduły `danaco_diagnostic/interfejs/`, manifest, komponenty lub `narzedzia/interfejs/`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |
| `kaskada-pary.json` | lista 13 zamierzonych par klas CSS zależnych od kolejności arkuszy (zapadka testu `test_kaskada_klas.py`) | administrator | tak |
| `test_aplikacja.py` | aplikacja instalowana: manifest PWA, service worker z wersją programu, ikony, pakiety edytora i terminala ze skrótem do ETag | administrator | tak |
| `test_blokady_przeladowania.py` | rejestracje blokad przeładowania w 13 komponentach z formularzami: po jednej na komponent, na poziomie modułu tylko w pakietach na żądanie (program główny jest w cyklu importów z `nowa-wersja.js`) | administrator | tak |
| `test_kaskada_klas.py` | pary klas zależne od kolejności arkuszy wyliczone z arkuszy i porównane z `kaskada-pary.json` (nowa para to czerwony test) | administrator | tak |
| `test_katalog_komponentow.py` | katalog komponentów: nazwa → katalog dla układu płaskiego i pogrupowanego, błędy przy powtórzonej nazwie i braku README | administrator | tak |
| `test_manifest.py` | manifest interfejsu: kształt `manifest.json`, grupy komponentów (14 dozwolonych, każdy komponent ma jedną), rozwiązanie nazw na pliki, błędy przy nieznanych komponentach | administrator | tak |
| `test_przenies_komponent.py` | narzędzie `przenies_komponent.py`: katalog, pliki, klasy, manifest, importy i selektory testów na małym drzewie szablonu (z `git mv` i bez), zakres, ostrzeżenia | administrator | tak |
| `test_readme_komponentow.py` | generator `readme_komponentow.py`: czytnik modułów ES, graf importów, bloki ze znacznikami, wykaz grup, a w repozytorium — aktualne bloki, „Cel” w każdym README i wykazy plików równe zawartości katalogów | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Nowy plik testów dopisz do tabeli wyżej razem z jednozdaniowym opisem tego, co sprawdza.
