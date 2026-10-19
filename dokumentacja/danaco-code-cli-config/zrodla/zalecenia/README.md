# zrodla/zalecenia — zalecenia Danaco dla pozycji wykazu

## Cel
Zalecenia (decyzja, wartość dla sesji właściciela i dla miejsc aplikacji, warstwa, zakres, uzasadnienie) dla każdej pozycji
wykazu konfiguracji Code CLI, po jednym pliku TSV na paczkę z `../paczki/`. Format i zasady: `../zasady-zalecen.md`.

## Kto korzysta
`buduj-wykaz.py scal`; właściciel i agenci przy przeglądzie zaleceń.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zmienne-narzedzia-agenci-sesje.tsv` | zalecenia paczki o tej samej nazwie | podagent (2026-10-11) | tak |
| `zmienne-dostawcy-siec-telemetria.tsv` | zalecenia paczki o tej samej nazwie | podagent (2026-10-11) | tak |
| `zmienne-model-kontekst-pamiec.tsv` | zalecenia paczki o tej samej nazwie | podagent (2026-10-11) | tak |
| `zmienne-spoza-indeksu.tsv` | zalecenia paczki o tej samej nazwie | podagent (2026-10-11) | tak |
| `zmienne-ogolne.tsv` | zalecenia paczki o tej samej nazwie | podagent (2026-10-11) | tak |
| `ustawienia.tsv` | zalecenia paczki o tej samej nazwie | podagent (2026-10-11) | tak |
| `flagi-hooki-narzedzia-pola.tsv` | zalecenia paczki o tej samej nazwie (wiersz `wyjatek` dopisany przez administratora) | podagent, administrator | tak |

## Sprzątanie
Nie usuwać. Kolejność wierszy odpowiada kolejności paczek (nazwy powtarzające się w paczce dopasowuje się kolejnością).
