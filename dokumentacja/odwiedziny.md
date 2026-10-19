# Odwiedziny
Zbieranie działa na każdym serwerze z `odwiedziny.wlaczone`: wątek `odwiedziny` co `co_ile_s` czyta nowe wpisy dzienników Caddy
(`/<serwer>/danaco-services/logs/<projekt>/<etap>/caddy/*.access*.log` i `.log.gz`, także pliki `*-przed-*`), a przy pierwszym uruchomieniu całą
historię. Plik dziennika jest rozpoznawany po skrócie pierwszego wiersza, a pozycja liczy bajty treści po rozpakowaniu, więc rotacja,
zmiana nazwy i kompresja nie dublują wpisów. Plik `.gz` jest czytany jednym strumieniem (nie od początku przy każdej porcji), a jego rozmiar
liczy się z rozpakowanego strumienia, bo pole ISIZE zaniża go powyżej 4 GiB; archiwum urwane w trakcie pakowania daje wpisy do miejsca urwania.
Błąd odczytu pliku trafia do dziennika i plik wraca w następnym przebiegu, a błąd przy obróbce wizyt wycofuje całą porcję.
Dane trafiają do `data/odwiedziny/odwiedziny.sqlite` (tryb WAL, katalog z prawami 0700, tylko konto usługi).

- **Wizyta**: ten sam adres IP, User-Agent i witryna z przerwami krótszymi niż 30 minut. **Odsłona**: GET dokumentu HTML (typ odpowiedzi
  `text/html`, a bez typu — ścieżka bez rozszerzenia poza `/_next/`, `/api/` itp.) z odpowiedzią 2xx albo 304, z wyjątkiem plików technicznych
  zwracanych przez aplikację jako HTML (`/robots.txt`, `/favicon.ico`, `/sitemap.xml`, `/manifest.json`, ścieżki z segmentem zaczynającym się od kropki jak `/.env` i `/.git/config`)
  oraz żądań z kodu strony (`fetch`, XHR: `Sec-Fetch-Dest` inny niż `document` i `iframe` albo `Accept: application/json` bez `text/html`). Prośba o ukryty plik
  (`/.env`, `/.git/config`, ścieżki skanerów) z odpowiedzią zastępczą 200 jest błędem, a nie odsłoną. Odpowiedzi 4xx i 5xx to
  błędy (osobna lista, 404 z adresami). Wizyta bez żadnej odsłony (same błędy) nie jest wizytą żadnej klasy: to **próba**; jej żądania są w sumie błędów i w zestawieniach
  „Próby błędnych adresów” oraz „Błędy robotów”. Żądania `/_o…` (pomiar z witryn) nie są odsłonami, ale liczą czas (niżej). Ścieżki zapisują się
  bez zapytania, a `/` i `/index.html` są jedną stroną. Segment ścieżki z UUID, z ciągiem co najmniej 16 znaków szesnastkowych
  (także po przedrostku, np. `nexus-a4452b3a…`), z długim losowym ciągiem base64url (co najmniej 20 znaków z cyframi i wymieszanymi
  wielkimi i małymi literami), tokenem JWT albo adresem e-mail zapisuje się jako `:id`; zwykłe słowa połączone myślnikami zostają.
  Z zapytania zostaje tylko informacja o kampanii: `utm_*` albo, gdy ich brak, system reklamowy wskazany przez `gclid`, `gbraid`, `wbraid`
  („Google Ads”), `fbclid` („Facebook”) lub `msclkid` („Microsoft Ads”); wartości identyfikatorów nie są zapisywane. Odsyłacz
  `android-app://com.google.android.googlequicksearchbox` to wyszukiwarka Google.
- **Czas na stronie**: po wdrożeniu obsługi w Caddy (`/_o.js` i odpowiedź 204 na `/_o`; stan wdrożenia i opis: `app/pomiar/README.md`) zbieracz czyta wpisy `/_o` i dolicza
  do otwartej wizyty największy zmierzony czas każdej odsłony (identyfikator `i`, czas `c` w ms, najwyżej 2 godziny na odsłonę i nie
  więcej niż czas od wejścia na stronę). „Średni czas” liczy wtedy rzeczywisty czas także dla wizyt z jedną stroną; bez pomiaru zostaje
  odstęp między pierwszą a ostatnią odsłoną (tylko wizyty z co najmniej dwiema stronami). Pomiar jest przyjmowany tylko z poprawnym `v`, liczbami zapisanymi cyframi (`[0-9]{1,12}`), nie później niż przerwa po końcu wizyty, w liczbie najwyżej `odsłony + 3` na wizytę i w sumie nie dłuższy niż wizyta z przerwą; pomiar z czasem większym od zera jest też dowodem przeglądarki, samo wejście `e=w&c=0` nim nie jest. Wpis, który nie daje się przetworzyć, jest pomijany i liczony w `bledne_wpisy`, nigdy nie wycofuje porcji.
- **Ludzie, niepewni, zalogowani w aplikacji i roboty** to cztery osobne klasy wizyt w agregatach (kolumna `ludzie`: 1, 2, 3, 0); do liczby ludzi (KPI „Odwiedziny”) wchodzą tylko ludzie, zalogowani mają osobną liczbę (`uzytkownicy`, filtr „Zalogowani”) i nie są w sumie robotów. Rodzaj wizyty
  ustala jedna funkcja (`odwiedziny_klasyfikacja.ustal_robota`) przy każdej zmianie wizyty, przy uzupełnieniu lokalizacji i przy zmianie reguł (`WERSJA_REGUL`), w tej kolejności:
  (1) **ruch wewnętrzny** — zakresy prywatne, pętli zwrotnej, link-local i współdzielone, `adresy_wewnetrzne` (domyślnie tunel, adresy IPv4 pięciu serwerów Danaco i
  trzy sieci IPv6 danaco-nexus i danaco-server; adresów IPv6 trzech pozostałych serwerów nie udało się odczytać) oraz adresy pełnych logowań właściciela do diagnostyki;
  (1a) **zalogowany użytkownik aplikacji** — wizyta z udaną odpowiedzią na `/api/auth/me` na `danaco-nexus.pl` albo z User-Agent `NexusDesktop/`: osobny rodzaj poza ludźmi. Odpowiedź
  nie mówi, kto jest zalogowany, a po otwarciu Nexusa dla klientów zalogowany to także klient, więc taki adres nie trafia do pliku adresów właściciela i nie wyklucza innych wizyt.
  Właściciela wskazują tylko pełne logowania do diagnostyki (druga weryfikacja kluczem albo kodem, zapisane przez usługę) oraz klient `Claude/` w User-Agent;
  (2) skaner — po ścieżce (`/.env`, `/.aws/…`, `/wp-login.php`…) niezależnie od statusu, bo aplikacja z odpowiedzią zastępczą oddaje 200; (3) robot z User-Agent (sam `Mozilla/5.0` to „inny robot”), a robot
  wyszukiwarki jest potwierdzany odwrotnym DNS (`niepotwierdzony` = podszywka); (3a) **zachowanie automatu** — adres, z którego w ciągu godziny
  przyszło więcej niż 6 różnych nagłówków przeglądarki (20 w sieciach komórkowych), albo wizyta z co najmniej 150 odsłonami lub z 40 i więcej
  odsłonami w tempie ponad 10 na minutę; (4) **centrum danych** po numerze ASN (`domeny/odwiedziny/sieci_centrow_danych.py`) — z mocnym dowodem przeglądarki ma rodzaj „automat z chmury z przeglądarką”
  (dawniej „możliwy człowiek przez VPN”; zasada niewliczania do ludzi bez zmian); (5) rozstrzyga **dowód przeglądarki**. *Mocny* (kolumna `zasoby`): pobranie pliku CSS, JS, obrazu, fontu albo manifestu,
  odpowiedź 304 na taki plik albo pomiar `/_o` z czasem większym od zera. *Słaby* (kolumna `nawigacja`): sam nagłówek `Sec-Fetch-Dest: document` z `Sec-Fetch-Mode: navigate` albo odpowiedź 304 na dokument;
  wpisują go także narzędzia pobierające strony. Ludzie to wizyty z mocnym dowodem, których nie wyłączyła żadna wcześniejsza reguła. **Wizyty niepewne** (rodzaj `niepewny`, powód w nazwie): (a) *zagraniczne wejście bezpośrednie*
  — kraj inny niż Polska, bez odsyłacza i kampanii, pierwszy język przeglądarki inny niż polski, bez pomiaru i bez powrotu (ta sama przeglądarka — adres i User-Agent — z drugą wizytą); także przy mocnym dowodzie;
  (b) *tylko nagłówek nawigacji* — słaby dowód bez mocnego; (c) *wiele odsłon bez dowodu przeglądarki* — więcej niż trzy odsłony bez żadnego dowodu. **Dowód pośredni** zastępuje mocny tam, gdzie pliki strony nie trafiają do dziennika (wpis `zmiany_zrodla` z `bez_zasobow`, dziś Cloudflare przed e-kancelaria.app od 2026-10-07): kliknięcie reklamy Google (`gclid`, `gbraid`, `wbraid`) z polskiej sieci niebędącej centrum danych i z polskim językiem. Wizyta z najwyżej trzema odsłonami bez żadnego dowodu to
  **prawdopodobny automat**. Niepewni mają osobną liczbę obok odwiedzin (kafel „Niepewni”, zestawienie „Wizyty niepewne”, filtr „Niepewni” na liście wizyt) i nie są w żadnej sumie ludzi ani robotów.
  Wejścia bez odsyłacza spoza Polski i Unii, po których gość nie wrócił, a które mają polski język albo pomiar, trafiają do zestawienia „Ruch do sprawdzenia” (ludzie, bez wykluczania).
- **Źródła**: identyfikatory kliknięcia (`gclid`, `gbraid`, `wbraid`, `fbclid`, `msclkid`) mają pierwszeństwo przed `utm_*`; `utm_source` z płatnym `utm_medium` (cpc, ppc, paid…) o wartości google, facebook albo bing
  jest sprowadzany do nazwy systemu reklamowego, więc ta sama kampania Google Ads to jedna pozycja źródła „Google Ads”. `utm_campaign` jest szczegółem w osobnym zestawieniu „Kampanie” (kolumna `kampania`, wymiar `kampania`).
- **Hierarchia domen** (`domeny/odwiedziny/hierarchia_domen.py`, ustawienia `odwiedziny.*`): grupa hosta to kolejno testowa (wzorce i etapy), alias (lista `aliasy`), zaparkowana, techniczna, witryna (lista `witryny`), a reszta usługa.
  Każdy host poza witrynami ma domenę nadrzędną (alias: host docelowy; usługa, host testowy i techniczny: wpis z `uslugi`, witryna będąca sufiksem nazwy albo strona główna domeny rejestrowej, w ostateczności sama domena).
  Grupa i domena są liczone przy każdym zapisie listy hostów (także dla hostów bez nowego ruchu), więc zmiana list w ustawieniach działa bez ponownego zbierania danych. Liczby zbiorcze (kafle, wykres,
  „Najważniejsze”) obejmują domyślnie zakres „Witryny” — witryny razem z aliasami — i tylko ludzi; przełącznik zakresu pozwala wybrać usługi, „Witryny i usługi”, testowe, techniczne i zaparkowane.
  Wybranie witryny obejmuje jej aliasy. Tabela „Witryny” to zawsze pełna hierarchia (pole `hierarchia` przeglądu): witryny z dziennikiem z doliczonymi aliasami, pod każdą zwijane „Usługi”, domena usług bez witryny
  jako osobny wiersz, a niżej zwinięte sekcje „Testowe”, „Techniczne”, „Zaparkowane” oraz lista „Hosty bez dziennika” (hosty bez żadnego żądania w dzienniku są ukryte w tabelach).
  Przypis o zmianie źródła danych (`zmiany_zrodla`) pojawia się nad liczbami, gdy data zmiany leży w porównywanych okresach (od początku poprzedniego do końca bieżącego) i dotyczy hosta zapytania.
- **Próby robotów**: wizyta robota bez żadnej odsłony nie jest wizytą (kafel „Roboty” liczy wizyty z odsłoną). Jej żądania z błędem są w sumie błędów i w zestawieniu „Próby błędnych adresów” (wymiar `proby_robot`, suma `proby`).
- **Adresy właściciela**: każde pełne logowanie do diagnostyki (drugi krok kluczem albo kodem; samo hasło nie liczy się) dopisuje adres do
  `data/odwiedziny/adresy-wlasciciela.json` (0600, najwyżej 500 adresów, przy każdym do 30 czasów logowań, wpisy do 180 dni; stary format z jednym czasem jest odczytywany). Przy pierwszym
  uruchomieniu zbieracz wczytuje jednorazowo wszystkie `logs/akcje-*.jsonl` (pliki do 64 MiB). Serwer naprawczy dołącza listę do zapytań o
  odwiedziny wysyłanych innemu serwerowi Danaco, a ten dopisuje ją do swojego pliku (zbieracz innego serwera Danaco czyta ją w następnym przebiegu).
  Adresy sieci komórkowych (Polkomtel, T-Mobile, P4, Orange) wykluczają tylko wizyty z okna ±1 dzień wokół któregokolwiek zapisanego
  logowania, bo ten sam adres dostają różni ludzie; adres z logowaniami w odstępie co najmniej 3 dni uchodzi za stały (łącze stacjonarne,
  także w Orange) i wyklucza wszystkie swoje wizyty. Opcja `pomijaj_adresy_logowania` wyłącza całość.
- **Wersja zbierania** (`WERSJA_ZBIERANIA`, znacznik w `meta`): po jej zmianie pozycje plików są zerowane i dzienniki Caddy czytane od początku, ale baza nie jest czyszczona z góry.
  Wizyty, odsłony i agregaty danego dnia danej witryny są kasowane dopiero wtedy, gdy w dzienniku pojawi się pierwszy wpis tego dnia (tabela `przebudowane_dni` pilnuje, żeby dzień czyścić raz),
  i od razu zastępowane przeliczeniem; dni, dla których nie ma już dziennika (rotacja Caddy), zostają ze starymi wizytami i agregatami. Dzień, którego dziennik jest niepełny (najstarszy wpis hosta jest późniejszy niż początek dnia albo mniej niż 95% odwiedzających — par adres + nagłówek — zapisanych w bazie z tego dnia ma jakikolwiek wpis w dzienniku, np. po usunięciu pliku; miara nie zależy od reguł odsłon), a baza ma ten dzień, nie jest przebudowywany: zostaje ze starymi wizytami i agregatami
  (przeklasyfikowanymi z zapisanych pól), a jego wpisy są pomijane, także ciąg dalszy starej wizyty po północy aż do jej zapisanego końca powiększonego o przerwę wizyty; dzień bez danych w bazie przebudowuje się zawsze. W praktyce najstarszy dzień każdego dziennika zostaje więc bez przeliczenia dowodu przeglądarki. Przebudowa kończy się, gdy wszystkie pliki są przetworzone (znacznik `przebudowa`); trwa kilka–kilkanaście sekund. Zostają też Search Console, bazy lokalizacji, ustawienia i lista hostów. Zapisane wizyty
  z dni bez dziennika dostają tylko nowy rodzaj ruchu z zapisanych pól (przy zmianie `WERSJA_REGUL`); ich dowód przeglądarki nie jest rozdzielany na mocny i słaby.
- **Lokalizacja**: bazy DB-IP Lite (miasto i ASN, CC BY 4.0, podpis „IP geolocation by DB-IP” na stronie) pobierane raz w miesiącu do
  `data/odwiedziny/geo/` w osobnym wątku `odwiedziny-geolokalizacja` (pobranie trwa minuty i nie wstrzymuje zbierania); całe pobranie ma
  limit 15 minut, a rozpakowanie jest ograniczone do 2 GiB. Nowy plik jest sprawdzany i dopiero potem podmieniany, przy błędzie zostaje
  poprzedni. Wizyty zapisane przed pobraniem baz dostają lokalizację po jego zakończeniu.
- **Przechowywanie**: wizyty i odsłony z pełnym IP najwyżej 90 dni (`retencja_dni`; usuwane całymi dniami razem z kopiami stron w pliku WAL), potem zostają dzienne agregaty (witryna, kraj, miasto, firma,
  źródło, urządzenie, system, przeglądarka, język, strony, wejścia, wyjścia, błędy, roboty) bezterminowo. Unikalni goście dla dni
  starszych niż 90 dni to suma dziennych liczb.
- **Search Console** (tylko serwer naprawczy): konto usługi z pliku `/etc/danaco/secrets/api/google-search-console.json` (ustawienie `odwiedziny.search_console.klucz`; root, tylko do odczytu dla grupy,
  nigdy nie wypisywany); raz na dobę pobiera zapytania, strony, kraje i urządzenia (przy pierwszym uruchomieniu do 16 miesięcy wstecz,
  opóźnienie 3 dni, ostatnie 7 dni odświeżane). Właściwości: `sc-domain:danaco-nexus.pl`, `sc-domain:e-kancelaria.app`,
  `sc-domain:danaco-lex.pl`; danaco-group.pl wymaga dodania konta usługi jako użytkownika w Search Console.

| Metoda i ścieżka (wymaga sesji, także od narzędzi lokalnych) | Odpowiedź |
|---|---|
| `GET /api/odwiedziny/witryny` | hosty z grupą (`witryny`, `aliasy`, `uslugi`, `testowe`, `techniczne`, `zaparkowane`), domeną nadrzędną (`nadrzedna`), serwerem i znacznikiem `ma_dane`, `historia_wczytana`, `geolokalizacja`, `google` |
| `GET /api/odwiedziny/przeglad?okres=&od=&do=&grupa=&witryna=` | `ludzie`, `niepewni` i `roboty` (wizyty, odsłony, goście, odbicia, czas, błędy; `roboty.proby` to wizyty-próby i ich błędne żądania), `szereg` (godziny albo dni), `poprzedni` (te same liczby i `szereg` dla okresu tej samej długości tuż przed wybranym), `po_witrynach` (wizyty, goście, odsłony, roboty, niepewni, `grupa`, `nadrzedna` i `ma_dane` każdego hosta zakresu), `hierarchia` (te same pola dla wszystkich hostów, z aliasami doliczonymi do hosta docelowego i listą `dolaczone`), `zmiany_zrodla` (przypisy do porównania okresów), `listy`, `listy_roboty` i `listy_niepewni` z polami `klucz`, `nazwa`, `wizyty`, `odslony` (a dla `proby_robot` także `bledy`); strony, błędy 404 i kody błędów są sortowane po odsłonach |
| `GET /api/odwiedziny/teraz?grupa=&witryna=` | ludzie z wizytą aktywną w ostatnich 30 minutach: `razem`, `goscie`, `wizyty[]` (najwyżej 20, najświeższe pierwsze) |
| `GET /api/odwiedziny/wizyty?…&kto=&q=&kraj=&miasto=&ip=&zrodlo=&sciezka=&strona=&na_stronie=` | strona listy wizyt (`razem`, `wizyty[]`; `czas_s` z pomiaru, gdy `czas_zmierzony`) |
| `GET /api/odwiedziny/wizyta?id=<serwer>:<numer>` | szczegóły wizyty z odsłonami i godzinami |
| `GET /api/odwiedziny/google?okres=&od=&do=&wlasciwosc=` | wyniki Search Console: `razem`, `szereg`, `listy` (zapytania, strony, kraje, urządzenia), stan właściwości |

`okres`: `dzis`, `wczoraj`, `7`, `30`, `90`, `wlasny` (z `od` i `do`); `grupa`: `witryny` (z aliasami, domyślna), `uslugi`, `wszystkie` (witryny i usługi), `testowe`, `techniczne`, `zaparkowane`; `kto`: `ludzie`,
`niepewni`, `uzytkownicy` (zalogowani w aplikacji), `roboty`, `proby` (roboty bez odsłony), `wszyscy`. Dane innego serwera Danaco przychodzą przez SSH poleceniem `sudo danaco-diagnostic odwiedziny <zestawienie> -`
(parametry jako JSON w pierwszym wierszu standardowego wejścia, nie w argumentach; bez nowego portu); gdy nie odpowie, odpowiedź zawiera `serwery_bez_danych`.
