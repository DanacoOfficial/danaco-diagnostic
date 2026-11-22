<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# app/template/terminal

## Cel
Pakiet terminala w przeglądarce: emulator xterm.js 6.0.0 (licencja MIT) z dopasowaniem do okna (`addon-fit`) i szerokościami znaków Unicode 11
(`addon-unicode11`), zbudowany do jednego pliku `terminal.js` (zmienna globalna `DanacoTerminal`, funkcja `utworz`). Usługa podaje go pod adresem
`/terminal.js` (jawny, bez logowania, z `ETag` i `Cache-Control: no-cache`), a strona pobiera go dopiero przy otwarciu terminala i wstawia jako skrypt;
polityka treści strony zna jego skrót SHA-256 (liczony w `danaco_diagnostic/page.py` przy każdym wygenerowaniu strony), więc przerobiony plik
nie zostanie wykonany. Style xterm.js trafiają do arkuszy konstruowanych w cieniu DOM, bo polityka treści nie przepuszcza elementów `style`
(zamiany robi `source/build.mjs`, który przerywa budowę, gdy wersja xterm.js ma inną liczbę takich miejsc).

## Kto korzysta
`danaco_diagnostic/app.py` i `server.py` (podawanie pliku), `danaco_diagnostic/page.py` (skrót w polityce treści), strona `index.html`
(widok terminala), testy (`tests/test_server.py`, `tests/test_page.py`, scenariusze przeglądarkowe).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `terminal.js` | zbudowany pakiet, ok. 380 kB, ładowany leniwie | `source/build.sh` | tak |
| `licenses.txt` | pełne teksty licencji pakietów zawartych w `terminal.js`, podawane pod `/terminal-licencje.txt` | `source/build.mjs` | tak |
| `source/` | kod wejściowy, wersje pakietów i skrypt budowy (opis: `source/README.md`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Po zmianie w `source/` uruchom `source/build.sh` i zatwierdź zmieniony `terminal.js` razem ze źródłem.
