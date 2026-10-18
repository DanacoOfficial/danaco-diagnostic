# app/testy/architektura

## Cel
Testy architektury programu: pilnują reguł z projektu docelowego (`docs/audyt-2026-10-18/P0-projekt-architektury.md`, rozdz. B):
kierunku importów między warstwami, braku nowych cykli, rozmiaru modułów, słownictwa (polskie nazwy, bez słów zakazanych),
liczby szerokich `except`, zapisu plików wyłącznie przez `rdzen/pliki.py`, układu README każdego katalogu i aliasów
tożsamościowych po przeniesieniach. Większość testów to zapadki: stan z początku fali 1 jest zamrożony w plikach JSON obok
testu i nie może rosnąć; maleć może bez zmiany pliku (opróżnienie list to zadanie fal 2–3).

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest testy.architektura -q` (także `testy.rownolegle jednostkowe` i narzędzie wydań przez
testy jednostkowe); wykonawcy pakietów naprawy przed scaleniem gałęzi.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |
| `test_ruff.py` | `ruff check app` bez nowych błędów (bez `ruff` w `PATH` pominięty) | administrator | tak |
| `ruff-znane.json` | zamrożone błędy ruff w cudzych plikach fali 1 (po scaleniu fali 1 pusty) | administrator | tak |
| `test_warstwy.py` | graf importów z AST po podpakietach; import tylko „w dół” według macierzy warstw B.1 | administrator | tak |
| `naruszenia-warstw.json` | zamrożone dzisiejsze naruszenia warstw (zapadka: lista nie rośnie) | administrator | tak |
| `test_cykle.py` | silnie spójne składowe grafu importów (Tarjan); zamrożona lista dzisiejszych cykli | administrator | tak |
| `cykle.json` | zamrożone cykle importów | administrator | tak |
| `test_rozmiary.py` | moduły ponad 800 wierszy tylko z listy wyjątków z terminem podziału; 600–800 raportowane | administrator | tak |
| `rozmiary.json` | wyjątki rozmiaru z terminami | administrator | tak |
| `test_slownictwo.py` | angielskie słowa w nazwach publicznych i słowa zakazane poza cudzymi nazwami — liczniki nie rosną | administrator | tak |
| `slownictwo.json` | zamrożone liczniki słownictwa | administrator | tak |
| `test_wyjatki.py` | liczba `except Exception` i `except BaseException` w pakiecie nie rośnie | administrator | tak |
| `test_zapis_atomowy.py` | zapisy plików poza `rdzen/pliki.py` (`write_text`, `write_bytes`, `open(..., "w")`) tylko z zamrożonej listy | administrator | tak |
| `zapis-atomowy.json` | zamrożone miejsca zapisu poza `rdzen/pliki.py` | administrator | tak |
| `test_readme_katalogow.py` | każdy katalog repozytorium ma `README.md` z czterema nagłówkami; zamrożona lista dzisiejszych braków | administrator | tak |
| `readme-braki.json` | zamrożone katalogi bez pełnego README | administrator | tak |
| `test_aliasy.py` | aliasy zgodności wskazują istniejące moduły i są tym samym obiektem w `sys.modules`; w korzeniu pakietu nie powstają nowe moduły | administrator | tak |
| `korzen-pakietu.json` | zamrożona lista modułów korzenia pakietu jeszcze nieprzeniesionych do podpakietów | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy nie zapisują plików.
