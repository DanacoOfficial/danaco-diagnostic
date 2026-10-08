# app/szablon

## Cel
Szablon strony `index.html`: jeden plik z HTML, CSS i JavaScriptem, bez zasobów zewnętrznych. Generator
(`danaco_diagnostic/strona.py`) wstawia do niego bieżący stan obu serwerów oraz kroje i obrazy z katalogu `zasoby/`
(jako adresy `data:`), więc wynik jest jednym plikiem.

## Kto korzysta
`danaco_diagnostic/strona.py` (co 60 s i na żądanie `GET /`), testy strony.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `index.html` | szablon strony z miejscem na osadzony stan (`<script id="stan-poczatkowy" type="application/json">`) i odwołaniami `zasob:<plik>` | admin | tak |
| `zasoby/` | kroje pisma z licencjami i obrazy strony (opis: `zasoby/README.md`) | admin | tak |
| `aplikacja/` | manifest, service worker i ikony aplikacji instalowanej na telefonie i komputerze (opis: `aplikacja/README.md`) | admin | tak |
| `edytor/` | pakiet edytora kodu (CodeMirror 6) podawany pod `/edytor.js`, jego źródło i licencje (opis: `edytor/README.md`) | admin | tak |
| `terminal/` | pakiet terminala w przeglądarce (xterm.js 6.0.0) podawany pod `/terminal.js`, jego źródło i licencje (opis: `terminal/README.md`) | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie.
