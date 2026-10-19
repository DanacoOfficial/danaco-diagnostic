# Rozwiązywanie problemów
| Objaw | Co sprawdzić |
|---|---|
| strona pokazuje stan z pliku i wyłączone przyciski | `systemctl status danaco-diagnostic`; z komputera: `http://10.77.0.1:9180/api/zdrowie` (danaco-server, serwer naprawczy; tunel danaco-vrack musi działać) |
| „Hasło właściciela nie jest ustawione” | ustaw hasło poleceniem `/haslo-ustaw` w sesji Claude |
| usługa nie startuje | `journalctl -t danaco-diagnostic -n 30` (błąd w `ustawienia.json` wypisuje pole i powód) |
| `index.html` się nie odświeża | `danaco-diagnostic sprawdz`; szablon `app/szablon/index.html` musi mieć miejsce na stan |
| inny serwer Danaco „nieosiągalny” | `danaco-diagnostic stan --zbiorczy`; zapasowa droga (z serwera naprawczego, dziś danaco-server): `ssh danaco-nexus cat /run/danaco-diagnostic/stan.json` |
| `danaco-diagnostic sprawdz` ostrzega o braku `python3-cryptography` albo `python3-yaml` | zainstaluj pakiety systemowe (`apt install python3-cryptography python3-yaml`); bez nich usługa działa, ale nie działają klucze dostępu urządzeń, powiadomienia push, Search Console, Danaco Too i kontrola składni YAML ([Instalacja i wydania](instalacja-i-wydania.md#zależności-opcjonalne), decyzja D-12) |
| `sprawdz` ostrzega, że usługa działa jako root | jednostka z szablonu nie ma `User=`; na serwerze z `danaco-config` źródłem prawdy jest jednostka produkcyjna ([Instalacja i wydania](instalacja-i-wydania.md#jednostki-systemd), decyzja D-16) |
| Caddy nie przekazuje strony do usługi | gniazdo `gniazdo_caddy` musi mieć prawa 0660 i grupę `grupa_caddy`; `danaco-diagnostic sprawdz` pokazuje błąd, gdy jest inaczej ([Bezpieczeństwo](bezpieczenstwo.md#odpowiedzi-i-żądania)) |
| po ponownym uruchomieniu usługi albo serwera strona wraca na ekran logowania | sesje żyją w pamięci usługi, więc logowanie trzeba powtórzyć; sesja wygasa też po godzinie bez aktywności, a naraz działa najwyżej 10 sesji ([Bezpieczeństwo](bezpieczenstwo.md#zasady)) |
| logowanie hasłem jest zablokowane po 5 błędnych próbach | blokada trwa do zmiany hasła; e-mail z jednorazowym linkiem do nowego hasła wysyła serwer naprawczy ([Akcje](akcje.md#hasło), decyzja D-109) |
