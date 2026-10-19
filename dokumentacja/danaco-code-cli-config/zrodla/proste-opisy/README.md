# zrodla/proste-opisy — proste opisy pozycji wykazu

## Cel
Opisy pozycji wykazu konfiguracji Code CLI prostym językiem (co robi, co polecam, dlaczego), po jednym pliku TSV na paczkę z `../paczki/`. Format i zasady: `../zasady-prostego-jezyka.md`.

## Kto korzysta
`../buduj-strone-wyboru.py` i `../buduj-czytelny-wykaz.py` (strona wyboru i czytelny wykaz dla właściciela), generator katalogu `../buduj-katalog-code-cli.py` (opisy w panelu).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zmienne-narzedzia-agenci-sesje.tsv` | opisy paczki o tej samej nazwie | podagenci, administrator | tak |
| `zmienne-dostawcy-siec-telemetria.tsv` | opisy paczki o tej samej nazwie | podagenci, administrator | tak |
| `zmienne-model-kontekst-pamiec.tsv` | opisy paczki o tej samej nazwie | podagenci, administrator | tak |
| `zmienne-spoza-indeksu.tsv` | opisy paczki o tej samej nazwie | podagenci, administrator | tak |
| `zmienne-ogolne.tsv` | opisy paczki o tej samej nazwie | podagenci, administrator | tak |
| `ustawienia.tsv` | opisy paczki o tej samej nazwie | podagenci, administrator | tak |
| `flagi-hooki-narzedzia-pola.tsv` | opisy paczki o tej samej nazwie | podagenci, administrator | tak |

## Sprzątanie
Nie usuwać; praca merytoryczna. Przy nowej wersji Code CLI uzupełnić o pozycje dodane.
