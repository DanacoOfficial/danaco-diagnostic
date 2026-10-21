# app/testy/dane

## Cel
Dane próbne dla testów: szablon strony w uproszczonej postaci, używany przez test usługi zamiast pełnego
`app/szablon/index.html`, żeby sprawdzić osadzanie stanu bez renderowania całej strony, oraz odczyt możliwości
skanera eSCL prawdziwej drukarki dla mocka `mock_escl.py`.

## Kto korzysta
Testy pakietu (`test_usluga.py`, `test_strona*.py`, `test_printer_scan.py`) uruchamiane przez konto `danaco-official`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `szablon-probny.html` | uproszczony szablon strony z miejscem na osadzony stan (`stan-poczatkowy`) | danaco-official | tak |
| `escl-scanner-capabilities.xml` | odpowiedź `GET /eSCL/ScannerCapabilities` drukarki HP Color LaserJet Flow E87660 z 21.10.2026 (wersja eSCL 2.9, szyba, podajnik jedno- i dwustronny); numer seryjny i UUID zamienione na wartości próbne | danaco-official | tak |
| `login-history/journal-{ssh,sudo,su,login,diagnostic}.jsonl` | wycinki dziennika systemd (jeden obiekt JSON `journalctl -o json` w wierszu: czas, identyfikator, treść) z logowaniami SSH, sudo, su, konsoli i Diagnostic względem chwili 21.10.2026 12:00 UTC; adresy z zakresów dokumentacyjnych i tunelu 10.77.0.0/24, polecenie sudo z sekretem do sprawdzenia, że nie wychodzi poza zaplecze; używają ich `test_login_history.py` i serwer próbny przeglądarki | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; pliki są stałym materiałem testów.
