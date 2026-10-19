# Rozwiązywanie problemów
| Objaw | Co sprawdzić |
|---|---|
| strona pokazuje stan z pliku i wyłączone przyciski | `systemctl status danaco-diagnostic`; z komputera: `http://10.77.0.1:9180/api/zdrowie` (danaco-server, serwer naprawczy; tunel danaco-vrack musi działać) |
| „Hasło właściciela nie jest ustawione” | ustaw hasło poleceniem `/haslo-ustaw` w sesji Claude |
| usługa nie startuje | `journalctl -t danaco-diagnostic -n 30` (błąd w `ustawienia.json` wypisuje pole i powód) |
| `index.html` się nie odświeża | `danaco-diagnostic sprawdz`; szablon `app/szablon/index.html` musi mieć miejsce na stan |
| inny serwer Danaco „nieosiągalny” | `danaco-diagnostic stan --zbiorczy`; zapasowa droga (z serwera naprawczego, dziś danaco-server): `ssh danaco-nexus cat /run/danaco-diagnostic/stan.json` |
