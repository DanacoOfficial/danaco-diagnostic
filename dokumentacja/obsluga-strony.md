# Obsługa strony
1. Wejdź na `https://diagnostyka.danaco-group.pl`. Agent może też użyć adresu w tunelu danaco-vrack:
   `http://10.77.0.1:9180` (danaco-server).
2. Gdy usługa jest osiągalna, strona odświeża stan co 5 s; gdy nie — pokazuje ostatnie pobrane dane i wyłącza przyciski
   z podaniem powodu.
3. Logowanie: strona bez zalogowania pokazuje tylko ekran logowania. Najpierw hasło właściciela (to samo co polecenie
   `/haslo`, sprawdza serwer naprawczy, dziś danaco-server), potem drugi krok: twarz lub odcisk palca (Windows Hello, klucz dostępu — tylko pod
   adresem `https://diagnostyka.danaco-group.pl`) albo sześciocyfrowy kod wysłany e-mailem. Po logowaniu kodem pod
   adresem publicznym strona proponuje dodanie urządzenia. Po zalogowaniu działa wszystko, także naprawy, bez
   kolejnych haseł. Wylogowanie: kłódka
   w nagłówku, zamknięcie karty albo godzina bez kliknięć i klawiszy (samo odświeżanie stanu się nie liczy).
4. Naprawa: przycisk → okno z opisem skutków, ryzykiem i informacją, czy da się ją cofnąć → potwierdzenie przyciskiem → wynik.
   Żadna czynność nie wymaga przepisywania słowa, nazwy ani adresu: o wadze decyzji mówi ryzyko w oknie, a nie pole do wpisania
   (decyzja D-119).
5. Naprawy przyjmuje wyłącznie serwer naprawczy (ustawienie `serwer_akcji`; wartości startowe: danaco-server). Naprawę własnego serwera
   wykonuje on lokalnie, a akcję na innym serwerze (danaco-nexus, danaco-system, danaco-web, danaco-data) wykonuje ten serwer na polecenie podpisane przez serwer naprawczy.
6. Pięć błędnych haseł z rzędu (z dowolnych adresów) blokuje logowanie hasłem do zmiany hasła. Właściciel dostaje e-mail
   z jednorazowym linkiem do ustawienia nowego hasła (24 h); działa też „Nie pamiętam hasła” i `/haslo-ustaw` w sesji Claude.

7. Aplikacja na telefon i komputer (PWA): po zalogowaniu strona działa jak aplikacja z ikoną. Android (Chrome): menu
   „Zainstaluj aplikację” albo „Dodaj do ekranu głównego”; iPhone (Safari, iOS 16.4 lub nowszy): „Udostępnij” →
   „Dodaj do ekranu początkowego”; komputer (Chrome, Edge): ikona instalacji w pasku adresu albo przycisk „Zainstaluj
   aplikację” w profilu. Logowanie w aplikacji jest takie samo jak w przeglądarce (ten sam adres, więc ten sam klucz
   dostępu): sesja trwa do godziny bez aktywności, po powrocie ekran logowania z odciskiem palca. Aplikację instaluje się
   raz: po każdym wydaniu przechodzi na nową wersję sama. Strona zna wersję programu, z której powstała, i co 30 s oraz przy
   powrocie na pierwszy plan porównuje ją z wersją usługi (`/api/zdrowie`). Gdy się różnią, przeładowuje się na ten sam adres
   `#/…` od razu, jeśli nic nie robisz. W trakcie edycji niezapisanego pliku, otwartego okna potwierdzenia, wysyłania, działającego
   terminala, trwającej odpowiedzi asystenta, rozmowy głosowej i rozmowy niezapamiętanej (rozmowę zapamiętaną strona odtwarza po przeładowaniu, więc go nie wstrzymuje) pokazuje „Jest nowa wersja programu” z przyciskiem „Odśwież teraz” i przeładowuje się
   po zakończeniu czynności. Raz na wersję: jeśli po przeładowaniu strona nadal jest stara, zostaje sam komunikat.
8. Powiadomienia push o alarmach: w profilu, sekcja „Telefon i powiadomienia” → „Włącz powiadomienia na tym urządzeniu”
   (na iPhonie tylko z aplikacji z ekranu początkowego), „Wyślij próbne powiadomienie”, lista urządzeń z przyciskiem
   „Usuń”. Powiadomienie o alarmie krytycznym albo braku łączności z serwerem przychodzi niezależnie od e-maila i
   dociera także wtedy, gdy nie działa danaco-server (tam jest skrzynka właściciela). Dotknięcie otwiera właściwy alarm.
   Subskrypcja należy do przeglądarki i adresu strony, więc przeładowanie i nowy service worker jej nie gubią. Zainstalowana
   aplikacja, która nie ma jeszcze powiadomień, raz na uruchomienie pyta „Włączyć powiadomienia o alarmach na tym urządzeniu?”
   („Włącz” / „Nie teraz”; po „Nie teraz” nie pyta, dopóki aplikacja nie zostanie zainstalowana od nowa).

9. Asystent AI (tylko po zalogowaniu, na serwerze naprawczym): asystent jest Claude Code działającym jak właściciel na jego serwerach
   (konto z `asystent.uzytkownik`, pełne `sudo` i SSH, tryb `bypassPermissions`), więc sam diagnozuje i naprawia; operacje nieodwracalne i mogące
   odciąć dostęp wykonuje dopiero po potwierdzeniu w rozmowie, a polecenia zmieniające trafiają do dziennika akcji. Na ekranie jest tylko
   jedna pływająca forma (ciemny pasek, zwijany do małej pigułki) oraz panel boczny z historią i okno głosowe.
   - Pasek (domyślnie w prawym dolnym rogu): uchwyt, przycisk „+” (dołącz plik, dołącz zaznaczenie z ekranu, nowa rozmowa, otwórz panel,
     zwiń pasek), pole pytania rosnące do 140 px (Enter wysyła, Shift+Enter dodaje wiersz), dyktowanie (mowa na tekst w polu, do poprawienia
     przed wysłaniem) i rozmowa głosowa. Wysłane z paska pytanie otwiera panel, w którym płynie odpowiedź. Pigułka ma tylko przycisk pola
     i rozmowy głosowej. Pasek i pigułkę przesuwa się myszą, palcem albo Shift ze strzałkami; położenie i zwinięcie zapamiętuje przeglądarka.
     Na telefonie pasek stoi u dołu na całą szerokość, a pigułka pływa.
   - Panel boczny: rozmowa tekstowa z pełną historią przy prawej krawędzi (szerokość 320–720 px zmieniana uchwytem albo strzałkami,
     na telefonie cały ekran), kroki pracy asystenta, przyciski propozycji napraw, załączniki (menu „+”); treść strony i nagłówek są
     wtedy węższe o szerokość panelu.
   - Okno głosowe: wskaźnik stanu (Słucham / Przetwarzam / Mówię), przycisk rozmowy (w czasie czytania przerywa je i wraca do słuchania),
     „Zatrzymaj”, wybór głosu (lista z usługi: Google Chirp 3 HD, zapasowo lokalny), ostatnie pytanie z odpowiedzią i sekcja „Kontekst”
     (widok, adres, serwer, zaznaczenie, otwarte okno, liczba znaków tekstu widoku — dokładnie pola obiektu wysyłanego do usługi).
     Okno przeciąga się myszą, palcem albo Shift ze strzałkami, „Przypnij w rogu” przenosi je po rogach, Escape zwija do paska; leży pod
     nagłówkiem i panelem stron. Na telefonie jest paskiem u dołu z przyciskiem rozwijającym transkrypcję i kontekst.
   - Rozmowa głosowa jak w Nexusie: strona wykrywa początek i koniec wypowiedzi (domyślnie 1,4 s ciszy), nagranie rozpoznaje Google, a na głos idzie dokładnie to,
     co asystent pisze na ekranie: wtrącenia między narzędziami i odpowiedź końcowa, w całości i po kolei, zdanie po zdaniu głosem usługi z wyprzedzeniem dwóch
     zdań (gotowe etykiety kroków są tylko wskaźnikiem na ekranie). Gdy po 4,5 s nie padło jeszcze żadne zdanie, asystent mówi „Odpowiem za moment.” (raz na
     pytanie). Głos użytkownika w czasie czytania (180 ms wyraźnie głośniej niż echo) tylko wycisza czytanie i od razu nagrywa nowe pytanie; trwająca praca
     (np. naprawa) nie jest przerywana, a nowe pytanie czeka na jej koniec (przycisk „Zatrzymaj” przerywa pracę jawnie). Bez rozpoznawania mowy na serwerze
     zostaje sam tekst. `speechSynthesis` przeglądarki nie jest używany.
   - Pasek na wierzchu (Edge i Chrome na komputerze): przycisk w nagłówku okna głosowego, pozycja menu „+” paska albo Ctrl+Alt+P otwiera małe
     okno zawsze na wierzchu (Document Picture-in-Picture) ze stanem rozmowy, czytanym zdaniem i przyciskami: rozmowa, wyciszenie, przerwanie
     czytania, powrót do karty programu. Okno można ustawić np. nad paskiem zadań Windows; przeglądarka pamięta jego położenie i rozmiar.
     Zamknięcie okna nie kończy rozmowy. Przy przejściu na inną kartę w trakcie rozmowy Chrome i Edge mogą otworzyć je same (ustawienie witryny
     „Automatyczny obraz w obrazie”); przy przejściu do innego programu trzeba je otworzyć przyciskiem albo skrótem. Rozmowa działa też w tle:
     wykrywanie mowy liczy wątek dźwięku przeglądarki (AudioWorklet), więc nie zwalnia w karcie w tle. W przeglądarce bez tego okna (Firefox,
     telefon) przycisk jest nieaktywny z wyjaśnieniem, a stan rozmowy w tle pokazuje ciche powiadomienie systemowe, jeśli strona ma już zgodę na
     powiadomienia (o zgodę nie pyta). Rozmową sterują też systemowe kontrolki multimediów (mikrofon, rozłączenie, pauza przerywa czytanie).
   - Załączniki: obrazy (PNG, JPEG, GIF, WebP do 5 MB) i pliki tekstowe UTF-8 do 1 MB (najwyżej 5 w pytaniu, 20 w rozmowie); asystent czyta
     je narzędziem Read.
   - Okno „Ustawienia asystenta” (menu „+” paska albo temat Narzędzia w panelu stron), sześć zakładek:
     Historia i pamięć — powrót do ostatniej rozmowy po przeładowaniu (wł./wył.), czas przechowywania rozmów (1–365 dni, domyślnie 30), liczba
     rozmów (1–50, domyślnie 8), pamięć modelu (czas do zapomnienia sesji Code CLI, 1–365 dni, domyślnie 30, nie dłuższy niż `cleanupPeriodDays` miejsca, z ostrzeżeniem, że transkrypty zawierają
     niezamaskowane wyniki poleceń) i lista rozmów (data, pierwsze pytanie, liczba wiadomości) z otwarciem w panelu, usunięciem pojedynczej
     i wszystkich po potwierdzeniu (razem z sesją Code CLI i załącznikami; zapis sesji Code CLI trafia do kosza serwera pod 0700/0600 i znika z niego po dobie, a załączniki w pamięci tymczasowej znikają od razu; rozmowy z trwającą odpowiedzią usunąć się nie da). Głos — domyślny głos,
     tempo 0,75–1,5 z odsłuchem próbki, czytanie odpowiedzi także na pytania pisane (Esc przerywa samo czytanie), wypełniacz „Odpowiem za moment.”,
     koniec rozmowy głosowej (do ręcznego zakończenia albo po 1–120 min słuchania bez mowy) i samoczynny pasek na wierzchu. Mikrofon (tylko ta
     przeglądarka, `localStorage` `danaco-diagnostic-asystent-mikrofon`) — czułość wykrywania mowy w pięciu stopniach, koniec wypowiedzi po
     0,6–3 s ciszy (domyślnie 1,4 s) i wybór mikrofonu (nazwy po zgodzie na mikrofon). Instrukcja — edycja instrukcji systemowej z licznikiem
     znaków, walidacją w usłudze, 20 poprzednimi wersjami (podgląd, przywrócenie) i przywróceniem domyślnej. Model — model, wysiłek, limit czasu,
     liczba kroków i konto tylko do podglądu (zmienia je konfiguracja usługi). Diagnoza — stan „Głos”: cały tor rozmowy głosowej po kolei, z oceną „Działa / Uwaga / Nie działa” i radą „co zrobić” przy każdej pozycji. Przeglądarka: HTTPS, dostęp do mikrofonu (getUserMedia, MediaRecorder), zgoda na mikrofon, „Próbne nagranie” (1,5 s, pomiar poziomu, nagranie nigdzie nie wychodzi). Serwer (`GET /api/asystent/diagnoza`, bez modelu): asystent włączony, miejsce Code CLI i jego konto, próbny start jednostki na koncie miejsca z katalogiem roboczym asystenta (`/bin/true`; kod 200 = brak dostępu do katalogu), wolne konta modelu, rozpoznawanie i czytanie mowy. Gdy proces asystenta nie wystartuje (kody jednostki 200, 203, 216, 217, 226), rozmowa pokazuje przyczynę i odsyła do diagnozy zamiast „spróbuj jeszcze raz”; przycisk rozmowy głosowej, gdy mowa jest niedostępna, zostaje widoczny i mówi dlaczego. Zmiany zapisują się od razu i obowiązują od następnego pytania.
   Z każdym pytaniem asystent dostaje opis ekranu: adres widoku, tytuł, tekst widoku, zaznaczenie i otwarte okno (hasła, klucze dostępu
   i klucze API zasłonięte); skrót stanu serwera z adresu dołącza usługa, strona go nie wysyła. Naprawę asystent może wykonać sam albo zaproponować
   przyciskiem, który otwiera zwykłe okno potwierdzenia.
10. Nawigacja: górny pasek ma tylko tematy główne (Pulpit, Serwery, Pliki, Witryny i ruch, Poczta, Bezpieczeństwo,
   Narzędzia), każdy jest skrótem do swojej głównej strony. Najechanie na pasek wysuwa pod nim panel na całą szerokość okna
   ze wszystkimi stronami programu w kolumnach tematów, z jednozdaniowym opisem każdej pozycji. W kolumnie Serwery wybiera się
   serwer (domyślnie z bieżącej strony), którego obszary — Stan, Usługi, Utrzymanie — pokazuje panel; obszary Pliki
   i Bezpieczeństwo dotyczą tego samego serwera. Panel otwiera się po 150 ms i zamyka po 250 ms od zjechania kursorem, zamyka
   się też po wyborze pozycji i po Esc. Bez myszy: przycisk z trzema kreskami (na telefonie panel jest listą na cały ekran
   ze zwijanymi grupami), na szerokim ekranie dotykowym dotknięcie tematu w pasku, z klawiatury strzałka w dół na temacie.

## Co widać na stronie
Wygląd strony powtarza stronę firmową danaco-group.pl (paleta, kroje Plus Jakarta Sans, Manrope i DM Sans osadzone w pliku,
logo, granatowe przyciski, złote nadtytuły). Strona ma podstrony z adresem w części `#`, okruszkami nad tytułem i działającym
przyciskiem „wstecz” przeglądarki (wraca też przewinięcie, filtry i rozwinięte listy):

| Adres | Strona |
|---|---|
| `#/strony` | Strony i usługi firmy: lista z kolorem stanu, czasem odpowiedzi, dniami ważności certyfikatu i dostępnością z 24 godzin, 7 i 30 dni, w grupach Witryny, Usługi dla klientów, Poczta i Testowe (zwinięte) |
| `#/strony/<identyfikator>` | szczegóły pozycji: stan, wykres czasu odpowiedzi, sprawdzenia z zewnątrz i z własnego serwera, przerwy z 30 dni; „Sprawdź teraz” (wynik w bloku „Sprawdzenie na żądanie”), przejścia do Witryn Caddy serwera celu i do odwiedzin domeny |
| `#/` | pulpit: kafelki serwerów z oceną („Wszystko w porządku”, „Wymaga uwagi”, „Wymaga reakcji”, „Brak łączności”), mini-miernikami i wstęgą ostatniej godziny, lista „Co wymaga uwagi” z radą, ostatnie naprawy |
| `#/serwer/<serwer>` | strona serwera: najważniejsze liczby, wstęga ostatniej godziny, trzy najważniejsze alarmy i 15 kafelków obszarów |
| `#/serwer/<serwer>/terminal` | terminal w przeglądarce z samouczkiem poleceń ([opis](terminal.md)); przycisk „Terminal” na stronie serwera i pozycja „Terminal” w panelu stron nagłówka (temat Serwery, w kolumnie wyboru serwera pod „Przeglądem serwera”, dla serwera wybranego w panelu; temat wynika z tego, że terminal jest narzędziem jednego serwera, jak jego obszary, a nie ogólnym narzędziem jak Pomoc i Profil; nie ma jej przy serwerach wyłączonych) |
| `#/serwer/<serwer>/<obszar>` | obszar: alarmy, procesor, pamięć (`/pamiec/grupy`, `/pamiec/procesy`, `/pamiec/swap`), dyski, usługi, zadania, kontenery, procesy, maszyny, sieć, sesje, kosz, kopie, `aktualizacje`, `dostep`, `konta`, `zapora`, `dzienniki`, `witryny`, `trend` (ostatnia godzina), naprawy z historią; liczby obszaru na górze, panel obszarów z boku |
| `#/serwer/<serwer>/procesy/<pid>-<start>`, `uslugi/<jednostka>`, `zadania/<jednostka>`, `kontenery/<nazwa>`, `maszyny/<strefa>-<gniazdo>`, `sesje/<pid>-<start>`, `alarmy/<id>`, `pamiec/grupy/<rodzaj>:<nazwa>` | szczegóły: karta „W skrócie”, panel „Co możesz zrobić” z przyciskiem naprawy albo powodem blokady, pełne polecenie, przyczyny, powiązane strony |
| `#/odwiedziny`, `#/odwiedziny/wizyty`, `#/odwiedziny/wizyty/<serwer>:<numer>`, `#/odwiedziny/google` | statystyki odwiedzin: przegląd („Teraz na stronach” z ostatnich 30 minut, liczby ze zmianą względem poprzedniego okresu, wykres z drugim przebiegiem poprzedniego okresu, zestawienie witryn obok siebie, zestawienia z przyciskiem „Pobierz CSV”), lista wizyt z filtrami, eksportem CSV i karta wizyty (przejścia: wszystkie wizyty z tego adresu IP z 90 dni, odwiedziny witryny, witryna i każda odwiedzona strona w nowej karcie; ścieżka zamaskowana przy zbieraniu zostaje tekstem), wyniki Google; filtry okresu, grupy i witryny są w adresie po `?` (np. `?okres=30&grupa=uslugi`) |
| `#/pomoc`, `#/pomoc/<rozdzial>` | pomoc: czytanie strony, kolory, naprawy i ryzyko, słowniczek, klawiatura |
| `#/zlecenia` | [Centrum zleceń](#centrum-zleceń): zespoły agentów w tle, agenci, decyzje, nowe zlecenie |
| `#/wydania` | [Wydania](#wydania) programu ze strony: kontrola, przygotowanie, podgląd, wydanie, po wydaniu |
| `#/koszty`, `#/koszty/zuzycie`, `#/koszty/limity` | [Koszty i limity](#koszty-i-limity): konta modelu, zużycie, limity pracy agentów |
| `#/konta-modelu` | [Konta modelu](#konta-modelu): stan kont, klucze dostępu, reguły przełączania |
| `#/dostepy` | [Dostępy](#dostępy): konta, konsole i klucze terminala, asystenta i automatów |
| `#/serwer/<serwer>/danaco-too` | [Danaco Too](#danaco-too): stan rdzenia, wydania, urządzenia (obszar serwera danaco-server) |
| `#/serwer/<serwer>/automatyzacje` | [Automatyzacje](#automatyzacje): synchronizacja repozytorium konfiguracji i zadania zaplanowane Danaco |
| `#/danaco-config` | zakładka Danaco Config ([opis](danaco-config.md)); `#/serwer/<serwer>/konfiguracja` — repozytorium konfiguracji serwera |
| `#/poczta` | [Poczta](poczta.md) |

Parametry widoku po `?` (rozbiór w `parametryAdresu`, budowa w `zParametrami`; nieznane nazwy i niepoprawne wartości są pomijane, a adres z
parametrem wraca przyciskiem „wstecz”): `?plik=<nazwa>` w `#/serwer/<serwer>/pliki/<katalog>` zaznacza wpis, przewija do niego i ustawia na nim
fokus (brakujący wpis daje komunikat), `?katalog=<ścieżka>` w `#/serwer/<serwer>/terminal` otwiera terminal w tym katalogu ([Terminal](terminal.md)), `?jednostka=<nazwa jednostki systemd>` w `#/serwer/<serwer>/dzienniki` ustawia filtr jednostki ([Dzienniki](zarzadzanie-serwerem.md#dzienniki));
nowy parametr to wpis w `PARAMETRY_ADRESU` z rodzajem wartości. Wartości: ścieżka bezwzględna do 4096 znaków, nazwa pliku bez ukośnika, „.” i „..” do 255 znaków, nazwa jednostki ze
znaków dozwolonych w systemd; żadna nie może mieć znaków sterujących. Filtry odwiedzin zostają przy własnym rozbiorze (`?okres=` itd.).

**Element ścieżki.** Każda ścieżka pliku albo katalogu na stronie (katalog roboczy procesu i usługi, plik jednostki usługi, pliki jednostki `*.timer` i
usługi zadania, punkty montowania i zmierzone katalogi w Dyskach, plik konfiguracji i katalog plików w Witrynach Caddy, katalog domowy w
Kontach, katalog strefy w Maszynach) jest pokazywana w całości i ma działania: „Otwórz w eksploratorze” (katalog; dla pliku jego katalog z
zaznaczonym plikiem), „Podgląd” (plik, istniejący podgląd i edytor), „Otwórz w terminalu” (katalog) i „Kopiuj ścieżkę”. Ścieżka drugiego
serwera otwiera eksplorator i terminal tamtego serwera. W szczegółach ścieżka się zawija, a działania są rzędem przycisków (poniżej 600 px w
menu „Działania”); w tabelach jest skrót z pełną ścieżką w podpowiedzi, a po rozwinięciu (klik, Enter, Esc zwija) cała ścieżka i działania.
Bez połączenia z usługą zostaje tylko kopiowanie; katalog roboczy usunięty (`(deleted)` z jądra) ma opis i tylko kopiowanie. Katalog roboczy
procesu nie jest już ucinany po 300 znakach (limit to `PATH_MAX`, 4096).

- Długie listy pokazują na start 10 pozycji (usługi i kontenery 15) i dokładają po 20 (25) przyciskiem „Pokaż kolejne”;
  „Pokaż wszystkie (N)” i „Zwiń listę” są obok licznika „Widoczne 10 z 45 pozycji”.
- Tabele nie przewijają się w poziomie: mniej ważne kolumny chowają się na węższym ekranie oraz wtedy, gdy treść (długie
  nazwy, plakietki) nie mieści się albo ściska kolumnę z nazwą; kolumna „Działanie” zostaje zawsze. Poniżej 560 px szerokości
  tabeli, a także gdy tabela mimo schowania kolumn nadal się nie mieści, wiersze stają się kartami. Pełne treści (polecenie,
  przyczyna) są na stronie szczegółów.
- Każdy przycisk, kolumna, kolor i wskaźnik ma opis w dymku — pełnym zdaniem: co to jest, co zrobi akcja, jakie ma skutki,
  czy da się ją cofnąć. Dymek pojawia się po najechaniu kursorem, po zaznaczeniu klawiaturą (Tab; strzałki, Home i End w
  tabelach, wykresach, wstędze i liczbach) i po dotknięciu na telefonie. Esc chowa dymek, znak zapytania otwiera pomoc.
  Kolor nigdy nie jest jedyną informacją: zawsze towarzyszą mu słowo i kształt znaczka. Strona ma tylko jasny wygląd, także przy
  ciemnym motywie systemu.
- Etykiety kolumn, pól, okruszki i nagłówki grup mają 12 px (0,75 rem). Ustawienie „Mniejszy (90 %)” w profilu zmniejsza całą stronę,
  także etykiety (do 10,8 px).
- Na telefonie powiadomienia przemijające pojawiają się nad komunikatami programu („Jest nowa wersja programu”, pytanie o powiadomienia),
  a nie na nich.
- Dzienniki usługi, kontenera i przebiegu zadania pokazują czas z sekundami („dziś 12:30:05”, „wczoraj …”, data), a błędy i ostrzeżenia mają
  znaczniki „[błąd]” i „[uwaga]”.
- W oknie szukania (Ctrl+K) zaznaczony wynik ma kremowe tło.

## Naprawy: ryzyko i cofnięcie
Okno potwierdzenia pokazuje opis z żywych danych serwera, co się stanie, ryzyko (niskie, średnie, wysokie — kolorem, słowem
i znaczkiem) oraz czy da się to cofnąć. Te same treści przychodzą z usługi, więc dotyczą też innego serwera Danaco.

| Przycisk | Co robi | Ryzyko | Cofnięcie |
|---|---|---|---|
| Zakończ (przy procesie), Zakończ nadrzędny (przy procesie zakończonym, ale nieodebranym) | prosi proces o zamknięcie, po 10 s wymusza | niskie dla zbędnych (osierocone, zapomniane, zatrzymane), średnie dla zwykłych i pomocniczych procesów usługi, wysokie dla głównego procesu usługi, kontenera lub maszyny | nie; usługa albo kontener wstanie sam tylko wtedy, gdy ma to ustawione |
| Uruchom ponownie (usługa) | zatrzymuje usługę i uruchamia ją od nowa | średnie, niskie gdy usługa i tak nie działa, wysokie dla Caddy, crona i DNS oraz gdy zależą od niej inne usługi | częściowo: usługa wraca sama, przepada tylko to, co trzymała w pamięci |
| Zatrzymaj (usługa) | zatrzymuje usługę do ręcznego uruchomienia; okno pokazuje zależne usługi i witryny | średnie, wysokie gdy zależą od niej inne usługi albo witryny | tak: przycisk „Uruchom”; w pamięci przepada to, co usługa trzymała |
| Uruchom (usługa) | uruchamia zatrzymaną usługę; przy błędzie startu pokazuje ostatnie wpisy dziennika | niskie | tak: „Zatrzymaj” |
| Włącz / Wyłącz przy starcie (usługa) | zmienia, czy usługa wstaje razem z serwerem; nie zmienia tego, co działa teraz | niskie; średnie przy wyłączaniu działającej usługi | tak: drugi z tych przycisków |
| Uruchom teraz (zadanie) | uruchamia zadanie zaplanowane od razu przez systemd; krótkie kończy się w oknie, dłuższe zostaje w tle, a wynik widać na stronie zadania | niskie, średnie dla kopii zapasowych i czyszczenia kosza | nie da się zatrzymać z tej strony; harmonogram się nie zmienia |
| Włącz zadanie, Wyłącz zadanie | `enable --now` albo `disable --now` jednostki `*.timer`; wyłączenie zadania krytycznego (kopie, certyfikaty, kosz, monitory) ma w oknie opis skutku, bez blokady | niskie (włączenie), średnie (wyłączenie) | tak: tym samym przyciskiem |
| Zakończ pozostałość (grupa) / Zakończ wszystkie pozostałości (obszar Procesy) | pokazuje listę procesów (PID, nazwa, pamięć), prosi o potwierdzenie w oknie, potem prosi o zamknięcie, po 10 s wymusza; tylko dla grup oznaczonych jako pozostałość | niskie (grupa po zakończonej sesji), średnie dla grupy z połączenia SSH | nie; zakończonych procesów nie da się wznowić |
| Zakończ sesję (obszar Sesje Claude, strona sesji) | `zakoncz-sesje-claude`: prośba o zakończenie procesu Claude, po 10 s siłą; sesja w użyciu (aktywna, także koordynatora w projekcie diagnostyki) ma w oknie wysokie ryzyko i ostrzeżenie o przerwanej pracy; sesja koordynatora i proces usługi tej strony też da się zakończyć (okno opisuje skutek) | średnie, wysokie dla sesji w użyciu | częściowo: rozmowa zostaje na dysku (`claude --resume`) |
| Usuń sesję (obszar Sesje Claude, strona sesji) | `usun-sesje-claude`: katalog sesji, transkrypt i jego katalog (`~/.claude/projects/<projekt>/<id>[.jsonl]`) do kosza nakładką `rm` przez funkcję usuwania eksploratora (ochrona po obiekcie); odmowa, gdy działa proces sesji, sesja zapisała coś w ostatnich 2 min, ścieżka leży poza katalogami sesji i konfiguracji Claude albo nie trafiłaby do kosza | niskie | tak: z kosza przed jego czyszczeniem |
| Usuń katalog do kosza (obszar Dyski, wynik pomiaru) | `usun-katalog`: zmierzony katalog razem z zawartością do kosza nakładką `rm` przez funkcję usuwania eksploratora (ochrona po obiekcie); katalog krytyczny dla serwera ma w oknie opis skutku, bez odmowy; odmowa dla punktów montowania (także wiązanych) i katalogów z montowaniem w środku, dowiązań, plików i katalogów, które nie trafiłyby do kosza | wysokie | tak, do czasu czyszczenia kosza (miejsce na dysku zwalnia się dopiero po jego opróżnieniu) |
| Zwolnij pamięć podręczną | zapisuje dane na dysk i opróżnia pamięć podręczną plików | niskie | nie ma czego cofać; przez kilka minut wolniejsze odczyty |
| Zatrzymaj maszynę | wymusza koniec sesji maszyny wirtualnej | niskie dla zawieszonej, średnie dla działającej | nie; zawartość maszyny znika |
| Uruchom serwer ponownie | ponowne uruchomienie całego serwera po 15 s; odmowa, gdy trwa instalacja aktualizacji albo inny program trzyma blokadę apt | wysokie | nie |
| Zainstaluj poprawki bezpieczeństwa (obszar Aktualizacje) | `unattended-upgrade` w tle, tylko archiwa `*-security` | niskie | nie; paczek nie wycofuje się z tej strony |
| Zainstaluj wszystkie (obszar Aktualizacje) | `apt-get --with-new-pkgs upgrade` w tle, bez usuwania pakietów | średnie | nie |
| Sprawdź teraz (obszar Aktualizacje) | `apt-get update` w tle, potem nowa lista | niskie | nie ma czego cofać |
| Zablokuj konto, Odblokuj konto (obszar Konta) | blokada ustawia kontu datę wygaśnięcia w przeszłości (`chage`), więc nie zaloguje się hasłem ani kluczem SSH; odblokowanie ją zdejmuje | średnie przy blokadzie, niskie przy odblokowaniu | tak: drugi z tych przycisków |
| Załóż konto | `useradd` z własną grupą i katalogiem domowym, bez hasła i kluczy SSH | niskie | częściowo: konto można zablokować, usunięcie robi się ręcznie na serwerze |
| Dodaj do grupy, Usuń z grupy | `gpasswd`; konto krytyczne (właściciela, usługi, systemowe) i grupy wrażliwe (także z wpisem w sudoers) mają w oknie opis skutku | niskie albo wysokie (grupy `sudo`, `docker`, `adm` i podobne), usunięcie średnie | tak: drugi z tych przycisków |
| Dodaj regułę (obszar Zapora) | `ufw allow in …` z portem, protokołem, źródłem, interfejsem i komentarzem | średnie, wysokie przy regule bez źródła i interfejsu (także ze źródłem obejmującym cały internet) | tak: usunięcie reguły |
| Usuń regułę (obszar Zapora) | `ufw --force delete` dla wiersza IPv4 i IPv6 reguły; reguły obejmujące port SSH albo diagnostyki, reguły bez portu i reguły na łączach WireGuard i sieci prywatnej są krytyczne: okno opisuje skutek usunięcia, ale ich nie blokuje | średnie, wysokie dla portów 80 i 443 | tak: dodanie reguły z tymi samymi parametrami |
| Uruchom, Zatrzymaj, Uruchom ponownie (obszar Kontenery) | polecenie do Dockera (`start`, `stop` z 10 s na zamknięcie, `restart`) i sprawdzenie stanu po zmianie | niskie przy uruchomieniu, średnie przy zatrzymaniu i ponownym uruchomieniu, wysokie, gdy w tym samym projekcie działają inne kontenery albo kontener jest krytyczny (baza, poczta, serwer HTTPS: okno opisuje skutek, bez blokady) | tak: zatrzymanie i uruchomienie cofają się wzajemnie; ponowne uruchomienie wraca samo |
| Przeładuj Caddy (obszar Witryny) | `caddy validate` na koncie usługi Caddy, potem `systemctl reload`; przy błędzie w plikach niczego nie przeładowuje | niskie | częściowo: poprzednich ustawień nie przywraca żaden przycisk |

Żadnego procesu nie blokuje lista chronionych: właściciel może zakończyć każdy proces na każdym serwerze. Procesy krytyczne
(PID 1, usługa diagnostyki, nasłuch SSH, główne procesy usług takich jak SSH, systemd, Docker, Caddy i bazy, aktywne sesje
Claude) mają przycisk „Zakończ” jak inne, a okno potwierdzenia dodaje czerwone ostrzeżenie „Obiekt krytyczny dla serwera”
z opisem skutku oraz przyciski „Zakończ” i „Anuluj”, bez wpisywania słów. Proces z grupy usługi dostaje sygnał (SIGTERM, po 10 s
SIGKILL), a usługa nie jest zatrzymywana. Bez przycisku zostają tylko wątki jądra i zombie (sygnał nic by nie zrobił; zombie
kończy się przez proces nadrzędny), z powodem technicznym. Ochrona przed wyścigiem zostaje: akcja nosi numer PID i czas startu,
a sygnał idzie przez pidfd. Zakończenie usługi diagnostyki odbywa się z opóźnieniem 2 s, żeby odpowiedź zdążyła wrócić. Sesja Claude Code jest aktywna, dopóki używa procesora (ponad 0,5% w ostatnich 10 minutach) albo w ostatnich
30 minutach zapisała transkrypt lub zdarzenie niezakończonej sesji; sesja bez śladów na dysku jest uznawana za aktywną
przez pierwszą godzinę działania.

## Historia napraw (obszar „Naprawy”, Pulpit)
Blok „Historia napraw” w obszarze Naprawy pokazuje naprawy z dziennika akcji usługi od najnowszej: czas, czytelną nazwę naprawy (każda
akcja zapisywana przez usługę ma nazwę na stronie; akcja nieznana stronie to „Inne działanie”, identyfikatory techniczne się nie
pokazują), wynik (Wykonano, Wykonano częściowo, Odmowa, Błąd), cel i źródło (adres komputera albo „Asystent”).
- **Filtry**: rodzaj naprawy (z liczbą wpisów), serwer (domyślnie ten, „Wszystkie serwery” albo inny) i wynik; filtruje usługa, a stan
  filtra wraca z przyciskiem „Wstecz”. Bez wyników — „Brak napraw pasujących do filtra” z „Wyczyść filtry”.
- **Cel z przejściem do elementu**: plik zapisany, wysłany albo spakowany i nowy katalog — element ścieżki (eksplorator, podgląd, terminal,
  kopiowanie ścieżki); usunięty plik — „Otwórz katalog” i „Otwórz: Kosz”; zmiana nazwy, kopia, przeniesienie, uprawnienia — „Pokaż
  w katalogu” (eksplorator z zaznaczonym wpisem); usługa, zadanie, kontener, maszyna — ich strony; konta, zapora, dostęp, aktualizacje,
  witryny, sesje, kopie, procesy, dyski — obszar serwera; poczta — Poczta; polecenie asystenta — treść polecenia.
- **Seria kosza** (usunięcie z kosza na stałe, przywrócenie z kosza) jest jednym wierszem z liczbą elementów i nieudanych oraz rozwijaną
  listą elementów (do 50; przy przywróceniu z odnośnikiem do miejsca w katalogu).
- **Eksport**: „Pobierz CSV” zapisuje pobraną listę (średniki, UTF-8 z BOM): czas, serwer, naprawa, cel, wynik, komunikat, źródło, elementy serii.
- Stany: ładowanie, brak połączenia, błąd z „Spróbuj ponownie”, pusta historia. Pokazanych jest do 300 wpisów pasujących do filtra.
- **Pulpit**, blok „Ostatnie naprawy”: 5 najnowszych napraw wszystkich serwerów; odnośnik „Historia napraw” prowadzi do serwera, którego
  dotyczą wpisy, a przy wpisach kilku serwerów pod tabelą jest odnośnik do historii każdego z nich; nazwa serwera w wierszu prowadzi do
  jego historii.

## Sesje Claude (obszar „Sesje Claude”)

Pełny obraz sesji wszystkich serwerów w jednej tabeli (`domeny/zarzadzanie/sesje_code_cli.py`, odczyt `sesje-claude` na każdym serwerze, na pozostałych przez SSH).
Procesy Claude wszystkich kont pochodzą ze stanu serwera (`sesje.claude[]`, z rodzajem: aplikacja Claude i terminal właściciela, podagent,
asystent diagnostyki, Code CLI aplikacji z miejscem projektu — rozpoznawany po programie `code-cli/bin/claude-*` — i inne). Sesje zapisane
to katalogi sesji (układ wspólny `<sesje>/<konto>/<data>-<id>/` i układ domowy `<dom>/sessions/<projekt>/[<asystent>/]<data>-<id>/`) i transkrypty `projects/*/<id>.jsonl` katalogów konfiguracji Claude: domy wszystkich
kont z `passwd`, konfiguracja asystenta, profile z `konfiguracje_claude` i `CLAUDE_CONFIG_DIR` działających procesów (czytane przez usługę).
Sesja zapisana i jej proces (ten sam identyfikator) to jeden wiersz: tytuł (tytuł nadany w aplikacji, nazwa, cel z README, pierwsze pytanie),
cel, katalog projektu, stan (aktywna, bezczynna, zapisana), rodzaj, konto, serwer, ostatnia aktywność, rozmiar na dysku (twarde dowiązania
liczone raz). Znaczniki i podpowiedzi szablonu README (`<!-- … -->`, wiersze w nawiasach) nie trafiają na stronę — zamiast nich „bez opisu”.
Filtry: stan, serwer (domyślnie bieżący), konto, rodzaj i szukanie po tytule, celu i ścieżce. Strona sesji zapisanej
(`#/serwer/<serwer>/sesje/<identyfikator>`): cel i stan pracy, ścieżki z odnośnikami do eksploratora (katalog sesji, projektu, transkryptu),
polecenia przejęcia do skopiowania (`danaco-session-takeover <id> --uruchom`, także przyciskiem „Przejmij w terminalu”, który otwiera terminal w katalogu projektu i wstawia polecenie bez wykonania, `cd <projekt> && claude --resume <id>`), opis (README.md bez komentarzy,
z maskowaniem sekretów, odczyt `sesja-opis`) i przebieg rozmowy (odczyt `sesja-przebieg`: pytania, odpowiedzi, wywołania narzędzi skrótowo,
wyniki skrócone do 400 znaków, maskowanie sekretów, strony po 60 wpisów liczone od pozycji w pliku w obie strony, okno najwyżej 4 MiB, wpis
dłuższy pomijany z informacją). Strona wskazuje sesję kluczem (identyfikator albo `konto/katalog`), nigdy ścieżką.
Usuwanie do kosza (`usun-sesje-claude`) obejmuje wyłącznie katalogi pojedynczych sesji o nazwie `<RRRR-MM-DD>-<8 znaków identyfikatora>` i ich transkrypty. Chronione są domy kont z `passwd`, katalogi asystentów i grup tożsamości (`danaco-official`, `danaco-code-cli`, `danaco-vm-remote`; zarządza nimi danaco-account), wpisy leżące bezpośrednio w domu konta i samo drzewo `sessions/` z katalogami projektów, żeby kolejne sesje miały gdzie się zapisać (zabezpieczenie na wypadek, gdy ustawienie `sesje` wskazuje zły katalog, np. `danaco-user` zamiast `danaco-users`). Tryb próbny bez zmian na dysku: `sudo danaco-diagnostic code-cli-sessions-dry-run [--json] [--all]` — sesje do usunięcia ze ścieżkami, zablokowane z powodem, katalogi odrzucone jako niebędące sesją i lista katalogów chronionych.

## Opis usług i porządek procesów (powiązanie z sesjami)
Strona odpowiada na pytania „co to jest, do którego projektu należy, czy to ważne i czy ktoś jeszcze tego używa”.

**Opis i ważność usług** (`wspolne/opisy_uslug.py`). Każda usługa ma w stanie `opis_prosty` (do czego służy, po polsku), `projekt`
(Nexus 1.0, Nexus 2.0, danaco-lex, e-kancelaria, danaco-group, Poczta, Diagnostyka, Claude Code, Infrastruktura Danaco, System
albo nazwa katalogu projektu) i `waznosc`: **system** — nie ruszać, **projekt** — działa dla klientów, **narzędzie** — można
zatrzymać, **pozostalosc** — można zakończyć. Źródła, od najpewniejszego: słownik znanych usług systemowych (np. `chrony` to
synchronizacja czasu serwera, a nie przeglądarka Chrome), wzorce nazw usług Danaco (`danaco-nexus-2-*`, `danaco-poczta*`, `*-przedsionek`
jako środowisko testowe), katalog z jednostki systemd (`WorkingDirectory` albo ścieżka programu w `ExecStart`, np.
`/danaco-nexus/danaco-projects/<projekt>/…`) i projekt compose kontenera. Usługa bez żadnej wskazówki nie ma oceny. Lista usług ma
kolumny „Ważność” i „Projekt” oraz filtry po obu.

**Sesja procesu** (`zbieracze/porzadek.py`). Proces należy do sesji, gdy wśród jego przodków jest proces Claude Code (`ccd-cli`). Identyfikator
sesji pochodzi, w tej kolejności, z `--resume`/`--session-id` w wierszu poleceń, ze zmiennych `CLAUDE_CODE_SESSION_ID` i `DANACO_SESSION`
(z `/proc/<pid>/environ` czytane są tylko nazwane zmienne), z otwartego katalogu zadań sesji
(`…/.claude/sesje/…/<identyfikator>/tasks`, odczyt `/proc/<pid>/fd` wymaga roota) i z dopasowania po nazwie albo czasie startu. Katalog
sesji (`/danaco-nexus/danaco-users/sessions/<konto>/<data>-<id>/`) daje nazwę, cel (pierwszy wiersz sekcji „Cel” z `README.md`, z maskowaniem
sekretów) i ostatni ślad (czas zmiany `transkrypt.jsonl`). Stan sesji:

| Stan | Znaczenie |
|---|---|
| aktywna | w ostatnich 30 minutach zapisała transkrypt albo jej proces zużywał procesor (ponad 0,5% w 10 minut); ta sama definicja chroni proces przed zakończeniem (stała `sesje.AKTYWNA_DO_S`) |
| bezczynna od X | proces Claude żyje, ale od X nie ma śladów pracy |
| zakończona | procesu Claude już nie ma, a grupa została (rodzicem jest init albo menedżer usług konta) |
| rozłączona | rodzicem grupy jest połączenie SSH bez terminala (`sshd-session: …@notty`) i bez żywego Claude |
| uruchomiona ręcznie | rodzicem jest powłoka, terminal albo SSH z terminalem — to nie jest pozostałość |

**Grupy** (jedna pozycja zamiast kilkudziesięciu procesów): przeglądarka sesji Claude (pomocnik `playwright mcp`, wszystkie procesy Chrome
i uchwyty zgłaszania awarii, razem z pamięcią i liczbą procesów), procesy żywej sesji, procesy po zakończonej sesji (`CLAUDE_PID`), procesy
jednej usługi i procesy jednego kontenera (z opisem, projektem i ważnością jak wyżej). **Bezczynność** grupy to średnie zużycie
procesora z migawek zapisywanych co minutę (do 31 minut): bezczynna, gdy od co najmniej 10 minut nie miała przedziału z pracą (ponad 2%
rdzenia); bez historii (po restarcie usługi) grupa starsza niż godzina i średnio poniżej 0,3% od uruchomienia jest bezczynna, a młodsza
— „za krótko obserwowana”. Progi są stałymi w `zbieracze/porzadek.py` z uzasadnieniem w komentarzach.

**Pozostałość** to grupa, której sesja jest zakończona i która działa dłużej niż 15 minut, albo grupa z połączenia SSH bez Claude,
bezczynna i starsza niż 6 godzin (połączenie SSH nie dowodzi śmierci sesji, bo pomocnik może obsługiwać sesję z komputera właściciela).
Grupa żywej sesji (aktywnej albo bezczynnej) nigdy nie jest pozostałością. Zbiorcza lista „zapomnianych” procesów prób (`zapomniane`)
nie wchodzi do pozostałości — są tylko przesłanką, a nie dowodem, więc kończy się je pojedynczo.

**Zakończenie pozostałości** (`zakoncz-pozostalosci`, cel `{"grupa": identyfikator}` albo `{"wszystkie": true}`): przygotowanie
buduje plan z żywych danych (tylko grupy-pozostałości i tylko procesy zwykłe: selekcja zbiorcza pomija wątki jądra, zombie, procesy krytyczne dla serwera (PID 1,
usługa diagnostyki, główne procesy usług krytycznych) i procesy Claude, które kończy się osobno przyciskiem przy procesie), zapamiętuje numery i czasy startu
procesów z podglądu (ważne 10 minut), a okno pokazuje je z pamięcią i prosi o zwykłe potwierdzenie przyciskiem (bez wpisywania słowa; obok hasła
albo sesji). Wykonanie liczy plan od nowa, bierze część wspólną z podglądem (nowych procesów nie rusza, inny program pod tym samym PID
jest pomijany), wysyła `SIGTERM` wszystkim naraz przez `pidfd`, po 10 s `SIGKILL` tym, które jeszcze żyją, i sprawdza wynik; komunikat z
numerami procesów trafia do dziennika akcji. Obszar „Procesy” ma blok „Porządek procesów i sesji” (grupy ze stanem, sesją, pamięcią,
projektem i ważnością, filtry po rodzaju, projekcie i ważności), obszar „Sesje Claude” — kolumnę „Stan” z celem sesji, a procesy z
list pamięci i procesora — znacznik „Pozostałość po sesji” oraz sekcję „Sesja i grupa” na stronie procesu. Szczegóły grup nie są częścią
`/api/stan` (dochodzi tylko krótkie podsumowanie `procesy.porzadek` i znaczniki przy procesach): strona pobiera je na żądanie trasą
`POST /api/procesy/porzadek` (odczyt z innego serwera Danaco idzie podpisanym poleceniem `porzadek-procesow`).

## Zarządzanie usługami
Logika leży w `domeny/zarzadzanie/uslugi_akcje.py` (akcje według stanu, zależności, dziennik, wykonanie) i nie zna listy ani
strony, więc może z niej korzystać także obszar zadań zaplanowanych. Zakres: każda jednostka `.service` serwera (lista pokazuje też zatrzymane
i zamaskowane usługi z `list-units`; statyczne, nieustawialne i nie-Danaco usługi zatrzymane pomija).
- Usługi niewczytane: `list-units --all` zwraca tylko jednostki trzymane w pamięci systemd, więc zainstalowana usługa z plikiem `enabled`,
  `enabled-runtime` albo `disabled`, której nic nie uruchomiło (np. `mariadb`, `php8.5-fpm`, `danaco-nexus-valkey-przedsionek`), dochodzi z
  `systemctl list-unit-files --type=service --state=…` (bez szablonów `@.` i nazw niepoprawnych; alias jednostki już obecnej jest pomijany).
  `systemctl show` wczytuje ją na chwilę, więc ma pełne właściwości i zwykłe akcje (`uruchom-usluge`, `wlacz-usluge-przy-starcie` albo
  `wylacz-usluge-przy-starcie`). Pole `niewczytana`; strona pokazuje je w osobnej grupie „Usługi niewczytane” pod listą,
  a karta usługi wyjaśnia, dlaczego nie ma stanu ani procesów. Błąd listy plików nie psuje wykazu (wpis `uslugi-niewczytane` w dzienniku usługi).
  Na danaco-server działa to samo, bo każdy serwer zbiera własny stan, a akcje idą istniejącą drogą podpisanych poleceń.
- Karta usługi ma „Dziennik usługi”: odczyt `dziennik` z filtrem jednostki (100 najnowszych wpisów, przedział godzina, doba albo 7 dni, poziom),
  pobierany przy wejściu na kartę i przyciskiem „Odśwież dziennik”, wpisy od najnowszego z oznaczeniem „[błąd]”/„[uwaga]”, maskowanie sekretów
  jak w Dziennikach; link „Pełny dziennik…” otwiera zakładkę Dzienniki z `?jednostka=`. Wyzwalacz będący zadaniem zaplanowanym z listy zadań, prowadzi do
  strony zadania, a karta zadania prowadzi do usługi uruchamianej przez harmonogram (gdy jest na liście usług) i do jej dziennika w Dziennikach.
- Bez ochrony i bez list chronionych (decyzja D-117): każdą usługę można uruchomić, zatrzymać, wyłączyć i uruchomić ponownie,
  a każdy jej proces zakończyć. Usługi krytyczne dla serwera (`danaco_diagnostic/krytyczne.py`: SSH, systemd-* i dbus, sieć, Docker, user@*,
  Caddy, usługa diagnostyki, bazy danych, cron, unbound, zapora, fail2ban, konsola awaryjna, Veeam, `danaco-srodowiska`) dostają w oknie
  ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku (np. zatrzymanie SSH odcina dostęp przez SSH, a zatrzymanie diagnostyki tę stronę), wysokie
  ryzyko i bez wpisywania słów, tylko przyciski czynności i „Anuluj”. Zostają blokady techniczne: statyczne, pośrednie, wygenerowane, przejściowe
  i zamaskowane jednostki nie mają przycisku włączania/wyłączania, szablon bez instancji i usługa niewczytana nie mają czego uruchomić (powód w oknie i na stronie).
  Błąd w pliku ustawień Caddy przed ponownym uruchomieniem jest ostrzeżeniem w oknie, nie odmową (przycisk „Przeładuj Caddy” nadal sprawdza `caddy validate` i przy błędzie niczego
  nie przeładowuje). Ponowne uruchomienie i zatrzymanie Caddy i diagnostyki idą przez `systemd-run` za 2 s, bo zerwałyby odpowiedź strony. Wireguard tunelu `danaco-vrack`
  obsługuje `systemd-networkd` (osobnej jednostki nie ma).
- Zakończenie procesu (`zakoncz-proces`) nie sprawdza żadnych list: proces z grupy usługi dostaje sygnał (SIGTERM, po 10 s SIGKILL), a usługa nie jest zatrzymywana
  (zatrzymuje ją osobny przycisk „Zatrzymaj”). Odmowa tylko z powodów technicznych (wątek jądra, zombie).

## Centrum zleceń
Ekran `#/zlecenia` pokazuje i steruje zespołem agentów w tle (program zespołu agentów części A; strona nie ma własnego stanu zlecenia). Karty: **Zlecenia** (zespoły z eksportu `work-orders`, a bez eksportu agenci jednej sesji;
warunki stopu, role, przebieg na żywo), **Agenci** (wszyscy agenci w tle trzech kont, wiadomość do agenta i zatrzymanie), **Decyzje** (sprawy czekające na właściciela z `work-decisions`: tylko pokaz i „Pokaż w sesji”) i **Nowe zlecenie**
(zapis do kolejki zleceń, z której pobiera je program zespołu). Przycisk „Zatrzymaj wszystko” jest wyłącznikiem awaryjnym. Widok odświeża się co 5 s, dopóki jest otwarty; na danaco-nexus czyta stan nexusa, a akcje są tylko tam, gdzie działa zespół agentów.
- Akcje (przez okno skutków, [lista](akcje.md#centrum-zleceń-zlecenia)): `run-order`, `pause-order`, `resume-order`, `stop-order`, `takeover-order`, `message-agent`, `stop-all-agents`. Zatrzymanie, wiadomość, wstrzymanie i wznowienie to polecenia programu zespołu agentów.
- Trasy odczytu: `GET /api/orders/{list,details,agents,decisions,trace}` (nazwy angielskie są kontraktem zewnętrznym, decyzja D-04). Nadzór liczy alarmy budżetu i braku postępu do pliku kontroli `data/kontrole/zlecenia.json`.
- Ryzyko: wiadomość i wstrzymanie niskie; zatrzymanie agenta i „Zatrzymaj wszystko” przerywają pracę w toku bez cofnięcia. Moduły: `domeny/zlecenia/`.

## Wydania
Ekran `#/wydania` wydaje program ze strony w pięciu krokach: **Kontrola**, **Przygotowanie** (walidator interfejsu, testy, wersja, staging), **Podgląd** (zatwierdzenia od produkcji, różnice, ryzyko, zrzuty ekranu, wynik staging),
**Wydanie** (z postępem zadania czytanym z jego pliku) i **Po wydaniu** (kontrola produkcji i pamięci usług, powrót automatyczny przy błędzie). „Cofnij” przywraca poprzednią wersję jednym przyciskiem, historia wydań ma „Cofnij tu”,
a „Wyślij main” wysyła zatwierdzenia do GitHuba osobno i tylko po potwierdzeniu. Wydania działają tylko na danaco-server (tam leży projekt); na danaco-nexus ekran jest informacją.
- Akcje: `release-prepare`, `release-run`, `release-rollback`, `push-main` ([lista](akcje.md#wydania-wydania)); każda uruchamia narzędzie wydań w osobnej jednostce systemd, więc ponowne uruchomienie usługi nie przerywa wydania. Trasy: `GET /api/releases/{state,preview,screenshot,progress}` i `POST /api/releases/check`.
- Kroki i polecenia narzędzia: [Instalacja i wydania](instalacja-i-wydania.md#narzędzia-wydania-i-instalator). Moduły: `domeny/wydania/`.

## Koszty i limity
Ekran `#/koszty` (karty `#/koszty/konta`, `#/koszty/zuzycie`, `#/koszty/limity`) pokazuje zużycie kont modelu liczone z zapisów rozmów Code CLI (bez powtórzeń): pięć kart kont (okna 5 godzin i 7 dni, odnowienia, alarm ostatniego konta),
zużycie według sesji, dni, agentów w tle, modeli, kont systemowych i projektów (doby w czasie UTC, kwoty ze stawką szacunkową oznaczone — decyzja D-27) oraz limity pracy agentów: zużycie wobec limitu, alarmy od 80 % i od 100 %, sprawy o przekroczonym limicie
i formularz zbudowany ze schematu limitów, z podglądem „było → będzie” i zapisem przez okno potwierdzenia (rodzaj `limits` w akcji `zapisz-zasob-konfiguracji`).
- Strona niczego nie egzekwuje: po przekroczeniu limitu program hooków zatrzymuje pracę agenta i zgłasza sprawę. Agregację uruchamia jednostka `danaco-diagnostic-costs.timer` co 5 minut (`danaco-diagnostic koszty`); alarmy trafiają do `data/kontrole/koszty.json`.
- Trasy odczytu: `GET /api/costs/{accounts,usage,limits}`. Moduły: `domeny/koszty/` (koszty, limity); dane: `data/costs/`.

## Konta modelu
Ekran `#/konta-modelu` pokazuje konta modelu Danaco Official: stan i zużycie (5 godzin i tydzień), odnowienia, organizację, liczbę pracujących agentów i maskę klucza dostępu (prefiks, ostatnie cztery znaki, długość).
- **Pokaż klucz** (`model-account-reveal`): pełny klucz do skopiowania po ponownym podaniu hasła Danaco Official; klucz zostaje w pamięci strony przez minutę.
- **Nowy klucz**: logowanie do subskrypcji bez wychodzenia ze strony (`model-account-oauth-start` daje adres logowania, `model-account-oauth-finish` przyjmuje wklejony kod jako sekret żądania) albo wymiana klucza wklejonego przez właściciela (`model-account-token-set`).
  Wymianę kodu na klucz, kontrolę w usłudze Anthropic, zapis i rozesłanie do wszystkich kopii na wszystkich serwerach robi pomocnik z uprawnieniami (wynik to raport dla każdej kopii: ścieżka, zapis, ponowne uruchomienie).
- **Pomiar na żądanie** (`model-account-check`) i **reguły przełączania kont**: kolejność, próg, wiek stanu, interwał, wyłączenie z rotacji, rezerwa dla sesji głównej, przypięcia sesji i etykiety — z podglądem różnic i zapisem przez okno z hasłem
  (rodzaj `model-accounts` w `zapisz-zasob-konfiguracji`). Akcje klucza działają tylko na serwerze strony ([lista](akcje.md#konta-modelu-konta_modelu)).
- Trasa odczytu: `GET /api/model-accounts` (nazwa angielska to kontrakt zewnętrzny). Moduły: `domeny/konta_modelu/`.

## Dostępy
Ekran `#/dostepy` ustawia polami wyboru, kto i czym łączy się z serwerami: **terminal** (na tym serwerze i na innych, konto terminala, włączone konsole, konsola domyślna), **asystent** (konto, pełne uprawnienia bez `/haslo`, dostęp do innych serwerów i do komputera właściciela)
oraz **konto techniczne każdego automatu** (połączenia między serwerami kontami z grupy `danaco-runtime`). Nazwy kont, kluczy i konsol pochodzą z modelu dostępów w danaco-config (`danaco-server-config/diagnostic/dostepy.json`), a bez modelu z wartości startowych programu
(`diagnostic-config/dostepy.json`). Podgląd liczy się sam po każdej zmianie pola i pokazuje skutki w plikach konfiguracji z plakietką ryzyka; jeden przycisk „Zastosuj…” (jedno hasło Danaco Official) zapisuje zmianę i wdraża ją po kolei na serwerach, a postęp widać na żywo.
- Akcje: `zapisz-dostepy`, `zastosuj-dostepy`, `wdroz-dostepy`, `dostepy-klucze` ([lista](akcje.md#dostępy-dostepy)); zapis i zastosowanie działają tylko na serwerze strony. Kontrole z modelu uruchamiane przed zapisem sprawdzają każdy argument będący ścieżką bezwzględną jak program (decyzja D-54).
- Trasa odczytu: `GET /api/dostepy`; kontrola dostępu do komputera właściciela przed każdym połączeniem: `danaco-diagnostic dostep-komputera`. Projekt ekranu i spory do rozstrzygnięcia: [Ekran Dostępy](ekran-dostepy.md). Moduły: `domeny/dostepy/`.

## Danaco Too
Obszar „Danaco Too” serwera danaco-server (`#/serwer/<serwer>/danaco-too`): stan rdzenia i usług `danaco-too*` (z ponownym uruchomieniem przez okno akcji), wydania aplikacji ze spisu `/releases/latest.json`, kolejka kont modelu i zdarzenia przełączania kont w rdzeniu,
urządzenia sparowane z programem, dziennik usług, połączenie programu z rdzeniem (parowanie kodem, wymiana klucza, odłączenie) oraz rozmowa z asystentem Too z tej strony. W wierszach stoi skutek (np. „Podpisany”, „suma kontrolna”), a szczegóły techniczne (Ed25519, minisign, pełna suma SHA-256) są w dymkach (decyzja D-55).
Na pozostałych serwerach obszar tylko odsyła do danaco-server.
- Trasy: `GET /api/danaco-too/stan`, `POST /api/danaco-too/{akcja,rozmowa}`; akcje idą przez API rdzenia, a nie przez listę akcji (decyzja D-26). Wymaga biblioteki `python3-cryptography` ([zależności opcjonalne](instalacja-i-wydania.md#zależności-opcjonalne)). Moduły: `domeny/danaco_too/`.

## Automatyzacje
Obszar „Automatyzacje” serwera (`#/serwer/<serwer>/automatyzacje`) łączy dwie rzeczy: **synchronizację** repozytorium konfiguracji danaco-config na wszystkich serwerach względem GitHuba (zatwierdzenia do wysłania i do pobrania, miejsca Code CLI do złożenia, przeszkody)
z przyciskiem „Synchronizuj” oraz **automatyczne naprawy i synchronizacje z harmonogramem** (zadania Danaco odczytane ze stanu serwera) z włączaniem, wyłączaniem i uruchomieniem teraz.
- „Synchronizuj” (`synchronizuj-konfiguracje`): wysłanie do GitHuba → pobranie bez scalania → złożenie miejsc Code CLI; okno skutków pokazuje plan, a dziennik kroków i punkt powrotu zostają. Odczyt `config-synchronizacja` pokazuje HEAD, gałąź, liczbę ręcznych zmian i zatwierdzeń przed i za repozytorium zdalnym.
- Zadania zaplanowane (harmonogram, włącz, wyłącz, uruchom teraz) korzystają z istniejących akcji zadań ([Dostęp i zadania zaplanowane](akcje.md#dostęp-i-zadania-zaplanowane)). Moduły: `domeny/konfiguracja_code_cli/synchronizacja.py`, `domeny/zarzadzanie/zadania_akcje.py`.

## Słowniczek
Słowa, których strona i dokumentacja używają zawsze w tym samym znaczeniu (słownik końcowy planu naprawczego; decyzje D-22…D-45 w [rejestrze](decyzje-wlasciciela.md)).

| Słowo | Znaczenie |
|---|---|
| strona | to, co widzi właściciel; „program” to oprogramowanie, a „usługa diagnostyki” — jego proces na serwerze (D-30, D-31) |
| ekran | pozycja nawigacji: Odwiedziny, Poczta, Danaco Config, Koszty i limity |
| karta | zakładka wewnątrz ekranu (np. Zużycie i Limity w Kosztach, Uruchomienia i Alarmy w Danaco Config) |
| podkarta | zakładka wewnątrz karty |
| panel | tylko panel nawigacji (wysuwany spod paska) i panel asystenta (boczny) |
| okno | okno dialogowe: potwierdzenia naprawy, Właściwości, Ustawienia asystenta |
| obszar | część strony serwera: Stan, Usługi, Zadania, Kontenery, Dyski… |
| blok | fragment ekranu albo obszaru z własnym nagłówkiem |
| naprawa | akcja z zamkniętej listy wykonana przez okno skutków; „działanie” to kolumna z przyciskami, „akcja” — słowo z kodu i dokumentacji kontraktu (D-33) |
| serwer naprawczy | serwer, który sprawdza hasło i wysyła naprawy do pozostałych; w ustawieniach `serwer_akcji` (dziś danaco-server) |
| inny serwer Danaco | każdy inny serwer; zamiast „drugi serwer”, bo program obsługuje do pięciu serwerów |
| klucz dostępu | zamiast „token” (D-35): klucze kont modelu, GitHuba i urządzeń; „hasło dostępu” tylko dla haseł kont |
| Ostrzeżenie | poziom bursztynowy alarmów, plakietek i ocen (D-32) |
| zatwierdzenie, wysłanie do GitHuba | zamiast „commit” i „push”; „wersja zmiany” zamiast „rewizja” (D-23) |
| staging | środowisko próbne wydania; nazwa przyjęta w planie zmiany nazw (D-23) |
| harmonogram | przełącznik i kolumna zadań zaplanowanych; „zadanie zaplanowane” to obiekt, a „timer” tylko nazwa jednostki systemd (D-22) |
| punkt przywracania | wersja kopii zapasowej (Veeam, „restore point”), z której przywraca się pliki (D-43) |
| woluminy | forma słownikowa zamiast „wolumeny” (D-40) |
| hooki | skrypty uruchamiane przez Code CLI przy zdarzeniach; pojęcie Code CLI, więc zostaje (D-03) |
| Danaco Config | zakładka konfiguracji miejsc Code CLI; „Pliki konfiguracji serwera” to repozytorium `/<serwer>/danaco-config` (D-42) |
| Stan serwerów Danaco | nazwa strony w tytule, manifeście i powiadomieniach; „Diagnostyka” tylko jako krótka nazwa ikony (D-30) |

