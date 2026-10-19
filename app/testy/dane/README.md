# app/testy/dane

## Cel
Dane próbne dla testów: szablon strony w uproszczonej postaci, używany przez test usługi zamiast pełnego
`app/szablon/index.html`, żeby sprawdzić osadzanie stanu bez renderowania całej strony.

## Kto korzysta
Testy pakietu (`test_usluga.py`, `test_strona*.py`) uruchamiane przez konto `danaco-official`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `szablon-probny.html` | uproszczony szablon strony z miejscem na osadzony stan (`stan-poczatkowy`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; pliki są stałym materiałem testów.
