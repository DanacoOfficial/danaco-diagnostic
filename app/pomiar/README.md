# app/pomiar

## Cel
Skrypt `o.js` mierzy na witrynach firmy czas spędzony na stronie i przewinięcie strony. Dziennik dostępu Caddy mówi, kto,
skąd i co otworzył; skrypt dodaje, jak długo karta była widoczna i jak głęboko odwiedzający przewinął stronę. Skrypt nie
używa ciasteczek ani żadnego zapisu w przeglądarce (localStorage, sessionStorage, IndexedDB), a identyfikator odsłony
istnieje tylko w pamięci strony i nie łączy odsłon ani wizyt. Przy włączonym `navigator.globalPrivacyControl` albo Do Not Track
(`navigator.doNotTrack` równe `"1"` lub `"yes"`, także `window.doNotTrack` i `navigator.msDoNotTrack`) nie wysyła niczego.

## Kto korzysta
- Caddy na danaco-nexus i danaco-server ma serwować plik na każdej witrynie pod `/_o.js` (korzeń
  `<katalog wyjścia>/app/pomiar`, czyli `/danaco-nexus/danaco-services/danaco-diagnostic/app/pomiar` i
  `/danaco-server/danaco-services/danaco-diagnostic/app/pomiar`, `Cache-Control: public, max-age=3600`) i przyjmować dane pod `/_o`
  odpowiedzią 204 (sendBeacon wysyła POST bez treści). **Stan na 11.10.2026**: Caddy (fragment `danaco-pomiar` w `witryny/00-metrics.caddy`
  i `00-nexus-common.caddy`) działa na danaco-server dla www.danaco-group.pl i danaco-lex.pl oraz na danaco-nexus dla danaco-nexus.pl i
  nexus.danaco-nexus.pl, a te strony ładują skrypt. e-kancelaria.app ma własny skrypt (ładowany po zgodzie na cookies analityczne) i nie ma
  w Caddy obsługi `/_o`, więc zbieracz liczy dla niej czas z odstępów między odsłonami.
- Witryny dołączają `<script src="/_o.js" defer></script>`; plik z własnej domeny przechodzi przez `script-src 'self'`. Wysyłka
  (`sendBeacon`/`fetch` na `/_o`) wymaga w polityce treści witryny także `connect-src 'self'` — bez tego przeglądarka blokuje pomiar
  po cichu (`sendBeacon` zwraca `true` niezależnie od polityki, ślad zostaje tylko w konsoli witryny). To wymaganie wdrożenia na każdej witrynie.
- Program diagnostyczny czyta te żądania z dzienników dostępu JSON (statystyki odwiedzin) i dolicza do wizyty największe `c` każdej
  odsłony (`i`); żądania `/_o` nie są odsłonami. Parametry zapytania trafiają do dziennika razem z adresem IP i danymi przeglądarki.

## Format żądania
`/_o?v=1&e=<w|k>&i=<id>&s=<ścieżka>&r=<poprzednik>&c=<czas>&p=<przewinięcie>&w=<szerokość>&h=<wysokość>`

| Parametr | Znaczenie |
|---|---|
| `v` | wersja formatu, obecnie `1` |
| `e` | `w` wejście na stronę, `k` koniec odsłony (ukrycie karty, `pagehide`, zmiana trasy) |
| `i` | losowy identyfikator odsłony, 10 znaków `a-z0-9`, tylko w pamięci strony |
| `s` | ścieżka i zapytanie; wartości parametrów usunięte poza `utm_*` (`/oferta?token=&utm_source=x`), segmenty wyglądające na identyfikator zastąpione przez `:id` (`/wynik/:id`) |
| `r` | poprzednik: host i ścieżka bez zapytania, z `:id` w miejscu identyfikatorów (z `document.referrer`, przy nawigacji SPA poprzednia strona witryny) |
| `c` | czas widoczności karty w ms od wejścia, narastająco |
| `p` | największe przewinięcie w %: dolna krawędź okna względem wysokości dokumentu |
| `w`, `h` | szerokość i wysokość okna w pikselach |

Po ukryciu karty skrypt wysyła `e=k`; po powrocie do karty i kolejnym ukryciu wysyła `e=k` z tym samym `i` i większym `c`
(program bierze ostatnie żądanie danego `i`). Nawigacja SPA (`history.pushState`, `popstate`) kończy poprzednią odsłonę i
zaczyna nową. `replaceState` oraz zmiana adresu na tę samą ścieżkę (po usunięciu wartości parametrów) nie tworzą odsłony.

## Zasady
- Skrypt działa tylko na hostach z listy `DOZWOLONE_HOSTY` w pliku: www.danaco-group.pl, danaco-lex.pl, www.danaco-lex.pl,
  e-kancelaria.app, www.e-kancelaria.app, danaco-nexus.pl, nexus.danaco-nexus.pl. Na `app.danaco-nexus.pl` (aplikacja
  zalogowanych) i hostach próbnych nie robi nic.
- Strony logowania, kont i paneli nie są mierzone (`STRONY_POMIJANE`): na danaco-nexus.pl `/konto`, `/zaloguj`, `/nowe-haslo`,
  `/odzyskaj-haslo`, `/potwierdz-adres` (także z `.html` i podstronami), na e-kancelaria.app i danaco-lex.pl `/panel`,
  `/administracja`, `/zaloguj`, `/potwierdz-email`, `/wypisz`. Przejście SPA na taką stronę kończy poprzednią odsłonę bez
  nowego wejścia.
- Segment ścieżki w postaci UUID, ciągu szesnastkowego od 16 znaków, ciągu liter i cyfr bez myślników od 16 znaków albo ciągu
  z wielką literą lub podkreśleniem od 22 znaków (tokeny base64url) trafia do pomiaru jako `:id`. Adresy z małych liter, cyfr i
  myślników (`/przepisy/kodeks-cywilny-2026/art-10`) zostają bez zmian. Dziennik dostępu samej strony nadal zawiera pełną ścieżkę.
- Wysyłka: `navigator.sendBeacon`, a bez niego `fetch(..., {keepalive: true})`. Brak odpowiedzi zbierania kończy pomiar na
  stronie bez błędu w konsoli; błąd w samym skrypcie również tylko wyłącza pomiar.
- Zmiana listy hostów albo formatu wymaga zmiany tego opisu, testów (`app/testy/pomiar`, `app/testy/test_pomiar.py`) i
  zdania o pomiarze w politykach prywatności witryn.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `o.js` | skrypt pomiaru ładowany przez witryny z `/_o.js` | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Instalator kopiuje katalog razem z całym `app/` do katalogu wyjścia (prawa 0644 dla
plików, 0755 dla katalogów, właściciel root), skąd czyta go Caddy.
