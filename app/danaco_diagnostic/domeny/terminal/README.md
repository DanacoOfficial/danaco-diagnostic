# app/danaco_diagnostic/domeny/terminal

## Cel
Domena terminala (warstwa 4): terminal w przeglądarce. Powłoka działa na PTY jako jednostka systemd `danaco-diagnostic-terminal-<id>.service`
(`systemd-run`) na koncie i w konsoli z modelu dostępów, na innym serwerze Danaco przez SSH. Wyjście idzie strumieniem z buforem
i wznawianiem od ostatniego bajtu, wejście ma limit i przepuszcza Ctrl+C sygnałem do grupy pierwszoplanowej. Limity: 3 terminale na
sesję, 6 ogółem, 60 minut bez wpisywania i bez wyjścia programu, 12 godzin pracy; terminal zamyka się przy wylogowaniu, rozłączeniu
i zatrzymaniu usługi. Kody błędów domeny: `KODY_BLEDOW` w `__init__.py`.

## Kto korzysta
- `usluga/` (`kompozycja.py` składa `Terminale`, `__init__.py` zatrzymuje pozostałości po poprzednim uruchomieniu), trasy `/api/terminal/*` w `serwer.py`,
  komponent `szablon/komponenty/terminal/` (strona) — w fali 1 przez alias `danaco_diagnostic.terminal`.
- Katalog startowy sprawdza domena plików (`domeny/pliki/katalog_terminala.py`).
- Testy: `app/testy/test_terminal.py`, `test_terminal_api.py`, `test_terminal_przegladarka.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (warstwa 4) | administrator | tak |
| `terminal.py` | rejestr terminali (`Terminale`), jeden przebieg na PTY (`Przebieg`), polecenie terminala z modelu dostępów, strumień wyjścia, wejście, nadzór limitów (warstwa 4) | administrator | tak |

## Sprzątanie
Bufory wyjścia żyją w pamięci usługi i znikają z zamknięciem terminala; jednostki `danaco-diagnostic-terminal-*.service` po poprzednim
uruchomieniu usługi zatrzymuje `Terminale.zakoncz_pozostalosci` przy starcie. Nic nie przyrasta na dysku.
