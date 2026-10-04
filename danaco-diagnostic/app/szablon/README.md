# app/szablon

## Cel
Szablon strony `index.html`: jeden plik z HTML, CSS i JavaScriptem, bez zasobów zewnętrznych. Generator
(`danaco_diagnostic/strona.py`) wstawia do niego bieżący stan obu serwerów.

## Kto korzysta
`danaco_diagnostic/strona.py` (co 60 s i na żądanie `GET /`), testy strony.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `index.html` | szablon strony z miejscem na osadzony stan (`<script id="stan-poczatkowy" type="application/json">`) | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
