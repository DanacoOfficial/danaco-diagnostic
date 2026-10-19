# `testy/architektura/` — testy architektury programu

## Cel
Pilnują reguł z projektu docelowego: kierunku importów między warstwami i domenami, braku nowych cykli, rozmiaru modułów, słownictwa (polskie
nazwy, bez słów zakazanych), liczby szerokich `except`, zapisu plików wyłącznie przez `rdzen/pliki.py`, układu README każdego katalogu, aliasów
zgodności po przeniesieniach oraz czystości lintera. Większość to zapadki: stan z początku fali 1 jest zamrożony w stałych na początku testu
i nie może rosnąć; maleć może bez zmiany pliku (opróżnianie list to zadanie kolejnych fal). Graf importów liczy
`narzedzia/architektura/graf_importow.py`; testy ładują go po ścieżce i pomijają się, gdy kodu uruchomiono poza repozytorium.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy/architektura -t . -q` (pakiet ma wspólny `__init__.py` bez `load_tests`, więc samo
`python3 -m unittest testy.architektura` nie znajdzie testów), pełny zestaw `testy/rownolegle.py` oraz wykonawcy pakietów prac przed scaleniem gałęzi.
Po scaleniu fali właściciel pakietu rdzeniowego odświeża listy: `python3 narzedzia/architektura/graf_importow.py --json`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |
| `test_warstwy.py` | import tylko „w dół” według macierzy warstw, inne domeny wyłącznie przez `__init__`; lista dzisiejszych naruszeń zamrożona; testy samej macierzy i grafu na próbnym pakiecie | administrator | tak |
| `test_cykle.py` | silnie spójne składowe grafu importów (Tarjan); lista cykli zamrożona w `cykle.json`, nowego cyklu test nie przepuszcza, zniknięcie dozwolone (ostrzeżenie) | administrator | tak |
| `cykle.json` | zamrożone cykle importów po fali 1: węzły, powód i pakiet prac, który cykl rozetnie (`do_usuniecia_przez`) | administrator | tak |
| `test_rozmiary.py` | moduły ponad 800 wierszy tylko z listy wyjątków z terminem podziału i bez wzrostu; 600–800 wierszy raportowane ostrzeżeniem | administrator | tak |
| `test_slownictwo.py` | angielskie słowa w nazwach publicznych i słowa zakazane: liczniki nie rosną; identyfikatory bez znaków diakrytycznych | administrator | tak |
| `test_wyjatki.py` | liczba `except Exception`, `except BaseException` i gołych `except` w pakiecie nie rośnie | administrator | tak |
| `test_zapis_atomowy.py` | bezpośrednie zapisy plików (`write_text`, `write_bytes`, `open(…, "w")`) poza `rdzen/pliki.py` tylko z zamrożonych miejsc | administrator | tak |
| `test_readme_katalogow.py` | każdy katalog repozytorium z plikami ma `README.md` z czterema nagłówkami; zamrożona lista dzisiejszych braków | administrator | tak |
| `test_aliasy.py` | aliasy zgodności mają wzorcową treść, wskazują istniejące moduły i są tym samym obiektem; w korzeniu pakietu nie powstają nowe moduły | administrator | tak |
| `test_ruff.py` | `ruff check app` bez nowych błędów (bez `ruff` w `PATH` pominięty); zamrożone błędy w cudzych plikach fali 1 | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy tylko czytają pliki repozytorium. Gdy lista zamrożona się opróżni (naruszenia warstw, cykle, braki README,
błędy ruff), usuń ją razem z testem jej nieprzekraczania i zostaw samą regułę.
