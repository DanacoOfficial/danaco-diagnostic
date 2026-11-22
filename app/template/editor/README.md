<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# app/template/editor

## Cel
Pakiet edytora kodu strony diagnostyki: CodeMirror 6 (licencja MIT) z kolorowaniem składni, numerami wierszy, szukaniem i zamianą,
cofaniem i wcięciami, zbudowany do jednego pliku `editor.js`. Usługa podaje go pod adresem `/edytor.js` (jawny, bez logowania, z `ETag`
i `Cache-Control: no-cache`), a strona pobiera go dopiero przy otwarciu pliku tekstowego i wstawia jako skrypt; polityka treści strony zna
jego skrót SHA-256 (liczony w `danaco_diagnostic/page.py` przy każdym wygenerowaniu strony), więc przerobiony plik nie zostanie wykonany.

## Kto korzysta
`danaco_diagnostic/app.py` i `server.py` (podawanie pliku), `danaco_diagnostic/page.py` (skrót w polityce treści), strona `index.html`
(widok edycji pliku), testy (`tests/test_server.py`, `tests/test_page.py`, scenariusze przeglądarkowe).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `editor.js` | zbudowany pakiet (zmienna globalna `DanacoEdytor`, funkcja `utworz`), ok. 690 kB, ładowany leniwie | `source/build.sh` | tak |
| `licenses.txt` | pełne teksty licencji wszystkich pakietów zawartych w `editor.js`, podawane pod `/edytor-licencje.txt` | `source/build.mjs` | tak |
| `source/` | kod wejściowy, wersje pakietów i skrypt budowy (opis: `source/README.md`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Po zmianie w `source/` uruchom `source/build.sh` i zatwierdź zmieniony `editor.js` razem ze źródłem.
