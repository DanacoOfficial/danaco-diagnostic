# app/szablon/edytor

## Cel
Pakiet edytora kodu strony diagnostyki: CodeMirror 6 (licencja MIT) z kolorowaniem składni, numerami wierszy, szukaniem i zamianą,
cofaniem i wcięciami, zbudowany do jednego pliku `edytor.js`. Usługa podaje go pod adresem `/edytor.js` (jawny, bez logowania, z `ETag`
i `Cache-Control: no-cache`), a strona pobiera go dopiero przy otwarciu pliku tekstowego i wstawia jako skrypt; polityka treści strony zna
jego skrót SHA-256 (liczony w `danaco_diagnostic/strona.py` przy każdym wygenerowaniu strony), więc przerobiony plik nie zostanie wykonany.

## Kto korzysta
`danaco_diagnostic/aplikacja.py` i `serwer.py` (podawanie pliku), `danaco_diagnostic/strona.py` (skrót w polityce treści), strona `index.html`
(widok edycji pliku), testy (`testy/test_serwer.py`, `testy/test_strona.py`, scenariusze przeglądarkowe).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `edytor.js` | zbudowany pakiet (zmienna globalna `DanacoEdytor`, funkcja `utworz`), ok. 690 kB, ładowany leniwie | `zrodlo/zbuduj.sh` | tak |
| `licencje.txt` | pełne teksty licencji wszystkich pakietów zawartych w `edytor.js`, podawane pod `/edytor-licencje.txt` | `zrodlo/zbuduj.mjs` | tak |
| `zrodlo/` | kod wejściowy, wersje pakietów i skrypt budowy (opis: `zrodlo/README.md`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Po zmianie w `zrodlo/` uruchom `zrodlo/zbuduj.sh` i zatwierdź zmieniony `edytor.js` razem ze źródłem.
