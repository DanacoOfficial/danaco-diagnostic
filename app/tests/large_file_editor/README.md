<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# app/testy/edytor_duzy
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# app/tests/large_file_editor

## Cel
Narzędzia testów Edytora plików w trybie porcjowym (pliki do 1 GiB), które potrzebują prawdziwych procesów operacji i dużego pliku: proces operacji
bez ustawień usługi (`file_editor_chunked_process.py`) i pomiar na pliku o rozmiarze do 1 GiB (`file_editor_chunked_1gib.py`): odczyt fragmentów, szukanie
wprzód i wstecz, przejście do wiersza, zapis łat przez usługę (sesja, porcje do 8 MiB, podgląd, zapis), sumy SHA-256 liczone niezależnie od programu, kopia
poprzedniej wersji w koszu, odmowa powyżej 1 GiB oraz szczytowe zużycie pamięci każdej operacji i usługi.

## Kto korzysta
- `../test_file_editor_chunked_service.py` (klasa `TestPrzezProces`): usługa zleca operacje prawdziwym procesom `file_editor_chunked_process.py`.
- Ręcznie na danaco-nexus: `python3 tests/large_file_editor/file_editor_chunked_1gib.py <katalog-tymczasowy> [rozmiar-w-MiB]` (domyślnie 1024); wynik na stdout i w `wynik-pomiaru.txt`
  w katalogu ze zmiennej `W` (albo bieżącym).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `file_editor_chunked_process.py` | proces operacji `edytor-duzy-*` jak `danaco-diagnostic pliki <operacja> -`, zasady kosza ze zmiennych `DANACO_PROBA_KOSZ` i `DANACO_PROBA_NAKLADKA`, szczyt pamięci (VmHWM) do pliku `DANACO_PROBA_PAMIEC` | danaco-official | tak |
| `file_editor_chunked_1gib.py` | pomiar na pliku do 1 GiB (plik testowy w podanym katalogu tymczasowym, usuwany po teście) | danaco-official | tak |

## Sprzątanie
Pomiar tworzy plik testowy (do 1 GiB), kopię poprzedniej wersji w własnym koszu próbnym i nowy plik w katalogu `edytor-duzy-pomiar-<pid>` w katalogu podanym w argumencie; całość jest
usuwana w bloku `finally` (także po błędzie). Pomiar potrzebuje w tym katalogu około 2,1 GiB wolnego miejsca (oryginał, nowa wersja i jej kopia w koszu próbnym to dwa i-węzły).
