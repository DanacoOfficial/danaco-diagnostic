# `testy/jednostkowe/` — testy jednostkowe w układzie pakietu

## Cel
Testy modułów programu rozmieszczone tak, jak same moduły: jeden podkatalog na warstwę (`rdzen/`, `ustawienia/`, `wspolne/`, `interfejs/`,
`http/` …) albo na domenę (`domeny/<domena>/`). Test jednostkowy importuje moduł testowany i pomoce z `testy/pomoce/`, a nie inne testy.
Test, który potrzebuje roota, konta systemowego, programu zewnętrznego albo sieci, należy do `testy/integracyjne/` i sam się pomija z czytelnym
powodem.

## Kto korzysta
Pełny zestaw (`testy/rownolegle.py` odkrywa podkatalogi samodzielnie; każda klasa testów to osobna grupa), wykonawcy pakietów prac zmieniających
moduły danej warstwy. Płaskie pliki `testy/test_*.py` przeniesie do tych podkatalogów jedna mechaniczna relokacja w fali 3 (ma wcześniej
wyniesione wspólne podstawy do `pomoce/`); do tego czasu nowe testy warstw 0–2 powstają tutaj, a pozostałe obok modułów.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |
| `rdzen/` | testy warstwy 0: dziennik, kontekst, czas, teksty, polecenia, wyjątki, wersja, adresy IP, opis akcji (opis w `rdzen/README.md`) | administrator | tak |
| `ustawienia/` | testy warstwy 1: scalanie ustawień przy instalacji i reeksporty pakietu (opis w `ustawienia/README.md`) | administrator | tak |
| `wspolne/` | testy warstwy 2: polecenia poza sandboxem, nazwy kont kluczy dostępu (opis w `wspolne/README.md`) | administrator | tak |
| `interfejs/` | miejsce na testy składania strony, szablonu, manifestu i pakietów na żądanie (opis w `interfejs/README.md`) | administrator | tak |
| `zbieracze/` | testy warstwy 3: tablica sekcji stanu `SEKCJE` i składanie stanu serwera (opis w `zbieracze/README.md`) | administrator | tak |
| `http/` | miejsce na testy warstwy HTTP (opis w `http/README.md`) | administrator | tak |
| `domeny/` | miejsce na testy domen, po jednym podkatalogu na domenę (opis w `domeny/README.md`) | administrator | tak |
| `akcje/` | miejsce na testy warstwy 5, pakietu `akcje/` (opis w `akcje/README.md`) | administrator | tak |
| `usluga/` | miejsce na testy usługi, pakietu `usluga/` (opis w `usluga/README.md`) | administrator | tak |
| `polecenia/` | testy poleceń programu `danaco-diagnostic <polecenie>`: parser, tablica `POLECENIA` i same polecenia na atrapach (opis w `polecenia/README.md`) | administrator | tak |
| `pomiar/` | miejsce na testy skryptu pomiaru czasu na stronie witryn `app/pomiar/o.js` (opis w `pomiar/README.md`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy działają w katalogach tymczasowych usuwanych po teście. Katalog `testy/jednostkowe/<warstwa>/`
z `load_tests` w `__init__.py` pozwala uruchomić całą warstwę poleceniem `cd app && /usr/bin/python3 -m unittest testy.jednostkowe.<warstwa> -q`;
całość: `cd app && /usr/bin/python3 -m unittest discover -s testy/jednostkowe -t . -q`.
