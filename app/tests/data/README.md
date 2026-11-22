<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# app/tests/data

## Cel
Dane próbne dla testów: szablon strony w uproszczonej postaci, używany przez test usługi zamiast pełnego
`app/template/index.html`, żeby sprawdzić osadzanie stanu bez renderowania całej strony, oraz odczyt możliwości
skanera eSCL prawdziwej drukarki dla mocka `mock_escl.py`.

## Kto korzysta
Testy pakietu (`test_service.py`, `test_strona*.py`, `test_printer_scan.py`) uruchamiane przez konto `danaco-official`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `sample-template.html` | uproszczony szablon strony z miejscem na osadzony stan (`stan-poczatkowy`) | danaco-official | tak |
| `escl-scanner-capabilities-response.json` | odpowiedź trasy `GET /api/printer/scan/capabilities` dla pliku `escl-scanner-capabilities.xml` (czyta ją test modelu strony Skaner w node; zgodność z parserem sprawdza `test_printer_scan.py`) | danaco-official | tak |
| `escl-hp-blank-page-scan.pdf` | prawdziwy PDF z próby skanu na HP E87660 (pusta strona A4, 200 dpi, `/Filter [/FlateDecode /DCTDecode]`, skala szarości) do testów liczenia stron i podglądu | danaco-official | tak |
| `scanner-sample-page.jpg` | próbny obraz strony (JPEG 240×340) dla mocka API w testach przeglądarkowych podglądu skanów | danaco-official | tak |
| `escl-scanner-capabilities.xml` | odpowiedź `GET /eSCL/ScannerCapabilities` drukarki HP Color LaserJet Flow E87660 z 21.10.2026 (wersja eSCL 2.9, szyba, podajnik jedno- i dwustronny); numer seryjny i UUID zamienione na wartości próbne | danaco-official | tak |
| `activity-log/` | dane testów historii czynności: dzienniki akcji dwóch serwerów (`danaco-nexus/`, `danaco-server/`: `akcje-RRRR-MM.jsonl` ze wszystkimi rodzajami wpisów, także uszkodzonymi wierszami) i dane drukarki (`danaco-nexus-data/printer/`: `config-history.jsonl`, `print-audit.jsonl`) | danaco-official | tak |
| `login-history/journal-{ssh,sudo,su,login,diagnostic}.jsonl` | wycinki dziennika systemd (jeden obiekt JSON `journalctl -o json` w wierszu: czas, identyfikator, treść) z logowaniami SSH, sudo, su, konsoli i Diagnostic względem chwili 21.10.2026 12:00 UTC; adresy z zakresów dokumentacyjnych i tunelu 10.77.0.0/24, polecenie sudo z sekretem do sprawdzenia, że nie wychodzi poza zaplecze; używają ich `test_login_history.py` i serwer próbny przeglądarki | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; pliki są stałym materiałem testów.
