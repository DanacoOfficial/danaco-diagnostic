# dokumentacja/danaco-code-cli-config/zrodla — źródła wykazu konfiguracji Code CLI

## Cel
Generatory i dane wejściowe wykazu `diagnostic-config/code-cli-config-index.json` i pakietów pracy.

## Kto korzysta
Administrator przy odtwarzaniu wykazu (np. po zmianie wersji Code CLI); podagenci opracowujący zalecenia.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zbierz-stan-serwera.py` | stan złożonych miejsc i polityki zarządzanej jednego serwera (JSON na stdout; uruchamiany przez `sudo`) | administrator | tak |
| `stan-danaco-server.json` | stan danaco-server z 2026-10-11 | `zbierz-stan-serwera.py` | tak (odtwarzalny) |
| `stan-danaco-nexus.json` | stan danaco-nexus z 2026-10-11 | `zbierz-stan-serwera.py` | tak (odtwarzalny) |
| `buduj-wykaz.py` | etap `fakty` (paczki z indeksów walidatora, specyfikacji Diagnostic, binarki i stanu) i etap `scal` (wykaz JSON) | administrator | tak |
| `buduj-pakiety.py` | pakiety pracy: różnice obecnej konfiguracji od zaleceń, osobno dla każdego serwera | administrator | tak |
| `buduj-katalog-code-cli.py` | katalog Code CLI dla panelu i walidatora składania (wynik na stdout; instalowany jako `danaco-code-cli-config/opcje/code-cli.json` na obu serwerach; zapas pod dawną nazwą pliku opcji jest do usunięcia w fazie 4) | administrator | tak |
| `zasady-prostego-jezyka.md` | zasady prostych opisów dla właściciela (format `proste-opisy/*.tsv`) | administrator | tak |
| `proste-opisy/` | proste opisy pozycji (co robi, co polecam, dlaczego), po jednym pliku na paczkę | podagenci, administrator | tak |
| `powody-blokad.tsv` | powody blokad pozycji katalogu prostym językiem (id, powód); nadpisują uzasadnienie z zaleceń przy generowaniu katalogu | administrator | tak |
| `buduj-strone-wyboru.py` | strona HTML dla właściciela do wyboru wartości każdej pozycji (wynik na stdout; trafia do katalogu odbiorcy `to-owner` w `danaco-cloud` na danaco-server; nazwa pliku wynikowego jest w skrypcie) | administrator | tak |
| `buduj-czytelny-wykaz.py` | czytelny wykaz JSON pogrupowany w kategorie (wynik na stdout) | administrator | tak |
| `zasady-zalecen.md` | zasady i format opracowania zaleceń (fakty o środowisku, ustalenia z pomiarów) | administrator | tak |
| `paczki/` | pozycje wykazu z faktami, podzielone na 7 paczek | `buduj-wykaz.py fakty` | tak (odtwarzalny) |
| `zalecenia/` | zalecenia Danaco dla każdej paczki (TSV) | podagenci, administrator | tak |

## Sprzątanie
`paczki/` i pliki `stan-*.json` odtwarza się generatorami. `zalecenia/` to praca merytoryczna — nie usuwać; przy nowej wersji
Code CLI uzupełniać o pozycje dodane.
