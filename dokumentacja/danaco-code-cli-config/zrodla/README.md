<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# dokumentacja/danaco-code-cli-config/zrodla — źródła wykazu konfiguracji Code CLI

## Cel
Generatory i dane wejściowe wykazu `diagnostic-config/code-cli-config-index.json` i pakietów pracy.

## Kto korzysta
Admin przy odtwarzaniu wykazu (np. po zmianie wersji Code CLI); podagenci opracowujący zalecenia.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `zbierz-stan-serwera.py` | stan złożonych miejsc i polityki zarządzanej jednego serwera (JSON na stdout; uruchamiany przez `sudo`) | admin | tak |
| `stan-danaco-server.json` | stan danaco-server z 2026-10-11 | `zbierz-stan-serwera.py` | tak (odtwarzalny) |
| `stan-danaco-nexus.json` | stan danaco-nexus z 2026-10-11 | `zbierz-stan-serwera.py` | tak (odtwarzalny) |
| `buduj-wykaz.py` | etap `fakty` (paczki z indeksów walidatora, specyfikacji Diagnostic, binarki i stanu) i etap `scal` (wykaz JSON) | admin | tak |
| `buduj-pakiety.py` | pakiety pracy: różnice obecnej konfiguracji od zaleceń, osobno dla każdego serwera | admin | tak |
| `buduj-katalog-code-cli.py` | katalog Code CLI dla panelu i walidatora składania (wynik na stdout; instalowany jako `danaco-code-cli-config/opcje/code-cli.json` na obu serwerach): pole wersji `code_cli_version` ze zmiennej `DANACO_CODE_CLI_VERSION_FREEZE` (`code-cli/release-rules.json`, opcjonalny trzeci argument), pola `plik`/`sciezka` w plikach obecnego układu kont (`app/danaco_diagnostic/config_account_files.py`) | admin | tak |
| `zasady-prostego-jezyka.md` | zasady prostych opisów dla właściciela (format `proste-opisy/*.tsv`) | admin | tak |
| `proste-opisy/` | proste opisy pozycji (co robi, co polecam, dlaczego), po jednym pliku na paczkę | podagenci, admin | tak |
| `powody-blokad.tsv` | powody blokad pozycji katalogu prostym językiem (id, powód); nadpisują uzasadnienie z zaleceń przy generowaniu katalogu | admin | tak |
| `buduj-strone-wyboru.py` | strona HTML dla właściciela do wyboru wartości każdej pozycji (wynik na stdout; trafia do `/danaco-server/danaco-cloud/to-owner/admin/wybor-zmiennych-silnika-cli.html`) | admin | tak |
| `buduj-czytelny-wykaz.py` | czytelny wykaz JSON pogrupowany w kategorie (wynik na stdout) | admin | tak |
| `zasady-zalecen.md` | zasady i format opracowania zaleceń (fakty o środowisku, ustalenia z pomiarów) | admin | tak |
| `paczki/` | pozycje wykazu z faktami, podzielone na 7 paczek | `buduj-wykaz.py fakty` | tak (odtwarzalny) |
| `zalecenia/` | zalecenia Danaco dla każdej paczki (TSV) | podagenci, admin | tak |
| `__pycache__/` | bajtkod generatorów Pythona; powstaje przy uruchomieniu, nie należy do zawartości; do kosza przed commitem | Python | nie |

## Sprzątanie
`paczki/` i pliki `stan-*.json` odtwarza się generatorami. `zalecenia/` to praca merytoryczna — nie usuwać; przy nowej wersji
Code CLI uzupełniać o pozycje dodane.
