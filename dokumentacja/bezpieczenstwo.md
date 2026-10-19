# Bezpieczeństwo i ryzyka
- Terminal to powłoka admina z sudo: dostęp ma tylko ważna sesja logowania, żądania wymagają `Origin` strony, terminal należy do sesji, która go otworzyła (inna sesja dostaje 404), a koniec sesji zamyka go w 2 s; treści sesji nie zapisuje nic, dziennik akcji ma tylko otwarcie i zamknięcie.
- Stan nie zawiera sekretów: polecenia procesów są maskowane (`--token`, `--password`, adresy z hasłem, tokeny `sk-…`, `ghp_…`, długie ciągi
  base64 i szesnastkowe), a ze środowiska procesów czytane są tylko cztery nazwane zmienne (`CLAUDE_PID`, `CLAUDECODE`,
  `CLAUDE_CODE_SESSION_NAME`, `DANACO_KEEP`); klucze tunelu danaco-vrack nie są odczytywane.
- Strona otwarta z dysku ma źródło `null`, które API przyjmuje; stan i naprawy wymagają jednak ważnej sesji logowania, której klucz
  zna tylko karta, w której właściciel się zalogował.
- Konto `agent` ma sudo bez hasła, więc może przeczytać klucz serwerów i wysłać podpisane polecenie do pozostałych serwerów (dziś do danaco-nexus; serwer naprawczy takich poleceń nie przyjmuje) z pominięciem hasła.
  Zamknięcie tej drogi wymaga zawężenia sudo agenta (decyzja właściciela).
- Konto próbne panelu (decyzja Danaco Official 28): sesja roli „dowody” do dowodów kliknięciem, zrzutów i pomiaru kroków bez logowania właściciela.
  Wydaje ją wyłącznie usługa próbna stagingu (`testy/e2e/usluga_probna.py`, plik 0600 `<katalog-roboczy>/konto-probne` konta testu); na usłudze
  z gniazdem Caddy albo adresem publicznym (produkcja) `wydaj_konto_probne` odmawia, a żadna trasa HTTP ani polecenie programu jej nie wywołuje.
  Klucz działa tylko z adresu, dla którego go wydano (127.0.0.1), wygasa bezwzględnie po 24 h albo z końcem usługi próbnej, nie przechodzi przez
  restart i nie trafia do dziennika. Rola ma tylko trasy z `serwer.TRASY_DOWODOW` (strona, stan, odczyty Danaco Config, zleceń, kosztów, wydań
  i odwiedzin, okno potwierdzenia bez wykonania); pliki, terminal, asystent, zarządzanie, profil (zapis) i wykonanie akcji dostają 403 `brak-dostepu`.
- Kod i ustawienia leżą w katalogu wyjścia, więc muszą należeć do roota (instalator to ustawia, `sprawdz` kontroluje).
- Asystent AI działa na koncie z `asystent.uzytkownik` z pełnymi uprawnieniami (decyzja właściciela z 09.10.2026), więc jego możliwości są równe możliwościom tego konta: wysyła do Anthropic opis ekranu i wyniki poleceń (po zasłonięciu haseł, tokenów i kluczy), a operacje nieodwracalne wykonuje po potwierdzeniu w rozmowie; polecenia zmieniające są w dzienniku akcji. Tokeny kont Claude czyta tylko usługa (root).
