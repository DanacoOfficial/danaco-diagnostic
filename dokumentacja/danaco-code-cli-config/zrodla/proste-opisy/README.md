<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# zrodla/proste-opisy — proste opisy pozycji wykazu

## Cel
Opisy pozycji wykazu konfiguracji Code CLI prostym językiem (co robi, co polecam, dlaczego), po jednym pliku TSV na paczkę z `../paczki/`. Format i zasady: `../zasady-prostego-jezyka.md`.

## Kto korzysta
`../buduj-strone-wyboru.py` i `../buduj-czytelny-wykaz.py` (strona wyboru i czytelny wykaz dla właściciela), generator katalogu `../buduj-katalog-code-cli.py` (opisy w panelu).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `zmienne-narzedzia-agenci-sesje.tsv` | opisy paczki o tej samej nazwie | podagenci, admin | tak |
| `zmienne-dostawcy-siec-telemetria.tsv` | opisy paczki o tej samej nazwie | podagenci, admin | tak |
| `zmienne-model-kontekst-pamiec.tsv` | opisy paczki o tej samej nazwie | podagenci, admin | tak |
| `zmienne-spoza-indeksu.tsv` | opisy paczki o tej samej nazwie | podagenci, admin | tak |
| `zmienne-ogolne.tsv` | opisy paczki o tej samej nazwie | podagenci, admin | tak |
| `ustawienia.tsv` | opisy paczki o tej samej nazwie | podagenci, admin | tak |
| `flagi-hooki-narzedzia-pola.tsv` | opisy paczki o tej samej nazwie | podagenci, admin | tak |

## Sprzątanie
Nie usuwać; praca merytoryczna. Przy nowej wersji Code CLI uzupełnić o pozycje dodane.
