# program/szablon

## Cel
Szablon strony `index.html`: jeden plik z HTML, CSS i JavaScriptem, bez zasobów zewnętrznych. Generator
(`diagnostyka/strona.py`) wstawia do niego bieżący stan obu serwerów.

## Kto korzysta
`diagnostyka/strona.py` (co 60 s i na żądanie `GET /`), testy strony.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `OPIS.md` | ten opis | admin | tak |
| `index.html` | szablon strony z miejscem na osadzony stan (`<script id="stan-poczatkowy" type="application/json">`) | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
