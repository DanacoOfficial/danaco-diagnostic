# `narzedzia/architektura/` — graf importów pakietu

## Cel
Jedna implementacja grafu importów pakietu `danaco_diagnostic` (drzewo składniowe, bez zależności spoza biblioteki standardowej): najczęściej
importowane i najwięcej importujące moduły (fan-in i fan-out, jak w projekcie architektury, rozdz. Z.1), cykle (algorytm Tarjana) i naruszenia
macierzy warstw (rozdz. B.1). Moduł przeniesiony do podpakietu jest rozpoznawany po dawnej nazwie z pliku-aliasu, a moduł jeszcze
nieprzeniesiony dostaje warstwę z tabeli docelowych ścieżek (rozdz. C.2), więc wynik nie zależy od tego, które pakiety prac już przenosiły moduły.

## Kto korzysta
Testy `app/testy/architektura/test_warstwy.py`, `test_cykle.py`, `test_rozmiary.py`, `test_zapis_atomowy.py` i `test_aliasy.py` (ładują plik po ścieżce)
oraz człowiek, który chce zobaczyć stan architektury i przygotować zamrożenie list po scaleniu fali.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `graf_importow.py` | `python3 narzedzia/architektura/graf_importow.py` wypisuje raport (także stan migracji: liczba aliasów oraz importy dawnym adresem i importy modułów z korzenia pakietu według pakietu importującego); `--json` daje stan do zamrożenia w testach; funkcje (`zbuduj_graf`, `naruszenia`, `cykle`, `polozenie`, `stan_migracji`) służą testom | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; narzędzie tylko czyta pliki. Tabela `DOCELOWE_SCIEZKI` w `graf_importow.py` jest potrzebna do usunięcia
aliasów (etap 5 migracji); po nim węzły dostają nazwy ścieżkowe i tabela znika razem z listami zamrożonymi w testach architektury.
