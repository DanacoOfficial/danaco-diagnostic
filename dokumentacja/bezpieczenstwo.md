# Bezpieczeństwo i ryzyka
Zasady, które program stosuje, i znane ryzyka z wariantami naprawy. Hasło, logowanie i sesje: [Akcje](akcje.md#hasło-logowanie-i-profil); kontrakt zewnętrzny:
[Kontrakt API](kontrakt-api.md); decyzje, na których opierają się zasady: [Decyzje właściciela](decyzje-wlasciciela.md).

## Zasady
- **Sesje.** Strona bez ważnej sesji pokazuje tylko ekran logowania. Sesja żyje w pamięci usługi, jest związana z adresem, przedłuża się o godzinę przy każdej czynności strony (samo odświeżanie stanu się nie liczy)
  i wygasa po godzinie bez aktywności. Naraz działa najwyżej 10 sesji: nowa wypiera najstarszą. Bezwzględnego limitu czasu życia sesji nie ma — sesja odnawiana aktywnością trwa, dopóki właściciel
  pracuje albo nie wyloguje się (decyzja D-60; wariant: limit bezwzględny 24 godziny).
- **Terminal** to konsola konta Danaco Official z sudo bez hasła: dostęp ma tylko ważna sesja logowania, żądania wymagają `Origin` strony, terminal należy do sesji, która go otworzyła (inna sesja dostaje 404),
  a koniec sesji zamyka go w 2 s; treści sesji nie zapisuje nic, dziennik akcji ma tylko otwarcie i zamknięcie ([Terminal](terminal.md)).
- **Stan nie zawiera sekretów:** polecenia procesów są maskowane (`--token`, `--password`, adresy z hasłem, klucze `sk-…`, `ghp_…`, długie ciągi
  base64 i szesnastkowe), a ze środowiska procesów czytane są tylko cztery nazwane zmienne (`CLAUDE_PID`, `CLAUDECODE`,
  `CLAUDE_CODE_SESSION_NAME`, `DANACO_KEEP`); klucze tunelu danaco-vrack nie są odczytywane.
- **Strona otwarta z dysku** ma źródło `null`, które API przyjmuje tylko przy bezpośrednim połączeniu; przez Caddy `Origin: null` jest odrzucane (wysyła je też obca strona w ramce z sandbox). Stan i naprawy
  wymagają ważnej sesji logowania, której klucz zna tylko karta, w której właściciel się zalogował.
- **Konto `danaco-agent`** ma sudo bez hasła, więc może przeczytać klucz serwerów i wysłać podpisane polecenie do pozostałych serwerów (dziś do danaco-nexus; serwer naprawczy takich poleceń nie przyjmuje)
  z pominięciem hasła. Zamknięcie tej drogi wymaga zawężenia sudo tego konta (decyzja właściciela). Polecenie podpisane niesie nazwę serwera docelowego (`dla`): odbiorca odrzuca polecenie
  dla innego serwera, a polecenie bez tego pola przyjmuje jeszcze przez jedno wydanie, aż wszystkie serwery dostaną nową wersję (decyzja D-15).
- **Konto próbne programu** (decyzja D-121): sesja roli „dowody” do dowodów kliknięciem, zrzutów i pomiaru kroków bez logowania właściciela.
  Wydaje ją wyłącznie usługa próbna stagingu (`testy/e2e/usluga_probna.py`, plik 0600 `<katalog-roboczy>/konto-probne` konta testu); na usłudze
  z gniazdem Caddy albo adresem publicznym (produkcja) `wydaj_konto_probne` odmawia, a żadna trasa HTTP ani polecenie programu jej nie wywołuje.
  Klucz działa tylko z adresu, dla którego go wydano (127.0.0.1), wygasa bezwzględnie po 24 h albo z końcem usługi próbnej, nie przechodzi przez
  ponowne uruchomienie usługi i nie trafia do dziennika. Rola ma tylko trasy z `TRASY_DOWODOW` (strona, stan, odczyty Danaco Config, zleceń, kosztów, wydań
  i odwiedzin, okno potwierdzenia bez wykonania; w [wykazie tras](kontrakt-api.md#wykaz-tras) to kolumna „Konto próbne”); pliki, terminal, asystent, zarządzanie, profil (zapis) i wykonanie akcji dostają 403 `brak-dostepu`.
- **Kod i ustawienia** leżą w katalogu wyjścia, więc muszą należeć do roota (instalator to ustawia, `sprawdz` kontroluje). Sama usługa działa na koncie usługi z zawężonymi uprawnieniami
  (`AmbientCapabilities`); szablon jednostki i jego zależność od `danaco-config`: [Instalacja i wydania](instalacja-i-wydania.md#jednostki-systemd).
- **Asystent AI** działa na koncie z `asystent.uzytkownik` z pełnymi uprawnieniami (decyzja D-116), więc jego możliwości są równe możliwościom tego konta: wysyła do Anthropic opis ekranu i wyniki poleceń (po zasłonięciu haseł, kluczy dostępu i kluczy API),
  a operacje nieodwracalne wykonuje po potwierdzeniu w rozmowie; polecenia zmieniające są w dzienniku akcji. Klucze dostępu kont Claude czyta tylko usługa (konto usługi, [Asystent](asystent.md)).
- **Polecenia na innych serwerach** (`pliki`, `poczta`, `zadania-szczegoly`, `odwiedziny`) wykonuje jeden wykonawca zdalny (`domeny/serwery/zdalne.py`): osobne połączenie SSH z konta `ssh_konto`
  sąsiada i `sudo -n`; parametry (hasła, treść plików, adresy) idą na standardowe wejście, nie w argumentach, bo te trafiają do dziennika sudo i na listę procesów ([Zarządzanie serwerem](zarzadzanie-serwerem.md)).
- **Zależności opcjonalne** (`python3-cryptography`, `python3-yaml`): bez nich usługa startuje, ale logowanie kluczem dostępu, powiadomienia push i kontrola składni YAML nie działają; instalator i `sprawdz` ostrzegają
  ([Instalacja i wydania](instalacja-i-wydania.md#zależności-opcjonalne), decyzja D-12).

## Odpowiedzi i żądania
- **Nagłówki każdej odpowiedzi:** `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy: camera=(), geolocation=(), microphone=(self)` (mikrofon tylko dla samej strony,
  na rozmowę głosową z asystentem) i `Cross-Origin-Resource-Policy`: `same-origin` dla API, a `cross-origin` dla plików aplikacji oraz pakietów edytora i terminala, które strona otwarta z dysku wczytuje jako skrypty.
- **Polityka treści strony.** `GET /` niesie w nagłówku `Content-Security-Policy` pełną politykę (skróty SHA-256 skryptu i stylu, adresy usługi) identyczną z `<meta>` oraz `frame-ancestors 'none'`,
  które działa tylko w nagłówku. `blob:` zostaje dozwolone (pakiety na żądanie, AudioWorklet); `'strict-dynamic'` nie jest używane, bo zmieniłoby semantykę ładowania pakietów (decyzja D-18).
- **Kolejność sprawdzeń** w trasie POST: źródło (`Origin`) → sesja → treść. Po odmowie nieprzeczytana treść jest porzucana do 15 MB (`MAKS_ODRZUCANEJ_TRESCI_B`), żeby klient dostał odpowiedź, a nie zerwanie połączenia przy dalszym wysyłaniu.
- **Gniazdo Caddy** (`gniazdo_caddy`) nigdy nie dostaje praw szerszych niż 0660; `sprawdz` pilnuje praw i grupy.
- **Dostępność.** Usługa przyjmuje najwyżej 64 połączenia na każdym nasłuchu (limit czasu połączenia 20 s), więc powolne żądania POST z sączoną treścią mogą zająć pulę gniazda. Zalecane ustawienia Caddy
  (poza programem, w `danaco-server-config`): limit czasu czytania treści (`request_body`) i ograniczenie liczby żądań na `/api/sesja/*` (`rate_limit`); osobnej puli dla żądań niezalogowanych usługa nie ma.

## Znane ryzyka i warianty naprawy
Zachowania, które program ma świadomie, a które wymagają zmian na serwerach albo decyzji właściciela. Każde jest opisane w [rejestrze decyzji](decyzje-wlasciciela.md) z wariantem naprawy.

| Ryzyko | Dlaczego tak jest | Wariant naprawy (decyzja) |
|---|---|---|
| `/run/danaco-diagnostic/stan.json` jest czytelny dla każdego konta lokalnego (katalog 0755, plik 0644) i zawiera procesy z poleceniami, sesje Claude, kosz, zadania i raport konfiguracji Code CLI | inny serwer Danaco czyta plik przez SSH jako konto zdalne, które nie jest właścicielem | plik 0640 z grupą konta zdalnego albo odczyt przez `sudo -n … stan-lokalny`; wymaga zmian na serwerach (D-14) |
| Lokalny proces bez sesji (127.0.0.1, bez `Origin`, nie przez Caddy) czyta stan zbiorczy i dziennik napraw oraz przygotowuje akcje; hasło do `wykonaj` zgaduje się tą drogą | narzędzia lokalne (`curl`, testy, agenci) działają bez sesji; to zamierzony wyjątek | plik-żeton 0600 dla narzędzi lokalnych albo wyłączenie wyjątku ustawieniem (`narzedzia_lokalne_bez_sesji`, [zadłużenie](zaleglosci.md)); wyjątek tylko dla odczytów (D-14) |
| Szablon jednostki w repozytorium nie ma `User=` i zawężonych uprawnień | źródłem prawdy na serwerach z `danaco-config` jest jednostka produkcyjna poza repozytorium | uzgodnienie szablonu z jednostką i test porównawczy (D-16) |
| Blokada po 5 błędnych hasłach jest globalna: zgadywanie hasła z lokalnego procesu blokuje logowanie właściciela | decyzja D-109; osobne kolejki logowań i resetów oraz odstęp e-maili o resecie tylko wzmacniają dostępność | próg na adres i wyższy próg globalny (D-17) |
| „Dodaj serwer” łączy się z nowym serwerem z `StrictHostKeyChecking=accept-new` | ryzyko podszycia jest jednorazowe i wymaga obecności właściciela; dla GitHuba są opublikowane klucze hostów (`github-known-hosts`, `StrictHostKeyChecking=yes`) | okno z odciskiem hosta i `hosts.tsv` z `danaco-config` (D-20) |
| Nowe pliki dziennika akcji mają prawa 0640, a instalator nie rozszerza praw plików do 0644 | nie wiadomo, jakie konto czyta dziennik poza usługą | katalog 0750 i grupa (D-19) |
| Akcje Danaco Too idą przez okno skutków bez osobnych nazw akcji | nowe nazwy akcji zmieniłyby kontrakt listy akcji | akcje `too-polacz`, `too-odlacz`, `too-rotacja-klucza`, `too-pomiar-kont` z hasłem (D-26) |
| Sesja nie ma bezwzględnego limitu czasu życia | decyzja właściciela | limit bezwzględny 24 godziny (D-60) |
