# `testy/architektura/` — testy architektury programu

## Cel
Pilnują reguł z projektu docelowego: kierunku importów między warstwami i domenami, braku nowych cykli, rozmiaru modułów, słownictwa (polskie
nazwy, bez słów zakazanych), liczby szerokich `except`, zapisu plików wyłącznie przez `rdzen/pliki.py`, układu README każdego katalogu, aliasów
zgodności po przeniesieniach oraz czystości lintera. Większość to zapadki: stan po scaleniu fali 2 jest zamrożony w stałych na początku testu
albo w `cykle.json` i nie może rosnąć; maleć może bez zmiany pliku (opróżnianie list to zadanie kolejnych fal), a przy każdym wpisie stoi powód
i pakiet prac, który go usunie („do W11…”). Graf importów liczy
`narzedzia/architektura/graf_importow.py`; testy ładują go po ścieżce i pomijają się, gdy kodu uruchomiono poza repozytorium.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy/architektura -t . -q` (pakiet ma wspólny `__init__.py` bez `load_tests`, więc samo
`python3 -m unittest testy.architektura` nie znajdzie testów), pełny zestaw `testy/rownolegle.py` oraz wykonawcy pakietów prac przed scaleniem gałęzi.
Po scaleniu fali właściciel pakietu rdzeniowego odświeża listy: `python3 narzedzia/architektura/graf_importow.py --json`; testy same ostrzegają
(`python3 -m unittest discover … ` pokazuje ostrzeżenia na końcu), gdy wpis zamrożonej listy albo limit jest wyższy niż stan faktyczny, czyli gdy należy go zaostrzyć.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |
| `test_warstwy.py` | import tylko „w dół” według macierzy warstw, inne domeny wyłącznie przez `__init__`; lista naruszeń po fali 2 zamrożona i pogrupowana według tego, kto je usuwa (`NARUSZENIA_WG_PRZYCZYN`); testy samej macierzy i grafu na próbnym pakiecie | administrator | tak |
| `test_cykle.py` | silnie spójne składowe grafu importów (Tarjan); lista cykli zamrożona w `cykle.json`, nowego cyklu test nie przepuszcza, zniknięcie dozwolone (ostrzeżenie) | administrator | tak |
| `cykle.json` | zamrożone cykle importów po fali 2: węzły, powód i pakiet prac, który cykl rozetnie (`do_usuniecia_przez`) | administrator | tak |
| `test_rozmiary.py` | moduły ponad 800 wierszy tylko z listy wyjątków z terminem podziału (fala 3) i bez wzrostu; 600–800 wierszy raportowane ostrzeżeniem | administrator | tak |
| `test_slownictwo.py` | angielskie słowa w nazwach publicznych i słowa zakazane: liczniki nie rosną; identyfikatory bez znaków diakrytycznych | administrator | tak |
| `test_wyjatki.py` | liczba `except Exception`, `except BaseException` i gołych `except` w pakiecie nie rośnie; klasy wyjątków poza hierarchią `BladProgramu` (`rdzen/bledy.py`) tylko z zamrożonego inwentarza z powodem, wyjątki domen kończące się odpowiedzią dla strony dziedziczą z `BladAkcji` | administrator | tak |
| `test_zapis_atomowy.py` | dwie zapadki z powodem przy każdym wpisie: bezpośrednie zapisy plików (`write_text`, `write_bytes`, `open(…, "w")`) poza `rdzen/pliki.py` tylko z zamrożonych miejsc oraz własne kopie zapisu atomowego (`os.fsync`) poza tym modułem | administrator | tak |
| `test_readme_katalogow.py` | każdy katalog repozytorium z plikami ma `README.md` z czterema nagłówkami; zamrożona lista dzisiejszych braków | administrator | tak |
| `test_aliasy.py` | aliasy zgodności mają wzorcową treść, wskazują istniejące moduły i są tym samym obiektem; w korzeniu pakietu nie powstają nowe moduły; wyjątki od wzorca (alias z dołożonymi nazwami, opisy aliasów pomocy testów z prefiksem `testy/`) tylko z zamrożonej listy | administrator | tak |
| `test_importy_interfejsu.py` | importy interfejsu (projekt architektury D.2): moduły wspólne bez wiedzy o komponentach, podstawa bez domen, szkielet bez komponentów domenowych, domeny bez siebie nawzajem; dzisiejsze wyjątki zamrożone w `importy-interfejsu.json` | administrator | tak |
| `importy-interfejsu.json` | zamrożona lista importów interfejsu (zapadka testu `test_importy_interfejsu.py`; nowy plik daje `python3 narzedzia/interfejs/readme_komponentow.py --importy`) | administrator | tak |
| `test_ruff.py` | `ruff check app` bez błędów (bez `ruff` w `PATH` pominięty); lista znanych błędów jest pusta, więc każdy nowy błąd jest porażką | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy tylko czytają pliki repozytorium. Gdy lista zamrożona się opróżni (naruszenia warstw, cykle, braki README,
błędy ruff), usuń ją razem z testem jej nieprzekraczania i zostaw samą regułę.
