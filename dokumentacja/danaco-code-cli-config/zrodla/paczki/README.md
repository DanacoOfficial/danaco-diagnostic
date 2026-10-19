# zrodla/paczki — pozycje wykazu z faktami

## Cel
Pozycje wykazu konfiguracji Code CLI z faktami (typ, wartość domyślna, obecność w binarce, opisy, obecne wartości na
serwerach), podzielone na 7 paczek do opracowania zaleceń.

## Kto korzysta
`buduj-wykaz.py scal`, podagenci opracowujący zalecenia.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zmienne-narzedzia-agenci-sesje.json` | zmienne: narzędzia, podagenci, zadania w tle, sesje, interfejs, skille, MCP | `buduj-wykaz.py fakty` | tak (odtwarzalny) |
| `zmienne-dostawcy-siec-telemetria.json` | zmienne: uwierzytelnianie, dostawcy, telemetria, sieć, aktualizacje, diagnostyka | `buduj-wykaz.py fakty` | tak (odtwarzalny) |
| `zmienne-model-kontekst-pamiec.json` | zmienne: model, wysiłek, cache, kontekst, pamięć, tożsamość, parametry API | `buduj-wykaz.py fakty` | tak (odtwarzalny) |
| `zmienne-spoza-indeksu.json` | zmienne `CLAUDE_*`/`ANTHROPIC_*` czytane przez binarkę, nieobecne w indeksie | `buduj-wykaz.py fakty` | tak (odtwarzalny) |
| `zmienne-ogolne.json` | zmienne ogólne środowiska czytane przez binarkę | `buduj-wykaz.py fakty` | tak (odtwarzalny) |
| `ustawienia.json` | klucze ustawień | `buduj-wykaz.py fakty` | tak (odtwarzalny) |
| `flagi-hooki-narzedzia-pola.json` | flagi CLI, zdarzenia hooków, narzędzia, pola profilu i miejsca | `buduj-wykaz.py fakty` | tak (odtwarzalny) |

## Sprzątanie
Nadpisywane przy każdym `buduj-wykaz.py fakty`.
