# app/asystent/konfiguracja-cli

## Cel
Profil Code CLI asystenta diagnostyki zbudowany według wzorca `danaco-code-cli-config` (profil `kod` generatora ustawień, nakładka z uzasadnieniem
każdego odstępstwa, walidacja `claude doctor`, lista kontrolna wdrożenia). Pełne uprawnienia asystenta (tryb `bypassPermissions`, bez piaskownicy)
to decyzja właściciela z 09.10.2026; sześć punktów listy kontrolnej oznaczonych BRAK (U01, U02, U05, U06, S01, S04) to jej świadome skutki.

## Kto korzysta
`danaco_diagnostic/asystent.py` i `asystent_proces.py` (czytają `ustawienia.json` i `zmienne.txt`), admin przy zmianie profilu albo wersji Code CLI
(`generuj.sh`), testy (`testy/test_asystent.py`: zgodność wyniku z bazą i nakładką, flag z `flagi.txt`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `generuj.sh` | generator → nakładka → walidator (z `claude doctor` przypięcia przedsionka) → lista kontrolna; zmienne `CODE_CLI_CONFIG`, `CLAUDE_BIN`, `WERSJA_CLI` | admin | tak |
| `naloz.py` | nakłada `nakladka.json` na `baza/`; wynik `ustawienia.json` i `zmienne.txt` | admin | tak |
| `nakladka.json` | odstępstwa asystenta od profilu `kod` (`ustaw`, `usun`, `zmienne_ustaw`) z uzasadnieniami | admin | tak |
| `baza/` | surowe wyjście generatora (`asystent-kod.settings.json`, `.zmienne.txt`, `.flagi.txt`) | `generuj.sh` | tak |
| `ustawienia.json` | plik `--settings` procesu asystenta | `naloz.py` | tak |
| `zmienne.txt` | zmienne procesu Code CLI (wartości `<…>` ustawia uruchomienie) | `naloz.py` | tak |
| `flagi.txt` | szablon flag uruchomienia (test sprawdza zgodność z `polecenie_claude`) | admin | tak |
| `kontrola/raport.md` | raport listy kontrolnej `bezpieczenstwo-wdrozenia` (profil usługa) dla tego profilu | `generuj.sh` | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; pliki z `baza/` i wyniki odtwarza `generuj.sh`.
