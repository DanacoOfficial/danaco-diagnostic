# app/szablon/terminal

## Cel
Pakiet terminala w przeglądarce: emulator xterm.js 6.0.0 (licencja MIT) z dopasowaniem do okna (`addon-fit`) i szerokościami znaków Unicode 11
(`addon-unicode11`), zbudowany do jednego pliku `terminal.js` (zmienna globalna `DanacoTerminal`, funkcja `utworz`). Usługa podaje go pod adresem
`/terminal.js` (jawny, bez logowania, z `ETag` i `Cache-Control: no-cache`), a strona pobiera go dopiero przy otwarciu terminala i wstawia jako skrypt;
polityka treści strony zna jego skrót SHA-256 (liczony w `danaco_diagnostic/strona.py` przy każdym wygenerowaniu strony), więc przerobiony plik
nie zostanie wykonany. Style xterm.js trafiają do arkuszy konstruowanych w cieniu DOM, bo polityka treści nie przepuszcza elementów `style`
(zamiany robi `zrodlo/zbuduj.mjs`, który przerywa budowę, gdy wersja xterm.js ma inną liczbę takich miejsc).

## Kto korzysta
`danaco_diagnostic/aplikacja.py` i `serwer.py` (podawanie pliku), `danaco_diagnostic/strona.py` (skrót w polityce treści), strona `index.html`
(widok terminala), testy (`testy/test_serwer.py`, `testy/test_strona.py`, scenariusze przeglądarkowe).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `terminal.js` | zbudowany pakiet, ok. 380 kB, ładowany leniwie | `zrodlo/zbuduj.sh` | tak |
| `licencje.txt` | pełne teksty licencji pakietów zawartych w `terminal.js`, podawane pod `/terminal-licencje.txt` | `zrodlo/zbuduj.mjs` | tak |
| `zrodlo/` | kod wejściowy, wersje pakietów i skrypt budowy (opis: `zrodlo/README.md`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Po zmianie w `zrodlo/` uruchom `zrodlo/zbuduj.sh` i zatwierdź zmieniony `terminal.js` razem ze źródłem.
