<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png">
  <img src=".github/assets/banner.png" alt="Danaco Diagnostic" width="100%">
</picture>
</p>

> **About.** Danaco Diagnostic: Danaco server diagnostics — resources, services, backups, scheduled tasks and alerts on the diagnostics page. Part of [Danaco Official](https://github.com/DanacoOfficial), owned by Danaco Holding Group sp. z o.o. The documentation below is written in Polish.

# danaco-diagnostic — diagnostyka serwerów Danaco

## Cel
Bieżący stan serwerów danaco-nexus i danaco-server na stronie `https://diagnostyka.danaco-group.pl`: procesor, pamięć z podziałem na
procesy, pamięć zapasowa (swap), dyski, usługi systemd, kontenery Docker, procesy wymagające uwagi (zakończone, ale
nieodebrane, pozostawione po sesjach, czekające na dysk, bezczynne po próbach, wstrzymane), maszyny wirtualne, sieć
prywatna (vRack OVH, tunel danaco-vrack), sesje Claude Code i agentów, kosz, kopie zapasowe Veeam, zadania zaplanowane (timery
systemd: ostatni i następny przebieg, wynik, historia, dziennik), aktualizacje systemu (apt) oraz alarmy, z wykresami
ostatniej godziny. Po zalogowaniu (hasło właściciela i drugi krok) strona daje też naprawy z zamkniętej listy (zakończenie
procesu, zarządzanie usługami systemd: zatrzymanie, uruchomienie, ponowne uruchomienie, start przy starcie serwera, zwolnienie pamięci podręcznej,
zatrzymanie maszyny wirtualnej, sprawdzenie i instalacja aktualizacji, restart serwera, uruchomienie i włączanie albo wyłączanie zadań zaplanowanych),
eksplorator plików, zarządzanie serwerem (konta i grupy z usuwaniem kont i ustawianiem haseł, zapora UFW z blokowaniem adresów, blokady Fail2ban i porty
opublikowane przez Docker, dodawanie kluczy SSH, przeglądarka dzienników systemowych, kontenery, witryny i certyfikaty Caddy, montowania i największe katalogi), profil właściciela oraz dodawanie i usuwanie serwerów. Alarmy krytyczne przychodzą e-mailem i powiadomieniem push.
Monitory aplikacji (np. e-kancelaria.app) przekazują wyniki swoich kontroli przez katalog `data/kontrole/` (rozdział „Kontrole aplikacji”).
Zaplecze zakładki Danaco Config (rozdział „Danaco Config”) niezależnie wychwytuje każde uruchomienie Claude na obu serwerach, porównuje je z rejestrem
miejsc Code CLI, pokazuje wersje Code CLI i pozwala zmieniać konfigurację miejsc z zapisem w repozytorium `danaco-config`.

## Kto korzysta
- Właściciel: strona `https://diagnostyka.danaco-group.pl` z każdego urządzenia.
- Usługa `danaco-diagnostic.service` na każdym serwerze: zbiera stan co 10 s, odpowiada stronie i drugiemu serwerowi.
- Agenci i programy na danaco-nexus: odczyt stanu i dziennika napraw bez logowania (`GET /api/stan`, `GET /api/akcje/dziennik`
  na `127.0.0.1:9180`, decyzja właściciela z 07.10.2026); zmiany wymagają logowania.
- Konto `danaco-official`: instalacja i aktualizacja (`app/danaco-diagnostic-zainstaluj`), testy.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis: cel, obsługa, instalacja, rozdział „Stan i API” | danaco-official | tak |
| `index.html` | strona diagnostyki bez danych serwerów, tylko z adresami usługi (tylko w katalogu usługi, nie w repozytorium) | `danaco-diagnostic.service` | nie (odtwarzany co minutę) |
| `app/` | program: pakiet Pythona, szablon strony, skrypt pomiaru witryn, szablony plików systemowych, instalator, testy (opis: `app/README.md`) | danaco-official | tak |
| `logs/` | w repozytorium opis dziennika akcji naprawczych `akcje-RRRR-MM.jsonl` (`logs/README.md`); na serwerze dziennik leży w `/<serwer>/danaco-services/logs/danaco-diagnostic/production/` (ustawienie `katalog_logow`), poza katalogiem wyjścia | usługa | tak |
| `data/` | dane usługi poza `app/`: historia dostępności stron i usług z 30 dni, lista celów drugiego serwera, baza statystyk odwiedzin i bazy lokalizacji IP w `data/odwiedziny/` (0700 root; opis: `data/README.md`) | instalator (katalogi), usługa (zawartość) | tak |

Repozytorium ma też katalog `diagnostic-config/` (wartości startowe ustawień serwerów; instalator kopiuje je do
`app/diagnostic-config/`), katalog `dokumentacja/` (stan i dziennik rozbudowy, opis `dokumentacja/README.md`) i plik
`ruff.toml` (reguły lintera) oraz `.gitignore` (pamięć podręczna Pythona); tych trzech instalator nie kopiuje. Żywe ustawienia, klucze i profil właściciela leżą poza
katalogiem wyjścia, w katalogu sekretów serwera `<sekrety>` = `/etc/danaco/secrets/danaco-diagnostic` (root 0711,
pliki 0600; na serwerze bez katalogu głównego Danaco `/etc/danaco/danaco-diagnostic`); kopia ustawień obu serwerów jest w
repozytorium `danaco-server-config` (`diagnostic/<serwer>/`).

## Sprzątanie
W repozytorium nic nie jest czyszczone automatycznie. W katalogu wyjścia usługa nadpisuje tylko `index.html`, a dopisuje
do dziennika akcji (pliki starsze niż 400 dni usuwa przy starcie). Katalog wyjścia `/<serwer>/danaco-services/danaco-diagnostic`
(danaco-nexus: `/danaco-nexus/…`, danaco-server: `/danaco-server/…`) to działająca usługa serwera: program w `app/`, stan i dane w `data/`,
strona `index.html` i ten opis; leży w katalogu usług serwera, nie w katalogu projektu (projekt, repozytorium i wydania są na danaco-server
w `/danaco-server/danaco-projects/danaco-diagnostic`). Dziennik akcji leży osobno, w katalogu dzienników aplikacji:
`/<serwer>/danaco-services/logs/danaco-diagnostic/production/`. Nikt tych katalogów nie czyści. Instalator usuwa dawną regułę tmpfiles z czasów wyjścia w `/danaco/wymiana`. Odinstalowanie:
`app/danaco-diagnostic-zainstaluj --odinstaluj` (pliki systemowe trafiają do kosza, katalog wyjścia zostaje).

## Obsługa strony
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
   (decyzja właściciela z 11.10.2026).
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
   Z każdym pytaniem asystent dostaje opis ekranu: adres widoku, tytuł, tekst widoku, zaznaczenie i otwarte okno (hasła i tokeny
   zasłonięte); skrót stanu serwera z adresu dołącza usługa, strona go nie wysyła. Naprawę asystent może wykonać sam albo zaproponować
   przyciskiem, który otwiera zwykłe okno potwierdzenia.
10. Nawigacja: górny pasek ma dziesięć zakładek, każda jednym słowem (Pulpit, Serwery, Utrzymanie, Pliki, Witryny, Statystyka, Biuro,
   Agenci, Konfiguracja, Ustawienia); każda jest skrótem do swojej głównej strony, a każda strona należy do dokładnie jednej zakładki,
   która ją podświetla i w której stoi w menu (sekcja „Nawigacja: zakładki, grupy i skróty” niżej). Pasek mieści się w 1366 px bez
   łamania; poniżej ok. 1220 px przewija się poziomo, a poniżej 1024 px zostaje przycisk panelu. Najechanie na pasek wysuwa pod nim panel
   na całą szerokość okna ze wszystkimi stronami programu: 5 równych kolumn, Serwery na dwie kolumny z wierszem kafelków wyboru serwera
   i grupami Sprzęt, System, Łączność i Bezpieczeństwo, pozycje o stałej wysokości (nazwa w jednym wierszu, jednozdaniowy opis do 50
   znaków zawinięty do dwóch wierszy, bez wielokropka). Wybrany serwer dotyczy też pozycji serwera w zakładkach Utrzymanie, Pliki, Agenci
   i Konfiguracja (nazwa serwera stoi przy nagłówku zakładki). Zakładki i strony pochodzą z jednego rejestru tras
   (`app/szablon/wspolne/route-registry.js`). Każda strona ma ten sam szkielet: przycisk „Wstecz” (poprzednia strona programu, a po
   wejściu z linku, e-maila albo powiadomienia — strona nadrzędna z rejestru, nie Pulpit), okruszki z rejestru, tytuł, w prawym górnym
   rogu świeżość odczytu („odczyt sprzed 8 s” / „dziś 11:57”, stan: bieżący, ręczny, nieaktualny, brak połączenia) z przyciskiem ⟳
   „Odśwież”, jedno miejsce akcji (akcja główna i menu „Więcej ▾”; akcje niszczące tylko w menu, czerwone) oraz karty w adresie.
   Skróty klawiszowe (nie działają w polach tekstowych): `u` w górę, `Alt+←` wstecz, `r` odśwież, `[` i `]` karty, `g` i cyfra
   1–9, 0 (zakładki) albo litera (najczęstsze strony), `?` pełna lista, `/` i `Ctrl+K` paleta (z listą ostatnio odwiedzonych stron). Panel otwiera się po 150 ms i zamyka po 250 ms od zjechania kursorem, zamyka
   się też po wyborze pozycji i po Esc. Bez myszy: przycisk z trzema kreskami (na telefonie, 400 px, panel jest listą na cały ekran:
   zakładki jako akordeon z grupami w środku), na szerokim ekranie dotykowym dotknięcie zakładki w pasku, z klawiatury strzałka w dół na zakładce.

### Co widać na stronie
Wygląd strony powtarza stronę firmową danaco-group.pl (paleta, kroje Plus Jakarta Sans, Manrope i DM Sans osadzone w pliku,
logo, granatowe przyciski, złote nadtytuły). Strona ma podstrony z adresem w części `#`, okruszkami nad tytułem i działającym
przyciskiem „wstecz” przeglądarki (wraca też przewinięcie, filtry i rozwinięte listy).

#### Tabela adresów (rejestr tras)
Każda strona programu jest trasą w `app/template/common/route-registry.js` (po wydaniu fali 2: wszystkie etapy C1–C8 są na klockach widoków). Tabela poniżej jest liczona z rejestru
(zakładka i grupa menu, skrót `g`, karty, opis z menu); `node app/tests/js_models/readme-tabele.mjs --zapisz` (z katalogu repozytorium) odświeża ją po zmianie rejestru, a test `readme-tabele.test.mjs`
(`node --test`) sprawdza, że README jest z nim zgodne. Parametry w nawiasach `<…>` to segmenty adresu, `[…]` segmenty opcjonalne; stan widoku (filtry, panel, sortowanie) idzie wyłącznie po `?`.

<!-- adresy:poczatek -->
| Adres | Strona | Zakładka (grupa) | Skrót | Karty | Opis |
|---|---|---|---|---|---|
| `#/` | Pulpit | Pulpit | `g p` | — | Stan wszystkich serwerów. |
| `#/serwer/<serwer>` | <serwer> | Serwery | — | — | — |
| `#/serwer/<serwer>/procesor` | Procesor | Serwery · Sprzęt | — | — | Obciążenie i najcięższe procesy. |
| `#/serwer/<serwer>/pamiec` | Pamięć | Serwery · Sprzęt | — | w ścieżce: grupy (domyślna), procesy, swap | Pamięć, swap i grupy procesów. |
| `#/serwer/<serwer>/dyski` | Dyski | Serwery · Sprzęt | `g d` | — | Miejsce, montowania i stan dysków. |
| `#/serwer/<serwer>/uslugi` | Usługi | Serwery · System | `g u` | — | Stan, start i restart usług. |
| `#/serwer/<serwer>/zadania` | Zadania | Serwery · System | — | — | Harmonogram i historia zadań. |
| `#/serwer/<serwer>/automatyzacje` | Automatyzacje | Serwery · System | — | — | Synchronizacja i naprawy według harmonogramu. |
| `#/serwer/<serwer>/kontenery` | Kontenery | Serwery · System | — | — | Stan i kontrola kontenerów. |
| `#/serwer/<serwer>/procesy` | Procesy | Serwery · System | `g r` | — | Procesy, procesor i pamięć. |
| `#/serwer/<serwer>/maszyny` | Maszyny wirtualne | Serwery · System | — | — | Działające maszyny wirtualne. |
| `#/serwer/<serwer>/siec` | Sieć | Serwery · Łączność | — | — | Interfejsy i ruch sieciowy. |
| `#/serwer/<serwer>/polaczenia` | Połączenia | Serwery · Łączność | — | — | Test SSH, tunelu, DNS, GitHub i Danaco Too. |
| `#/serwer/<serwer>/aktualizacje` | Aktualizacje | Serwery · System | — | — | Poprawki systemu i instalacja. |
| `#/serwer/<serwer>/dostep` | Dostęp | Serwery · Bezpieczeństwo | — | — | Prawa dostępu i wzorzec do przywrócenia. |
| `#/serwer/<serwer>/uwierzytelnienia` | Uwierzytelnienia | Serwery · Bezpieczeństwo | — | — | Tokeny GitHub i ich ważność. |
| `#/serwer/<serwer>/konta` | Konta | Serwery · Bezpieczeństwo | — | — | Konta systemowe i grupy. |
| `#/serwer/<serwer>/zapora` | Zapora | Serwery · Bezpieczeństwo | — | — | Stan zapory i jej reguły. |
| `#/serwer/<serwer>/danaco-too` | Danaco Too | Serwery · System | — | — | Stan, wydania i dziennik Danaco Too. |
| `#/serwer/<serwer>/trend` | Ostatnia godzina | Serwery · Sprzęt | — | — | Procesor i pamięć co minutę. |
| `#/serwer/<serwer>/pamiec/grupy/<id>` | <id> | Serwery · Sprzęt | — | — | — |
| `#/serwer/<serwer>/procesy/<id>` | <id> | Serwery · System | — | — | — |
| `#/serwer/<serwer>/uslugi/<id>` | <id> | Serwery · System | — | — | — |
| `#/serwer/<serwer>/zadania/<id>` | <id> | Serwery · System | — | — | — |
| `#/serwer/<serwer>/kontenery/<id>` | <id> | Serwery · System | — | — | — |
| `#/serwer/<serwer>/maszyny/<id>` | <id> | Serwery · System | — | — | — |
| `#/serwer/<serwer>/terminal` | Terminal | Serwery · Łączność | `g t` | — | Powłoka konta właściciela z samouczkiem poleceń. |
| `#/serwer/<serwer>/tunel` | Tunel SSH | Serwery · Łączność | — | — | WireGuard, tunele i klucze SSH. |
| `#/terminale` | Terminale | Serwery · Łączność | — | — | Terminale Diagnostic, tmux i screen. |
| `#/serwer/<serwer>/logowania` | Historia logowań | Serwery · Bezpieczeństwo | — | — | Kto i skąd logował się na serwer. |
| `#/przegladarka` | Przeglądarka | Serwery · Łączność | `g v` | — | Podgląd produkcji i stagingu. |
| `#/serwer/<serwer>/alarmy` | Alarmy | Utrzymanie | `g a` | — | Co na serwerze wymaga uwagi. |
| `#/serwer/<serwer>/kopie` | Kopie zapasowe | Utrzymanie | — | — | Ostatnie przebiegi i zadania kopii. |
| `#/serwer/<serwer>/dzienniki` | Dzienniki | Utrzymanie | — | — | Dziennik systemowy z filtrami. |
| `#/serwer/<serwer>/centrum-napraw` | Centrum napraw | Utrzymanie | `g n` | — | Gotowe naprawy i historia wykonanych. |
| `#/serwer/<serwer>/naprawy` | Naprawy | Utrzymanie | — | — | w menu scalona z pozycją „Centrum napraw” |
| `#/serwer/<serwer>/alarmy/<id>` | <id> | Utrzymanie | — | — | — |
| `#/przywracanie` | Przywracanie | Utrzymanie | — | — | Kopie, przeglądanie i przywracanie plików. |
| `#/historia-czynnosci` | Historia czynności | Utrzymanie | `g c` | — | Co zrobiono na serwerach i przez kogo. |
| `#/serwer/<serwer>/kosz` | Kosz | Pliki | — | — | Usunięte pliki i ich przywracanie. |
| `#/serwer/<serwer>/pliki[/<ścieżka>]` | Pliki | Pliki | `g l` | — | Przeglądanie i edycja plików. |
| `#/serwer/<serwer>/edycja/<ścieżka>` | <ścieżka> | Pliki | — | — | — |
| `#/pliki-wspolne` | Repozytorium plików | Pliki | — | — | Wspólny magazyn plików Danaco. |
| `#/chmura` | Chmura | Pliki | — | po `?karta=`: przeglad (domyślna), alarmy, koszty, limity | OVH, Cloudflare i magazyny. |
| `#/chmura/<dostawca>` | <dostawca> | Pliki | — | — | OVH, Cloudflare, Hugging Face i magazyny sieciowe. |
| `#/serwer/<serwer>/witryny` | Witryny | Witryny | — | — | Caddy i witryny serwera. |
| `#/strony` | Strony | Witryny | — | — | Czy strony firmy działają. |
| `#/strony/<id>` | <id> | Witryny | — | — | — |
| `#/platformy` | Platformy | Witryny | — | — | Stan platform firmy. |
| `#/platformy/<id>` | <id> | Witryny | — | — | Stan, usługi, bazy i wydania platformy. |
| `#/uslugi-firmy` | Usługi firmy | Witryny | — | — | MCP, API, poczta i worker. |
| `#/odwiedziny` | Odwiedziny | Statystyka | — | w ścieżce: przeglad (domyślna), wizyty, google | Ilu gości i skąd przychodzą na witryny i usługi firmy. |
| `#/odwiedziny/wizyty/<id>` | Wizyta | Statystyka | — | — | Ilu gości i skąd przychodzą na witryny i usługi firmy. |
| `#/sprzedaz` | Sprzedaż | Statystyka | — | w ścieżce: przeglad (domyślna), transakcje, subskrypcje, zrodla | Przychód, transakcje, subskrypcje. |
| `#/analityka` | Analityka | Statystyka | — | — | Odwiedziny, wizyty, Google i sprzedaż. |
| `#/poczta` | Poczta | Biuro | `g o` | — | Domeny, konta i skrzynki. |
| `#/poczta/konto/<id>` | <id> | Biuro | — | — | — |
| `#/poczta/domena/<id>` | <id> | Biuro | — | — | — |
| `#/poczta/skrzynka/<konto>[/<folder>][/<wiadomość>]` | <konto> | Biuro | — | — | — |
| `#/drukarka` | Drukarka | Biuro | `g b` | w ścieżce: stan (domyślna), kopie, drukowanie, konfiguracja, haslo | Stan, kopie i drukowanie. |
| `#/skaner` | Skaner | Biuro | — | — | Skanuj i przeglądaj zeskanowane dokumenty. |
| `#/serwer/<serwer>/sesje` | Sesje Claude | Agenci | — | — | w menu scalona z pozycją „Sesje” |
| `#/serwer/<serwer>/agenci` | Agenci i konta modelu | Agenci | — | — | w menu scalona z pozycją „Sesje” |
| `#/serwer/<serwer>/sesje/<id>` | <id> | Agenci | — | — | — |
| `#/zlecenia` | Zlecenia | Agenci | `g z` | po `?karta=`: zlecenia (domyślna), agenci, decyzje | Agenci w tle i zespoły. |
| `#/koszty` | Koszty i limity | Agenci | — | w ścieżce: konta (domyślna), zuzycie, limity | Zużycie kont modelu i limity. |
| `#/konta-modelu` | Konta modelu | Agenci | — | — | Stan i tokeny kont modelu z bramy API. |
| `#/git` | Git | Agenci | `g i` | — | Klony, zmiany i zatwierdzanie commitów. |
| `#/git/<repo>` | <repo> | Agenci | — | — | Zmiany, historia i kolejka zatwierdzania klonu. |
| `#/projekty` | Projekty | Agenci | `g j` | — | Wersje, kandydaci i adresy projektów. |
| `#/projekty/<id>` | <id> | Agenci | — | — | Wersja produkcji, wydania, kandydaci, usługi i sesje projektu. |
| `#/repozytoria` | Repozytoria | Agenci | — | — | GitHub, klony, PR, CI i rozjazd z originem. |
| `#/repozytoria/<id>` | <id> | Agenci | — | — | Stan repozytorium na GitHubie i w lokalnych klonach. |
| `#/sesje` | Sesje | Agenci | — | po `?karta=`: drzewo (domyślna), sesje, podagenci | Sesje i podagenci obu serwerów. |
| `#/sesje/<id>` | <id> | Agenci | — | — | Sesja albo podagent. |
| `#/danaco-config` | Danaco Config | Konfiguracja | — | w ścieżce: uruchomienia (domyślna), alarmy, raport, wersje, konfiguracja, zasoby, historia, hooki | Konfiguracja Code CLI, uruchomienia i wersje. |
| `#/danaco-config/miejsce/<id>` | <id> | Konfiguracja | — | — | Konfiguracja Code CLI na obu serwerach: miejsca, uruchomienia, zasoby, hooki i historia zmian. |
| `#/danaco-config/miejsce/<id>/edycja` | Zmiana konfiguracji | Konfiguracja | — | — | Konfiguracja Code CLI na obu serwerach: miejsca, uruchomienia, zasoby, hooki i historia zmian. |
| `#/dostepy` | Dostępy | Konfiguracja | — | — | Terminal, asystent i konta automatów. |
| `#/serwer/<serwer>/konfiguracja[/<plik>]` | Repozytorium konfiguracji | Konfiguracja | — | — | Pliki, historia i zmiany w danaco-config. |
| `#/wydania` | Wydania | Ustawienia | `g w` | — | Wydanie, cofnięcie i push. |
| `#/pomoc` | Pomoc | Ustawienia | `g h` | w ścieżce: czytanie, kolory, naprawy, slowniczek, klawiatura | Jak czytać tę stronę. |
| `#/profil` | Profil | Ustawienia | `g f` | — | Hasło, e-mail i logowanie. |
| `#/dodaj-serwer` | Dodaj serwer | Ustawienia | — | — | Podłącz kolejny serwer. |
| `#/wzorce` | Klocki widoków | Ustawienia | — | w ścieżce: zasob (domyślna), potwierdzenie, formularz, sekcja, fakty, kafelki, karty, tabela, lista, panel | Przykłady użycia wspólnych klocków widoków: jedna karta na klocek. |
<!-- adresy:koniec -->

#### Zawartość najważniejszych stron

| Adres | Strona |
|---|---|
| `#/strony` | Strony i usługi firmy: jedna tabela z filtrami (grupy Witryny, Usługi dla klientów, Poczta i Testowe zaparkowane), z kolorem stanu, czasem odpowiedzi, dniami ważności certyfikatu i dostępnością z 24 godzin i 7 dni (kolumna 30 dni pojawia się na szerokim ekranie) |
| `#/strony/<identyfikator>` | szczegóły pozycji: stan, wykres czasu odpowiedzi, sprawdzenia z zewnątrz i z własnego serwera, przerwy z 30 dni; „Sprawdź teraz” (wynik w bloku „Sprawdzenie na żądanie”), przejścia do Witryn Caddy serwera celu i do odwiedzin domeny |
| `#/` | pulpit: kafelki serwerów z oceną („Wszystko w porządku”, „Wymaga uwagi”, „Wymaga reakcji”, „Brak łączności”), mini-miernikami i wstęgą ostatniej godziny, lista „Co wymaga uwagi” z radą, ostatnie naprawy |
| `#/serwer/<serwer>` | strona serwera: najważniejsze liczby, wstęga ostatniej godziny, trzy najważniejsze alarmy i kafelki obszarów pogrupowane według stanu (klocek `tile-group`: najpierw to, co wymaga reakcji, „Pokaż jeszcze N w normie”, szukanie, filtry stanu, przełącznik Kafelki / Lista); akcje: Pliki, a w menu „Więcej ▾” Terminal, Oznacz jako wyłączony, Usuń serwer |
| `#/serwer/<serwer>/terminal` | terminal w przeglądarce z samouczkiem poleceń (rozdział „Terminal w przeglądarce”); przycisk „Terminal” na stronie serwera i pozycja „Terminal” w panelu stron nagłówka (zakładka Serwery, grupa Łączność, dla serwera wybranego w panelu; terminal jest narzędziem jednego serwera, jak jego obszary, a nie ogólnym narzędziem jak Pomoc i Profil; nie ma jej przy serwerach wyłączonych) |
| `#/serwer/<serwer>/<obszar>` | obszar: alarmy, procesor, pamięć (`/pamiec/grupy`, `/pamiec/procesy`, `/pamiec/swap`), dyski, usługi, zadania, kontenery, procesy, maszyny, sieć, sesje, kosz, kopie, `aktualizacje`, `dostep`, `konta`, `zapora`, `dzienniki`, `witryny`, `trend` (ostatnia godzina), naprawy z historią; liczby obszaru na górze, panel obszarów z boku |
| `#/serwer/<serwer>/procesy/<pid>-<start>`, `uslugi/<jednostka>`, `zadania/<timer>`, `kontenery/<nazwa>`, `maszyny/<strefa>-<gniazdo>`, `sesje/<pid>-<start>`, `alarmy/<id>`, `pamiec/grupy/<rodzaj>:<nazwa>` | szczegóły: karta „W skrócie”, panel „Co możesz zrobić” z przyciskiem naprawy albo powodem blokady, pełne polecenie, przyczyny, powiązane strony |
| `#/odwiedziny`, `#/odwiedziny/wizyty`, `#/odwiedziny/wizyty/<serwer>:<numer>`, `#/odwiedziny/google` | Odwiedziny (zakładka Statystyka; `#/analityka` zestawia odwiedziny i sprzedaż, `#/sprzedaz` to osobna strona): przegląd („Teraz na stronach” z ostatnich 30 minut, liczby ze zmianą względem poprzedniego okresu, wykres z drugim przebiegiem poprzedniego okresu, zestawienie witryn obok siebie, zestawienia z przyciskiem „Pobierz CSV”), lista wizyt z filtrami, eksportem CSV i karta wizyty (przejścia: wszystkie wizyty z tego adresu IP z 90 dni, odwiedziny witryny, witryna i każda odwiedzona strona w nowej karcie; ścieżka zamaskowana przy zbieraniu zostaje tekstem), wyniki Google; filtry okresu, grupy i witryny są w adresie po `?` (np. `?okres=30&grupa=uslugi`) |
| `#/pomoc`, `#/pomoc/<rozdzial>` | pomoc: czytanie strony, kolory, naprawy i ryzyko, słowniczek, klawiatura |
| `#/wydania` | Wydania (zakładka Ustawienia): kontrola, podgląd, wydanie z kontrolą pamięci, cofnięcie |
| `#/zlecenia`, `#/zlecenia?karta=agenci\|decyzje\|nowe` | Centrum zleceń (zakładka Agenci); bieżąca karta jest w adresie po „?” |
| `#/koszty`, `#/koszty/konta\|zuzycie\|limity`, `#/konta-modelu` | Koszty i limity oraz Konta modelu (zakładka Agenci; Konta modelu pod Kosztami) |
| `#/dostepy` | Dostępy: terminal, asystent i konta automatów (zakładka Konfiguracja) |
| `#/drukarka`, `#/drukarka/kopie\|drukowanie\|konfiguracja\|haslo`, `#/drukarka?karta=skanowanie`, `#/drukarka/konfiguracja?strona=<strona ustawień>&q=<szukanie>`, `#/drukarka/kopie?panel=<kopia>` | Drukarka (zakładka Biuro), sześć kart w widoku: Przegląd (`stan`), Drukowanie, Skanowanie (osadzone z pakietu `scanner`), Konfiguracja, Kopie, Bezpieczeństwo (`haslo`); karta w ścieżce (Skanowanie po „?karta=”, bo rejestr tras nie ma jej jeszcze w `tabs`), stan widoku po „?”; Skaner ma też własną stronę `#/skaner`; akcje `printer.*` przez okno potwierdzenia, opis w `app/template/components/printer/README.md` |
| `#/danaco-config`, `#/danaco-config/<karta>`, `#/danaco-config/miejsce/<id>[/edycja]` | Danaco Config: osiem kart (uruchomienia, alarmy, raport, wersje, konfiguracja, zasoby, historia, hooki), strona i edycja miejsca (zakładka Konfiguracja) |
| `#/profil`, `#/dodaj-serwer` | Profil i Dodaj serwer (zakładka Ustawienia) |

### Nawigacja: zakładki, grupy i skróty
Adresy `#/…` stron nie zmieniły się przy przebudowie nawigacji (etap A′): zmieniło się tylko przypisanie strony do zakładki i grupy, jej nazwa w menu i opis (do 50 znaków).
Tabela poniżej to rejestr tras w kolejności menu (liczona z `route-registry.js`, odświeżana tak jak tabela adresów); litera po „g” to skrót `g`+litera (cyfry 1–9, 0 to zakładki w kolejności paska), a „…” zastępuje początek adresu `#/serwer/<serwer>`.

<!-- nawigacja:poczatek -->
| Zakładka (`g` + cyfra) | Pozycje menu (skrót `g` + litera, adres) |
|---|---|
| Pulpit (`g 1`) | Pulpit (`g p`) `#/` |
| Serwery (`g 2`) | wybór serwera (kafelki). **Sprzęt:** Procesor `…/procesor`, Pamięć `…/pamiec`, Dyski (`g d`) `…/dyski`, Ostatnia godzina `…/trend` · **System:** Usługi (`g u`) `…/uslugi`, Procesy (`g r`) `…/procesy`, Zadania `…/zadania`, Kontenery `…/kontenery`, Maszyny wirtualne `…/maszyny`, Automatyzacje `…/automatyzacje`, Aktualizacje `…/aktualizacje`, Danaco Too `…/danaco-too` · **Łączność:** Połączenia `…/polaczenia`, Sieć `…/siec`, Tunel SSH `…/tunel`, Terminal (`g t`) `…/terminal`, Przeglądarka (`g v`) `#/przegladarka`, Terminale `#/terminale` · **Bezpieczeństwo:** Dostęp `…/dostep`, Konta `…/konta`, Zapora `…/zapora`, Uwierzytelnienia `…/uwierzytelnienia`, Historia logowań `…/logowania` |
| Utrzymanie (`g 3`) | Alarmy (`g a`) `…/alarmy`, Naprawy (`g n`) `…/centrum-napraw`, Historia czynności (`g c`) `#/historia-czynnosci`, Dzienniki `…/dzienniki`, Kopie zapasowe `…/kopie`, Przywracanie `#/przywracanie` |
| Pliki (`g 4`) | Eksplorator (`g l`) `…/pliki[/<ścieżka>]`, Kosz `…/kosz`, Repozytorium plików `#/pliki-wspolne`, Chmura `#/chmura` |
| Witryny (`g 5`) | Strony `#/strony`, Platformy `#/platformy`, Usługi firmy `#/uslugi-firmy`, Witryny Caddy `…/witryny` |
| Statystyka (`g 6`) | Odwiedziny `#/odwiedziny`, Wizyty `#/odwiedziny/wizyty`, Google `#/odwiedziny/google`, Sprzedaż `#/sprzedaz`, Analityka `#/analityka` |
| Biuro (`g 7`) | Poczta (`g o`) `#/poczta`, Drukarka (`g b`) `#/drukarka`, Skaner `#/skaner` |
| Agenci (`g 8`) | Zlecenia (`g z`) `#/zlecenia`, Sesje `#/sesje`, Projekty (`g j`) `#/projekty`, Repozytoria `#/repozytoria`, Git (`g i`) `#/git`, Koszty `#/koszty`, Konta modelu `#/konta-modelu` |
| Konfiguracja (`g 9`) | Danaco Config `#/danaco-config`, Dostępy `#/dostepy`, Repozytorium konfiguracji `…/konfiguracja[/<plik>]` |
| Ustawienia (`g 0`) | Profil (`g f`) `#/profil`, Wydania (`g w`) `#/wydania`, Dodaj serwer `#/dodaj-serwer`, Pomoc (`g h`) `#/pomoc` |

Układ pełnej mapy (`MENU_LAYOUT`): 5 kolumn, Serwery na dwie (grupy Sprzęt + System i Łączność + Bezpieczeństwo); liczba pozycji w kolumnach: 12, 12, 11, 13, 12; łącznie 60 pozycji z rejestru (kolumny różnią się najwyżej o 2 pozycje, sprawdza to test rejestru).
<!-- nawigacja:koniec -->

Pozostałe strony otwiera paleta `Ctrl+K` albo lista w oknie `?` (z rejestru tras). Wszystkie strony z listy A′ są zbudowane (lista stron do zbudowania `PLANNED_PAGES` jest pusta).
Poza rejestrem tras menu ma jedną pozycję akcji: „Asystent” w zakładce Ustawienia otwiera okno ustawień asystenta (to okno, nie strona; z nią pełna mapa ma 61 pozycji). Tabela jest liczona z rejestru (patrz „Tabela adresów”); po dodaniu strony przelicza się `MENU_LAYOUT` z zapasem na kolejne pozycje (okno 1080 px mieści pełną mapę).

Parametry widoku po `?` (rozbiór w `parametryAdresu`, budowa w `zParametrami`; nieznane nazwy i niepoprawne wartości są pomijane, a adres z
parametrem wraca przyciskiem „wstecz”; nowy stan widoku trafia do adresu wyłącznie po „?”, istniejące adresy ścieżkowe są niezmienne;
od etapu A także `?karta=` (karta Zleceń i pliku repozytorium konfiguracji), `?strona=` (strona ustawień Drukarki), `?q=` (filtr tekstowy) i `?panel=` (otwarty panel szczegółów; rozbiór je przyjmuje, używają ich klocki etapu B) — widoki czytają je z `t.parametry`): `?plik=<nazwa>` w `#/serwer/<serwer>/pliki/<katalog>` zaznacza wpis, przewija do niego i ustawia na nim
fokus (brakujący wpis daje komunikat), `?katalog=<ścieżka>` w `#/serwer/<serwer>/terminal` otwiera terminal w tym katalogu (rozdział „Terminal w
przeglądarce”), `?jednostka=<nazwa jednostki systemd>` w `#/serwer/<serwer>/dzienniki` ustawia filtr jednostki (rozdział „Dzienniki”);
nowy parametr to wpis w `PARAMETRY_ADRESU` z rodzajem wartości. Wartości: ścieżka bezwzględna do 4096 znaków, nazwa pliku bez ukośnika, „.” i „..” do 255 znaków, nazwa jednostki ze
znaków dozwolonych w systemd; żadna nie może mieć znaków sterujących. Filtry odwiedzin zostają przy własnym rozbiorze (`?okres=` itd.).

**Element ścieżki.** Każda ścieżka pliku albo katalogu na stronie (katalog roboczy procesu i usługi, plik jednostki usługi, pliki timera i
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

### Klocki widoków (etap B) i stan po fali 2
Widoki składają się ze wspólnych klocków z `app/template/components/<klocek>/` (opis każdego w jego `README.md`, ogólny w `app/template/components/README.md` i `app/template/common/README.md`).
Przykłady użycia na żywo pokazuje strona `#/wzorce` (jedna karta na klocek, `#/wzorce/<karta>`; zakładka Ustawienia, poza menu głównym), a testy przeglądarkowe szukają elementów po atrybutach `data-*`
(`data-table`, `data-row`, `data-akcja`, `data-filter-list`, `data-detail-panel`, `data-form`, `data-section`, `data-tile`, `data-fact`, `data-stan-zasobu`). Elementy, które klocek jeszcze nie oznacza, mają wpisy
w `app/tests/browser/selektory-bez-data.cjs` (selektor `:is([proponowany atrybut], .klasa)`), a lista do uzupełnienia w klockach jest w wyniku części D-6 etapu D.

| Klocek | Rola | Widoki, które go importują* |
|---|---|---|
| `resource-state` (`resourceView`, `common/resource-model.js`) | stany zasobu: wczytywanie (szkielet o docelowej wysokości), odświeżanie, błąd z „Spróbuj ponownie” i starymi danymi, brak danych z następnym krokiem | 31 |
| `confirm` (`common/confirm-model.js`) | jedno okno potwierdzenia każdej zmiany: ryzyko, „Czy da się cofnąć”, podgląd „było → będzie”; `undoableAction` (akcje odwracalne bez okna, z „Cofnij”) | 26 |
| `form`, `form-actions` (`common/form-model.js`) | formularz z walidacją przy opuszczeniu pola, znacznikiem zmiany, ochroną przed utratą zmian i przyklejonym paskiem „Przywróć wartości / Zastosuj” | 12, 10 |
| `section` | sekcja strony: tytuł, podtytuł, akcje, zwijanie, własny zasób i świeżość | 65 |
| `fact-list` | wiersze faktów: etykieta, wartość, podpowiedź, stan, „Kopiuj”, link | 44 |
| `page-header`, `page-tabs`, `freshness`, `action-menu` | szkielet strony: Wstecz, okruszki z rejestru tras, tytuł, świeżość odczytu z ⟳, akcja główna i „Więcej ▾”, karty w adresie (pozostałe widoki dostają go przez `zlozWidok`) | 11, 11, 2, 3 |
| `data-table` (`common/data-table-model.js`) | tabela z priorytetami kolumn, kartami poniżej 560 px, sortowaniem w adresie, zaznaczaniem z paskiem działań zbiorczych, kolumną „Działania” i wierszem rozwijanym | 51 |
| `filter-list` (`common/list-state.js`) | szukanie, chipy filtrów z liczbami, „Wyczyść”, licznik „N z M”, stan w adresie (`?q=`, `?f=`) i „Pokaż kolejne N” | 33 |
| `detail-panel` | panel szczegółów obok listy (`?panel=`), pełny ekran poniżej 820 px, „Otwórz jako stronę” | 23 |
| `tile-group` (`common/tile-group-model.js`) | kafelki pogrupowane według stanu, „Pokaż jeszcze N w normie”, szukanie, filtry, sortowanie, widok Kafelki / Lista | 2 (strona serwera, `#/wzorce`) |
| `dymek` | dymki z opisów przy najechaniu i fokusie | 13 |

\* liczba katalogów w `components/`, które importują klocek bezpośrednio (stan z 22.10.2026 na `integration/wave-2`).

Fala 2 objęła etapy C1–C8: Drukarka (C1), Danaco Config, Wydania, Zlecenia, Koszty, Konta modelu i Dostępy (C2), obszary serwera, strony szczegółów, strona serwera i Pulpit (C3a–C3c), Pliki, Edytor,
Terminal i Właściwości (C4), Poczta (C5), Strony i Odwiedziny (C6), Repozytorium konfiguracji (C7) oraz Profil, Dodaj serwer, Pomoc, stronę 404, logowanie i okna (C8). Starych klocków używają jeszcze widoki
bez migracji: `blok` (24 katalogi), `tabela` (14), `rozwijany-blok` (6), `filtry` (3), `lista-stopniowa` (2) — m.in. Historia czynności, Przywracanie, Chmura, Połączenia (Terminale), Git, Historia logowań, Projekty,
Repozytoria, Kolejka napraw i Sesje (widoki fali 1) — oraz `okno-naprawy` (51 katalogów; zostaje tam, gdzie usługa wymaga przygotowania naprawy, przez `confirm-adapter`). Ich usunięcie jest zadaniem etapu D.

### Naprawy: ryzyko i cofnięcie
Okno potwierdzenia pokazuje opis z żywych danych serwera, co się stanie, ryzyko (niskie, średnie, wysokie — kolorem, słowem
i znaczkiem) oraz czy da się to cofnąć. Te same treści przychodzą z usługi, więc dotyczą też drugiego serwera.

| Przycisk | Co robi | Ryzyko | Cofnięcie |
|---|---|---|---|
| Zakończ (przy procesie), Zakończ nadrzędny (przy procesie zakończonym, ale nieodebranym) | prosi proces o zamknięcie, po 10 s wymusza | niskie dla zbędnych (osierocone, zapomniane, zatrzymane), średnie dla zwykłych i pomocniczych procesów usługi, wysokie dla głównego procesu usługi, kontenera lub maszyny | nie; usługa albo kontener wstanie sam tylko wtedy, gdy ma to ustawione |
| Uruchom ponownie (usługa) | zatrzymuje usługę i uruchamia ją od nowa | średnie, niskie gdy usługa i tak nie działa, wysokie dla Caddy, crona i DNS oraz gdy zależą od niej inne usługi | częściowo: usługa wraca sama, przepada tylko to, co trzymała w pamięci |
| Zatrzymaj (usługa) | zatrzymuje usługę do ręcznego uruchomienia; okno pokazuje zależne usługi i witryny | średnie, wysokie gdy zależą od niej inne usługi albo witryny | tak: przycisk „Uruchom”; w pamięci przepada to, co usługa trzymała |
| Uruchom (usługa) | uruchamia zatrzymaną usługę; przy błędzie startu pokazuje ostatnie wpisy dziennika | niskie | tak: „Zatrzymaj” |
| Włącz / Wyłącz przy starcie (usługa) | zmienia, czy usługa wstaje razem z serwerem; nie zmienia tego, co działa teraz | niskie; średnie przy wyłączaniu działającej usługi | tak: drugi z tych przycisków |
| Uruchom teraz (zadanie) | uruchamia zadanie zaplanowane od razu przez systemd; krótkie kończy się w oknie, dłuższe zostaje w tle, a wynik widać na stronie zadania | niskie, średnie dla kopii zapasowych i czyszczenia kosza | nie da się zatrzymać z tej strony; harmonogram się nie zmienia |
| Włącz zadanie, Wyłącz zadanie | `enable --now` albo `disable --now` timera; wyłączenie zadania krytycznego (kopie, certyfikaty, kosz, monitory) ma w oknie opis skutku, bez blokady | niskie (włączenie), średnie (wyłączenie) | tak: tym samym przyciskiem |
| Zakończ pozostałość (grupa) / Zakończ wszystkie pozostałości (obszar Procesy) | pokazuje listę procesów (PID, nazwa, pamięć), prosi o potwierdzenie w oknie, potem prosi o zamknięcie, po 10 s wymusza; tylko dla grup oznaczonych jako pozostałość | niskie (grupa po zakończonej sesji), średnie dla grupy z połączenia SSH | nie; zakończonych procesów nie da się wznowić |
| Zakończ sesję (obszar Sesje Claude, strona sesji) | `zakoncz-sesje-claude`: prośba o zakończenie procesu Claude, po 10 s siłą; sesja w użyciu (aktywna, także koordynatora w projekcie diagnostyki) ma w oknie wysokie ryzyko i ostrzeżenie o przerwanej pracy; sesja koordynatora i proces usługi tej strony też da się zakończyć (okno opisuje skutek) | średnie, wysokie dla sesji w użyciu | częściowo: rozmowa zostaje na dysku (`claude --resume`) |
| Usuń sesję (obszar Sesje Claude, strona sesji) | `usun-sesje-claude`: katalog sesji, transkrypt i jego katalog (`~/.claude/projects/<projekt>/<id>[.jsonl]`) do kosza nakładką `rm` przez funkcję usuwania eksploratora (ochrona po obiekcie); odmowa, gdy działa proces sesji, sesja zapisała coś w ostatnich 2 min, ścieżka leży poza katalogami sesji i konfiguracji Claude albo nie trafiłaby do kosza | niskie | tak: z kosza przed jego czyszczeniem |
| Usuń katalog do kosza (obszar Dyski, wynik pomiaru) | `usun-katalog`: zmierzony katalog razem z zawartością do kosza nakładką `rm` przez funkcję usuwania eksploratora (ochrona po obiekcie); katalog krytyczny dla serwera ma w oknie opis skutku, bez odmowy; odmowa dla punktów montowania (także wiązanych) i katalogów z montowaniem w środku, dowiązań, plików i katalogów, które nie trafiłyby do kosza | wysokie | tak, do czasu czyszczenia kosza (miejsce na dysku zwalnia się dopiero po jego opróżnieniu) |
| Zwolnij pamięć podręczną | zapisuje dane na dysk i opróżnia pamięć podręczną plików | niskie | nie ma czego cofać; przez kilka minut wolniejsze odczyty |
| Zatrzymaj maszynę | wymusza koniec sesji maszyny wirtualnej | niskie dla zawieszonej, średnie dla działającej | nie; zawartość maszyny znika |
| Uruchom serwer ponownie | restart całego serwera po 15 s; odmowa, gdy trwa instalacja aktualizacji albo inny program trzyma blokadę apt | wysokie | nie |
| Zainstaluj poprawki bezpieczeństwa (obszar Aktualizacje) | `unattended-upgrade` w tle, tylko archiwa `*-security` | niskie | nie; paczek nie wycofuje się z tej strony |
| Zainstaluj wszystkie (obszar Aktualizacje) | `apt-get --with-new-pkgs upgrade` w tle, bez usuwania pakietów | średnie | nie |
| Sprawdź teraz (obszar Aktualizacje) | `apt-get update` w tle, potem nowa lista | niskie | nie ma czego cofać |
| Zablokuj konto, Odblokuj konto (obszar Konta) | blokada ustawia kontu datę wygaśnięcia w przeszłości (`chage`), więc nie zaloguje się hasłem ani kluczem SSH; odblokowanie ją zdejmuje | średnie przy blokadzie, niskie przy odblokowaniu | tak: drugi z tych przycisków |
| Załóż konto | `useradd` z własną grupą i katalogiem domowym, bez hasła i kluczy SSH | niskie | częściowo: konto można zablokować, usunięcie robi się ręcznie na serwerze |
| Dodaj do grupy, Usuń z grupy | `gpasswd`; konto krytyczne (właściciela, usługi, systemowe) i grupy wrażliwe (także z wpisem w sudoers) mają w oknie opis skutku | niskie albo wysokie (grupy `sudo`, `docker`, `adm` i podobne), usunięcie średnie | tak: drugi z tych przycisków |
| Dodaj regułę (obszar Zapora) | `ufw allow in …` z portem, protokołem, źródłem, interfejsem i komentarzem | średnie, wysokie przy regule bez źródła i interfejsu (także ze źródłem obejmującym cały internet) | tak: usunięcie reguły |
| Usuń regułę (obszar Zapora) | `ufw --force delete` dla wiersza IPv4 i IPv6 reguły; reguły obejmujące port SSH albo diagnostyki, reguły bez portu i reguły na łączach WireGuard i sieci prywatnej są krytyczne: okno opisuje skutek usunięcia, ale ich nie blokuje | średnie, wysokie dla portów 80 i 443 | tak: dodanie reguły z tymi samymi parametrami |
| Uruchom, Zatrzymaj, Uruchom ponownie (obszar Kontenery) | polecenie do Dockera (`start`, `stop` z 10 s na zamknięcie, `restart`) i sprawdzenie stanu po zmianie | niskie przy uruchomieniu, średnie przy zatrzymaniu i restarcie, wysokie, gdy w tym samym projekcie działają inne kontenery albo kontener jest krytyczny (baza, poczta, serwer HTTPS: okno opisuje skutek, bez blokady) | tak: zatrzymanie i uruchomienie cofają się wzajemnie; restart wraca sam |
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

### Historia napraw (obszar „Naprawy”, Pulpit)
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

### Sesje Claude (obszar „Sesje Claude”)

Pełny obraz sesji obu serwerów w jednej tabeli (`danaco_code_cli_sessions.py`, odczyt `sesje-claude` na każdym serwerze, na drugim przez SSH).
Procesy Claude wszystkich kont pochodzą ze stanu serwera (`sesje.claude[]`, z rodzajem: aplikacja Claude i terminal właściciela, podagent,
asystent diagnostyki, Code CLI aplikacji z miejscem projektu — rozpoznawany po programie `code-cli/bin/claude-*` — i inne). Sesje zapisane
to katalogi sesji (dawny wspólny `<sesje>/<konto>/<data>-<id>/` i układ W3 `<dom>/sessions/<projekt>/[<asystent>/]<data>-<id>/`) i transkrypty `projects/*/<id>.jsonl` katalogów konfiguracji Claude: domy wszystkich
kont z `passwd`, konfiguracja asystenta, profile z `konfiguracje_claude` i `CLAUDE_CONFIG_DIR` działających procesów (czytane jako root).
Sesja zapisana i jej proces (ten sam identyfikator) to jeden wiersz: tytuł (tytuł nadany w aplikacji, nazwa, cel z README, pierwsze pytanie),
cel, katalog projektu, stan (aktywna, bezczynna, zapisana), rodzaj, konto, serwer, ostatnia aktywność, rozmiar na dysku (twarde dowiązania
liczone raz). Znaczniki i podpowiedzi szablonu README (`<!-- … -->`, wiersze w nawiasach) nie trafiają na stronę — zamiast nich „bez opisu”.
Filtry: stan, serwer (domyślnie bieżący), konto, rodzaj i szukanie po tytule, celu i ścieżce. Strona sesji zapisanej
(`#/serwer/<serwer>/sesje/<identyfikator>`): cel i stan pracy, ścieżki z odnośnikami do eksploratora (katalog sesji, projektu, transkryptu),
polecenia przejęcia do skopiowania (`danaco-session-takeover <id> --uruchom`, także przyciskiem „Przejmij w terminalu”, który otwiera terminal w katalogu projektu i wstawia polecenie bez wykonania, `cd <projekt> && claude --resume <id>`), opis (README.md bez komentarzy,
z maskowaniem sekretów, odczyt `sesja-opis`) i przebieg rozmowy (odczyt `sesja-przebieg`: pytania, odpowiedzi, wywołania narzędzi skrótowo,
wyniki skrócone do 400 znaków, maskowanie sekretów, strony po 60 wpisów liczone od pozycji w pliku w obie strony, okno najwyżej 4 MiB, wpis
dłuższy pomijany z informacją). Strona wskazuje sesję kluczem (identyfikator albo `konto/katalog`), nigdy ścieżką.
Usuwanie do kosza (`usun-sesje-claude`) obejmuje wyłącznie katalogi pojedynczych sesji o nazwie `<RRRR-MM-DD>-<8 znaków identyfikatora>` i ich transkrypty. Chronione są domy kont z `passwd`, katalogi asystentów i grup tożsamości (`danaco-official`, `danaco-code-cli`, `danaco-vm-remote`; zarządza nimi danaco-account), wpisy leżące bezpośrednio w domu konta i samo drzewo `sessions/` z katalogami projektów, żeby kolejne sesje miały gdzie się zapisać (zabezpieczenie po zdarzeniu z 15.10.2026, gdy ustawienie `sesje` wskazywało `danaco-user`). Tryb próbny bez zmian na dysku: `sudo danaco-diagnostic code-cli-sessions-dry-run [--json] [--all]` — sesje do usunięcia ze ścieżkami, zablokowane z powodem, katalogi odrzucone jako niebędące sesją i lista katalogów chronionych.

### Opis usług i porządek procesów (powiązanie z sesjami)
Strona odpowiada na pytania „co to jest, do którego projektu należy, czy to ważne i czy ktoś jeszcze tego używa”.

**Opis i ważność usług** (`opisy_uslug.py`). Każda usługa ma w stanie `opis_prosty` (do czego służy, po polsku), `projekt`
(Nexus 1.0, Nexus 2.0, danaco-lex, e-kancelaria, danaco-group, Poczta, Diagnostyka, Claude Code, Infrastruktura Danaco, System
albo nazwa katalogu projektu) i `waznosc`: **system** — nie ruszać, **projekt** — działa dla klientów, **narzędzie** — można
zatrzymać, **pozostalosc** — można zakończyć. Źródła, od najpewniejszego: słownik znanych usług systemowych (np. `chrony` to
synchronizacja czasu serwera, a nie przeglądarka Chrome), wzorce nazw usług Danaco (`danaco-nexus-2-*`, `danaco-poczta*`, `*-przedsionek`
jako środowisko testowe), katalog z jednostki systemd (`WorkingDirectory` albo ścieżka programu w `ExecStart`, np.
`/danaco-nexus/danaco-projects/<projekt>/…`) i projekt compose kontenera. Usługa bez żadnej wskazówki nie ma oceny. Lista usług ma
kolumny „Ważność” i „Projekt” oraz filtry po obu.

**Sesja procesu** (`porzadek.py`). Proces należy do sesji, gdy wśród jego przodków jest proces Claude Code (`ccd-cli`). Identyfikator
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
— „za krótko obserwowana”. Progi są stałymi w `porzadek.py` z uzasadnieniem w komentarzach.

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
`POST /api/procesy/porzadek` (odczyt z drugiego serwera idzie podpisanym poleceniem `porzadek-procesow`).

### Zarządzanie usługami
Logika leży w `zarzadzanie_uslugami.py` (ochrona, działania według stanu, zależności, dziennik, wykonanie) i nie zna listy ani
strony, więc może z niej korzystać także obszar timerów. Zakres: każda jednostka `.service` serwera (lista pokazuje też zatrzymane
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
  jak w Dziennikach; link „Pełny dziennik…” otwiera zakładkę Dzienniki z `?jednostka=`. Wyzwalacz-timer, który jest na liście zadań, prowadzi do
  strony zadania, a karta zadania prowadzi do usługi uruchamianej przez timer (gdy jest na liście usług) i do jej dziennika w Dziennikach.
- Bez ochrony i bez list chronionych (decyzja właściciela z 11.10.2026): każdą usługę można uruchomić, zatrzymać, wyłączyć i uruchomić ponownie,
  a każdy jej proces zakończyć. Usługi krytyczne dla serwera (`danaco_diagnostic/krytyczne.py`: SSH, systemd-* i dbus, sieć, Docker, user@*,
  Caddy, usługa diagnostyki, bazy danych, cron, unbound, zapora, fail2ban, konsola awaryjna, Veeam, `danaco-srodowiska`) dostają w oknie
  ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku (np. zatrzymanie SSH odcina dostęp przez SSH, a zatrzymanie diagnostyki tę stronę), wysokie
  ryzyko i bez wpisywania słów, tylko przyciski czynności i „Anuluj”. Zostają blokady techniczne: statyczne, pośrednie, wygenerowane, przejściowe
  i zamaskowane jednostki nie mają przycisku włączania/wyłączania, szablon bez instancji i usługa niewczytana nie mają czego uruchomić (powód w oknie i na stronie).
  Błąd w pliku ustawień Caddy przed restartem jest ostrzeżeniem w oknie, nie odmową (przycisk „Przeładuj Caddy” nadal sprawdza `caddy validate` i przy błędzie niczego
  nie przeładowuje). Restart i zatrzymanie Caddy i diagnostyki idą przez `systemd-run` za 2 s, bo zerwałyby odpowiedź strony. Wireguard tunelu `danaco-vrack`
  obsługuje `systemd-networkd` (osobnej jednostki nie ma).
- Zakończenie procesu (`zakoncz-proces`) nie sprawdza żadnych list: proces z grupy usługi dostaje sygnał (SIGTERM, po 10 s SIGKILL), a usługa nie jest zatrzymywana
  (zatrzymuje ją osobny przycisk „Zatrzymaj”). Odmowa tylko z powodów technicznych (wątek jądra, zombie).

### Zarządzanie serwerem
Obszary `konta`, `zapora`, `dzienniki`, `kontenery`, `witryny` i `dyski` pokazują dane pobierane na żądanie (`POST /api/zarzadzanie/odczyt`, osobno od
stanu głównego, z sesją, bez przedłużania jej), a zmiany idą przez te same okna potwierdzenia co inne naprawy i trafiają do dziennika akcji. Na drugim
serwerze odczyt idzie przez SSH poleceniem `danaco-diagnostic zarzadzanie-odczyt -` (zlecenie JSON na standardowym wejściu), a akcja jako polecenie podpisane na standardowym wejściu `wykonaj-podpisane`; żadne parametry (szukany tekst, nazwa konta, komentarz reguły) nie trafiają do argumentów polecenia ani opisu jednostki `systemd-run`, który jest stały. Logika leży w osobnych modułach
(`konta_serwera.py`, `konta_bezpieczenstwo.py`, `zapora.py`, `ochrona_adresow.py`, `fail2ban.py`, `porty_dockera.py`, `dziennik_systemowy.py`, `kontenery_akcje.py`, `witryny_caddy.py`, `dyski_szczegoly.py`); rejestr odczytów to
`odczyty_zarzadzania.py`, a akcji `akcje_zarzadzania.py`. Zmiany zapisujące /etc idą przez `systemd-run` poza sandboxem usługi (`poza_sandbox.py`).

#### Konta
- Lista: konto root i konta od UID 1000 z `/etc/passwd`: UID, grupa główna i dodatkowe, powłoka, stan (aktywne, zablokowane: data wygaśnięcia w
  przeszłości w `/etc/shadow`), ostatnie logowanie i jego źródło (`/var/log/lastlog`), liczba kluczy w `~/.ssh/authorized_keys`.
- Konta krytyczne (bez blokady; okno opisuje skutek): root, danaco-official, każde konto z UID 0 (także o innej nazwie), konta usług (`danaco-*`, `nexus-*`) i konto, przez które serwery
  łączą się ze sobą (`ssh_konto` sąsiada). Wiersz konta nie pokazuje już „Chronione”; zablokowanie, hasło, grupy i usunięcie są dostępne dla każdego konta. Klucze kont root i danaco-official zostają w obszarze Dostęp; wiersz konta kieruje do niego.
- Usunięcie konta (`usun-konto`, `konta_bezpieczenstwo.py`): `userdel` bez `-r`, a katalog domowy przenosi do kosza nakładka rm serwera (ta sama ścieżka co usuwanie plików;
  bez kosza na serwerze konta się nie usuwa). Okno wysokiego ryzyka. Konta krytyczne (`root`, `danaco-official`, `danaco-nexus`, `diagnostic`, konta usług Danaco `danaco-*`, `nexus-*`,
  konto łączące serwery, konta systemowe poniżej UID 1000, konto usługi diagnostyki) można usunąć: okno ma ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku, bez wpisywania słów.
  Techniczne odmowy zostają: konto z uruchomionymi procesami (najpierw zakończ je w obszarze Procesy), katalog domowy, który nie należy do konta, jest dowiązaniem albo
  nie trafiłby do kosza. Lista kont niesie `krytyczne` i `krytyczne_usuniecie` (teksty skutku).
- Hasło (`ustaw-haslo-konta`): nowe hasło (12–128 znaków, bez nazwy konta) przychodzi w polu `sekret` żądania przygotowania, nigdy w `cel`, i czeka w tokenie akcji
  (`repr` ukryty) do wykonania; nie trafia do dziennika akcji, adresu, odpowiedzi ani komunikatów błędów (wystąpienia w wyniku `chpasswd` są zasłaniane). Do systemu idzie plikiem 0600 w katalogu
  stanu usługi (`chpasswd` czyta go z wejścia, nie z argumentów polecenia), usuwanym zaraz po użyciu. Konta krytyczne jak przy blokowaniu (ostrzeżenie w oknie, bez odmowy). Na drugim serwerze hasło dochodzi dopiero w poleceniu
  wykonania, podpisanym i wysłanym siecią prywatną (tunel danaco-vrack albo SSH).
- Zakładanie konta: nazwa `[a-z_][a-z0-9_-]{0,30}`, bez prefiksów `danaco-` i `nexus-`, powłoka z `/etc/shells` (`useradd --create-home --home-dir
  <katalog domów>/<konto> --user-group`); katalog domów to `HOME` z `/etc/default/useradd` (domyślnie `/home`), a nazwa, która jest już wpisem w tym katalogu
  (np. `sessions`), jest odrzucana, żeby nowe konto nie przejęło cudzych plików; konto nie dostaje hasła ani kluczy. Blokada to `chage --expiredate 0` (nie zaloguje się hasłem ani kluczem; trwające sesje
  zostają), odblokowanie `chage --expiredate -1`. Grupy: `gpasswd --add` i `--delete`. Wrażliwość grup jest liczona na żywo, a nie z samej listy
  nazw. Grupy z wpisem `%grupa` (albo `%#gid`) w `/etc/sudoers` i `/etc/sudoers.d/*`, także przez `User_Alias` i dyrektywy `include`, dają roota, więc zmiana ich członkostwa
  ma w oknie ostrzeżenie o pełnych uprawnieniach, bez odmowy (`sudo`, `admin`, `wheel` i każda inna z wpisem w sudoers). Pozostałe grupy wrażliwe: grupa główna konta krytycznego, każda o GID poniżej 1000
  oraz `docker`, `adm`, `disk`, `shadow`, `kvm`, `libvirt`, `programy-zapis`, `ekran`, `srodowiska-klienci` i podobne; mają wysokie ryzyko w oknie potwierdzenia, bez wpisywania nazwy konta.

#### Zapora
- Lista z `ufw status numbered` i domyślną polityką z `ufw status verbose`; wiersz IPv4 i jego odpowiednik IPv6 to jedna pozycja z numerami obu wierszy.
- Krytyczne (przycisk usunięcia jest, okno ma ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku) są reguły wybrane po tym, czego dotyczą, a nie po komentarzu: zakres albo lista portów (`22,80`, `20:30`) zawierająca port SSH
  (z `sshd -T`, nie stałe 22; przy awarii polecenia 22) albo port diagnostyki z ustawień; reguły bez portu („Każdy port na łączu …”, tylko źródło); reguły na łączu `wg*`,
  łączu sieci prywatnej i łączu WireGuard z ustawień `siec` oraz port 51820. Komentarz „ssh” przy innym porcie nie czyni reguły krytyczną.
- Dodanie: przepuszczanie ruchu przychodzącego z portem (lub zakresem z protokołem), protokołem (TCP, UDP, dowolny), źródłem (puste: każdy adres), interfejsem
  i komentarzem do 80 znaków bez apostrofu i znaków sterujących (nazwa interfejsu nie może zaczynać się od myślnika). Potwierdzenie: okno z ryzykiem;
  port otwarty dla każdego adresu i interfejsu, także ze źródłem `0.0.0.0/0` albo `::/0` („cały internet”), ma wysokie ryzyko. Usunięcie: okno z ryzykiem; przed wykonaniem usługa porównuje numery i opis
  reguły z bieżącą listą, więc zmiana listy w międzyczasie kończy się odmową „stan się zmienił”.
- Blokada adresu (`zablokuj-adres-w-zaporze`): `ufw insert … deny in from <adres> to any` na początku listy swojej rodziny adresów (IPv4 przed IPv6; numer pozycji liczony jak w ufw),
  więc wyprzedza reguły przepuszczające. Adres IP albo sieć nie szersza niż /16 (IPv4) i /48 (IPv6), komentarz do 80 znaków. Wysokie ryzyko dla sieci, średnie dla adresu; okno potwierdzenia bez wpisywania adresu.
  Reguły blokujące (DENY, REJECT) są zawsze usuwalne („Zdejmij blokadę”). Po zmianie strona pobiera listę od razu. Adres krytyczny (`ochrona_adresow.py`) można zablokować, a okno ostrzega o skutku: adres, z którego łączy się
  właściciel (źródło żądania i logowania z ostatniej doby), adresów serwerów Danaco (sąsiedzi, adresy strony, nasłuch, węzły tunelu, adresy interfejsów tego serwera, także nazwy
  domenowe i aliasy SSH rozwiązane na IPv4 i IPv6), sieci prywatnej (vRack i tunel) ani pętli zwrotnej. Gdy nazwy serwera nie da się rozwiązać w 3 s, okno ostrzega, że adresu nie sprawdzono. Blokada UFW nie obejmuje portów opublikowanych przez Docker.
- Blokady Fail2ban (`fail2ban.py`): odczyt `fail2ban-client status` i `status <więzienie>` (adresy IPv4 i IPv6, liczniki); brak programu albo usługi to stan z powodem, nie błąd. Zdjęcie blokady
  (`zdejmij-blokade-fail2ban`, `set <więzienie> unbanip <adres>`) idzie przez zwykłe okno potwierdzenia i sprawdza, że adres zniknął z listy. Przy adresie także „Zablokuj w zaporze”.
- Porty Dockera (`porty_dockera.py`): porty działających kontenerów opublikowane na serwerze z zasięgiem (cały internet, sieć prywatna, jeden adres, tylko serwer); porty na `0.0.0.0` i `::`
  omijają UFW. Zasięg uwzględnia reguły łańcucha DOCKER-USER (na serwerach Danaco zakłada je `danaco-zapora-docker`: odrzuca nowy ruch z interfejsu
  publicznego): port na `0.0.0.0` albo `::` za takim odrzuceniem ma zasięg „sieć prywatna”, a wiersz podaje też `zasieg_opublikowany` (wynikający z samego adresu),
  `odciety_przez_zapore_docker` i `omija_zapore` (fałsz dla portu odciętego od internetu). Reguły są czytane (`iptables -S`, `ip6tables -S`), gdy jakikolwiek port
  wychodzi poza serwer; odrzucenie bezwarunkowe interfejsu przed którąkolwiek regułą przepuszczającą liczy się jako odcięcie, wszystko inne (wyjątki, warunki,
  skoki do innych łańcuchów, nieodczytane reguły) zostawia zasięg z adresu publikacji. Sekcja `zapora_docker` odczytu mówi, czy reguły odczytano (`odczytano`, `powod`,
  `interfejs_publiczny`, `interfejsy` osobno dla `ipv4` i `ipv6`). Odczyt `zapora` niesie sekcje `fail2ban` i `docker`, więc wszystko odświeża się razem z regułami.

#### Dzienniki
- Przeglądarka `journalctl -o json -r`: jednostka (puste: cały system), przedział (15 minut, godzina, 6 godzin, doba, 7 dni albo dowolny z datą początku i końca),
  poziom (priorytet 0–7: wpisy o wybranej ważności i ważniejsze), szukany tekst (bez rozróżniania wielkości liter, filtrowany w programie po treści już zamaskowanej, a nie przez `journalctl -g`: filtr po surowej treści pozwalałby odgadywać zamaskowane sekrety znak po znaku; przy szukaniu przeglądane jest 5000 najnowszych wpisów przedziału i strona o tym informuje).
- Strony po 100 wpisów, najwyżej 20. Pierwsza odpowiedź ustala kotwicę czasu (`kotwica`), a kolejne strony ją powtarzają, więc nowe wpisy nie przesuwają stron.
  Treść wpisów przechodzi przez `oczysc_tekst` (hasła, klucze i tokeny zasłonięte, wiersz najwyżej 700 znaków). Odczyt `dziennik`.
- Filtr z adresu: `#/serwer/<serwer>/dzienniki?jednostka=<nazwa>` wpisuje jednostkę w pole i pobiera jej wpisy (także przy kolejnym wejściu z inną
  jednostką); wysłany formularz zapisuje jednostkę w adresie (puste pole usuwa parametr), więc link prowadzi do tego samego widoku. Wpisana, a niewysłana
  jednostka nie jest nadpisywana przy odświeżaniu stanu. Źródło wpisu, które jest usługą z listy, prowadzi do jej strony.

#### Kontenery
- Obsługiwany jest Docker (przez gniazdo `/var/run/docker.sock`, jak lista kontenerów w stanie). Podman nie działa na serwerach jako usługa systemowa, więc jego
  kontenerów ta usługa nie widzi.
- Lista kontenerów i strona kontenera mają przyciski Uruchom, Zatrzymaj, Uruchom ponownie i Usuń zależnie od stanu (wstrzymany kontener nie ma działań). Zatrzymanie każdego
  kontenera idzie przez okno potwierdzenia z ryzykiem. Kontenery krytyczne (nazwy `*postgres*`, `*mariadb*`, `*mysql*`, `*valkey*`, `*redis*`,
  `*stalwart*`, `*caddy*`, `*clamav*`, wbudowane w `krytyczne.py`) mają wszystkie te same przyciski, a okno pokazuje ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku, wysokim ryzykiem; kontener z etykietą
  Compose dostaje ostrzeżenie o projekcie, bo ręczna zmiana jego stanu nie zmienia konfiguracji projektu. Okno
  potwierdzenia pokazuje obraz, politykę restartu, porty i inne kontenery projektu Compose, które mogą zależeć od wybranego. Przycisk „Zakończ główny proces”
  na stronie kontenera zastąpiły te działania.
- Dziennik kontenera na jego stronie: ostatnie 50, 200, 500 albo 1000 wierszy z `GET /containers/<nazwa>/logs` (strumienie stdout i stderr rozdzielone,
  kontenery z TTY obsługiwane), szukanie w ostatnich 3000 wierszach, maskowanie sekretów `oczysc_tekst`. Odczyt `kontener-dziennik`.
- Usunięcie zatrzymanego kontenera (`usun-kontener`, `DELETE /containers/<nazwa>?v=0&force=0&link=0`): tylko kontener zatrzymany (`exited`, `created`, `dead`; działający,
  restartujący się i wstrzymany dostają odmowę z poleceniem zatrzymania), po potwierdzeniu w oknie (kontener krytyczny też; okno opisuje skutek). Wolumeny i podłączone
  katalogi zostają na dysku (`v=0`), a po usunięciu usługa sprawdza, że Docker nie zna już kontenera. Kontenery nie idą do kosza serwera, bo nie są plikami: okno mówi
  wprost, że usunięcia nie da się cofnąć (kontener można utworzyć od nowa z obrazu).
- Widok „Według projektów” na liście kontenerów (przełącznik obok filtrów): osobna karta dla każdego projektu Docker Compose (etykieta `com.docker.compose.project`,
  pole `projekt` stanu) z liczbą kontenerów, działających, zatrzymanych i wymagających uwagi; kontenery bez projektu są w ostatniej karcie. Filtry i szukanie działają w obu widokach.
- Woluminy i katalogi kontenerów: odczyt na żądanie `kontenery-montowania` (osobno od stanu, który ich nie niesie) zwraca dla każdego kontenera `montowania[]` z `Mounts`
  inspekcji Dockera: `rodzaj` (`wolumin`, `katalog`, `pamiec`, `inne`), `nazwa` (tylko wolumin), `zrodlo` (ścieżka na serwerze, `null` dla pamięci), `cel` (miejsce w kontenerze),
  `zapis`, `plik` (podłączony zasób to pojedynczy plik, sprawdzone na serwerze kontenera: strona otwiera go wtedy jak plik, z podglądem). Lista kontenerów ma blok „Woluminy i katalogi kontenerów” (filtr grupy i szukanie obejmują kontener, ścieżkę i miejsce), strona kontenera sekcję „Woluminy
  i katalogi”; ścieżka każdego woluminu i katalogu ma element ścieżki z „Otwórz w eksploratorze”.

#### Maszyny wirtualne
- Strefy i gniazda czyta usługa od brokera `danaco-srodowiska` (ten sam protokół gniazda uniksowego, którego używa polecenie `danaco-srodowisko`; żadnych maszyn nie stawia
  się obok brokera). Sesje założone z tej strony mają identyfikator zadania `danaco-diagnostic` i należą do konta usługi (root); tylko ich właściciel może
  na nich wykonywać operacje brokera, więc tylko takie maszyny usługa uruchamia, obsługuje i pobiera z nich wyniki. Zatrzymanie (`koniec` z wymuszeniem i numerem
  gniazda) idzie pod identyfikatorem `danaco-diagnostic-zatrzymanie`: broker najpierw kończy sesję pytającego właściciela bez względu na gniazdo, więc pod
  `danaco-diagnostic` zatrzymanie cudzej maszyny trafiłoby w maszynę uruchomioną z tej strony.
- Uruchomienie (`uruchom-maszyne`, przycisk „Uruchom maszynę” w nagłówku strefy i na stronie zatrzymanej maszyny): `start` w trybie `praca` z czekaniem na gniazdo najwyżej
  2 s (zajęta strefa daje odmowę zamiast kolejki). Start trwa do kilku minut, więc usługa odpowiada od razu, a brokera pyta wątek w tle (jeden naraz na strefę); maszyna
  pojawia się na liście jako „Uruchamia się”, a potem „Działa”. Nieudany start trafia do dziennika akcji jako błąd (`wykonanie`), udany jako wpis `maszyna-gotowa`. Pracę
  w uruchomionej maszynie prowadzi się z terminala: `sudo danaco-srodowisko --zadanie danaco-diagnostic <strefa> shell|ssh '…'` (strona podaje polecenie na karcie maszyny).
- Wyniki przed zatrzymaniem: dla maszyny uruchomionej z tej strony (`uruchomiona_stad`, `mozna_pobrac_wyniki`) przyciski „Zatrzymaj maszynę” i „Pobierz wyniki”.
  Zatrzymanie najpierw otwiera okno „Zanim zatrzymasz maszynę” z ostrzeżeniem, że maszyny są jednorazowe, polem ścieżek (względem katalogu pracy; w Androidzie bezwzględne) i
  przyciskami „Pobierz wyniki”, „Zatrzymaj bez pobierania” i „Anuluj”; po pobraniu przycisk zatrzymania zmienia nazwę na „Zatrzymaj maszynę” i prowadzi do zwykłego
  potwierdzenia zatrzymania. Maszyna cudzej sesji zatrzymuje się od razu, a okno potwierdzenia podaje polecenie, którym jej właściciel pobierze wyniki
  (`danaco-srodowisko <strefa> pobierz <ścieżki> --do <katalog>`).
- Pobranie: `POST /api/maszyny/wyniki` (`{"serwer","strefa","gniazdo","sciezki"}`, sesja wymagana) prosi brokera o `pobierz` i zapisuje archiwum tar.gz na chwilę w
  `data/wyniki-maszyn/`; odpowiedź niesie jednorazowy token (120 s, ten sam adres) do `GET /api/maszyny/wyniki/plik?t=…`, po którym plik znika. Do 4 niepobranych archiwów
  naraz, jedno zbieranie naraz; osierocone pliki starsze niż 10 minut usuwa kolejne pobranie. Ścieżki: 1–20, bez ścieżek bezwzględnych (poza Androidem), `..` i znaków
  specjalnych powłoki. Każde pobranie, także odmowa, trafia do dziennika akcji (`pobierz-wyniki-maszyny`).

#### Witryny
- Lista z plików z ustawienia `strony.pliki_caddy` (tych samych, z których `strony` ustala cele sprawdzania; `caddy_odczyt` rozwija `import` i snippety): adresy, plik, cel
  (usługa, pliki, stała odpowiedź, przekierowanie). Odczyt niesie też `sciezka_pliku` (pełna ścieżka pliku konfiguracji) i `katalog` (ostatni argument dyrektywy `root`
  witryny z `file_server`, gdy jest ścieżką bez symboli zastępczych); oba są elementami ścieżki z podglądem pliku i eksploratorem. Plik ustawień dla walidacji bierze jednostka Caddy (`danaco-caddy.service` albo `caddy.service`), więc różnice
  między serwerami (ścieżka programu, konto Caddy) nie mają znaczenia.
- Ważność certyfikatu bierze się z wyniku sprawdzania stron tego serwera (`strony`), a gdy go nie ma (drugi serwer, host spoza celów) z połączenia TLS z `127.0.0.1:443` z nazwą
  witryny; witryny `http://`, z adresem IP, wildcardem albo nietypowym portem nie mają sprawdzenia. Próg ostrzeżenia to `strony.certyfikat_dni_ostrzezenie`. Stan serwera nie ma
  sekcji witryn i nie ma osobnego alarmu o certyfikatach: alarm zgłasza wyłącznie `strony`, więc jeden certyfikat to jeden alarm.
- „Przeładuj Caddy”: `caddy validate` na koncie usługi Caddy (to samo sprawdzenie, co przed restartem w obszarze Usługi), dopiero potem `systemctl reload`. Gdy programu nie da się
  rozpoznać jako Caddy albo w poleceniu jednostki nie ma pliku ustawień, sprawdzenie nie może się odbyć i przeładowanie jest odrzucone (nie uznaje się go za poprawne).
  Błąd walidacji opisuje `caddy_walidacja.py`: plik i wiersz z błędem (z `plik:wiersz` albo `line N` w komunikacie Caddy; względna nazwa głównego pliku zamieniana na pełną
  ścieżkę, `host:port` nie jest miejscem w pliku), opis po polsku znanych komunikatów (brzmienie sprawdzone na Caddy 2.11) i oryginalny komunikat bez dziennika JSON i łańcucha
  importów. Ten sam opis dostaje odmowa przeładowania i odmowa restartu Caddy w obszarze Usługi.
- „Sprawdź ustawienia”: to samo `caddy validate` bez przeładowania (odczyt `caddy-sprawdzenie`, także na drugim serwerze), wynik pod przyciskami: „Poprawne” z plikiem
  ustawień i czasem albo błąd z wierszem, opisem, elementem ścieżki pliku z błędem (podgląd, eksplorator) i komunikatem Caddy.
- Przejścia przy witrynie (pole odczytu `domeny`: nazwy z adresów bez IP, wildcardów, nazw lokalnych i symboli zastępczych; `adres_strony`: pierwszy taki adres z
  jego schematem i nietypowym portem): „Otwórz stronę” (nowa karta), „Monitoring” (szczegóły celu strony o tym hoście, gdy jest sprawdzany; przy kilku celach cel strony
  głównej) i „Odwiedziny” (przegląd odwiedzin zawężony do domeny).

#### Procesy: pełna lista na żądanie
- Blok „Wyszukiwanie procesów” w obszarze Procesy pobiera pełną listę osobnym odczytem `procesy-lista` (`procesy_lista.py`; stan niesie tylko procesy do przejrzenia i największe). Parametry:
  `szukaj` (do 100 znaków; proces musi zawierać każde słowo w nazwie, koncie, poleceniu albo numerze PID, bez rozróżniania wielkości liter), `jadro` (dołącza wątki jądra) i `limit` (do 500 wierszy,
  domyślnie 300). Odpowiedź ma `razem`, `pasuje`, `pokazano`, `ucieto` i wiersze w kształcie procesów ze stanu (ocena zakończenia, grupa, katalog roboczy), od największej pamięci.
- Polecenia są zasłaniane przez `oczysc_polecenie`, potem przez te same wzorce co teksty asystenta (`maskuj_tekst`) i regułę długich ciągów liter i cyfr; szukanie działa na tekście już zasłoniętym,
  więc fragment sekretu niczego nie znajduje. Samo `-p` w poleceniach MySQL zasłania następny argument, o ile nie jest opcją.
- „Zakończ” przy wierszu to ta sama akcja `zakoncz-proces` (liczy `/proc` od nowa, więc działa dla każdego procesu, nie tylko ze stanu); nazwa prowadzi do strony procesu (dla procesu spoza stanu
  dane bierze z pobranej listy), a katalog roboczy ma element ścieżki. Po każdej naprawie lista pobiera się sama z tymi samymi parametrami.

#### Dyski
- Punkty montowania (tabela zajętości i Montowania, bez systemów wirtualnych jądra) i katalogi z pomiaru mają element ścieżki z eksploratorem i terminalem.
- Do tabeli zajętości doszły „Montowania” (`findmnt`: punkt, źródło, system plików, opcje z oznaczeniem „Tylko odczyt” i „Bez uruchamiania”, miejsce; domyślnie bez
  systemów wirtualnych jądra, montowania kontenerów i sesji są pominięte i policzone) oraz „Największe katalogi”.
- Pomiar katalogu (`du -x -B1 --max-depth=1`) działa w tle jako osobna jednostka `danaco-diagnostic-du-<id>` (stały opis, bez ścieżki) z `Nice=19`, `IOSchedulingClass=idle`, limitem 90 s (`timeout`)
  i `RuntimeMaxSec`; wynik zapisuje do `/run/danaco-diagnostic/du/<id>.txt`, a strona odpytuje o niego co 2,5 s (`pomiar-start`, `pomiar-wynik`). Katalog wyników ma prawa 0700 (zawiera ścieżki katalogów serwera). Naraz trwa jeden pomiar
  na serwer: sprawdzenie i zapis opisu idą pod wspólnym zamkiem (`flock`), więc dwa jednoczesne starty nie uruchomią dwóch pomiarów. Pliki starsze niż godzina są
  sprzątane przy starcie pomiaru, przy pierwszej próbce stanu po starcie usługi i co 10 minut. Przerwany pomiar jest oznaczony jako niepełny. Start pomiaru trafia do dziennika akcji (`pomiar-katalogu`).
- Pomiar w głąb: przy każdym wierszu wyniku „Zmierz głębiej” (mierzy podkatalog tym samym pomiarem i wpisuje go w pole katalogu), „Otwórz” (eksplorator plików) i „Usuń do kosza”
  (akcja `usun-katalog`, okno potwierdzenia z ryzykiem wysokim, wpis w dzienniku akcji z celem `{"sciezka"}`; po usunięciu pomiar rusza ponownie sam). Nad tabelą
  „Wyżej: <katalog nadrzędny>” i „Otwórz ten katalog”.
- Macierze RAID i zdrowie dysków (blok „Macierze i dyski”, tylko odczyt): sekcja stanu `zdrowie_dyskow` (moduł `zdrowie_dyskow.py`). Macierze z `/proc/mdstat` przy każdej próbce (poziom, członkowie,
  `[n/m] [UU]`, trwająca odbudowa z postępem, ocena `ok`/`uwaga`/`krytyczne`); dyski z `smartctl -j -a` (NVMe: zużycie, zapas bloków, błędy nośnika, ostrzeżenie krytyczne, temperatura z progami; ATA: sektory
  przeniesione i oczekujące), odświeżane co 10 minut, a cały odczyt mieści się w 45 s (dyski, na które zabrakło czasu, są oznaczone jako niesprawdzone z podaną przyczyną i zachowują ostatnią znaną ocenę, tak samo jak dyski z przekroczonym czasem odczytu, więc alarm krytyczny nie znika, ale tylko przez 3 kolejne odczyty i tylko wtedy, gdy sysfs nie pokazuje innego modelu ani numeru seryjnego niż w ostatnim udanym odczycie; w następnym odczycie dyski niesprawne w poprzednim idą na koniec kolejki, a najdawniej badane na początek; odczyt przerwany tylko wyczerpaniem budżetu nie liczy się jako niepowodzenie dysku badanego wcześniej bez zarzutu). Bez programu `smartctl` (danaco-server) strona dostaje z sysfs model, wersję oprogramowania i temperaturę, bez oceny. Alarmy (obszar `dysk`): macierz
  zdegradowana, nieaktywna albo z uszkodzonym dyskiem i dysk w stanie krytycznym (SMART nie przeszedł, ostrzeżenie krytyczne, zapas bloków przy progu, zużycie 100%, temperatura krytyczna) to alarm krytyczny;
  odbudowa sprawnej macierzy to informacja, a dysk z zastrzeżeniami (zużycie od 80%, błędy nośnika, temperatura ponad próg) to ostrzeżenie. Obszar Dyski dostaje znacznik oceny, a przy macierzach RAID 0
  strona przypomina, że nie mają nadmiarowości. Strona niczego nie zmienia na dyskach ani w macierzach.

## Kontrole aplikacji i powiadomienia push
- **Kiedy przychodzi push.** Alarm krytyczny dowolnego serwera i brak łączności z serwerem idą e-mailem i pushem z serwera
  naprawczego (dziś danaco-server), więc dociera także przy niedziałającym danaco-nexus; gdy nie działa sam serwer naprawczy, powiadomienia
  nie wyśle nikt (ryzyko przyjęte przy przeniesieniu całej diagnostyki na danaco-server). Zwykły alarm musi trwać 3 minuty;
  alarmy stron i usług (obszar `strony`) oraz kontroli aplikacji (obszar `kontrola`) są już potwierdzone u źródła
  kilkoma kolejnymi nieudanymi próbami, więc idą od razu. Ten sam alarm przypomina się najwyżej raz na dobę.
- **Wraca do normy.** Gdy alarm stron, kontroli albo brak łączności zniknie na 3 minuty, przychodzi osobne powiadomienie
  „Wraca do normy: <serwer>” (push ze znacznikiem `norma-…` i e-mail „Wróciło do normy…”). Alarmy serwera bez łączności,
  alarmy stron zastąpione alarmem zbiorczym i kontrole monitora bez świeżego wyniku nie są wtedy uznawane za minione.
- **Kontrole aplikacji.** Monitor aplikacji zapisuje wynik do `data/kontrole/<źródło>.json` (format i zasady:
  `data/kontrole/README.md`); usługa robi z niego alarmy w obszarze `kontrola` („Kontrola aplikacji” na stronie).
- **e-kancelaria.app** (od 08.10.2026). Strony i usługi sprawdzane z danaco-server z zewnątrz co 60 s (`strony.co_ile_s`
  na obu serwerach), alarm po 2 kolejnych nieudanych cyklach (każdy z dwiema powtórkami po 5 s): `https://e-kancelaria.app`
  (cel z Caddy), `…/api/health`, `…/cennik`, `…/przepisy`, `…/silnik/stan` (proxy analiz; adres publiczny bez zmian) i
  `https://api.e-kancelaria.app/health` (Worker z bazą D1) — wpisy `strony.dodatkowe` w ustawieniach danaco-server.
  Zakresy adresów Cloudflare są w `strony.dopuszczone_sieci_dns` obu serwerów, bo domeny e-kancelarii są za jego proxy.
  Usługi na pętli zwrotnej (proxy 3100, 3200, 3400, generator PDF 3500, engine analizy 8792), kolejkę engine, błędy biegów i
  próbny bieg `/asystent` sprawdza monitor `ekancelaria-alarm-szybki.timer` (co minutę, repozytorium e-kancelarii,
  `infrastruktura/monitoring/README.md`) i przekazuje przez `data/kontrole/e-kancelaria.json` (ważność 5 min).

## Poczta
Zakładka „Poczta” (`#/poczta`) zarządza serwerem pocztowym Stalwart 0.16 (usługa `danaco-poczta` na danaco-server) i przekazywaniem w Cloudflare.
- Strony: przegląd domen z kontami (rozmiar, limit, aliasy, stan, szukanie), konto (`#/poczta/konto/<id>`: hasło, limit, aliasy, wyłączenie, usunięcie),
  domena (`#/poczta/domena/<id>`: rekordy DNS MX, SPF, DKIM, DMARC do ustawienia u dostawcy domeny, usunięcie) i skrzynka (`#/poczta/skrzynka/<id>`: foldery,
  wiadomości, treść, załączniki; tylko do odczytu, treść HTML w ramce `sandbox` bez skryptów i bez obrazów z internetu).
- Hasło nowego konta albo zmienione generuje program (20 znaków) i pokazuje raz do skopiowania; hasło wpisane przez właściciela (pole ukryte, z przyciskiem „Pokaż hasło”) nie wraca na stronę.
  Hasła nie trafiają do dziennika akcji, dzienników systemowych ani odpowiedzi poza tą jedną. Usunięcie konta i domeny to ostrzeżenie z przyciskami „Usuń … na stałe” i „Anuluj”; adresu ani nazwy nie trzeba przepisywać, a usługa niczego takiego nie sprawdza.
  Konto administracyjne serwera pocztowego, którego używa diagnostyka, można zmienić (odmowa tylko techniczna, gdy diagnostyka nie ma jego hasła), a domenę z kontami albo aliasami można usunąć dopiero po ich usunięciu.
  Wyłączone konto nie może się zalogować (uprawnienie `authenticate`), ale nadal przyjmuje pocztę. Rekordów DNS program nie zmienia.
- Architektura: API Stalwarta (JMAP z obiektami `x:Domain`, `x:Account`, port 2580) słucha tylko na pętli zwrotnej danaco-server. Serwer naprawczy zleca operacje
  poleceniem `danaco-diagnostic poczta <operacja> -` (parametry, także hasła, tylko na standardowym wejściu: argumenty trafiłyby do dziennika sudo i systemd oraz na listę procesów) tym samym mechanizmem co eksplorator plików (lokalnie `systemd-run`, na drugim serwerze SSH i `sudo -n`);
  żaden nowy port nie jest otwarty. Konto `admin` Stalwarta i jego hasło (`plik_hasla`, 0600) czyta tylko to polecenie. Każda trasa `/api/poczta/*` wymaga sesji,
  a każda zmiana trafia do dziennika akcji (adresy i identyfikatory, bez haseł).
- Ustawienia: sekcja `zarzadzanie_poczta` (`serwer`, `adres_api`, `uzytkownik`, `plik_hasla`, `plik_tokenu_cloudflare`); instalator dopisuje ją do żywych ustawień z pliku startowego.
- Cloudflare Email Routing (domeny bez skrzynek, np. e-kancelaria.app): reguły przekazywania (lista, dodanie, usunięcie) i adresy docelowe w strefach widocznych dla tokenu.
  Token leży w pliku `plik_tokenu_cloudflare` (0600, root) i musi mieć uprawnienia „Zone: Read”, „Email Routing Rules: Edit” (strefa) i „Email Routing Addresses: Edit” (konto).
  Bez tokenu strona pokazuje, gdzie go wpisać; konta pocztowe działają niezależnie.

## Pomiar czasu na stronie witryn
Katalog `app/pomiar/` zawiera skrypt `o.js`, który witryny firmy (www.danaco-group.pl, danaco-lex.pl, e-kancelaria.app,
danaco-nexus.pl, nexus.danaco-nexus.pl) ładują z własnej domeny pod `/_o.js`. Skrypt mierzy czas widoczności karty i
przewinięcie, nie używa ciasteczek ani zapisu w przeglądarce, nie wysyła nic przy GPC albo Do Not Track i działa tylko na
liście hostów wpisanej w pliku. Dane idą pod `/_o` w parametrach adresu, a Caddy odpowiada 204, więc trafiają do
dzienników dostępu razem z adresem IP i danymi przeglądarki. Instalator wdraża katalog razem z `app/` (prawa 0755 i 0644),
a samokontrola (`sprawdz`) pilnuje, że plik jest czytelny dla Caddy. Format parametrów: `app/pomiar/README.md`; obsługa w Caddy
(`/_o.js` i `/_o`) jest konfigurowana poza programem, w plikach Caddy obu serwerów.

## Instalacja i aktualizacja
Wydanie na produkcję idzie zawsze przez `app/danaco-diagnostic-wydanie wydaj` (konto danaco-official, czyste repozytorium):
testy → wersja przyrostowa w `/danaco-server/danaco-projects/danaco-diagnostic/releases/<commit>` → staging
(`environments/staging/`: próbna usługa i test od początku do końca, `app/testy/e2e/`; testy i staging idą przez SSH na danaco-nexus, gdzie jest
Chromium) → instalacja na danaco-server
i niewyłączonych serwerach → kontrola produkcji → wpis w `releases/rollback/wydania.json`. Kontrola produkcji sprawdza na każdym serwerze, że usługa odpowiada
na `/api/zdrowie` w nowej wersji i że strona daje 200; gdy instalator albo kontrola zgłosi błąd, produkcja od razu wraca do poprzedniej wersji (punkt
przywracania, poprzednia produkcja zostaje do następnej zmiany), w rejestrze powstaje wpis `test: kontrola produkcji nieudana`, a na stronie diagnostyki
każdego serwera pojawia się alarm krytyczny z e-mailem i powiadomieniem push (plik monitora aplikacji `data/kontrole/wydanie.json`, zdejmowany
przy następnym udanym wydaniu albo cofnięciu). `wydaj --bez-testow` (decyzja właściciela: jeden przebieg testów robi się osobno, przed commitem wydawanym na
produkcję) pomija testy jednostkowe, przeglądarkowe i scenariusze staging; zostają walidator interfejsu, lekka kontrola staging (próbna usługa
z kodu wersji wstaje, `/api/zdrowie` odpowiada, strona daje 200; `testy/e2e/uruchom.sh` z `DANACO_E2E_LEKKI=1`), instalacja, kontrola produkcji i powrót z alarmem.
Powrót do poprzedniej wersji: `app/danaco-diagnostic-wydanie cofnij` (po nim ta sama kontrola produkcji). Bezpośrednie
uruchomienie instalatora (niżej) służy do pierwszej instalacji i napraw.

```
cd /danaco-server/danaco-projects/danaco-diagnostic/repositories/worktrees/main
app/danaco-diagnostic-zainstaluj --zdalnie danaco-server --zdalnie danaco-system --zdalnie danaco-web --zdalnie danaco-data
app/danaco-diagnostic-zainstaluj --sprawdz                    # samokontrola
```
Instalator (uruchamiany jako root; z konta `danaco-official` sam wywołuje `sudo`):
1. kopiuje `app/`, wartości startowe (`diagnostic-config/` → `app/diagnostic-config/`), `data/README.md` i `README.md`
   do katalogu wyjścia (domyślnie `/<serwer>/danaco-services/danaco-diagnostic` pod katalogiem głównym serwera;
   na serwerze bez takiego katalogu `/danaco-services/danaco-diagnostic`; wyjście z ustawień leżące poza katalogiem głównym
   serwera wraca pod niego, a dawne `/<serwer>/danaco-diagnostic` z etapu E5 przechodzi do katalogu usług) oraz `logs/README.md`
   do katalogu dziennika akcji (w układzie danaco-services `/<serwer>/danaco-services/logs/danaco-diagnostic/production`, w każdym
   innym `logs/` obok programu; w ustawieniach pole `katalog_logow`). Działającą instalację z dawnego miejsca (wyjście
   `/<serwer>/danaco-diagnostic`, katalog `dane` zamiast `data`, sekrety w `/etc/danaco/danaco-diagnostic`) najpierw przenosi
   razem z danymi i dziennikiem akcji (usługa stoi na czas przeniesienia i instalacji; przeniesienie nie nadpisuje niczego,
   przerwane kończy się przy kolejnym uruchomieniu, a ta sama opcja `--wyjscie <dawny katalog>` cofa je razem z dziennikiem akcji),
   ustawia właściciela root i prawa 0755/0644,
   a w `app/WERSJA` zapisuje wdrożoną wersję (skrót commita, z dopiskiem `-zmiany` przy niezatwierdzonych zmianach;
   plik powstaje tylko w katalogu wyjścia, nie ma go w repozytorium);
2. tworzy `<sekrety>/settings.json` (0600) z wartości startowych serwera (istniejącego nie nadpisuje, dopisuje tylko
   nowe pola, `wyjscie` i `serwer`); instalację sprzed zmiany nazwy (żywy `ustawienia.json`, także w dawnym
   `/etc/danaco/danaco-diagnostic`) przemianowuje na `settings.json` z tą samą treścią i zostawia dawny plik (do kosza po sprawdzeniu usługi);
3. na serwerze naprawczym generuje klucz serwerów `<sekrety>/servers-key` (0600), a przy `--zdalnie`
   wysyła ten sam klucz przez SSH na drugi serwer (nie jest nigdzie wypisywany);
4. instaluje nakładkę `/usr/local/sbin/danaco-diagnostic` i jednostkę `danaco-diagnostic.service` (dawną regułę
   tmpfiles usuwa);
5. dodaje regułę UFW dla portu z ustawień (domyślnie `9180/tcp`) tylko z interfejsu tunelu `danaco-vrack`, a własną regułę dla
   poprzedniego portu usuwa (`--bez-zapory` pomija ten krok); włącza i uruchamia usługę, sprawdza `GET /api/zdrowie`
   i uruchamia samokontrolę.

Serwer bez sieci prywatnej nie ma własnego pliku startowego: dostaje `settings-new-server.json` (bez interfejsów tunelu);
serwer naprawczy czyta jego stan i wysyła naprawy przez SSH (sąsiedzi z pustym `adresy`). Usługa uruchomiona ponownie (wdrożenie)
nie wylogowuje: ważne sesje zapisuje przy zatrzymaniu do `/run/danaco-diagnostic/sesje.json` (0600), a przy starcie
wczytuje i usuwa ten plik.

Pełna lista opcji: `app/danaco-diagnostic-zainstaluj --help`. `--korzen <katalog>` to tryb próbny: pliki systemowe trafiają
pod wskazany katalog, bez systemd i zapory; nie łączy się z `--zdalnie`, bo instalator na drugim serwerze działałby naprawdę.

Zmiana ścieżki wyjścia: `app/danaco-diagnostic-wydanie wydaj --wyjscie <katalog>` (przez staging; dotyczy
danaco-nexus, bo drugi serwer zawsze ustala katalog sam pod własnym katalogiem głównym; instalator ma tę samą opcję).
Instalator wdraża program z repozytorium w nowe miejsce, przenosi tam dotychczasowy katalog wyjścia razem z danami (`data/`)
i dziennikiem akcji (bez nadpisywania, ponawialnie), zmienia w żywych `settings.json` pola `wyjscie` i `katalog_logow`
i odtwarza nakładkę i jednostkę. Jeśli przeniesienie jest niemożliwe (inny system plików), dawny katalog zostaje nietknięty
z komunikatem, a nowy powstaje pusty.

Testy (bez zmian w systemie): `cd app && /usr/bin/python3 -m unittest discover -s testy -t .`; scenariusze strony w Chromium
dodatkowo z `DANACO_TESTY_PRZEGLADARKA=1 … -p test_strona_przegladarka.py` (opis: `app/testy/przegladarka/README.md`).

## Stan i API
Kontrakt wersji 1 z uzupełnieniami; trwała wersja tej specyfikacji (katalog sesji z planem znika po 48 h).

### Usługa i pliki
| Co | Wartość |
|---|---|
| Jednostka, polecenie | `danaco-diagnostic.service` (root, `Type=notify`, watchdog 90 s), `/usr/local/sbin/danaco-diagnostic {usluga,stan,strona,wykonaj-podpisane,sprawdz}` |
| Interpreter | `/usr/bin/python3`, tylko biblioteka standardowa |
| Nasłuch | `127.0.0.1:9180` i adres serwera w tunelu danaco-vrack (`10.77.0.2` nexus, `10.77.0.1` server; `IP_FREEBIND`, więc działa przed powstaniem `danaco-vrack`); nigdy adresy publiczne ani vRack |
| Ustawienia | `<sekrety>/settings.json` (root 0600; `<sekrety>` = `/etc/danaco/secrets/danaco-diagnostic`, na serwerze bez katalogu sekretów `/etc/danaco/danaco-diagnostic`) |
| Plik pochodny dla pomocnika połączenia z komputerem | `/danaco-nexus/danaco-services/danaco-diagnostic/config/danaco-official-access.json` (0644, tylko `serwer`, `wyjscie`, `danaco_config.korzen`; usługa zapisuje go przy starcie; opis w „Dostęp do komputera właściciela”) |
| Klucz serwerów | `<sekrety>/servers-key` (0600, 64 znaki szesnastkowe, ten sam na obu serwerach) |
| Klucz powiadomień push | `<sekrety>/vapid.key` (0600, klucz prywatny VAPID, tworzony przy pierwszym uruchomieniu usługi na serwerze naprawczym; jego wymiana unieważnia subskrypcje urządzeń). Subskrypcje urządzeń są w profilu `wlasciciel.json` (pole `powiadomienia`) |
| Stan bieżący | `/run/danaco-diagnostic/stan.json` (stan lokalny), `trend.json`, `nonce`, `ssh-<konto>/<serwer>` (gniazdo trwałego połączenia zapasowej drogi SSH) |
| Dziennik | `journalctl -t danaco-diagnostic` oraz `<katalog_logow>/akcje-RRRR-MM.jsonl` (`/<serwer>/danaco-services/logs/danaco-diagnostic/production`; bez pola `katalog_logow` `<wyjscie>/logs`) |
| Rytm | próbka 10 s, `index.html` 60 s, drugi serwer 15 s, kosz 900 s, trend 60 punktów co 60 s |

### Dostęp do komputera właściciela (pomocnik `danaco-official-access`)
`ProxyCommand` z `ssh_config-danaco-official` (`danaco-diagnostic --ustawienia <plik> danaco-official-access %h %p`) uruchamiają konta bez roota, a
`settings.json` jest `root:root 0600`. Prawa pliku zostają bez zmian: usługa zapisuje przy starcie (`danaco_official_access_file.zapisz`, atomowo,
tylko przy zmianie treści) jawny plik pochodny `/danaco-nexus/danaco-services/danaco-diagnostic/config/danaco-official-access.json` (0644, katalog `ReadWritePaths` jednostki) z trzema
polami — `serwer`, `wyjscie` (z niego katalog danych `<wyjscie>/data`) i `danaco_config.korzen` (klon danaco-config z modelem dostępów
`diagnostic/access.json` i rejestrem `pc-access.tsv`); bez ścieżek sekretów i sekcji `printer`, `poczta`, `asystent`. Pomocnik wczytuje go przez
`danaco_official_access_file.wczytaj`: bierze tylko te pola (reszta pliku jest pomijana), wymaga zwykłego pliku roota albo konta usługi,
niezapisywalnego dla grupy i innych, w katalogu o tych cechach (konto bez roota nie podmieni go na własny rejestr). Błąd odczytu kończy się kodem 78
z powodem na stderr i odmową połączenia. Plik jest podzbiorem `settings.json`, więc wydania pomocnika sprzed zmiany też go czytają. Pole modelu
dostępów `asystent.polaczenie_komputera.ustawienia_pomocnika` wskazuje ten plik.

### Ustawienia (`settings.json`)
Brak pola = wartość domyślna; nieznane pole albo błąd wartości = usługa nie startuje (powód w dzienniku).

| Pole | Znaczenie |
|---|---|
| `serwer`, `serwer_akcji` | nazwa tego serwera i serwera przyjmującego hasło (serwer naprawczy; wartości startowe wskazują danaco-server; ten sam serwer na wszystkich) |
| `wyjscie` | jedyne miejsce ścieżki katalogu wyjścia (program `app/`, dane `data/`, strona, opis); w układzie danaco-services `/<serwer>/danaco-services/danaco-diagnostic` |
| `katalog_logow` | dziennik akcji naprawczych poza katalogiem wyjścia (domyślnie brak = `<wyjscie>/logs`); instalator wpisuje `/<serwer>/danaco-services/logs/danaco-diagnostic/production` i przenosi tam dotychczasowe pliki `akcje-*.jsonl`; starsza wersja programu nie zna tego pola (narzędzie wydań usuwa je przed cofnięciem) |
| `port`, `nasluch` | port (9180; 8960 należy do Nexus One) i adresy IPv4 nasłuchu |
| `adresy_strony` | adresy, pod którymi strona szuka usługi (kolejność: lokalny, nexus, server); są też dozwolonymi źródłami CORS |
| `sasiedzi` | pozostałe serwery Danaco: `serwer`, `adresy` (HTTP przez tunel danaco-vrack), `ssh` (alias zapasowy), `ssh_konto`; serwer naprawczy ma na liście wszystkie pozostałe, bez listy w kodzie programu |
| `haslo_modul` | plik `haslo.py` (tylko serwer naprawczy; `null` na pozostałych serwerach) |
| `srodowiska_kod` | kod brokera maszyn wirtualnych (`null` tam, gdzie nie ma stref) |
| `kosz`, `sesje` | katalogi kosza i sesji Claude |
| `konfiguracje_claude` | wzorce glob katalogów konfiguracji Claude Code poza domami kont (profile Code CLI aplikacji); domyślnie `<katalog serwera>/danaco-projects/*/environments/*/*/data/claude-profil[/konta/*]` (etapy Nexusa 1.0 i 2.0) oraz `<katalog serwera>/danaco-projects/*/*/*/*/dane/claude-profil[/konta/*]` |
| `konfiguracja_git` | repozytorium konfiguracji pokazywane i zmieniane ze strony: `katalog` (domyślnie `/<serwer>/danaco-config`), `autor_nazwa` (domyślnie „Danaco Admin”) i `autor_email` (domyślnie adres właściciela) — autor każdego zatwierdzenia zrobionego ze strony |
| `siec` | `publiczny`, `vrack`, `wireguard` (nazwy interfejsów), `monitoring_json` (opcjonalna ścieżka pliku stanu zewnętrznego monitoringu sieci; domyślnie brak, bo żaden program Danaco go nie tworzy; nieistniejący plik nie daje alarmu ani błędu, sekcja `monitoring_sieci` jest wtedy `null`), `nazwy_peerow` (adres → nazwa) |
| `uslugi_restart` | wzorce `fnmatch` usług własnych (np. `danaco-*.service`): pokazywane na liście także wtedy, gdy są zatrzymane |
| `uslugi_chronione`, `uslugi_bez_zatrzymania`, `uslugi_bez_uruchomienia`, `kontenery_chronione`, `zadania_chronione` | wycofane (decyzja właściciela z 11.10.2026): program nie blokuje akcji z żadnej listy, a krytyczność (ostrzeżenie w oknie) wynika z wbudowanej listy w `krytyczne.py`. Klucze w pliku ustawień są martwe (przyjmowane i ignorowane); `danaco-diagnostic-zainstaluj` usuwa je z żywych ustawień |
| `zapomniane` | `wiek_min_h`, `cpu_maks_proc`, `wzorce` (wyrażenia regularne) procesów prób |
| `progi` | pary [ostrzeżenie, krytyczny] dla alarmów (`dysk_proc`, `inody_proc`, `pamiec_dostepna_proc`, `swap_proc`, `psi_*`, `obciazenie_na_watek`, `wymiana_strony_na_s`, `sasiad_brak_s`, `wg_uzgodnienie_s`) |
| `co_ile_s` | `probka`, `strona`, `sasiedzi`, `kosz` |
| `asystent` | asystent AI (domyślnie wyłączony; tylko serwer naprawczy): `wlaczony`, `uzytkownik` (konto, na którym działa asystent; bez wartości domyślnej, `root` jest odrzucane; ścieżki domowe, klucze, `sudo` i SSH pochodzą z tego konta), `code_cli` (polecenie miejsc Code CLI, domyślnie `/usr/local/sbin/danaco-code-cli`), `miejsce` (miejsce Code CLI asystenta, domyślnie `diagnostic/asystent`; program, model, wysiłek, limit kroków, MCP, zmienne, konto i limit czasu jednostki pochodzą z niego), `tokeny` (katalog plików z tokenami kont Claude właściciela, po jednym na plik; usługa czyta tylko ich nazwy i treść wybranego), `katalog_roboczy` (`/run/danaco-diagnostic/asystent`), `program` (nakładka uruchamiana na koncie asystenta), `mowa` (`wlaczona`, `uzytkownik` konto lokalnych programów mowy bez uprawnień administratora, `google_klucz` plik klucza API Google Cloud z Nexusa, `glos_domyslny`, `ffmpeg` (polecenie programu), `ffmpeg_serwer` (nazwa sąsiada z listy `sasiedzi` z kluczem `ssh`, na którym działa `ffmpeg`; pusta = lokalnie; na serwerze bez narzędzi programy są tylko na danaco-nexus), `mowa_serwer` (nazwa sąsiada jak wyżej, na którym działa zapasowa mowa lokalna: rozpoznawanie i Piper; pusta = na tym serwerze; ścieżki poniżej dotyczą wtedy sąsiada), `python_rozpoznawania`, `model_rozpoznawania`, `piper`, `glos`, `ukryte`, `limit_czasu_s` 90) |
| `odwiedziny` | statystyki odwiedzin (domyślnie wyłączone): `wlaczone`, `katalog_danych` (domyślnie `<wyjscie>/data/odwiedziny`), `katalogi_dziennikow` (`/<serwer>/danaco-services/logs`), `konfiguracje_caddy` (`/etc/caddy/Caddyfile`), hierarchia domen: `witryny` (wzorce hostów grupy „witryny”: www.danaco-group.pl, e-kancelaria.app, danaco-lex.pl, danaco-nexus.pl, nexus.danaco-nexus.pl), `aliasy` (obiekt alias → host docelowy: przekierowania `www` i dawne domeny), `uslugi` (obiekt host → domena nadrzędna dla usług, których domeny nie widać w nazwie, np. nexus.mail.pl), `techniczne` (wzorce: autoconfig, autodiscover, mta-sts, api, mcp, diagnostyka), `zaparkowane`, `testowe` (wzorce adresów) i `etapy_testowe` (nazwy etapów dzienników) dla grupy „testowe”; host spoza tych list to usługa, `zmiany_zrodla` (lista obiektów `witryna`, `od`, `opis`: zmiany sposobu zbierania danych, np. Cloudflare przed e-kancelaria.app od 2026-10-07, pokazywane jako uwaga przy porównaniu okresów przez tę datę; wartości domyślne są w kodzie, a pliki startowe serwerów tych pól nie powtarzają, bo starsza wersja programu odrzuca nieznane pola), `przerwa_wizyty_min` (30), `retencja_dni` (90), `co_ile_s` (120), `geolokalizacja` (true), `search_console` (`klucz`, `wlasciwosci`, `uzupelnienie_dni` 486, `opoznienie_dni` 3; tylko serwer naprawczy), `adresy_wewnetrzne` (sieci i adresy ruchu własnego: domyślnie tunel 10.77.0.0/24 oraz publiczne IPv4 i IPv6 serwerów Danaco; zakresy prywatne i pętli zwrotnej są rozpoznawane zawsze), `pomijaj_adresy_logowania` (domyślnie true: adresy, z których właściciel zalogował się do diagnostyki w ostatnich 30 dniach, to ruch własny) |
| `danaco_config` | zakładka Danaco Config (rozdział „Danaco Config”): `korzen` (repozytorium `danaco-config`, domyślnie `/<serwer>/danaco-config`), `magazyn` (magazyn Code CLI, `/<serwer>/danaco-services/code-cli`), `program` (`/usr/local/sbin/danaco-code-cli`), `katalogi_kodu` (katalogi z projektami do przeszukania, domyślnie `/<serwer>/danaco-projects`), `przechwytywanie` (wątek wychwytywania uruchomień Claude, domyślnie `true`), `co_ile_skanu_kodu_s` (6 h; 600 s – 7 dni), `retencja_dni` (dziennik uruchomień, 30; 1–365), `poziom_alarmow` (`krytyczny`, `ostrzezenie` — domyślnie, `informacja`, `wylaczone`: poziom alarmów zgodności i kodu; alarmy wersji Code CLI zostają krytyczne), `znaczniki_prob` (przedrostki katalogów konfiguracji prób `danaco-code-cli`), `publikacja` (`wlaczona` — domyślnie `false`, `zdalne` `origin`, `galaz` `main`, `gh_config_dir` — katalog konfiguracji `gh` z poświadczeniami do `git push`/`git pull` przez HTTPS, `klucz_ssh` — klucz wdrożeniowy repozytorium dla zdalnego adresu ssh, czytelny dla konta usługi; `GIT_SSH_COMMAND` ma pierwszeństwo przed `core.sshCommand` z repozytorium) |

### Stan serwera
`GET /api/stan/lokalny` (serwer), `GET /api/stan` (zbiorczy: `serwery` + `kolejnosc`, `akcje_mozliwe`, `akcje_powod`, `progi`,
`adresy_strony`), ten sam stan zbiorczy jest osadzony w `index.html` w elemencie `stan-poczatkowy`. Czasy: ISO 8601 UTC z `Z`;
bajty `_b`, sekundy `_s`, procenty `_proc`; pole nieznane = `null`. Sekcja, której źródło zawiodło:
`{"dostepne": false, "powod": "…"}` (dla list — obiekt z pustą `lista`). Serwer nieosiągalny:
`{"serwer", "osiagalny": false, "powod", "ostatni_stan"}`.

| Sekcja | Zawartość |
|---|---|
| nagłówek | `serwer`, `osiagalny`, `zebrano`, `czas_zbierania_ms`, `rozruch`, `jadro`, `system`, `wersja_programu` |
| `procesor` | `watki`, `uzycie_proc`, `obciazenie` [1, 5, 15 min], `psi` (`cpu_some10/60`, `pamiec_some10/full10`, `io_some10/full10`), `najwiecej` (10 procesów) |
| `pamiec` | `razem_b`, `dostepne_b`, `uzyte_b`, `podreczna_b`, `wolne_b`, swap (`swap_razem_b`, `swap_uzyte_b`, `swap_procesow_b`), `wymiana_we_na_s`, `wymiana_wy_na_s` (strony na sekundę), `oom_od_rozruchu`, `grupy` (co zajmuje pamięć: usługa, kontener, sesja, maszyna, użytkownik; z uwagą o procesach do przejrzenia i `procesy_lista` — do 5 największych procesów grupy: `pid`, `start`, `nazwa`, `pamiec_b`, `swap_b`, `cpu_proc`), `najwieksze` (30), `najwieksze_swap` (10) |
| `dyski` | `punkt`, `urzadzenie`, `system_plikow`, `razem_b`, `wolne_b`, `uzycie_proc`, `inody_proc`; urządzenie z kilkoma punktami montowania występuje raz, pod katalogiem głównym serwera (`/danaco-nexus`); aliasy tego katalogu (`/danaco`) są pomijane |
| `uslugi` | `jednostka`, `opis`, `stan` (`dziala`, `zatrzymana`, `awaria` — na stronie „Błąd”, `uruchamia`, `zatrzymuje`), `pod_stan`, `od`, `pid`, `pamiec_b`, `restarty`, `restart_dozwolony`, `autostart`, `plik_jednostki` (`UnitFileState`), `akcje` (działania dostępne w tym stanie, nazwy akcji napraw), `blokady` (działania niemożliwe ze względu na rodzaj jednostki (statyczna, zamaskowana) → powód po polsku), `dodatkowa` (usługa spoza głównej listy: zatrzymana z ustawieniem startu, własna zatrzymana albo zamaskowana — bez alarmów i liczników problemów), `niewczytana` (usługa dodatkowa, której systemd nie trzymał w pamięci: z `list-unit-files`, nie z `list-units`), `wlasna` (usługa Danaco), `zamaskowana`, `uwaga`; ostatnie zakończenie głównego procesu z tego samego `systemctl show`: `wynik` (`Result`, np. `success`, `exit-code`), `kod_wyjscia` (gdy proces zakończył się sam), `sygnal` (gdy został przerwany), `uruchomiono`, `zakonczono`; `wyzwalacze` (`TriggeredBy`, np. `x.timer`), `typ` (`Type`), `restart_polityka` (`Restart`), `projekt`, `waznosc` (`system`/`projekt`/`narzedzie`/`pozostalosc` albo `null`), `opis_prosty` (do czego służy), `sciezka_jednostki` (`FragmentPath`) i `katalog_roboczy` (`WorkingDirectory`, gdy jest ścieżką bezwzględną); zakończone jednorazowe jednostki `systemd-run` (przejściowe, w awarii albo zatrzymane) są pomijane |
| `kontenery` | `lista[]`: `nazwa`, `obraz`, `stan`, `zdrowie`, `od`, `pamiec_b`, `kod_wyjscia`, `restarty`, `projekt`, `porty` (`adres:port→port/protokół` albo `port/protokół`), `restart_polityka`, `utworzono`, `oom` (zamknięty z braku pamięci), `blad` (komunikat Dockera, sekrety zamaskowane, do 300 znaków), `polecenie` (sekrety zamaskowane, do 300 znaków) |
| `procesy` | `liczba`, `watki`, `zombie` (z `rodzic`), `sieroty`, `zapomniane`, `wiszace`, `zatrzymane`, `porzadek` (`grupy`, `pozostalosci`: `grupy`/`procesy`/`pamiec_b`, `bezczynne`); procesy z pozostałych list mają przy sobie `porzadek` (`id`, `nazwa`, `stan`, `stan_sesji`, `sesja`), gdy należą do przeglądarki, sesji albo pozostałości |
| `maszyny` | `strefy[]`: `strefa`, `gniazda`, `wolne_gb`, `kolejka`, `katalog` (katalog strefy z konfiguracji usługi maszyn, `null`, gdy jej nie ma), `wolne_gniazda`, `akcje` (`uruchom-maszyne`, gdy jest wolne gniazdo i żadna maszyna tej strefy nie pochodzi z tej strony), `maszyny[]` (`gniazdo`, `stan`, `sesja`, `wlasciciel`, `rola`, `od`, `podejrzenie_zawieszenia`, `powod_podejrzenia`, `trwa_s`, `bezczynna_s`, `akcje`, `uruchomiona_stad`, `mozna_pobrac_wyniki`) |
| `siec` | `interfejsy`, `wireguard` (`jest`, `port`, `peery[]` z uzgodnieniem i licznikami), `sasiedzi` (droga: `wireguard`, `ssh`, `brak`), `monitoring_sieci` |
| `sesje` | `claude[]` (proces, nazwa, katalog, pamięć, procesor, wersja, podprocesy, rodzaj `sesja`/`podagent`/`nexus`, `kategoria` `wlasciciel-aplikacja`/`wlasciciel-terminal`/`podagent`/`asystent`/`aplikacja`/`inne`, `miejsce` (projekt Code CLI aplikacji), `ostatnia_aktywnosc`, `stan_sesji` `aktywna`/`bezczynna`, `bezczynna_od_s`, `cel`, `identyfikator`, `akcje` z `zakoncz-sesje-claude`), `katalogi[]` |
| `zadania` | `lista[]` timerów systemowych (bez użytkowników): `zadanie` (nazwa timera), `usluga`, `opis`, `grupa` (`danaco` — nazwa `danaco-*` albo plik jednostki w `/etc/systemd/system`/`/run/systemd`; `systemowe`), `harmonogram` (po polsku, z czasem polskim przy UTC), `okres_s`, `wlaczone` (timer aktywny), `timer_awaria`, `autostart`, `zmiana_mozliwa`, `krytyczne` (tekst skutku wyłączenia zadania krytycznego albo `null`), `uruchomienie_grozne`, `uruchom_mozliwe`, `dziala_teraz`, `ostatnie`, `nastepne`, `wynik` (`sukces`, `blad`, `trwa`, `brak` — usługa nie ma wpisu od startu serwera), `wynik_systemd`, `kod_wyjscia`, `sygnal`, `komunikat`, `uruchomiono`, `zakonczono`, `czas_trwania_s`, `zalegle`, `zalegle_od`, `kopia`, `przejsciowe`, `sciezka_timera` i `sciezka_uslugi` (`FragmentPath` timera i usługi); liczniki `z_bledem` i `zalegle`; zadania z błędem są pierwsze |
| `kosz` | `sciezka` (katalog kosza serwera, dla samouczka terminala), `rozmiar_b` (miejsce zajęte na dysku, w blokach, jak `du`), `wpisy`, `najstarszy`, `nastepne_czyszczenie`, `zmierzono`, `dysk` (punkt montowania dysku z sekcji `dyski`, na którym leży kosz, albo null) |
| `aktualizacje` | `pakiety[]` (`nazwa`, `obecna` — `null` dla nowego pakietu, `nowa`, `archiwum`, `bezpieczenstwa`, `nowy`, `wstrzymany`, `powod_wstrzymania`: `etapowe` albo `zaleznosci`), `liczby` (`wszystkie`, `bezpieczenstwa` — bez wstrzymanych — i `wstrzymane`), `obcieto`, `pierwsza_poprawka_od`, `zmierzono`, `listy_sprawdzono`, `restart` (`potrzebny`, `od`, `pakiety`), `apt` (`zajety`, `proces`), `zadanie` (`stan`: `brak`/`trwa`/`gotowe`/`blad`, `rodzaj`, `start`, `koniec`, `przyczyna`, `wiersze` — ostatnie 12 wierszy dziennika), `automatyczne` (ostatni przebieg `unattended-upgrades`: `ostatni_przebieg`, `wynik`, `pakietow`, `blad`, `ostatnia_instalacja`, `ostatnia_instalacja_pakietow`) |
| `kontrole` | `dostepne`, `katalog`, `zrodla[]` (wyniki monitorów aplikacji z `data/kontrole/*.json`): `zrodlo`, `nazwa`, `plik`, `zmierzono`, `waznosc_s`, `nieswieze`, `blad` (plik nieczytelny albo niebezpieczny), `kontrole[]` (`klucz`, `nazwa`, `stan` `ok`/`uwaga`/`blad`, `tekst`, `rada`, `od`) |
| `zdrowie_dyskow` | `macierze` (`dostepne`, `powod`, `lista[]`: `nazwa`, `urzadzenie`, `stan`, `poziom`, `czlonkowie[]` (`urzadzenie`, `numer`, `uszkodzony`, `zapasowy`), `rozmiar_b`, `oczekiwane`, `dzialajace`, `mapa`, `zdegradowana`, `uszkodzone`, `operacja`, `postep_proc`, `pozostalo_min`, `predkosc_kb_s`, `bez_nadmiarowosci`, `ocena`) i `dyski` (`dostepne`, `powod`, `odczytano`, `lista[]`: `urzadzenie`, `typ`, `model`, `firmware`, `pojemnosc_b`, `dostepny`, `powod`, `zdrowie_ok`, `zuzycie_proc`, `zapas_proc`, `bledy_nosnika`, `ostrzezenie_krytyczne`, `temperatura_c`, `godziny_pracy`, `stan` `ok`/`uwaga`/`krytyczny`/`null` (dla dysku niesprawdzonego z braku czasu albo z przekroczonym czasem odczytu: ostatnia znana ocena, o ile była i nie wygasła), `ocena_z` (czas udanego odczytu, z którego pochodzi zachowana ocena; tylko przy ocenie zachowanej), `powody[]`) |
| `danaco_config` | `dostepne`, `zebrano`, `rejestr` (`miejsc`, `blad`), `przechwytywanie` (`tryb` `zdarzenia+skan`/`skan`/`przerwane`/`wylaczone`, `krotkie_procesy_pewne` — prawda tylko w trybie `zdarzenia+skan` i tylko gdy od startu usługi nie utracono żadnego zdarzenia ani nie przepełnił się bufor, liczniki), `uruchomienia` (`razem`, `doba`, `pomijane`), `naruszenia[]` (`klucz`, `rodzaj` `inaczej`/`poza-rejestrem`/`binarka`/`kod-tresc`/`kod-wywolania`/`przechwytywanie`/`wersje`, `poziom`, `tekst`, `rada`, `od`, `liczba`) i `wersje` (`produkcja`, `staging`, `aktualizacja`); z naruszeń `alarmy.py` robi alarmy obszaru `config` (identyfikator `config:<klucz>:<poziom>`) |
| `alarmy` | `id` (stały identyfikator `obszar:klucz:poziom`, adres strony alarmu), `poziom` (`krytyczny`, `ostrzezenie`, `informacja`), `obszar`, `tekst`, `od`, `cel`, `rada` („Co zrobić”) |
| `trend` | `krok_s` (60), `punkty[]`: `t`, `cpu_proc`, `pamiec_uzyta_proc`, `swap_uzyte_b`, `obciazenie`, `psi_cpu`, `psi_pamiec`, `psi_io` |

Proces: `pid`, `start` (takty od rozruchu — razem z `pid` identyfikuje proces), `uzytkownik`, `nazwa`, `polecenie` (sekrety
zamaskowane, najwyżej 200 znaków), `polecenie_pelne` (to samo, najwyżej 1000 znaków — dla strony szczegółów), `stan`, `od`,
`wiek_s`, `cpu_proc`, `cpu_10min_proc` (średnia z 10 minut), `pamiec_b` (PSS), `swap_b`, `watki`, `grupa`, `katalog_roboczy`
(najwyżej 4096 znaków, `PATH_MAX`), `ppid` i `rodzic_nazwa` (program nadrzędny), `potomne` (liczba procesów potomnych), `powod`, `skutek`,
`rola` (`glowny-uslugi`, `czesc-uslugi`, `glowny-kontenera`, `w-kontenerze`, `glowny-maszyny`, `w-maszynie`, `sesja-claude`,
`zbedny`, `zwykly`), `akcje` (`["zakoncz-proces"]` albo puste dla wątku jądra i zombie), `krytyczny` (czy to obiekt krytyczny dla serwera), `krytyczny_rodzaj`
(`pierwszy-proces`, `diagnostyka`, `ssh`, `usluga-krytyczna`, `sesja-aktywna` albo `null`), `niemozliwe` (techniczny powód braku akcji) i `niemozliwe_rodzaj`
(`watek-jadra`, `zombie` albo `null`), `ryzyko`. Sesja Claude w `sesje.claude[]` ma też `niemozliwe_rodzaj`, `krytyczny_rodzaj` i `w_uzyciu`. Nowe pola są uzupełnieniem kontraktu w wersji 1: strona radzi sobie z
ich brakiem (stara usługa), a dzienników usług i kontenerów stan celowo nie zawiera — mogą mieć sekrety, więc strona podaje
tylko polecenie do terminala. Pamięć usługi, kontenera i
grupy to suma PSS jej procesów; obejmuje też pliki zmapowane w pamięci, więc baza mapująca pliki (np. `qdrant`) pokazuje więcej
niż `docker stats`, które pomija pamięć podręczną plików.

Klasyfikacja: **sieroty** — reguły skryptu `danaco-sieroty-ubij` (katalog roboczy usunięty albo w koszu; właściciel
`CLAUDE_PID` już nie działa; bez `.service`, bez `DANACO_KEEP=1`); **zombie** — stan `Z` (akcja na rodzicu);
**wiszące** — stan `D` w dwóch kolejnych próbkach; **zapomniane** — sesje logowania, wiek ≥ `wiek_min_h`, procesor ≤
`cpu_maks_proc` przez 10 minut (liczone po 9 minutach działania usługi), polecenie pasuje do wzorców, nie sesja Claude i nie
jej serwer MCP; **zatrzymane** — stan `T`.

Alarmy (progi w `progi`, pary [ostrzeżenie, krytyczny]): **usługa** w awarii (zadanie okresowe uruchamiane przez timer
dostaje opis ostatniego przebiegu, nie „nie działa”), restartująca się w kółko albo włączona, a stojąca; **kontener**
restartujący się, chory albo zakończony kodem błędu; **proces** zombie starszy niż godzina, osierocony, wiszący,
zapomniany, zatrzymany; **maszyna** podejrzana o zawieszenie; **sieć**: publiczny interfejs (krytyczny), vRack OVH i tunel danaco-vrack
(ostrzeżenie), brak połączeń przez tunel danaco-vrack z drugim serwerem (`wg_uzgodnienie_s`) — komputer właściciela tylko jako informacja,
bo łączy się, gdy jest włączony; **drugi serwer** dopiero po `sasiad_brak_s` sekundach bez kontaktu (pojedyncze nieudane
odpytanie nie jest alarmem); **zadanie zaplanowane** (obszar `zadanie`, identyfikator `zadanie:<timer>:blad|zaleglosc|timer:<poziom>`): przebieg zakończony błędem to ostrzeżenie, a dla nazwy zawierającej „kopia” albo „backup” (bez względu na wielkość liter; poza `dpkg-db-backup`, kopią bazy pakietów systemu) — alarm krytyczny; włączony timer, którego zadanie nie uruchomiło się dłużej niż 2 okresy harmonogramu (plus zapas na losowe opóźnienie, co najmniej 2 min), to ostrzeżenie; timer w stanie `failed` to ostrzeżenie; wyłączone zadanie nie daje alarmów, a alarmy znikają same po udanym przebiegu; awaria usługi uruchamianej przez timer nie daje już osobnego alarmu usługi (byłby powtórzeniem); **powiadomienie** z dziennika `danaco-powiadom` z ostatnich 24 h; **kontrola** aplikacji (identyfikator `kontrola:<źródło>:<klucz>:<poziom>`): kontrola monitora w stanie `blad` — alarm krytyczny, `uwaga` — ostrzeżenie, wynik starszy niż jego `waznosc_s` (`<źródło>:brak-wyniku`) albo nieczytelny (`<źródło>:plik`) — alarm krytyczny; **aktualizacje** (tylko ostrzeżenie): poprawki bezpieczeństwa czekające
ponad 3 dni albo restart po aktualizacji czekający ponad 7 dni.

### API HTTP
Odpowiedzi `application/json; charset=utf-8` (poza `GET /`), nagłówki `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`,
`Referrer-Policy: no-referrer`. Błąd: `{"ok": false, "kod", "komunikat"}` bez śladu stosu.

| Metoda i ścieżka | Odpowiedź |
|---|---|
| `GET /api/zdrowie` | `ok`, `serwer`, `wersja_programu`, `wersja_kontraktu`, `akcje_mozliwe`, `akcje_powod` |
| `GET /api/stan`, `GET /api/stan/lokalny` | stan zbiorczy / stan serwera (503 `stan-niegotowy` przed pierwszą próbką) |
| `GET /api/strony/szczegoly?cel=<identyfikator>` | szereg czasów odpowiedzi i przerwy celu z 30 dni: `szczegoly` = serwer sprawdzający → lista dróg (`droga`, `szereg`, `przerwy`); drugi serwer jest dopytywany tylko na to żądanie (przez sieć prywatną); wymaga sesji jak `/api/stan`; strona pobiera to przy wejściu w `#/strony/<identyfikator>` i odświeża co 60 s |
| `GET /api/strony/szczegoly/lokalne?cel=` | to samo tylko dla tego serwera, wyłącznie dla drugiego serwera (jak `/api/stan/lokalny`) |
| `GET /api/akcje/dziennik?akcja=&serwer=&wynik=&limit=` | historia napraw (`historia_napraw.py`): tylko wykonania akcji i odrzucone hasła, od najnowszego, z 50 000 najnowszych wpisów dziennika akcji; filtry nieobowiązkowe: `akcja` (nazwa akcji), `serwer` (wpisy bez serwera, np. poczta, pasują do każdego), `wynik` = `ok`, `nieudane` (odmowa albo błąd), `czesciowo`, `limit` 1–1000 (domyślnie 300); niepoprawny filtr — 400 `dane-niepoprawne`. Kolejne wpisy `kosz-usun` i `kosz-przywroc` tego samego serwera i źródła z przerwami do 120 s są jednym wpisem (`cel`: `liczba`, `udane`, `nieudane`, `elementy[]` do 50: `zrodlo`, `do`, `wynik`, `komunikat`; `seria`: `wpisow`, `od`), także dawne wpisy zapisane po jednym elemencie. Odpowiedź: `wpisy[]` (`czas`, `akcja`, `serwer`, `cel`, `zrodlo`, `wynik`, `zdarzenie`, `komunikat`), `wiecej`, `akcje` (liczba wpisów każdej akcji przy filtrze serwera), `serwery`, `niepelna`; strona pobiera ją na pulpicie (`limit=5`) i w obszarze Naprawy (co 60 s i po zmianie filtra). `wszystkie=1` (dla agentów, dawny widok): surowe wpisy dziennika akcji od najnowszego, także logowania, przygotowania i inne zdarzenia, bez łączenia serii, `limit` domyślnie 30 (do 1000); z filtrami `akcja`, `serwer`, `wynik` — 400 |
| `POST /api/procesy/porzadek` | `{"serwer"}` (wymaga sesji, nie przedłuża jej) → `grupy[]` (`id`, `rodzaj`, `nazwa`, `opis`, `projekt`, `waznosc`, `stan` `pozostalosc`/`pracuje`/`bezczynna`/`obserwowana`, `stan_sesji`, `sesja`, `procesy`, `pamiec_b`, `cpu_proc`, `bezczynna_od_s`, `pozostalosc`, `powod`, `mozna_zakonczyc`, `blokada`, `czlonkowie`), `sesje[]`, `podsumowanie`, `progi`, `projekty[]`; dane z ostatniej próbki usługi |
| `GET /api/asystent/stan` | (sesja, nie przedłuża jej) `dostepny`, `powod`, `aktywny`, `model`, `konta[]` (`nazwa`, `odpoczywa_do`, `limit`: `rodzaj`, `uzycie_proc`, `reset`), `mowa` (`rozpoznawanie`, `synteza`, `google`), `limity`, `ustawienia` (ustawienia właściciela jak w `GET /api/asystent/ustawienia`) |
| `GET /api/asystent/diagnoza` | (sesja, nie przedłuża jej) `stan` (`ok`, `uwaga`, `blad`), `kontrole[]` (`klucz`: `wlaczony`, `miejsce`, `katalog`, `konta`, `rozpoznawanie`, `synteza`; `nazwa`, `stan`, `opis`, `rada`), `sprawdzono`; kontrola `katalog` uruchamia próbną jednostkę `/bin/true` na koncie asystenta z jego katalogiem roboczym (bez modelu) |
| `POST /api/asystent/zapytanie` | (sesja) `{"pytanie", "rozmowa"?, "glos"?, "zalaczniki"?, "ekran": {"trasa", "tytul", "tekst", "zaznaczenie", "okno"}}`, najwyżej 60 000 B; odpowiedź `text/event-stream`: zdarzenia `start`, `konto`, `limit`, `narzedzie` (`opis`, w rozmowie głosowej krótkie `mowa`), `tekst`, `nowa-sesja`, `puls` i na końcu `koniec` (`tekst`, `propozycje[]`: `serwer`, `akcja`, `cel`, `powod`) albo `blad` (`kod`, `komunikat`); 409 `asystent-zajety`, 503 `asystent-niedostepny` |
| `GET /api/asystent/rozmowa?id=<16 znaków hex>` | (sesja, nie przedłuża jej) historia rozmowy do odtworzenia panelu: `rozmowa` (identyfikator albo `null`, gdy rozmowa jest nieznana, zapomniana lub starsza niż okres przechowywania z ustawień), `wiadomosci[]` (`rola` `uzytkownik`: `tekst`, `zalaczniki`; `rola` `asystent`: `tekst`, `wtracenia`, `kroki`, `propozycje`, `blad`, `kod`); 400 `zle-zadanie` przy złym identyfikatorze |
| `POST /api/asystent/zatrzymaj` | (sesja) przerywa trwającą odpowiedź → `zatrzymano` |
| `POST /api/asystent/rozpoznaj` | (sesja) treść = nagranie (`audio/webm`, `audio/mp4`, `audio/ogg`, `audio/wav`), najwyżej 7 000 000 B (Caddy: 8 MB) → `tekst`, `engine` (`google` albo `lokalnie`); 409 `mowa-zajeta`, 502 `mowa-blad` |
| `POST /api/asystent/plik?nazwa=…&rozmowa=…` | (sesja) treść = bajty pliku (obraz do 5 MB albo tekst UTF-8 do 1 MB; typ po rozszerzeniu i zawartości) → `nazwa` zapisanego pliku, `rodzaj`, `rozmiar`, `rozmowa`; 415 `zalacznik-niedozwolony`, 413 `zalacznik-za-duzy`, 429 `zalacznik-limit` |
| `GET /api/asystent/glosy` | (sesja, nie przedłuża jej) `dostepna`, `glosy[]` (`id`, `nazwa`: Google `google:pl-PL-Chirp3-HD-…`, zapasowo `lokalny:…`), `glos_domyslny` |
| `POST /api/asystent/mowa` | (sesja) `{"tekst", "glos"?, "tempo"?}` (tempo 0,5–2,0; bez tempa obowiązuje tempo z ustawień właściciela) → dźwięk (`audio/mpeg` z Google albo `audio/wav` z Piper, tempo przez `--length_scale`); 502 `mowa-blad` |
| `GET /api/asystent/ustawienia` | (sesja, nie przedłuża jej) `ustawienia` (`pamietaj_rozmowy`, `retencja_dni`, `maks_rozmow`, `pamiec_modelu_dni`, `glos`, `tempo`, `czytaj_odpowiedzi`, `wypelniacz`, `koniec_po_ciszy_min`, `pasek_na_wierzchu_automatycznie`), `domyslne`, `zakresy`, `model` (`miejsce`, `model`, `wysilek`, `limit_czasu_s`, `maks_krokow`, `konto`, `pamiec_dni` (`cleanupPeriodDays`) z miejsca Code CLI; gdy miejsce jest niedostępne: `miejsce`, `konto` i `blad` z przyczyną; tylko do odczytu) |
| `POST /api/asystent/ustawienia` | (sesja z aktywnością, źródło strony) `{"ustawienia": {pole: wartość, …}}` — całość albo część; każde pole sprawdzane co do typu i zakresu → `ustawienia`, `zmienione[]`; 400 `zle-zadanie` z opisem pola; zmiana w dzienniku akcji (`asystent-ustawienia`) |
| `GET /api/asystent/rozmowy` | (sesja, nie przedłuża jej) `rozmowy[]` od najnowszej: `id`, `zmieniona` (sekundy epoki), `pierwsze_pytanie` (do 140 znaków), `wiadomosci`, `aktywna` |
| `POST /api/asystent/rozmowy/usun` | (sesja z aktywnością, źródło strony) `{"id"}` albo `{"wszystkie": true}` — historia, sesja Code CLI (do kosza serwera, R-10) i załączniki → `usuniete`; 404 `rozmowa-nieznana`, 409 `rozmowa-trwa` (asystent właśnie odpowiada); wpis w dzienniku akcji (`asystent-rozmowa-usun`, `asystent-rozmowy-usun`) |
| `GET /api/asystent/instrukcja` | (sesja, nie przedłuża jej) `tekst`, `wersja` (skrót treści), `domyslna`, `zmieniona`, `wersje[]` (`id`, `zapisana`, `znakow`, `domyslna`), `limit_znakow`, `znacznik`, `pola` |
| `GET /api/asystent/instrukcja/wersja?id=<id albo domyslna>` | (sesja, nie przedłuża jej) `tekst` poprzedniej wersji; 404 `wersja-nieznana`, 400 `zle-zadanie` |
| `POST /api/asystent/instrukcja` | (sesja z aktywnością, źródło strony) `{"tekst", "wersja"}` — zapis tylko, gdy `wersja` to skrót obecnej treści; walidacja: niepusta, do 24 000 znaków, bez znaków sterujących, dokładnie jeden znacznik `__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__` z treścią przed nim i pola `{konto}`, `{serwery}`, `{plik_stanu}`, `{lista_napraw}` → odczyt jak w GET; 422 `instrukcja-niepoprawna` (`bledy[]`), 409 `instrukcja-zmieniona`; w dzienniku akcji tylko skróty i rozmiar |
| `POST /api/asystent/instrukcja/przywroc` | (sesja z aktywnością, źródło strony) `{"id", "wersja"}` — przywrócenie poprzedniej wersji albo domyślnej (`domyslna`) tą samą drogą co zapis |
| `POST /api/terminal/otworz` | (sesja, przedłuża ją) `{"serwer", "kolumny", "wiersze", "katalog"?}` → `id`, `serwer`, `katalog` (ścieżka rzeczywista katalogu startowego albo `null`), `bezczynnosc_s`, `ponowne_polaczenie_s`, `maks_czas_s`; 404 `serwer-nieznany`, 409 `serwer-wylaczony`, 429 `terminal-limit`, 503 `terminal-niedostepny`; z `katalog`: 400 `sciezka-niepoprawna`, 404 `nie-ma`, 409 `nie-katalog`, 403 `kosz-tylko-odczyt` albo `brak-dostepu`, 502 `program-przestarzaly`; tylko na serwerze naprawczym |
| `POST /api/terminal/wyjscie` | (sesja, nie przedłuża jej) `{"id", "od"}` → `text/event-stream`: `start` (`od`, `luka`, `wejscie`), `dane` (`o`, `b` w base64, `luka`), `koniec` (`powod`, `kod`, `komunikat`), `zastapiony`; komentarz `: zycie` co 15 s; 404 `terminal-nieznany` |
| `POST /api/terminal/wejscie` | (sesja, przedłuża ją) `{"id", "o", "d"}` (`o` — liczba bajtów wejścia wysłanych wcześniej, `d` — base64, do 32 KiB) → `przyjete`; 410 `terminal-zamkniety`, 409 `terminal-zajety` |
| `POST /api/terminal/rozmiar` | (sesja, przedłuża ją) `{"id", "kolumny", "wiersze"}` (20–500 × 5–200) |
| `POST /api/terminal/zamknij` | (sesja, przedłuża ją) `{"id"}` |
| `GET /terminal.js`, `GET /terminal-licencje.txt` | jawny pakiet terminala i licencje (`ETag`, `no-cache`) |
| `POST /api/zadania/szczegoly` | `{"serwer", "zadanie"}` (wymaga sesji, nie przedłuża jej) → `przebiegi[]` (do 10, od najnowszego: `id`, `poczatek`, `koniec`, `czas_trwania_s`, `wynik` `sukces`/`blad`/`trwa`/`nieznany`, `opis`), `dziennik[]` (do 80 wierszy ostatniego przebiegu z maskowaniem sekretów: `czas`, `tekst`, `poziom`, `zrodlo`), `dziennik_przebieg`; na drugim serwerze przez SSH: `sudo danaco-diagnostic zadania-szczegoly '{"zadanie": …}'` |
| `POST /api/zarzadzanie/odczyt` | `{"serwer", "odczyt", "parametry"}` (wymaga sesji, nie przedłuża jej) → dane obszaru zarządzania (`odczyt`: `konta`, `zapora`, `dziennik`, `kontener-dziennik`, `witryny`, `montowania`, `pomiar-start`, `pomiar-wynik`, `sesje-claude`, `sesja-opis`, `sesja-przebieg`, `caddy-sprawdzenie`, `strona-sprawdzenie` z `{"id"}`, `kopie-sesje`, `kopie-sesja-dziennik`, `aktualizacje-historia`, `procesy-lista` z `{"szukaj", "jadro", "limit"}`, `kontenery-montowania`, `alarmy-historia`, `config-raport` — raport miejsc Code CLI jednego serwera, `parametry` pomijane); na drugim serwerze przez SSH: `sudo -n danaco-diagnostic zarzadzanie-odczyt -` ze zleceniem `{"odczyt": …, "parametry": …}` na standardowym wejściu (parametry, np. szukany tekst, nie trafiają do argumentów ani dziennika sudo); `pomiar-start` trafia do dziennika akcji |
| `GET /api/danaco-config/raport` | (sesja, nie przedłuża jej) raport miejsc obu serwerów: `miejsca[]`, `podsumowanie`, `wersje` (po serwerze), `kod`, `przechwytywanie`, `wyjatki`, `naruszenia[]`, `niedostepne` (serwer, który nie odpowiedział, z powodem), `konta_claude`; opis w rozdziale „Danaco Config” |
| `GET /api/danaco-config/katalog` | (sesja) katalog opcji i opis pól miejsca: `opcje` (listy wyboru), `pola[]` (typ, granice, `edytowalne` z `powod`), `sekcje[]`, `limity` |
| `GET /api/danaco-config/miejsce?id=<projekt/miejsce>` | (sesja) pola, pełna treść sekcji, `wersja` (znacznik do kontroli równoczesnej zmiany), konfiguracja złożona na tym serwerze, `nieaktualne`, `historia` (10 zmian) |
| `GET /api/danaco-config/historia?miejsce=&limit=&po=` | (sesja) zmiany plików miejsc z gita: autor (`wlasciciel`, `agent`, `poza-panelem`), miejsca, pliki, `cofniete`, `mozna_cofnac`; `dalej` do stronicowania |
| `GET /api/danaco-config/zmiana?commit=<skrót>` | (sesja) jedna zmiana z różnicami plików (unified diff, do 64 KB) |
| `GET /api/danaco-config/wersje` | (sesja) dane aktualizacji Code CLI po serwerach (ze stanu automatu) |
| `POST /api/danaco-config/podglad` | (sesja z aktywnością, źródło strony, treść do 60 000 B) `{"miejsce", "pola"?, "poziomy"?, "tresc"?, "autor"?, "baza"?}` (pola `code-cli:<id>` to pozycje Code CLI, `poziomy` wskazuje plik podstawowy albo `polityka.json`) — sprawdza zmiany, składa konfigurację kandydata programem `danaco-code-cli` w nakładce (nic nie zapisuje w repozytorium) → `propozycja` (identyfikator ważny 30 min), `roznice_pol`, `roznice_tresci`, `ryzyko`, `zlozone` (pliki, które powstaną), `roznice_zlozone`; zapis robi akcja `zapisz-konfiguracje-miejsca` |
| `GET /` | ten sam `index.html` co w katalogu wyjścia (kroje i obrazy z `app/szablon/zasoby/` są w nim jako `data:`; polityka treści dopuszcza `img-src 'self' data:`, `font-src data:`, `manifest-src 'self'` i `worker-src 'self'`) |
| `GET /manifest.webmanifest`, `GET /service-worker.js`, `GET /ikony/<plik>.png` | jawne pliki aplikacji instalowanej z `app/szablon/aplikacja/` (bez sesji, `no-store`); `service-worker.js` ma w pierwszym wierszu wersję programu, więc każde wydanie instaluje go na nowo |
| `GET /api/profil/powiadomienia` | (sesja) `dostepne`, `klucz_publiczny` (VAPID), `urzadzenia[]` (`id`, `nazwa`, `dodano`, `ostatnio`) |
| `POST /api/profil/powiadomienia/subskrypcja` | (sesja) `{"subskrypcja": {endpoint, keys: {p256dh, auth}}, "nazwa"}` → `id`; adres musi należeć do usługi push Google, Mozilli, Apple albo Microsoft, urządzeń najwyżej 10 |
| `POST /api/profil/powiadomienia/usun`, `POST /api/profil/powiadomienia/proba` | (sesja) usunięcie urządzenia `{"id"}`; próbne powiadomienie na wszystkie urządzenia → `wyslano`, `usunieto`, `bledy` |
| `POST /api/akcje/przygotuj` | `{"serwer", "akcja", "cel"}` → `token`, `opis`, `skutek`, `ostrzezenia`, `ryzyko`, `ryzyko_opis`, `odwracalne` (`tak`/`nie`/`czesciowo`), `cofniecie`, `szczegoly`, `krytyczne` (tekst skutku, gdy czynność dotyczy obiektu krytycznego dla serwera; ten sam tekst jest pierwszym ostrzeżeniem), `wygasa_s` (pola `potwierdzenie_dodatkowe` nie ma: od 11.10.2026 żadna czynność nie wymaga wpisania słowa) |
| `POST /api/akcje/wykonaj` | `{"token", "haslo"}` (zalogowana strona nie podaje hasła; dawne pole `potwierdzenie` jest ignorowane) → `ok`, `komunikat`, `szczegoly` |
| `POST /api/wewnetrzne/akcja` | tylko drugi serwer, treść podpisana HMAC; serwer naprawczy odmawia |
| `OPTIONS *` | preflight CORS |

CORS: dozwolone `Origin`: `null` (plik z dysku) i adresy z `adresy_strony` (dla 127.0.0.1 także `localhost`). `POST` wymaga
`Content-Type: application/json`, treści do 16 KiB i dozwolonego `Origin` (bez `Origin` tylko z 127.0.0.1). Na `GET /` nagłówek
`Content-Security-Policy: frame-ancestors 'none'`; resztę polityki niesie strona w `<meta>`.

### Akcje (zamknięta lista)
| Akcja | Cel | Reguły | Wykonanie |
|---|---|---|---|
| `zakoncz-proces` | `{"pid", "start"}` | proces istnieje, `start` się zgadza; nie jest wątkiem jądra ani zombie (akcja na rodzicu); żadna lista chronionych nie odmawia, a proces krytyczny (PID 1, usługa diagnostyki, nasłuch SSH, główny proces usługi krytycznej, aktywna sesja Claude Code; definicja aktywności wyżej, w „Naprawy”) dostaje w odpowiedzi przygotowania pole `krytyczne` i pierwsze ostrzeżenie „Obiekt krytyczny dla serwera…”, bez drugiego potwierdzenia | `SIGTERM`, po 10 s `SIGKILL`, przez `pidfd` (numer i czas startu muszą się zgadzać, więc sygnał nie trafi w inny program); proces usługi diagnostyki dostaje sygnał po 2 s, żeby odpowiedź zdążyła wrócić |
| `restart-uslugi` | `{"jednostka"}` | `*.service`, załadowana, nie szablon bez instancji; usługa krytyczna: ostrzeżenie z opisem skutku i wysokie ryzyko, bez wpisywania słów; przed Caddy sprawdzenie pliku ustawień (`caddy validate`) jako ostrzeżenie | `systemctl restart --no-block`, do 30 s czekania na nowe wywołanie i stan `active`; usługa diagnostyki i Caddy przez `systemd-run` za 2 s (restart zerwałby odpowiedź strony) |
| `zatrzymaj-usluge` | `{"jednostka"}` | `*.service`, załadowana, działająca; usługa krytyczna: ostrzeżenie z opisem skutku, bez odmowy | `systemctl stop`; okno pokazuje usługi zatrzymywane razem z nią (`RequiredBy`, `BoundBy`, `ConsistsOf`), usługi z niej korzystające (`list-dependencies --reverse`) i witryny Caddy kierujące ruch na jej port (z `ss` i `/etc/caddy`) |
| `uruchom-usluge` | `{"jednostka"}` | `*.service`, załadowana (także zamaskowana → odmowa z powodem), zatrzymana albo w awarii; usługi groźne przy uruchomieniu (np. powłoka roota, tryby ratunkowe, wyłączenie lub restart serwera) mają ostrzeżenie w oknie, bez odmowy | `systemctl start --no-block`, do 30 s czekania na `active` (usługa jednorazowa: `inactive` z wynikiem `success`); przy błędzie 12 ostatnich wierszy dziennika (`journalctl`, zamaskowane hasła) |
| `wlacz-usluge-przy-starcie` | `{"jednostka"}` | plik jednostki w stanie `disabled`; `static`, `indirect`, `generated`, `transient`, `alias`, `linked`, zamaskowane → odmowa z powodem technicznym | `systemctl enable` (nie uruchamia usługi); sprawdzenie stanu pliku po zmianie |
| `wylacz-usluge-przy-starcie` | `{"jednostka"}` | plik jednostki w stanie `enabled` albo `enabled-runtime`; usługa krytyczna: ostrzeżenie z opisem skutku | `systemctl disable` (`--runtime` dla `enabled-runtime`; nie zatrzymuje usługi); sprawdzenie stanu pliku po zmianie |
| `zakoncz-pozostalosci` | `{"grupa"}` albo `{"wszystkie": true}` | jak w „Opis usług i porządek procesów”: tylko grupy-pozostałości i procesy, które wolno zakończyć; jedna naraz | `SIGTERM` wszystkim naraz, po 10 s `SIGKILL`, przez `pidfd`, tylko część wspólna z podglądem |
| `porzadek-procesow` | `{}` | tylko odczyt, bez tokenu; polecenie podpisane do drugiego serwera | grupy procesów z powiązaniem z sesjami (jak `POST /api/procesy/porzadek`) |
| `zwolnij-pamiec-podreczna` | `{}` | jedna naraz | `sync`, `3` do `/proc/sys/vm/drop_caches`; wynik: pamięć przed i po |
| `zatrzymaj-maszyne` | `{"strefa", "gniazdo"}` | tylko serwer z maszynami; strefa i gniazdo istnieją; gniazdo ma sesję (broker kończy tylko sesje — maszynę działającą bez sesji wyłącza restart usługi `danaco-srodowiska`) | broker stref: koniec sesji z wymuszeniem; odpowiedź bez zakończonej sesji jest błędem |
| `uruchom-zadanie-teraz` | `{"jednostka"}` (nazwa `*.timer`) | timer istnieje, ma załadowaną usługę, usługa nie trwa teraz, zadanie nie uruchamia ponownie ani nie wyłącza serwera (`danaco-diagnostic-restart*`, `*reboot*`, `*poweroff*`, `*shutdown*`) | `systemctl start --no-block <usługa>` (albo `restart` dla `active (exited)`), do 6 s czekania na wynik; błąd krótkiego zadania wraca jako odmowa z przyczyną |
| `wlacz-zadanie`, `wylacz-zadanie` | `{"jednostka"}` | timer ma plik jednostki w stanie `enabled`/`disabled` (nie tymczasowy, nie wbudowany); wyłączenie zadania krytycznego: ostrzeżenie z opisem skutku, bez odmowy; nie wykonuje, gdy stan już jest taki | `systemd-run … systemctl enable|disable --now <timer>` poza sandboxem usługi (zapis w `/etc/systemd`), potem sprawdzenie stanu |
| `utworz-konto` | `{"konto", "powloka"}` | nazwa wolna (konto, grupa i katalog domowy), bez prefiksów `danaco-` i `nexus-`, powłoka z `/etc/shells` | `useradd --create-home --home-dir <katalog domów>/<konto> --user-group --shell` poza sandboxem, sprawdzenie w `/etc/passwd`; odmowa, gdy w katalogu domów (`HOME` z `/etc/default/useradd`, domyślnie `/home`) jest już wpis o tej nazwie |
| `zablokuj-konto`, `odblokuj-konto` | `{"konto"}` | konto istnieje; konto krytyczne (root, danaco-official, każde konto z UID 0, konta usług, konto łączące serwery) ma w oknie ostrzeżenie z opisem skutku, bez odmowy; stan jeszcze się nie zgadza | `chage --expiredate 0` albo `-1` poza sandboxem, sprawdzenie daty wygaśnięcia w `/etc/shadow` |
| `dodaj-konto-do-grupy`, `usun-konto-z-grupy` | `{"konto", "grupa"}` | konto istnieje (krytyczne: ostrzeżenie w oknie), grupa istnieje (grupy z wpisem w sudoers, np. `sudo`, `admin`, `wheel`, i konto krytyczne: ostrzeżenie o skutku, bez odmowy); dodanie: konto nie jest jeszcze członkiem i to nie jego grupa główna; usunięcie: konto jest członkiem dodatkowym; pozostałe grupy wrażliwe: wysokie ryzyko | `gpasswd --add` albo `--delete` poza sandboxem, sprawdzenie w `/etc/group` |
| `dodaj-regule-zapory` | `{"port", "protokol", "zrodlo", "interfejs", "komentarz"}` | zapora włączona; port 1–65535 albo zakres (z protokołem); źródło puste albo adres IP lub sieć; komentarz do 80 znaków bez apostrofu i znaków sterujących; interfejs nie zaczyna się od myślnika; źródło `0.0.0.0/0` albo `::/0` to „cały internet” (ryzyko wysokie) | `ufw allow in [on interfejs] from źródło to any port port [proto protokół] [comment …]` poza sandboxem; „taka reguła już istnieje” to odmowa |
| `usun-regule-zapory` | `{"numery", "regula"}` | numery i opis reguły zgadzają się z bieżącą listą (zmiana listy: „stan się zmienił”); reguła krytyczna (zakres albo lista portów z portem SSH z `sshd -T` lub diagnostyki, reguła bez portu, reguła na łączu `wg*`, łączu sieci prywatnej i WireGuard z ustawień) ma w oknie ostrzeżenie o skutku, bez odmowy | `ufw --force delete` dla każdego numeru od najwyższego, sprawdzenie, że reguły nie ma na liście |
| `usun-kontener` | `{"kontener"}` | jak niżej; kontener zatrzymany (`exited`, `created`, `dead`), także krytyczny (ostrzeżenie z opisem skutku) | Docker przez gniazdo: `DELETE /containers/<nazwa>?v=0&force=0&link=0` (bez wolumenów i bez wymuszenia), potem sprawdzenie, że `GET /containers/<nazwa>/json` daje 404 |
| `uruchom-maszyne` | `{"strefa"}` | tylko serwer z maszynami; strefa istnieje, ma wolne gniazdo i nie działa w niej maszyna uruchomiona z tej strony; jeden start naraz na strefę | broker stref: `start` (tryb `praca`, czekanie na gniazdo do 2 s) w wątku w tle; odpowiedź od razu, wynik w dzienniku akcji (`wykonanie` z błędem albo `maszyna-gotowa`) |
| `uruchom-kontener`, `zatrzymaj-kontener`, `restartuj-kontener` | `{"kontener"}` | nazwa `[A-Za-z0-9][A-Za-z0-9_.-]{0,127}`; kontener istnieje; uruchomienie: nie działa; zatrzymanie i restart: działa; kontener krytyczny (bazy danych, poczta, serwer HTTPS) ma ostrzeżenie z opisem skutku, wysokie ryzyko i restart bez wpisywania nazwy; ryzyko wysokie także, gdy działają inne kontenery tego samego projektu Compose; kontener z etykietą Compose dostaje ostrzeżenie o projekcie | Docker przez gniazdo: `POST /containers/<nazwa>/start`, `stop?t=10`, `restart?t=10`, do 20 s czekania na stan (przy restarcie na nowy czas startu) |
| `przeladuj-caddy` | `{}` | usługa `danaco-caddy.service` albo `caddy.service` działa i ma plik ustawień w poleceniu; `caddy validate --config` na koncie usługi Caddy (nie roota) kończy się powodzeniem, przed opisem i jeszcze raz przed wykonaniem | `systemctl reload`, sprawdzenie, że usługa nadal jest aktywna |
| `restart-serwera` | `{}` | brak zaplanowanego restartu; nie trwa instalacja aktualizacji ani inny program nie trzyma blokady apt | `systemd-run --unit=danaco-diagnostic-restart --on-active=15 systemctl reboot` |
| `sprawdz-aktualizacje` | `{}` | nie trwa instalacja, apt nie jest zajęty | zadanie `danaco-diagnostic-aktualizacja`: `apt-get -q update` |
| `aktualizuj-bezpieczenstwa` | `{}` | jak wyżej; są poprawki bezpieczeństwa do zainstalowania | to samo zadanie: `unattended-upgrade -v` |
| `aktualizuj-wszystkie` | `{}` | jak wyżej; są aktualizacje do zainstalowania | to samo zadanie: `apt-get -y -q --with-new-pkgs -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade` |
| `zapisz-konfiguracje-miejsca` | `{"miejsce", "propozycja"}` | tylko serwer naprawczy; propozycja z podglądu (30 min, jednorazowa), znacznik wersji miejsca bez zmian od podglądu, repozytorium na gałęzi `publikacja.galaz`, bez trwającej operacji git i bez ręcznych zmian w katalogu miejsca, jeden zapis naraz (blokada) | ponowne złożenie kandydata, zapis `profile.json` i `tresc/*.md`, zatwierdzenie z autorem w stopce, `danaco-code-cli zloz` z próbą Code CLI; nieudana próba cofa zmianę zatwierdzeniem odwracającym, poprzednia konfiguracja złożona zostaje; potem `git push`, gdy `publikacja.wlaczona` |
| `cofnij-zmiane-konfiguracji` | `{"commit"}` | tylko serwer naprawczy; zwykłe zatwierdzenie zmieniające wyłącznie pliki jednego miejsca (`profile.json` i `tresc/*.md` w układzie dawnym, dziewięć plików JSON w nowym), jeszcze niecofnięte i nie będące cofnięciem | odwrócenie zmiany na bieżących plikach (konflikt z późniejszymi zmianami: odmowa), nowe zatwierdzenie ze stopką `Cofnieto`, złożenie z próbą jak przy zapisie; plik, który cofana zmiana utworzyła (np. pierwszy zapis `polityka.json`), jest usuwany w tym samym zatwierdzeniu (nowy układ, każdy plik poza `profile.json`; jego treść zostaje w cofanym zatwierdzeniu), a okno potwierdzenia o tym uprzedza |
| `opublikuj-konfiguracje` | `{}` | tylko serwer naprawczy; `publikacja.wlaczona` | `git push <zdalne> HEAD:<galaz>` (bez wymuszania) |
| `wdroz-konfiguracje-miejsca` | `{"miejsce"}` | dowolny serwer (drugi dostaje zmianę po publikacji); repozytorium na właściwej gałęzi, bez trwającej operacji git | `git pull --ff-only`, potem `danaco-code-cli zloz` z próbą; przy niepowodzeniu poprzednia konfiguracja złożona zostaje |
| `wroc-wersje-code-cli` | `{}` albo `{"etap": "produkcja"}` | stan automatu ma poprzednią wersję produkcji | `danaco-code-cli wroc produkcja`, potem obowiązkowe `sprawdz produkcja` |
| `przypnij-wersje-code-cli` | `{"wersja"}` | wersja jest tą, którą stan automatu ocenia jako przetestowaną i niewdrożoną (`przetestowana-mozna-wdrozyc`) | `danaco-code-cli przypnij produkcja <wersja>`, potem `sprawdz produkcja` (ręczne przypięcie, gdy automat tego nie zrobił) |

Przepływ: `przygotuj` (walidacja i opis z żywych danych, jednorazowy token 120 s związany z serwerem, akcją, celem i adresem; najwyżej
20 aktywnych) → `wykonaj` (token zużywa się przy pierwszej próbie niezależnie od wyniku; sprawdzenie hasła, ponowna
walidacja celu) → wpis w dzienniku (`akcja=… serwer=… cel=… zrodlo=… wynik=… zdarzenie=…`; błędne hasło `LOG_WARNING`,
wykonanie `LOG_NOTICE`). Zdarzenia: `przygotuj`, `wykonanie` i `polecenie-podpisane` (polecenie między serwerami). Odmowy
zapisuje się także wtedy, gdy żądanie odpada przed walidacją celu (`wynik=odmowa:<kod>`; pola akcji i celu tylko wtedy, gdy
żądanie je zawierało). Przy zablokowanym haśle `wykonaj` z hasłem zwraca 423 `haslo-zablokowane`; zalogowana strona naprawia dalej.

**Hasło**: funkcje `wczytaj()` i `zgodne(haslo, zapis)` modułu `haslo.py` ładowanego przy każdym sprawdzeniu (zmiany działają bez restartu;
plik nie jest zmieniany). Limit (decyzja właściciela 07.10.2026): 5 błędnych haseł z rzędu, z dowolnych adresów (sprawdzenia idą po
kolei, po błędzie 2 s zwłoki), blokuje logowanie hasłem i `wykonaj` z hasłem — 423 `haslo-zablokowane` — aż hasło się zmieni
(stroną, linkiem z e-maila albo `/haslo-ustaw`; zmianę wykrywa odcisk zapisu hasła). Poprawne hasło zeruje licznik. Licznik,
blokada i skrót biletu są w `<sekrety>/blokada-hasla.json` (0600), więc restart ich nie zeruje. Przy blokadzie
właściciel dostaje e-mail z adresami prób i linkiem `<adres_publiczny>/?reset=<bilet>` (jednorazowy, 24 h). Hasła nie widać
w dzienniku, plikach ani poleceniach do drugiego serwera.

**Logowanie**: dwa kroki. `POST /api/sesja/zaloguj {"haslo"}` (limity prób jak wyżej) zwraca `{"krok": "drugi",
"logowanie", "klucz_dostepu", "kod_email", "email"}` — token logowania wstępnego (5 min, związany z adresem), opcje
WebAuthn (tylko gdy żądanie przyszło z `adres_publiczny` i profil ma urządzenia), czy działa kod e-mailem i
zamaskowany adres. Drugi krok: `POST /api/sesja/klucz {"logowanie", "odpowiedz"}` (WebAuthn: ES256/RS256, atestacja
`none`, wymagana weryfikacja użytkownika, kontrola pochodzenia, rpId i licznika) albo `POST /api/sesja/kod/wyslij
{"logowanie"}` (6 cyfr, ważny 10 min, najwyżej 5 wysyłek co 30 s) i `POST /api/sesja/kod {"logowanie", "kod"}` (5 prób,
po błędzie 2 s zwłoki). Wynik: `{"sesja", "bezczynnosc_s": 3600}` — klucz w pamięci
usługi, związany z adresem, najwyżej 10 aktywnych. Strona wysyła go w nagłówku `Authorization: Bearer …` i trzyma
w `sessionStorage` karty. Bez ważnej sesji `GET /api/stan`, `GET /api/akcje/dziennik`, `przygotuj` i `wykonaj`
zwracają 401 `sesja-wygasla`; wyjątek: narzędzia lokalne (127.0.0.1 bez nagłówka `Origin`, nie przez Caddy) czytają stan i
dziennik napraw bez sesji, a w `wykonaj` podają hasło właściciela. Profil, serwery, pliki, kosz, asystent i terminal zawsze wymagają sesji. Ważność przedłużają `przygotuj`, `wykonaj` i `POST /api/sesja/aktywnosc` (strona wysyła go
najwyżej co minutę po kliknięciu albo klawiszu); `POST /api/sesja/wyloguj` kończy sesję. Urządzenia: zalogowana
strona pod adresem publicznym — `POST /api/profil/urzadzenie/opcje`, potem `POST /api/profil/urzadzenie
{"odpowiedz", "nazwa"}`. Logowanie kodem i dodanie urządzenia wysyłają właścicielowi powiadomienie e-mailem. Zdarzenia dziennika: `logowanie`, `kod-email`, `urzadzenie`, `wylogowanie`; kluczy,
kodów i haseł nie widać w dzienniku. Odrzucone potwierdzenie tożsamości (`odmowa:klucz-niepoprawny`) zapisuje flagi uwierzytelniacza
(`0x01` to sama obecność, `0x05` obecność i weryfikacja) oraz jego rodzaj (`platform`, `cross-platform` albo `nieznany`).

**Profil i poczta**: profil właściciela (`profil`, domyślnie `<sekrety>/wlasciciel.json`, root
0600): adres e-mail (na start z `email_wlasciciela`) i urządzenia z kluczami publicznymi. Widok strony `#/profil`
(zalogowany): `GET /api/profil` (adres, urządzenia bez kluczy, zalogowane sesje — identyfikator to skrót klucza),
`POST /api/profil/haslo {"obecne","nowe"}` (zapis przez moduł `haslo.py`: `zapisz` i w tle `rozeslij` do drugiego
serwera; obowiązuje też w sesjach Claude; pozostałe sesje strony wylogowane), `POST /api/profil/email/kod {"email"}`
i `POST /api/profil/email {"kod"}` (kod na nowy adres, powiadomienie na stary), `POST /api/profil/urzadzenie/usun
{"id"}`, `POST /api/profil/sesja/wyloguj {"id"}`. Zapomniane hasło: `POST /api/sesja/reset/kod` (kod na adres z profilu,
najwyżej 3 na godzinę; gdy profil ma urządzenia — tylko pod adresem publicznym i z opcjami WebAuthn), `POST
/api/sesja/reset {"logowanie","kod","nowe","odpowiedz"}` (kod, a przy urządzeniach także twarz/odcisk) → nowe hasło
i sesja. Link z e-maila o blokadzie: `POST /api/sesja/reset/bilet {"bilet"}` (410 `bilet-niewazny`, gdy zużyty albo
po 24 h) daje logowanie wstępne zmiany hasła bez kodu. Logowanie wstępne zmiany hasła daje sesję wyłącznie przez
`/api/sesja/reset` z nowym hasłem, nigdy samym kodem albo kluczem dostępu. Poczta (`poczta`): poczta firmowa `mail.danaco-group.pl:587`, STARTTLS, konto `noreply@danaco-group.pl`,
hasło w `plik_hasla` (root 0600); wiadomości w wersji tekstowej i HTML z logo (`wiadomosci.py`). Poczty Nexusa
(danaco-nexus.pl) program nie używa. Jednostka ma `ReadWritePaths=-/etc/danaco/danaco-diagnostic -/etc/danaco/haslo -/etc/ssh/sshd_config.d` (hasło i ustawienia SSH przywracane ze wzorca; katalog sekretów pod katalogiem głównym serwera leży poza `/etc` i jest zapisywalny).

**Wejście z Caddy**: `gniazdo_caddy` (`/run/danaco-diagnostic/caddy.sock`, 0660 root:`grupa_caddy` = caddy) — nasłuch
przez gniazdo uniksowe, do którego łączy się tylko Caddy (witryna `diagnostyka.danaco-group.pl`, `reverse_proxy
unix//run/danaco-diagnostic/caddy.sock`); inne procesy tego serwera nie podadzą fałszywego `X-Forwarded-For`.
Dawny nasłuch `port_caddy` (127.0.0.1:9182) jest wycofany: ustawienia przyjmują już tylko `null`. Adres klienta z `X-Forwarded-For` (Caddy podmienia go na adres połączenia), wymagany
`Origin` (przez Caddy bez `null`), bez wyjątku dla narzędzi lokalnych; `/api/stan/lokalny` i `/api/wewnetrzne/akcja` zamknięte. Rekord DNS
`diagnostyka A 5.39.69.152` w strefie OVH danaco-group.pl.

**Dodawanie serwerów** (widok `#/dodaj-serwer`, przycisk „Dodaj serwer” na pulpicie; tylko serwer naprawczy):
`POST /api/serwery/dodaj {"nazwa","adres","konto"}` uruchamia w tle: sprawdzenie SSH jako konto dodawania serwerów tego serwera (`konto_dodawania_serwerow`)
(`StrictHostKeyChecking=accept-new`, sudo bez hasła, systemd, Python 3.10+), instalację
`danaco-diagnostic-zainstaluj --tylko-zdalnie --zdalnie <nazwa>=<konto>@<adres>` (ustawienia startowe
`ustawienia-nowy-serwer.json`, interfejs publiczny z trasy domyślnej), pierwszy odczyt stanu przez SSH i dopisanie sąsiada
do żywego `settings.json` oraz do działającej usługi (bez restartu). Postęp: `GET /api/serwery/dodawanie`
(`etap`: `dostep`, `instalacja`, `polaczenie`, `gotowe`; `wynik`: `trwa`, `ok`, `blad`; przy braku dostępu SSH
`klucz_publiczny` tego konta do dopisania w `authorized_keys`). `POST /api/serwery/usun {"nazwa", "tylko_lista"}` odinstalowuje
program z serwera przez SSH (`danaco-diagnostic-zainstaluj --odinstaluj --z-katalogiem`: usługa, pliki systemowe, klucz,
katalog programu do kosza) i zdejmuje sąsiada z listy; z `tylko_lista: true` tylko zdejmuje z listy (gdy serwer nie
odpowiada). Serwera naprawczego nie można usunąć. Oba zdarzenia trafiają do dziennika
akcji (`dodanie-serwera`, `usuniecie-serwera`).

**Eksplorator plików** (widoki `#/serwer/<serwer>/pliki/<ścieżka>` i `#/serwer/<serwer>/edycja/<ścieżka>`, przycisk
„Pliki” na stronie serwera; wymaga sesji, także od narzędzi lokalnych): `POST /api/pliki/lista|tekst|zapisz|katalog|nazwa|usun
{"serwer","sciezka",…}`, `POST /api/pliki/pobierz` → jednorazowy token (60 s, ten sam adres) → `GET /api/pliki/plik?t=…`
(strumień z `Content-Disposition`), `POST /api/pliki/wyslij?serwer=&katalog=&nazwa=&nadpisz=0|1` (surowa treść, do 4 GB).
Operacje wykonuje `danaco-diagnostic pliki <operacja> -` (parametry JSON w pierwszym wierszu standardowego wejścia, nie w argumentach) (moduł `eksplorator.py`) jako root: na serwerze naprawczym
przez `systemd-run --pipe` (poza sandboxem usługi), na pozostałych przez SSH i `sudo -n`. Edycja: pliki UTF-8 do 2 MiB,
zapis nadpisuje tylko plik niezmieniony od odczytu (`zmieniono_ns` to wersja pliku: `mtime`-`ctime`-`i-węzeł`-`rozmiar`, jako tekst), zachowuje prawa, właściciela, ACL i atrybuty rozszerzone (kolejność `fchown` przed `fchmod`, żeby nie zgubić setuid i setgid); plik z kilkoma twardymi dowiązaniami jest zapisywany w miejscu, żeby wszystkie nazwy widziały nową treść. Usuwanie przez
nakładkę rm serwera (`rm_kosz` w ustawieniach; bez niej każde usunięcie jest trwałe i wymaga „Usuń trwale”); gdzie nakładka naprawdę
przenosi do kosza, program odczytuje z samej nakładki (tablice `WYJATKI`, `ZAKRES` i wzorce `case … POMIN=1`; nakładki
nie da się odczytać — każde usunięcie wymaga potwierdzenia trwałego) — poza koszem
lista oznacza wpis `poza_koszem`, a strona od razu pokazuje ostrzeżenie o trwałym usunięciu i przycisk „Usuń trwale” (`trwale: true`); bez `trwale` usunięcie
poza koszem daje pytanie `bez-kosza`, które nie trafia do dziennika akcji jako odmowa; `/`, `/etc`, `/usr`, `/danaco` i inne
katalogi główne, katalogi w katalogu głównym serwera (`/danaco-nexus/danaco-services`, `/danaco-server/danaco-trash`…) i
katalogi usług (`/danaco-nexus/danaco-services/<usługa>`, w tym katalog tej usługi) są krytyczne dla serwera: usunięcie i zmiana nazwy
nie są blokowane, a okno pokazuje ostrzeżenie „Obiekt krytyczny dla serwera” z opisem skutku (pole `krytyczny` wpisu i planu).
Rozpoznanie krytyczności działa po obiekcie, nie po tekście ścieżki: porównywana jest tożsamość (urządzenie i i-węzeł) wpisu i jego przodków, więc ten sam
katalog pod aliasem (`/danaco` obok `/danaco-nexus`, dowiązanie symboliczne, montowanie wiązane) jest krytyczny tak samo, a kosz jest tylko do odczytu
pod każdą ścieżką. Sprawdzenie i operacja idą przez ten sam otwarty katalog nadrzędny (`O_PATH|O_NOFOLLOW`, `/proc/<pid>/fd/…`), więc podmiana
składnika ścieżki w trakcie niczego nie przekieruje. Nie obejmuje to aliasów podkatalogów `/usr` ani kosza utworzonych osobnym montowaniem wiązanym
w głębi drzewa (na danaco-nexus i danaco-server takich montowań nie ma).
**Edytor plików** (widok `#/serwer/<serwer>/edycja/<ścieżka>`): w liście eksploratora każdy plik tekstowy ma przycisk „Edytuj” (w koszu „Podgląd”),
a zaznaczony pojedynczy plik ma go także na pasku zaznaczonych; „Nowy plik” pyta o nazwę i prowadzi od razu do edytora („Utwórz i edytuj”).
Kliknięcie nazwy pliku też go otwiera. Pliki binarne, obrazy i pliki powyżej 2 MiB nie mają „Edytuj” (strona proponuje pobranie).
Edytor to CodeMirror 6 (MIT), zbudowany lokalnie do `app/szablon/edytor/edytor.js` (źródło, przypięte wersje i licencje obok; budowa
`app/szablon/edytor/zrodlo/zbuduj.sh` w `$TMPDIR`) i podawany przez usługę pod `GET /edytor.js` (jawny, `ETag`, `Cache-Control: no-cache`).
Strona ładuje go dopiero przy otwarciu pliku i wstawia jako skrypt; polityka treści zawiera jego skrót SHA-256, liczony przy generowaniu
strony (`strona.py`), więc `script-src` nadal przepuszcza wyłącznie dwa znane skróty, bez zewnętrznych CDN. Edytor działa w cieniu DOM
(style trafiają do arkuszy konstruowanych, bo `style-src` ze skrótem nie przepuszcza elementów `style`). Gdy pakiet się nie wczyta,
strona pokazuje komunikat i prosty edytor tekstu (dawne pole `textarea`) z tym samym zapisem, konfliktem i ostrzeżeniem.
Możliwości: kolorowanie składni (Python, JavaScript, TypeScript, JSON, YAML, TOML, INI i conf, Bash, Caddyfile, Markdown, HTML, CSS, SQL, XML, nginx,
Dockerfile, jednostki systemd; język z nazwy pliku lub pierwszego wiersza z `#!`), numery wierszy, zwijanie bloków, szukaj (Ctrl+F) i zamień
(Ctrl+H) z polskimi napisami, przejdź do wiersza (Ctrl+G), cofnij i ponów, Tab wcina, zawijanie wierszy (pamiętane w przeglądarce), Ctrl+S zapis,
pasek stanu (wiersz, kolumna, wierszy, język, UTF-8). Zapis nadpisuje tylko plik niezmieniony od odczytu (`zmieniono_ns`); przy konflikcie strona
wstrzymuje zapis, zostawia zmiany w edytorze i proponuje „Nadpisz plik moją wersją”, „Wczytaj wersję z serwera” albo „Zapisz kopię na
komputerze”. Tekst powyżej 2 MiB nie jest wysyłany, a komunikat podaje kopię na komputerze albo skrócenie treści. Przy niezapisanych
zmianach przycisk „Zamknij”, odnośniki aplikacji, „Wstecz” i zamknięcie karty pytają: „Zapisz i wyjdź”, „Odrzuć zmiany” albo „Wróć do edycji”.
Kosz otwiera plik tylko do odczytu (bez wpisywania i zapisu); sprawdzany jest pełny `realpath` celu, więc dowiązanie do pliku w koszu też jest tylko do odczytu.
Zakończenia wierszy: pliki z samymi CRLF albo samymi CR wracają z zapisu bajt w bajt (edytor kodu przez `lineSeparator`, prosty edytor przez przywrócenie
rozpoznanego separatora); plik z mieszanymi zakończeniami ma ostrzeżenie, a zapis (ujednolicony do LF) wymaga potwierdzenia.
Pliki krytyczne (`/etc/sudoers`, `/etc/sudoers.d/*`, `/etc/ssh/sshd_config` i `sshd_config.d/*`, `/etc/fstab`, `/etc/caddy/**`,
`/etc/systemd/system/*.service|timer`, także przez dowiązanie): odpowiedź `tekst` ma `krytyczny: true`, strona ostrzega i przy zapisie otwiera okno
potwierdzenia opisującego skutek (przycisk, bez wpisywania i bez dodatkowego parametru: R-08, tak samo jak przywracanie z kopii), a serwer przed podmianą sprawdza treść
w katalogu tymczasowym: `visudo -cf`, `sshd -t -f` (dla `.d` pełna konfiguracja z podmienionym plikiem), `findmnt --verify --tab-file` (kod 64, same ostrzeżenia, przechodzi),
`caddy validate` na kopii drzewa `/etc/caddy`, `systemd-analyze verify`. Błąd to `walidacja-nieudana` z wynikiem programu (zmiany zostają w edytorze), brak programu
to `walidator-niedostepny` i zapis jest wstrzymany. Nowe pliki w `/etc/danaco/**` i `*.env`, `*.token`, `*.key` dostają prawa 0600.
Szkic: przy ukryciu karty (`visibilitychange`, `pagehide`) niezapisane zmiany trafiają do `sessionStorage` (klucz na serwer i ścieżkę), a po ponownym otwarciu
pliku strona proponuje „Przywróć szkic”; gdy plik zmienił się od zapisania szkicu, ostrzega, a zapis przywróconego szkicu zgłasza konflikt zamiast nadpisać cudze zmiany.
Wyjście z edytora przez „Wstecz” i „Odrzuć zmiany” albo „Zapisz i wyjdź” podmienia adres bieżącego wpisu historii zamiast dodawać nowy.
Licencje bibliotek pakietu: `GET /edytor-licencje.txt`; pierwszy wiersz pakietu ma na nie odnośnik.
**Kosz w eksploratorze** (obszar `#/serwer/<serwer>/kosz`, blok „Usunięte wpisy”, moduł `kosz_wpisy.py`; przycisk „Kosz” w pasku eksploratora):
lista wpisów kosza serwera z nazwą, katalogiem źródłowym, czasem usunięcia (czas Polski), rozmiarem (katalogi liczone osobno,
w ograniczonym czasie), terminem zniknięcia i filtrami (nazwa lub ścieżka, katalog źródłowy, daty), sortowaniem i zaznaczaniem
wielu wpisów. „Przywróć” przenosi wpis na miejsce źródłowe: tym samym dyskiem bez kopiowania (także między montowaniami
wiązanymi jednego dysku, jak widoki /danaco-trash i /danaco-projects na danaco-server, przez wspólne montowanie z /proc/self/mountinfo),
przy innym dysku kopią z kontrolą miejsca i porównaniem drzewa, dopiero potem usunięciem z kosza; brakujące katalogi
nadrzędne należą do właściciela wpisu (grupa i jej prawa z najbliższego istniejącego katalogu, gdy ma bit setgid, inaczej 0755),
właściciel i prawa wpisu zostają. Wiele zaznaczonych wpisów strona wysyła paczkami (do 100 wpisów i 12 kB na żądanie).
Kosz zapisuje ścieżki w „widoku” nakładki rm (na danaco-server `/danaco-users` to montowanie wiązane `/danaco-server/danaco-users`, według
tablicy `ZAKRES`); gdy takiego widoku nie ma jako działającego montowania (po restarcie, odmontowaniu `danaco-users.mount`), przywrócenie
idzie pod odpowiadającą ścieżkę na dysku, a nie pod pusty katalog `/danaco-users` na dysku systemowym, dzięki czemu konflikty z istniejącymi
wpisami są wykrywane.
Gdy na miejscu coś już jest, strona pyta: „Przywróć pod nową nazwą” (`nazwa (przywrócone RRRR-MM-DD gg-mm).rozszerzenie`),
„Zamień — obecny trafi do kosza” (tylko gdy nakładka rm naprawdę przeniesie obecny plik do kosza) albo
„Anuluj”. „Usuń z kosza na stałe” wymaga osobnego potwierdzenia przyciskiem. „Opróżnij cały kosz” otwiera panel z ostrzeżeniem (liczba wpisów, także ukrytych przez filtry,
i brak cofnięcia) oraz przyciskami „Opróżnij kosz na stałe” i „Anuluj”; słowa ani niczego innego nie trzeba przepisywać, a `POST /api/kosz/oproznij {"serwer"}` niczego takiego nie sprawdza.
API: `POST /api/kosz/lista|rozmiar|przywroc|usun {"serwer",…}` (`przywroc`: `wpisy`, `konflikt` = `zapytaj`|`nowa-nazwa`|`zamien`;
odpowiedź ma wynik osobno dla każdego wpisu: `przywrocono`, `konflikt`, `zniknal`, `blad`, `usunieto`); każda paczka to jeden wpis
dziennika akcji (`kosz-przywroc`, `kosz-usun`) z liczbami `liczba`, `udane`, `nieudane` i listą `elementy` (wpis kosza, źródło, miejsce
po przywróceniu, wynik i komunikat błędu każdego elementu; wpisy w konflikcie nazw niczego nie zmieniły i są pomijane). Wpisem jest wyłącznie element o nazwie `RRRR-MM-DDTgg-mm-ss-PID-LOS_<nazwa>`
leżący bezpośrednio w koszu (ustawienie `kosz`: `/danaco-nexus/danaco-trash`, `/danaco-server/danaco-trash`, albo `<punkt montowania>/.danaco-kosz`); ścieżki spoza kosza,
z `..` albo z dowiązaniem w drodze są odrzucane (`poza-koszem`), a kosz jest dla zwykłych operacji eksploratora tylko do odczytu
(`kosz-tylko-odczyt`; podgląd katalogów i plików z kosza działa, bez zapisu). Wpis, który zniknął w trakcie (czyszczenie o
21:45 UTC), daje komunikat `wpis-zniknal`, a niepełna kopia jest odrzucana. Termin zniknięcia to pierwsze czyszczenie po dobie
od wrzucenia (wiek ze skryptu `danaco-kosz-czysc`, godzina z `danaco-kosz-czysc.timer`). Kto usunął — nie da się ustalić,
bo nakładka nie zapisuje metadanych, więc strony tego nie pokazuje.
Szukanie w katalogu (`POST /api/pliki/szukaj`), zaznaczanie kilku plików (pobranie albo usunięcie), podgląd obrazów i PDF. Każda zmiana i pobranie trafiają do dziennika akcji (`pliki-<operacja>`). Na serwerze dodanym
przyciskiem „Dodaj serwer” nie ma pola `rm_kosz`, więc usuwanie jest tam zawsze trwałe, po osobnym potwierdzeniu. Caddy przepuszcza większą treść tylko dla `/api/pliki/wyslij` (4 GB) i `/api/pliki/zapisz` (12 MB = 12 000 000 B); limit usługi dla zapisu to 11 000 000 B, więc odmowę zawsze daje usługa z czytelnym komunikatem.

**Uprawnienia plików i katalogów** (przycisk „Uprawnienia” przy wpisie eksploratora i „Uprawnienia zaznaczonych”, okno na
stronie, moduły `uprawnienia.py`, `acl_posix.py` i `podglady_uprawnien.py`): zmiana właściciela (konto), grupy, praw (odczyt, zapis,
wykonanie dla właściciela, grupy i pozostałych z podglądem ósemkowym, bit grupy setgid dla katalogów), wpisów ACL dla kont i grup
oraz domyślnych ACL katalogu, także dla zawartości katalogu. API (wymaga sesji): `POST /api/pliki/uprawnienia/odczyt
{"serwer","sciezki":[…]}` → `wpisy[]` (`typ`, `wlasciciel`, `grupa`, `prawa`, `oktalnie`, `setuid`, `setgid`, `sticky`, `acl`; wpis
niemożliwy do otwarcia bezpiecznie ma `odmowa`, a wpis poza zwykłym miejscem pracy ma `ostrzezenia`) oraz listy `konta` i `grupy` do wyboru; `POST …/podglad` i `POST …/ustaw` z polami `sciezka`,
`wlasciciel`, `grupa`, `prawa` (trzy cyfry ósemkowe), `setgid`, `rekurencja`, `zawartosc` (`prawa_plikow`, `prawa_katalogow`,
`setgid_katalogow`) i `acl` (lista `{"dzialanie":"ustaw"|"usun","rodzaj":"konto"|"grupa","nazwa","prawa":0–7,"domyslne"}`). Pole
pominięte oznacza „bez zmian”; wymagana jest co najmniej jedna zmiana. Wykonuje je `danaco-diagnostic pliki
uprawnienia-odczyt|uprawnienia-podglad|uprawnienia-ustaw '<JSON>'` jako root, na drugim serwerze przez ten sam SSH co reszta
eksploratora (serwer docelowy musi mieć wersję programu z tą funkcją).
- Zakres: zwykłym miejscem pracy są drzewa danych: `/danaco-*/danaco-projects/*`, `/danaco-*/danaco-cloud/*`, `/danaco-*/danaco-users/<konto>/*`,
`/home/<konto>/*`, `/srv/*`, `/tmp/*` i `/var/www/*` (strony WWW mają tam własnych właścicieli, a to dane, nie system). Zmiana poza nimi
nie jest blokowana (decyzja właściciela, R-08): odczyt i podgląd zwracają `ostrzezenia` ze skutkami, a strona pokazuje je w oknie przed
zatwierdzeniem. Ostrzeżenie dostają: system (`/`, `/etc`, `/usr`, `/bin`, `/sbin`, `/lib*`, `/boot`, `/proc`, `/sys`, `/dev`, `/run`,
`/var` poza `/var/www`, `/root`, `/snap`, `/opt`, `/danaco-*/danaco-services`, `-programs`, `-cache`, `-trash`, `-config`, `-mail`…), katalogi
główne drzew, katalogi krytyczne eksploratora (`sciezka_krytyczna`), katalog usługi diagnostyki (`wyjscie` z ustawień), kosze,
`.ssh` i `authorized_keys*`. W katalogu konta (`danaco-users/<konto>`, `/home/<konto>`) zwykłe są katalogi projektów (nazwa
zaczyna się od litery lub cyfry, poza `klucze`, `sekrety`, `secrets` i `CLAUDE.md`) oraz `danaco-users/sessions`; wpis z kropką na
dowolnej głębokości (`.claude`, `.config`, `.bashrc`, `.profile`, `.erlang.cookie`, `.env`, `.git`…) dostaje ostrzeżenie. W `/tmp` ostrzega
wpis z kropką na najwyższym poziomie (`.X11-unix`, `.ICE-unix`) i `systemd-private-*` na każdej głębokości, w `/var/www` katalog `acme`.
Rekurencja po drzewie danych pomija takie wpisy (liczone jako `pominiete.chronione`); gdy sam cel leży poza drzewami danych, obejmuje całą
zawartość, bo właściciel potwierdził ostrzeżenie.
- Ścieżka jest otwierana składnik po składniku bez podążania za dowiązaniami (`O_NOFOLLOW`, kontrola `st_dev`/`st_ino`): dowiązanie
w drodze albo na końcu to odmowa `uprawnienia-dowiazanie`, pliki specjalne to `uprawnienia-rodzaj`, a zwykły plik z `st_nlink > 1`
(twarde dowiązanie, np. pliki współdzielone z `danaco-programs`) to odmowa `uprawnienia-twarde-dowiazanie`. Zmiany idą na
deskryptorze (`fchown`, `fchmod`, atrybuty `system.posix_acl_access` i `system.posix_acl_default`), więc `getfacl` i `setfacl` nie są
potrzebne. Rekurencja nie wchodzi w dowiązania, pomija pliki z twardymi dowiązaniami (`pominiete.twarde_dowiazania`), wpisy na innym
systemie plików i na innym montowaniu (porównanie `mnt_id` z `/proc/self/fdinfo`, więc także montowania wiązane tego samego dysku),
`.ssh`, kosze i katalog usługi; działa do 300 000 wpisów i 15 minut, a błędy pojedynczych wpisów w środku trafiają do `bledy` (ścieżka,
kod, komunikat) bez przerywania pracy.
- Bity specjalne: setuid i sticky nie są ustawiane ze strony (zostają, jak były), setgid tylko dla katalogów. Plik, który po zmianie
ma zapis dla grupy, pozostałych albo wpis ACL z zapisem, traci setuid i setgid (wynik: `uwagi` z kodem `bity-specjalne-zdjete`);
podgląd ostrzega też, gdy plik wykonywalny trafia do roota i jest zapisywalny dla innych (`root-wykonywalny-zapisywalny`). Maska ACL
jest przeliczana tylko po zmianie praw albo wpisów; w plikach z zawartości katalogu prawo wykonania we wpisie ACL zostaje tylko tam, gdzie
plik jest wykonywalny (jak `X` w `chmod`).
- Konta i grupy do wyboru: `root`, konta od UID 1000 i konta `danaco-…` poniżej 1000, grupy od GID 1000, grupy `danaco-…` oraz grupy
poniżej 1000, do których należy konto zwykłe (na danaco-nexus wspólne grupy pracy mają GID poniżej 1000), bez grup uprzywilejowanych
i technicznych (`sudo`, `docker`, `adm`, `disk`, `kvm`, `systemd-journal`…). Konta techniczne z wykazu kont danaco-config
(`danaco-users-config/accounts.tsv`, wiersze rodzaju `program` dla tego serwera, np. `danaco-nexus`; podział kont 19.10.2026) i ich
grupy główne nie trafiają na listy; konto użytkownika (np. `danaco-nexus-agent`, wiersze `czlonkostwo` i `asystent`) zostaje.
Wykaz nieczytelny nie wyłącza żadnego konta.
Odczyt podaje też listy `konta_pozostale` i `grupy_pozostale` (pozostałe istniejące konta i grupy): można je przypisać, a podgląd ostrzega o skutku. Nazwa, której nie ma w systemie, daje `konto-nieznane`.
- Podgląd jest warunkiem każdej zmiany, także bez rekurencji: `podglad` zwraca `bylo` i `bedzie` celu, przy rekurencji `wpisy`,
`do_zmiany` i `pominiete`, oraz jednorazowy `token_podgladu` (ważny 5 minut, `wazny_s`). Usługa wiąże token (HMAC kluczem losowanym przy
starcie) z serwerem, ścieżką, i-węzłem celu, parametrami zmiany i liczbą wpisów; `ustaw` wymaga pola `token_podgladu`, zużywa token przy
pierwszej próbie, a zmiana któregokolwiek parametru, serwera albo wygaśnięcie to odmowa `podglad-niewazny`. Usługa przekazuje na serwer
docelowy `oczekiwany_ino`/`oczekiwany_dev` (podmiana wpisu po podglądzie to `zmiana-w-trakcie`) i `podglad_wpisow` (zmiana, gdy drzewo
urosło o ponad 25% i 50 wpisów: `zmiana-drzewa`). Strona pokazuje „było → będzie” i przy rekurencji „Zmienisz N wpisów”; podgląd
większy od limitu jest niepełny i zmiany nie da się potwierdzić. Zamknięcie okna w trakcie pracy wymaga potwierdzenia.
- Dziennik akcji: wpis `pliki-uprawnienia-ustaw` z `zdarzenie=start` (przed wykonaniem, z identyfikatorem operacji), potem wynik osobno dla
każdego wpisu z `bylo` i `jest` (właściciel, grupa, prawa ósemkowo, ACL jako tekst `u:agent:rw-`), liczbą zmienionych plików i
katalogów, uwagami, listą błędów (ścieżka i kod) i nazwą pliku cofania; odmowy też trafiają do dziennika. Plik cofania
`uprawnienia-cofanie-RRRR-MM-DD-<id>.jsonl` (0600, w katalogu dziennika serwera docelowego, rotowany: do 300 plików i 90 dni) dostaje
polecenie, a przed każdą zmianą wpisu jego ścieżkę, i-węzeł i stan sprzed zmiany (właściciel, grupa, prawa, ACL w postaci szesnastkowej);
przerwana praca (czas, awaria) zostawia więc listę już zmienionych wpisów. Gdy pliku nie da się zapisać, nic nie jest zmieniane
(`dziennik-cofania`).

**Właściwości plików i katalogów** (przycisk „Właściwości” w wierszu eksploratora, na pasku jednego zaznaczonego wpisu i w widoku edycji
pliku; moduły `wlasciwosci.py`, `kopiowanie.py`, `archiwum_zip.py`, `historia_sciezki.py`): okno z zakładkami Ogólne, Uprawnienia, Operacje
i Historia (klawiatura: strzałki, Home i End; Esc zamyka okno; wpis z kosza ma tylko Ogólne, Operacje z samym pobraniem i Historię).
Link „Uprawnienia” i „Uprawnienia zaznaczonych” otwierają to samo okno: pierwszy od razu na zakładce uprawnień, drugi (kilka wpisów)
tylko z uprawnieniami. Zakładka Uprawnienia to dotychczasowa funkcja bez zmian logiki; niezapisane zmiany zostają po przełączeniu zakładek.
- Ogólne: nazwa, ścieżka z przyciskiem „Kopiuj”, typ (plik, katalog, dowiązanie z celem, plik specjalny), rozmiar i miejsce na dysku, daty
  zmiany, dostępu i zmiany i-węzła, właściciel i grupa, prawa tekstem i ósemkowo, typ zawartości (MIME rozpoznany po początku pliku, obok typu
  z rozszerzenia), liczba nazw twardych dowiązań, i-węzeł, system plików z punktem montowania i wolnym miejscem. Dla katalogu liczba wpisów
  bezpośrednich jest od razu (do 100 000 wpisów i 5 s), a rozmiar całego drzewa dopiero po „Policz rozmiar” (limit 30 s i 2 000 000 wpisów;
  przerwane liczenie daje wynik częściowy oznaczony powodem, bez dowiązań i bez wchodzenia na inne systemy plików). „Policz sumę SHA-256”
  dotyczy tylko zwykłych plików do 4 GiB (limit 240 s); plik zmieniony w trakcie liczenia jest oznaczony ostrzeżeniem.
- Operacje: zmiana nazwy, przeniesienie i kopiowanie do wskazanego katalogu na tym samym serwerze (z własną nazwą w miejscu docelowym),
  pobranie pliku, spakowanie do ZIP obok źródła albo do wskazanego katalogu (z linkiem „Pobierz archiwum” do powstałego pliku) i usunięcie
  do kosza z potwierdzeniem (poza koszem ostrzeżenie i „Usuń trwale”, jak w liście). Wpis krytyczny ma te same działania, a okno
  zmiany nazwy, przeniesienia i usunięcia ostrzega o skutku. Konflikt nazwy w katalogu docelowym rozwiązuje się jak przy przywracaniu z kosza:
  odpowiedź `status: konflikt` z proponowaną nazwą, potem „Zapisz jako…” (`nowa-nazwa`, dopisek `(przeniesione|kopia|spakowane RRRR-MM-DD gg-mm)`)
  albo „Zastąp” (`zamien`: obecny wpis trafia do kosza; gdy nakładka rm nie przeniesie go do kosza, nic nie jest zamieniane).
  Zamknięcie okna w trakcie operacji pyta o potwierdzenie.
- Historia: zmiany tej ścieżki zapisane przez stronę w dzienniku akcji (zapis, nazwa, uprawnienia, usunięcie, przywrócenie z kosza,
  przeniesienie, kopiowanie, pakowanie, wysłanie, nowy katalog), od najnowszej, z miejscem przed i po, stanem uprawnień i błędami. Dziennik
  prowadzi ta usługa, więc zmiany zrobione w terminalu nie są w nim widoczne; wpis „start” zmiany uprawnień bez wyniku oznacza zmianę
  trwającą albo przerwaną.

API (wymaga sesji; `serwer` w każdym żądaniu): `POST /api/pliki/wlasciwosci`, `…/wlasciwosci/rozmiar`, `…/wlasciwosci/suma` z polem `sciezka`;
`POST /api/pliki/przenies`, `…/kopiuj`, `…/spakuj` z polami `sciezka`, `katalog`, `nazwa` (opcjonalna) i `konflikt` (`zapytaj` domyślnie,
`nowa-nazwa`, `zamien`) → `status` `przeniesiono`, `skopiowano`, `spakowano` albo `konflikt`; `POST /api/pliki/historia` z polem `sciezka`.
`…/spakuj` z polem `nazwy` (lista do 1000 nazw wpisów katalogu `sciezka`) pakuje je do jednego archiwum (domyślna nazwa: nazwa katalogu `.zip`;
limity 2 GiB i 100 000 wpisów liczą się łącznie; wynik ma też `nazwy`); w dzienniku akcji wpis ma `nazwy` (pierwsze 50) i `liczba`.
**Operacje na wielu zaznaczonych** (pasek zaznaczonych w eksploratorze, poza koszem i kopią): „Kopiuj zaznaczone…” i „Przenieś zaznaczone…” wysyłają
`…/kopiuj` i `…/przenies` wpis po wpisie (każdy ma swój wpis w dzienniku akcji, odmowa jednego, np. `kosz-tylko-odczyt`, nie
zatrzymuje pozostałych; zajęta nazwa: „Pomiń ten wpis” albo „Zapisz pod nową nazwą”), przeniesienie wymaga drugiego potwierdzenia z liczbą wpisów i
katalogami; „Spakuj zaznaczone do ZIP…” to jedno żądanie `…/spakuj` z `nazwy` (zajęta nazwa archiwum: „Zapisz jako …”). Wynik to komunikat z liczbą
udanych, pominiętych i odrzuconych wpisów.
Operacje wykonuje `danaco-diagnostic pliki wlasciwosci-odczyt|wlasciwosci-rozmiar|wlasciwosci-suma|przenies|kopiuj|spakuj -` jak reszta
eksploratora (lokalnie `systemd-run`, na innych serwerach SSH, parametry na standardowym wejściu); serwer docelowy musi mieć wersję programu
z tą funkcją. Zmiany trafiają do dziennika akcji jako `pliki-przenies`, `pliki-kopiuj`, `pliki-spakuj` (z miejscem docelowym w polu `do`);
odczyty właściwości i konflikty nazw nie są zapisywane.
- Katalogi bez wyścigu: katalog źródła i katalog docelowy są otwierane raz (`O_PATH|O_DIRECTORY|O_NOFOLLOW` po rozwinięciu dowiązań), a
  sprawdzenia (chronione, kosz, cel w źródle) i operacje (`renameat2`, `cp`, liczenie rozmiaru) idą przez `/proc/<pid>/fd/<fd>/…`, więc
  podmiana katalogu na dowiązanie po otwarciu nie przekieruje operacji. Pakowanie czyta drzewo przez `openat` z `O_NOFOLLOW` na każdym
  członie; podmiana podkatalogu w trakcie to odmowa. Przed zastąpieniem (wysłaniem obecnego wpisu do kosza przez nakładkę rm, która
  dostaje ścieżkę nazwaną) program sprawdza, że ścieżka katalogu nadal prowadzi do otwartego katalogu (`plik-zmieniony` w razie różnicy).
  Kopia nie ma bitów SUID i SGID (zdejmowane z plików i katalogów kopii); przeniesienie zachowuje je, bo to ten sam wpis. Punkt montowania
  nie jest przenoszony (`punkt-montowania`).
- Termin: jeden `time.monotonic()` na całą operację (1800 s dla kopiowania i przenoszenia, 900 s dla ZIP) obejmuje liczenie rozmiaru, `cp` i
  porównanie drzew; po przekroczeniu plik tymczasowy jest usuwany, a odmowa ma kod `limit-czasu`. Na tym serwerze jednostka `systemd-run`
  dla operacji `przenies`, `kopiuj`, `spakuj`, `wlasciwosci-rozmiar` i `wlasciwosci-suma` dostaje `RuntimeMaxSec` równe limitowi usługi
  (zabicie klienta `systemd-run` nie zatrzymuje jednostki); na innych serwerach operacja kończy się po własnym terminie.
- Starsza wersja programu na serwerze docelowym, która nie zna operacji (argparse `invalid choice`), daje odmowę `program-przestarzaly` z
  komunikatem „Na serwerze X jest starsza wersja programu, która nie zna tej operacji.”
- Ograniczenia techniczne: wpisy krytyczne eksploratora przenosi się i zastępuje z ostrzeżeniem w oknie, bez odmowy; kosz jest tylko do odczytu w obie
  strony (`kosz-tylko-odczyt`, także przez dowiązanie do kosza); katalogu nie da się przenieść ani skopiować do jego wnętrza ani zastąpić
  katalogu, w którym leży (`cel-w-zrodle`); wpis nie zastąpi sam siebie (`to-samo-miejsce`); systemy `/proc`, `/sys`, `/dev` i `/run` nie są
  kopiowane, pakowane ani sumowane. Dowiązania są przenoszone, kopiowane (`cp -a`) i pakowane jako dowiązania, bez rozwijania. Ścieżki i
  nazwy przechodzą tę samą walidację co reszta eksploratora (`..` jest normalizowane, nazwa bez ukośnika).
- Przeniesienie: `renameat2` bez nadpisania. Między dwoma montowaniami wiązanymi jednego dysku (np. `/danaco-server` i osobno
  `/danaco-projects` na danaco-server) zwykłe przemianowanie daje `EXDEV`, więc program otwiera montowanie obejmujące oba katalogi
  (`O_PATH`), schodzi do ich odpowiedników przez `openat` z `O_NOFOLLOW`, sprawdza `samestat` z już otwartymi katalogami źródła i celu i
  dopiero wtedy przemianowuje (ten sam i-węzeł, bez kopiowania). Gdy takiego montowania nie ma albo coś się nie zgadza, a także na inny
  dysk, przeniesienie to kopia z porównaniem drzewa i dopiero potem usunięcie źródła (rozbieżność przerywa bez kasowania).
- Kopiowanie (`cp -a --reflink=auto --one-file-system`, więc zawartość innych montowań wewnątrz katalogu nie jest kopiowana), przeniesienie
  na inny dysk i przywracanie z kosza kopiują do prywatnego katalogu roboczego `.danaco-diagnostic-robocze` (0700, właściciel proces,
  zakładany przez deskryptor). Kopia leży więc poza katalogiem docelowym, do którego mogą zapisywać inne konta i w którym podmieniłyby
  w trakcie `cp` katalog tymczasowy na dowiązanie. Po kopii sprawdzany jest jej typ, zdejmowane są SUID i SGID (każdy błąd, także `ELOOP`,
  przerywa operację i usuwa kopię), a dopiero potem następuje `renameat2` przez deskryptory do celu (między montowaniami jednego dysku
  przez wspólne montowanie, jak przy przeniesieniu). Katalog roboczy:
  - **gdzie:** w korzeniu systemu plików celu, czyli w montowaniu, którego korzeń w mountinfo to `/` danego urządzenia (np. `/danaco-server`,
    `/danaco-nexus`), a nie w montowaniu wiązanym (katalogi `_data` wolumenów Dockera, `/danaco-projects` itp.); gdy korzeń jest
    zamontowany kilka razy, wybierany jest ten zawierający cel;
  - **kiedy znika:** po zakończeniu operacji (udanej i nieudanej) program usuwa go, jeśli jest pusty (`rmdir` względem deskryptora korzenia);
    niepusty (trwa inna operacja albo zostały pozostałości po zabitym procesie) zostaje do ręcznego usunięcia;
  - **kiedy nie powstaje:** na systemie plików `/` (dysk systemowy), na tmpfs, ramfs i overlay, w korzeniu zapisywalnym dla grupy lub
    innych kont (np. `/tmp`, `/var/tmp`) ani gdy istniejący `.danaco-diagnostic-robocze` jest dowiązaniem, ma inne prawa niż 0700
    albo innego właściciela. Wtedy kopia powstaje wprost w katalogu docelowym, ale tylko jeśli ani on, ani żaden jego przodek nie jest
    zapisywalny dla nikogo poza rootem i kontem procesu; inaczej odmowa `katalog-niebezpieczny`.
  Limit czasu kopiowania 30 min, miejsce sprawdzane z zapasem 1 GiB.
- „Zastąp” (`zamien`) zostaje oparte na ścieżce nazwanej: nakładka rm ocenia, czy wpis trafi do kosza, po ścieżce, więc program tuż przed
  wysłaniem obecnego wpisu do kosza sprawdza, że ścieżka katalogu nadal prowadzi do otwartego katalogu (`plik-zmieniony` w razie różnicy).
  Wąskie okno między tym sprawdzeniem a `rm` zostaje i jest zaakceptowane; sama kopia i jej przemianowanie na miejsce idą przez deskryptory.
- ZIP: tylko pliki i katalogi (nie dowiązania), do 2 GiB danych źródłowych, 100 000 wpisów i 15 min; limit przekroczony to odmowa (`za-duzy`,
  `limit-wpisow`, `limit-czasu`), nie archiwum obcięte. Pliki specjalne są pomijane, katalogi z innych systemów plików trafiają jako puste
  (liczone w `pominiete`). Archiwum powstaje jako `.<nazwa>.danaco-pakowanie-*` i dopiero gotowe dostaje nazwę (rozszerzenie `.zip` jest
  dopisywane); archiwum zawsze należy do konta, na którym działa program (root), z prawami 0600, bo zawiera treść plików niezależnie od ich praw; pobranie przez stronę działa nadal, bo usługa jest rootem.

Serwer, który nie jest serwerem naprawczym (dziś danaco-nexus), nie loguje i nie pokazuje stanu przeglądarce (odmowa `zrodlo-niedozwolone`). Plik `index.html` nie zawiera danych serwerów — tylko adresy
usługi.

**Kopie zapasowe** (obszar `#/serwer/<serwer>/kopie`, moduł `kopie.py`): co 10 min odczyt `veeamconfig` (zadania, ostatnie
sesje, restore points) przez `systemd-run`, bo usługa ma `PrivateTmp`. Alarm krytyczny, gdy nie ma udanej kopii typu
Backup od ponad 36 h; nieudana ostatnia próba daje ostrzeżenie z opisem błędu po polsku.

**Przywracanie plików z kopii** (ten sam obszar, moduł `punkty_kopii.py`, operacje `punkt-*` eksploratora):
- Lista punktów przywracania (`backup list`, `point list`) jest w sekcji kopii każdego serwera; strona pokazuje datę, rodzaj, stan
  (uszkodzony punkt nie da się zamontować) i uwagę o retencji („dziś dostępny 1 punkt; po 14 dniach będzie ich 14”, retencja z `job info`).
- „Przeglądaj” montuje punkt (`veeamconfig point mount`) w katalogu `data/backup-points/montaz` i otwiera go w zwykłym eksploratorze,
  oznaczonym jako „kopia z <data>”. Agent montuje całe drzewo systemu jak `/` (plik `/etc/hostname` jest w `montaz/etc/hostname`),
  z woluminami `boot`, `danaco` itd. jako podmontowaniami i z prawem zapisu, więc program przemontowuje każde z nich tylko do odczytu
  (`mount -o remount,bind,ro`, sprawdzane w mountinfo) zanim udostępni punkt. Tylko odczyt (zapis, zmiana nazwy, usunięcie, wysyłanie, przenoszenie i zmiana uprawnień są odrzucane
  w `punkty_kopii.wykonawca`), dowiązania wskazujące poza punkt nie są otwierane. Na serwer najwyżej jeden punkt; kolejny wymaga odmontowania.
  Punkt odmontowuje się przyciskiem, sam po 15 minutach bez czynności (stała `BEZCZYNNOSC_S`; pętla usługi sprawdza co minutę,
  także po restarcie usługi) i przy zatrzymaniu usługi. Ochrona obejmuje też ścieżki prowadzące do punktu przez dowiązanie spoza niego. Katalog montażu jest własnym, prywatnym montowaniem, żeby punkt nie propagował się pod inną nazwą tego samego
  dysku (`/danaco` obok `/danaco-nexus`). Montowanie, odmontowanie (także automatyczne) i przywrócenie są w dzienniku akcji.
- „Przywróć” (przy wpisie w podglądzie kopii, w widoku pliku i w oknie Właściwości, zakładka Operacje) otwiera okno: co, skąd (data
  kopii), dokąd (domyślnie dawne miejsce: ta sama ścieżka bezwzględna, a dla dysku zamontowanego pod kilkoma nazwami dłuższa z nich,
  np. `/danaco-nexus` zamiast `/danaco`; można wskazać inny katalog) i co stanie się z obecną wersją.
  Obecna wersja nigdy nie jest nadpisywana: „Zastąp” wysyła ją do kosza serwera (gdy nakładka `rm` nie przeniosłaby jej do kosza,
  zastąpienie jest odrzucane), „Zachowaj obie” zapisuje wersję z kopii pod nową nazwą. Pliki krytyczne (sudoers, sshd,
  fstab, Caddy, jednostki systemd) i katalogi, w których leżą, wymagają osobnego potwierdzenia, także przy „Zachowaj obie”. Kopiowanie idzie przez `kopiowanie.kopiuj` (deskryptory katalogów,
  zdjęcie bitów SUID i SGID z kopii). „Porównaj z obecną wersją” pokazuje różnicę wiersz po wierszu (plik tekstowy do 2 MiB).
- Z agenta Veeam strona używa wyłącznie `backup list`, `point list`, `point mount`, `session list` i `session stop --id` sesji typu Mount
  (decyzja właściciela z 09.10; typ sprawdzany w `session list` tuż przed zatrzymaniem). `wywolaj_veeamconfig` odrzuca każde inne polecenie
  (`point restore`, `backup restore`, `job start`, `backup delete`, `mode reset`, zatrzymanie sesji kopii), zanim cokolwiek uruchomi.
  Samo `umount` nie kończy sesji montowania (zostaje FUSE w `/tmp/veeamflr` i urządzenia pętli), więc odmontowanie (przycisk, po
  bezczynności, przy zatrzymaniu usługi) zamyka też sesję montowania zapisaną w rejestrze; po przerwanym montowaniu sprzątanie zamyka
  tylko sesję montowania, której nie było przed nim.
- Montowanie wymaga na serwerze biblioteki FUSE zgodnej z agentem: Veeam 13.1.1.4 oczekuje libfuse3 3.16, a Ubuntu 26.04 ma 3.18.2.
  Od 09.10 obie maszyny mają libfuse 3.16.2 w `/opt/veeam/transport/libfuse3.so` (zwykły plik; dowiązania poza `/opt/veeam` agent
  odrzuca). Bez niej agent zgłasza „FUSE version mismatch: got 318, expected 316”, a strona pokazuje to jako „serwer ma bibliotekę FUSE
  w wersji 3.18, a agent oczekuje 3.16”. Aktualizacja agenta Veeam może zmienić oczekiwaną wersję.

**Strony i usługi firmy** (widok `#/strony`, moduły `strony.py`, `strony_cele.py`, `strony_sondy.py`, `strony_historia.py`,
`caddy_odczyt.py`, `dns_publiczny.py`; ustawienie `strony`, domyślnie wyłączone, włączone w plikach startowych danaco-nexus
i danaco-server):
- Cele powstają same: strony z konfiguracji Caddy tego serwera (`/etc/caddy/Caddyfile` i importy), porty poczty z rekordów MX
  domen (host MX wskazujący na ten serwer, porty 25, 465, 587, 993 plus `poczta_porty_dodatkowe`), domeny wskazujące na serwer
  bez witryny w Caddy (poziom informacji). Oczekiwany stan wynika z konfiguracji (przekierowanie całej witryny, hasło dla wszystkich,
  odpowiedź stała, domyślnie 200); wyjątki daje `nadpisania` (np. aplikacja za logowaniem odpowiadająca 302 albo 401). Ręcznie:
  `dodatkowe` (strona https, port tcp albo poczty), `wylaczone` (wzorce nazw). Grupy: `grupy` (wzorce nazw; domyślnie testowe
  `test.*`, `test-*`, `*.test.*` i poczta `mail.*`, `mta-sts.*`, `autoconfig.*`, `autodiscover.*`).
- Droga sprawdzania: każdy serwer sprawdza cele drugiego „z zewnątrz” (publiczny DNS z `1.1.1.1` i `8.8.8.8`, połączenie z
  publicznym adresem, bez 127.0.0.1) — ta droga decyduje o alarmach. Własne cele „lokalnie” (ten sam publiczny adres) są
  sprawdzane tylko wtedy, gdy drugi serwer nie ma ich świeżych wyników z zewnątrz (nie działa albo jego sprawdzanie utknęło) —
  inaczej oba serwery podwajałyby ruch w dziennikach Caddy i poczty — i wtedy dopiero dają alarm. Lista celów drugiego serwera
  idzie w jego stanie (sekcja `strony.cele`) i jest zapisywana w `data/`. Cykl co `co_ile_s` (120 s), do `rownolegle` (6) zapytań naraz.
- „Sprawdź teraz” (`strony_na_zadanie.py`, odczyt zarządzania `strona-sprawdzenie` z `{"id"}`): strona wysyła je do drugiego serwera (jak droga z zewnątrz), a gdy ten
  nie odpowiada, do serwera celu. Serwer bierze cel z własnego ostatniego stanu (`strony.cele` w `stan.json`), więc sprawdza tylko to, co i tak sprawdza w cyklu, i ocenia
  wynik tą samą sondą (`strony_sondy`), jednorazowo i bez powtórek; wynik nie zmienia historii dostępności, liczników potwierdzeń ani alarmów.
- Strona: GET `/` z User-Agent `danaco-diagnostic`, bez podążania za przekierowaniami, treść czytana tylko przy oczekiwanym
  fragmencie (`tresc`); kod, czas, certyfikat (dni, nazwa, zaufanie), zgodność DNS z adresami serwera (`dopuszczone_sieci_dns`
  dla sieci pośredniczących). Poczta: połączenie, powitanie, TLS albo STARTTLS z ważnym certyfikatem; połączenia z jednym serwerem
  poczty co `odstep_poczty_s` (0,3 s), bo Stalwart przyjmuje z jednego adresu najwyżej 5 połączeń na sekundę.
- Alarm: nieudane sprawdzenie jest powtarzane (`ponowienia`), awaria wymaga `potwierdzenia` (2) kolejnych cykli, uwaga —
  `potwierdzenia_uwagi` (3). Krytyczny: strona albo usługa nie działa; ostrzeżenie: certyfikat poniżej 14 dni, odpowiedź wolniejsza
  niż 8 s, inny kod niż oczekiwany; informacja: cele testowe, zaparkowane i domeny bez witryny. Od `prog_skupienia` (4) krytycznych
  alarmów jednego serwera powstaje jeden zbiorczy. Alarm znika sam po powrocie, a e-mail o krytycznym wysyła `powiadomienia_alarmow`
  z serwera naprawczego (dziś danaco-server); danaco-nexus tylko odczytuje własny stan i niczego nie wysyła.
- Historia: `data/strony-historia.json` (liczniki godzinowe, przerwy z czasem trwania, szereg czasów odpowiedzi do wykresu).
  Zapis atomowy co 10 min (`INTERWAL_ZAPISU_S`), od razu po zmianie stanu celu (otwarcie i zamknięcie przerwy) oraz przy
  zatrzymaniu usługi, więc restart nie gubi przerw.
- Stan: sekcja `strony` w `/api/stan` jest zwięzła (cele i bieżący stan wyników z dostępnością); szereg czasów odpowiedzi i przerwy
  niesie osobna trasa `/api/strony/szczegoly`, bo wykres i lista przerw zwiększały odpowiedź `/api/stan` o połowę.

**Dostęp** (obszar `#/serwer/<serwer>/dostep`, moduły `dostep.py`, `klucze_ssh.py`, `dostep_tunel.py`): przywracanie dostępu do serwerów
jednym przyciskiem. Stan: klucze `authorized_keys` kont root i danaco-official (odciski i opcje, bez treści kluczy), ustawienia sshd
(`sshd -t`, nasłuch na porcie 22, jednostki `ssh.socket`/`ssh.service`, pliki `sshd_config.d` z „danaco” w nazwie), tunel `danaco-vrack`
(uzgodnienia z drugim serwerem, odpowiedź SSH komputera właściciela w tunelu), ostatnie połączenie roota po SFTP z dziennika sshd
(dyski sieciowe komputera) i liczba odblokowanych sesji Claude. Wzorzec zapisuje właściciel przyciskiem „Zapamiętaj obecny dostęp jako
wzorzec” (plik `<sekrety>/wzorzec-dostepu.json`, root 0600, osobny na każdym serwerze; tylko klucze publiczne i
ustawienia; podgląd skutków przed zapisem). `POST /api/dostep/sprawdz {"serwer"}` pokazuje różnice (tylko odczyt, bez wpisu w
dzienniku napraw); akcje `zapamietaj-wzorzec-dostepu`, `przywroc-dostep`, `przywroc-klucze-ssh`, `uruchom-ponownie-tunel` i
`usun-obcy-klucz` idą zwykłym trybem napraw (token, opis skutków, dziennik). Akcja `dodaj-klucz-ssh` dopisuje wklejony klucz publiczny na koniec pliku
`authorized_keys` konta root albo danaco-official: jeden wiersz (do 4096 znaków, bez znaków sterujących), rozbiór własny i `ssh-keygen -l -f` na tej samej treści (odcisk musi być zgodny), odmowa dla
klucza już obecnego; zapis atomowy z zachowaniem właściciela i praw, po zapisie sprawdzenie, że klucz jest w pliku (inaczej plik wraca do poprzedniej treści); wysokie ryzyko w oknie potwierdzenia.
Klucz jest poza wzorcem, więc „Sprawdź dostęp” pokazuje go jako obcy do czasu zapamiętania wzorca. Stan niesie ścieżki (`plik`, `katalog_ssh` kont i `sshd.katalog`), z których strona robi elementy
ścieżki: plik kluczy, katalog `.ssh`, katalog `sshd_config.d` i jego pliki otwierają się w eksploratorze i podglądzie. Przywracanie naprawia tylko różnice, zapisuje pliki
atomowo (właściciel i prawa 600/700, 644 dla sshd), przed przeładowaniem sshd sprawdza `sshd -t`, używa `reload`, a przy błędzie
przywraca poprzednią treść z pamięci operacji (bez kopii na dysku). Obcych kluczy nie usuwa; usuwa je wyłącznie `usun-obcy-klucz`
(z własnym oknem o wysokim ryzyku; odmawia dla klucza ze wzorca, dla jedynego klucza konta, gdy po usunięciu nie zostałby żaden klucz ze wzorca
i dla klucza użytego przy ostatnim logowaniu roota). Pliki kont są otwierane bez podążania za dowiązaniami symbolicznymi (katalog domowy, `.ssh`
i `authorized_keys`, operacje względem deskryptora katalogu); dowiązanie kończy się czytelną odmową, bo usługa działa jako root. Tunel: `networkctl reload`, a gdy brak uzgodnienia —
`ip link del` i ponowny `reload`; systemd-networkd nie jest restartowany. „Odblokuj Claude” nie istnieje celowo: odblokowanie sesji wymaga
hasła wpisanego przez właściciela w czacie (`/haslo`); strona pokazuje tylko, czy hasło jest ustawione i ile sesji jest odblokowanych.
Jednostka ma dodatkowo `ReadWritePaths=-/etc/ssh/sshd_config.d`.

**Zadania zaplanowane** (obszar `#/serwer/<serwer>/zadania`, moduły `zadania.py`, `harmonogram.py`, `zadania_szczegoly.py`, `akcje_zadan.py`): każda próbka czyta `systemctl show` timerów (załadowanych i zainstalowanych, także wyłączonych, bo po `disable` znikają z pamięci systemd) i ich usług oraz `list-timers`. Harmonogram z `OnCalendar` i `On…USec` jest opisany po polsku („codziennie o 21:45 UTC (23:45 w Polsce)”, „co 10 minut”, „w pierwszą niedzielę miesiąca”); wyrażenia spoza obsługi wracają jako „według harmonogramu: …”. Zadania Danaco są na stronie od razu, systemowe zwinięte. Historia przebiegów i dziennik ostatniego przebiegu idą z `journalctl` na żądanie (wpisy menedżera systemd po `MESSAGE_ID`, `INVOCATION_ID`, `UNIT_RESULT`), z maskowaniem sekretów. Zadania krytyczne (wyłączenie ma w oknie opis skutku, bez blokady): kosz (bez niego dysk zapełnia się usuniętymi plikami), kopie zapasowe, certyfikaty, rotacja dzienników, aktualizacje i sprzątanie systemu, kontrole i monitory Danaco, sama diagnostyka — wyłączenie któregokolwiek po cichu pogarsza bezpieczeństwo lub grozi utratą danych, a właściciel nie przywróci go sam.

**Aktualizacje systemu** (obszar `#/serwer/<serwer>/aktualizacje`, moduł `aktualizacje.py`): liczby „Bezpieczeństwa”, „Wszystkie” i
„Restart”, tabela pakietów, przyciski „Zainstaluj poprawki bezpieczeństwa”, „Zainstaluj wszystkie”, „Sprawdź teraz” i „Uruchom
ponownie serwer”, postęp i wynik ostatniej instalacji (ostatnie 12 wierszy dziennika), wynik ostatniego przebiegu automatycznych
aktualizacji. Źródła danych:
- lista: symulacja `apt-get -s upgrade --with-new-pkgs` (wiersze `Inst`; format opisany w apt-get(8), w odróżnieniu od `apt list`,
  którego wyjście apt uznaje za niestabilne) uruchamiana przez `systemd-run`, poza sandboxem usługi: pod `ProtectSystem`
  i `PrivateTmp` apt przestaje stosować etapowe wydawanie i pokazałby 23 pakiety zamiast 17. Druga symulacja z
  `APT::Get::Always-Include-Phased-Updates=true` daje wersje pakietów wstrzymanych (`etapowe`); pakiety zatrzymane z powodu zależności
  (sekcja „kept back”) mają `zaleznosci` i nie mają wersji. Poprawka jest „bezpieczeństwa”, gdy jej wersja jest w archiwum `*-security`
  (także ESM). Odczyt co 30 min i od razu po zmianie `/var/lib/dpkg/status` albo `update-success-stamp`;
- restart: plik `/var/run/reboot-required` (data pliku = od kiedy) i `.pkgs` (powody);
- zajęty apt: `/proc/locks` porównany z plikami blokad dpkg i apt, bez zakładania własnej blokady (która mogłaby przerwać instalację);
- automatyczne aktualizacje: `/var/log/unattended-upgrades/unattended-upgrades.log` — przebieg zaczyna wiersz „Initial blacklist”, wynik
  wynika z poziomu `ERROR` i wierszy „Packages that will be upgraded” oraz „No packages found that can be upgraded unattended”, bo te
  wiersze są po angielsku także przy polskim języku systemu, a komunikaty końcowe są tłumaczone; przebieg bez żadnego z nich (pobieranie
  paczek na zapas przez `apt-daily`, przebieg w toku) nie jest liczony;
- `pierwsza_poprawka_od`: apt nie zna daty publikacji, więc usługa zapisuje, kiedy po raz pierwszy zobaczyła każdą poprawkę
  bezpieczeństwa (`<sekrety>/aktualizacje-widziane.json`; wpisy zainstalowanych znikają).

Instalacja to osobne zadanie systemd `danaco-diagnostic-aktualizacja` (`systemd-run --collect`, polecenie `danaco-diagnostic aktualizuj
<sprawdz|bezpieczenstwa|wszystkie>`), więc nie przerywa jej ani restart usługi diagnostyki, ani zamknięcie strony. Zadanie działa nieinteraktywnie
(`DEBIAN_FRONTEND=noninteractive`, zachowanie bieżących plików konfiguracyjnych), z `NEEDRESTART_MODE=l`: instalator tylko wypisuje usługi do
ponownego uruchomienia i nie restartuje ich w ciągu dnia (pakiety, których skrypty instalacyjne same restartują swoje usługi, robią to nadal).
Dziennik i wynik (`aktualizacja.log`, `aktualizacja.json`) leżą w `katalog_stanu`; po restarcie serwera znikają razem z `/run`.
Stan „trwa” bez aktywnej jednostki (np. po restarcie) jest błędem „przerwana”. Naraz działa jedno zadanie (nazwa jednostki, blokada w usłudze,
sprawdzenie blokad apt); gdy apt jest zajęty, odpowiedź to `cel-niedozwolony` z komunikatem „Trwa inna instalacja, spróbuj za kilka minut.”
Dlaczego `upgrade --with-new-pkgs`, a nie `dist-upgrade`/`full-upgrade`: metapakiet jądra (`linux-generic`) wymaga nowego pakietu
`linux-image-*`, więc zwykły `upgrade` zostawiłby jądro bez zmian, a `--with-new-pkgs` nie usuwa żadnych pakietów. Poprawki
bezpieczeństwa instaluje `unattended-upgrade`, bo respektuje te same ustawienia i źródła (`Allowed-Origins`) co nocny przebieg,
w tym pakiety zależne (może też usunąć stare jądra, jak co noc). Na danaco-nexus package-guard przepuszcza nowe pakiety
instalowane przez `unattended-upgrade` i `apt-get upgrade` bez nazw pakietów (oba polecenia zadania); gdyby jednak odmówiła, zadanie kończy się
błędem z przyczyną „Package-guard serwera nie pozwolił zainstalować nowych pakietów: …”. Po restarcie serwera, na którym działa strona
(danaco-server), sesje logowania znikają (leżą w `/run`) i trzeba zalogować się ponownie.

**Powiadomienia o alarmach** (`powiadomienia_alarmow.py`, tylko serwer naprawczy): alarm krytyczny albo
brak łączności z serwerem po 3 min trwania daje e-mail do właściciela i push na jego urządzenia, przypomnienie co 24 h. Każdy
kanał ma własny stan wysyłek (`powiadomienia-alarmow.json` dla poczty, `powiadomienia-alarmow-push.json` dla push, oba w
`<sekrety>/`), więc restart usługi nie powtarza powiadomień, a awaria jednego kanału nie wstrzymuje
drugiego. Trwające wyciszenia alarmów są zapisane w `powiadomienia-alarmow-wyciszone.json` (też w `<sekrety>/`), żeby alarm, który zniknął
w czasie wyciszenia, nie dał po restarcie usługi wiadomości „Wróciło do normy”. Nowy rodzaj alarmu krytycznego dodaje się tylko w `_aktualne`; trafia wtedy do obu kanałów.

**Powiadomienia push** (`powiadomienia_push.py`): Web Push z biblioteką `cryptography` i biblioteką standardową — szyfrowanie
treści `aes128gcm` (RFC 8291, wektor testowy z dodatku A RFC jest w testach), podpis VAPID (RFC 8292, token ES256 ważny
12 h), żądanie HTTPS z serwera naprawczego do usługi push przeglądarki (Google FCM, Apple, Mozilla, Microsoft; inne adresy są
odrzucane, połączenie tylko z publicznym adresem IP, bez przekierowań i proxy). Odpowiedź 404 albo 410 oznacza wygasłą subskrypcję i usuwa urządzenie z profilu. Treści push nie ma w
dzienniku; w dzienniku akcji są wpisy `powiadomienia-push` (dodano, odnowiono, usunięto, próba).
Od 19.10.2026 (R-12): wygasła subskrypcja trafia na listę `powiadomienia_wygasle` profilu (nazwa, kiedy, kod; bez adresu), do
dziennika jako błąd i e-mailem do właściciela z instrukcją odnowienia; strona pokazuje ją w „Telefon i powiadomienia”. Edge na
Windows (WNS) i Chrome zmieniają adres subskrypcji bez zdarzenia `pushsubscriptionchange`, dlatego strona po zalogowaniu (cykl
odświeżania, najwyżej co 10 min) porównuje subskrypcję przeglądarki z listą usługi i, gdy urządzenie miało powiadomienia i zgoda
przeglądarki trwa, sama ją tworzy albo zgłasza od nowa (`odnowienie: true`; subskrypcji już odrzuconej kodem 410 nie wysyła
ponownie). Odpowiedź 429 albo 503 wstrzymuje wysyłkę na to urządzenie na czas z `Retry-After` (bez niego 60 s, potem dwa razy
dłużej, najwyżej godzinę); w tym czasie kanał push czeka, a alarm idzie po końcu wstrzymania. Odmowa trafia do dziennika z kodem,
nagłówkami diagnostycznymi usługi push (`Retry-After`, `X-WNS-*`, `MS-CV`) i początkiem treści odpowiedzi.

**Awarie usług** (R-13–R-15, 19.10.2026): wpis `awaria: <jednostka> (wynik: …)` z `danaco-notify` (cel `OnFailure=` wszystkich usług
produkcyjnych obu serwerów, e-mail wysyła sam skrypt) jest alarmem krytycznym przez godzinę od ostatniego wpisu (e-mail i push
z panelu), potem ostrzeżeniem do końca doby; wynik `success` (system zdążył uruchomić usługę) od razu ostrzeżeniem, jednostki
próbne `danaco-proba-*` tylko informacją. Pętla restartów (stan auto-restart od 5 prób) jest alarmem krytycznym, a pętla, w
której usługa po starcie chwilę działa, daje alarm krytyczny `usluga:<jednostka>:restarty` z przyrostu licznika NRestarts
(co najmniej 5 w ciągu godziny; identyfikator stały przez całe okno, więc alarm nie miga między próbkami). Kontener w pętli
restartów też jest alarmem krytycznym.

**Serwer wyłączony**: pole `wylaczony` sąsiada w ustawieniach, `POST /api/serwery/wylacz {"nazwa","wylaczony"}` (przyciski
„Oznacz jako wyłączony” i „Włącz kontrolę” na stronie serwera); wyłączony serwer nie jest odpytywany, nie daje alarmów ani
e-maili, na pulpicie ma kafelek „Wyłączony”.

**Akcje na innym serwerze**: hasło sprawdza tylko serwer naprawczy, a naprawy własnego serwera wykonuje on lokalnie. Po sprawdzeniu wysyła polecenie `{"akcja", "cel", "tryb": "przygotuj"|"wykonaj",
"zlecil", "czas", "nonce"}` (JSON z posortowanymi kluczami) z nagłówkiem `X-Danaco-Diagnostic-Podpis: HMAC-SHA256(klucz, treść)` — HTTP przez
tunel danaco-vrack, a gdy nie działa, zapasową drogą SSH (opis niżej) jako `sudo danaco-diagnostic wykonaj-podpisane`. Odbiorca sprawdza podpis, okno ±30 s, jednorazowość
`nonce` (plik z blokadą) i nadawcę (tylko serwer naprawczy), po czym waliduje cel na własnych danych. Serwer naprawczy nie przyjmuje poleceń od innych.

**Zapasowa droga SSH**: gdy HTTP przez tunel danaco-vrack nie przechodzi, usługa czyta stan sąsiada i wysyła polecenia przez SSH. Tożsamość konta
z `ssh_konto` nadaje `setpriv --reuid … --regid … --init-groups` (nie `runuser`, który co próbę otwierałby sesję PAM i zaśmiecał dziennik
wpisami `pam_unix(runuser) session opened/closed`). Wszystkie wywołania idą przez jedno trwałe połączenie: proces `ssh -N` z
`ControlMaster=yes` jest dzieckiem usługi, a jego gniazdo leży w `/run/danaco-diagnostic/ssh-<konto>/<serwer>` (katalog 0700, właściciel
konta SSH); pojedyncze polecenia dołączają się z `ControlMaster=no`. Jednostka wymaga więc `setpriv` (util-linux), zachowania
`CAP_SETUID`/`CAP_SETGID` (bez `NoNewPrivileges=yes`) i dostępu do katalogu domowego konta (bez `ProtectHome`), bo `ssh` czyta `~/.ssh`.

### Odwiedziny
Zbieranie działa na każdym serwerze z `odwiedziny.wlaczone`: wątek `odwiedziny` co `co_ile_s` czyta nowe wpisy dzienników Caddy
(`/<serwer>/danaco-services/logs/<projekt>/<etap>/caddy/*.access*.log` i `.log.gz`, także pliki `*-przed-*`), a przy pierwszym uruchomieniu całą
historię. Plik dziennika jest rozpoznawany po skrócie pierwszego wiersza, a pozycja liczy bajty treści po rozpakowaniu, więc rotacja,
zmiana nazwy i kompresja nie dublują wpisów. Plik `.gz` jest czytany jednym strumieniem (nie od początku przy każdej porcji), a jego rozmiar
liczy się z rozpakowanego strumienia, bo pole ISIZE zaniża go powyżej 4 GiB; archiwum urwane w trakcie pakowania daje wpisy do miejsca urwania.
Błąd odczytu pliku trafia do dziennika i plik wraca w następnym przebiegu, a błąd przy obróbce wizyt wycofuje całą porcję.
Dane trafiają do `data/odwiedziny/odwiedziny.sqlite` (tryb WAL, katalog 0700 root).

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
  odsłonami w tempie ponad 10 na minutę; (4) **centrum danych** po numerze ASN (`sieci_centrow_danych.py`) — z mocnym dowodem przeglądarki ma rodzaj „automat z chmury z przeglądarką”
  (dawniej „możliwy człowiek przez VPN”; zasada niewliczania do ludzi bez zmian); (5) rozstrzyga **dowód przeglądarki**. *Mocny* (kolumna `zasoby`): pobranie pliku CSS, JS, obrazu, fontu albo manifestu,
  odpowiedź 304 na taki plik albo pomiar `/_o` z czasem większym od zera. *Słaby* (kolumna `nawigacja`): sam nagłówek `Sec-Fetch-Dest: document` z `Sec-Fetch-Mode: navigate` albo odpowiedź 304 na dokument;
  wpisują go także narzędzia pobierające strony. Ludzie to wizyty z mocnym dowodem, których nie wyłączyła żadna wcześniejsza reguła. **Wizyty niepewne** (rodzaj `niepewny`, powód w nazwie): (a) *zagraniczne wejście bezpośrednie*
  — kraj inny niż Polska, bez odsyłacza i kampanii, pierwszy język przeglądarki inny niż polski, bez pomiaru i bez powrotu (ta sama przeglądarka — adres i User-Agent — z drugą wizytą); także przy mocnym dowodzie;
  (b) *tylko nagłówek nawigacji* — słaby dowód bez mocnego; (c) *wiele odsłon bez dowodu przeglądarki* — więcej niż trzy odsłony bez żadnego dowodu. **Dowód pośredni** zastępuje mocny tam, gdzie pliki strony nie trafiają do dziennika (wpis `zmiany_zrodla` z `bez_zasobow`, dziś Cloudflare przed e-kancelaria.app od 2026-10-07): kliknięcie reklamy Google (`gclid`, `gbraid`, `wbraid`) z polskiej sieci niebędącej centrum danych i z polskim językiem. Wizyta z najwyżej trzema odsłonami bez żadnego dowodu to
  **prawdopodobny automat**. Niepewni mają osobną liczbę obok odwiedzin (kafel „Niepewni”, zestawienie „Wizyty niepewne”, filtr „Niepewni” na liście wizyt) i nie są w żadnej sumie ludzi ani robotów.
  Wejścia bez odsyłacza spoza Polski i Unii, po których gość nie wrócił, a które mają polski język albo pomiar, trafiają do zestawienia „Ruch do sprawdzenia” (ludzie, bez wykluczania).
- **Źródła**: identyfikatory kliknięcia (`gclid`, `gbraid`, `wbraid`, `fbclid`, `msclkid`) mają pierwszeństwo przed `utm_*`; `utm_source` z płatnym `utm_medium` (cpc, ppc, paid…) o wartości google, facebook albo bing
  jest sprowadzany do nazwy systemu reklamowego, więc ta sama kampania Google Ads to jedna pozycja źródła „Google Ads”. `utm_campaign` jest szczegółem w osobnym zestawieniu „Kampanie” (kolumna `kampania`, wymiar `kampania`).
- **Hierarchia domen** (`odwiedziny_domeny.py`, ustawienia `odwiedziny.*`): grupa hosta to kolejno testowa (wzorce i etapy), alias (lista `aliasy`), zaparkowana, techniczna, witryna (lista `witryny`), a reszta usługa.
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
  odwiedziny wysyłanych drugiemu serwerowi, a ten dopisuje ją do swojego pliku (zbieracz drugiego serwera czyta ją w następnym przebiegu).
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
`niepewni`, `roboty`, `proby` (roboty bez odsłony), `wszyscy`. Dane drugiego serwera przychodzą przez SSH poleceniem `sudo danaco-diagnostic odwiedziny <zestawienie> -`
(parametry jako JSON w pierwszym wierszu standardowego wejścia, nie w argumentach; bez nowego portu); gdy nie odpowie, odpowiedź zawiera `serwery_bez_danych`.

### Repozytorium konfiguracji (`/<serwer>/danaco-config`)
Podgląd całych plików z różnicami gita, historia, edycja z zatwierdzeniem, cofnięcie i wdrożenie dla repozytorium konfiguracji, które każdy serwer ma
w `/<serwer>/danaco-config` (jedno repozytorium z katalogami `danaco-server-config`, `danaco-code-cli-config` i `danaco-mcp-config`; narzędzia wdrożenia i testów obsługiwane są dla dwóch pierwszych). Interfejs to widok `#/serwer/<serwer>/konfiguracja` (opis w rozdziale „Danaco Config”, część „Interfejs”); moduły: `git_repozytorium.py` (wspólne operacje git), `repozytorium_konfiguracji.py` (operacje),
`kontrola_skladni.py`, `wdrozenie_konfiguracji.py`. Operacje działają jako root na wskazanym serwerze (`danaco-diagnostic pliki konfig-<operacja> -`), każdy serwer ma
własne repozytorium. Wszystkie żądania: `POST`, JSON, wymagają sesji, pole `serwer`; ścieżki plików są względne wobec katalogu repozytorium
(np. `danaco-server-config/rules/serwer.md`). `secrets/`, `.git/` i pliki ignorowane przez git są niedostępne; ścieżki przez dowiązania symboliczne są odrzucane.

| Trasa | Pola | Wynik |
|---|---|---|
| `/api/konfiguracja/stan` | | `galaz`, `glowa`, `zmiany` (niezatwierdzone, do 2000: `sciezka`, `rodzaj`, `w_indeksie`; `liczba_zmian`, `zmiany_obcieto`), `czysto`, `operacja_w_toku`, `przed_origin`, `za_origin`, `autor`, `katalogi` (z narzędziami wdrożenia i testów) |
| `/api/konfiguracja/pliki` | `rewizja` (skrót, nazwa albo `robocza`), `prefiks` | `pliki` (do 20 000), `obcieto` |
| `/api/konfiguracja/plik` | `sciezka`, `rewizja` (domyślnie `robocza`) | `tresc`, `rozmiar`, `zmieniono_ns` (dla `robocza`), `niezatwierdzony`, `rodzaj_kontroli`, `miejsca` (gdzie plik działa na serwerze według `deploy/manifest.tsv`: `dowiazanie` albo `kopia`), `ryzyka`, `katalog`, `wdrozenie`, `testy` (nazwy) |
| `/api/konfiguracja/historia` | `sciezka` (brak = całe repozytorium), `limit` (1–200, domyślnie 50), `pomin` | `wpisy` od najnowszej (`rewizja`, `rodzice`, `autor`, `email`, `czas`, `temat`, `sciezka` w tej rewizji, `zmiana`, `poprzednia_sciezka`, `przed_polaczeniem`), `wiecej`; śledzi zmianę nazwy i doklejanie historii sprzed scalenia poddrzewa |
| `/api/konfiguracja/zmiana` | `rewizja` | wpis rewizji z pełnym `komunikat` i `pliki` (zmiana, `dodane`, `usuniete`) |
| `/api/konfiguracja/roznica` | `sciezka`, `od` (domyślnie `HEAD`), `do` (domyślnie `robocza`), `od_sciezka`, `do_sciezka` (po zmianie nazwy), `kontekst` (brak = cały plik) | `rodzaj` (`zmieniony`, `bez-zmian`, `dodany`, `usuniety`, `binarny`), `dodane`, `usuniete`, `wiersze` (`t`: `=` bez zmiany, `+` dodany na zielono, `-` usunięty na czerwono, `~` ukryty przedział; `s` i `n` numery, `x` tekst), `bloki` (indeksy początków zmian), `od` i `do` (rewizja, ścieżka, `zmieniono_ns` roboczego) |
| `/api/konfiguracja/sprawdz` | `sciezka`, `tresc` | podgląd zapisu bez zmian: `kontrola` (składnia), `miejsca`, `ryzyka`, `wymaga_potwierdzenia`, `roznica` względem pliku roboczego |
| `/api/konfiguracja/zapisz` | `sciezka`, `tresc`, `komunikat`, `zmieniono_ns` (brak dla nowego pliku), `testy` (`true` albo lista nazw), `wdroz`, `potwierdzam`, `pomin_kontrole` | `status`: `zapisano` (`rewizja`, `galaz`, `kontrola`, `testy`, `wdrozenie`), `wymaga-potwierdzenia` (`ryzyka`), `testy-nieudane` (plik przywrócony) |
| `/api/konfiguracja/cofnij` | `rewizja`, `komunikat`, `testy`, `wdroz`, `potwierdzam` (pełny skrót) | `status`: `cofnieto` (nowa `rewizja`, `cofnieta`, `pliki`), `wymaga-potwierdzenia`, `testy-nieudane` |
| `/api/konfiguracja/wdroz` | `katalog`, `tryb` (`sprawdz` albo `wdroz`), `obszary` | wynik narzędzia katalogu: `ok`, `kod`, `wyjscie` (koniec, do 16 KiB), `czas_s`, `przekroczono_czas` |
| `/api/konfiguracja/testy` | `katalog`, `nazwy` | `ok`, `uruchomienia` (każde z `kod` i `wyjscie`) |

Zapis: kontrola składni (JSON, YAML, TOML, Python, bash, sh; błąd to `walidacja-nieudana` z numerem wiersza, `pomin_kontrole` wymaga `potwierdzam`), ocena
ryzyka z wykazu wdrożenia katalogu (plik dowiązany na serwerze działa od razu; plik krytyczny — sudoers, sshd, fstab, Caddy, jednostki — przechodzi sprawdzenie
programem narzędziowym; wzorce kluczy i tokenów w nowej treści) i potwierdzenie przez `potwierdzam` równe dokładnej ścieżce pliku, zapis względem deskryptora katalogu
(kontrola wersji `zmieniono_ns`), opcjonalne testy katalogu, zatwierdzenie jednego pliku (inne zmiany zostają) z autorem z ustawienia `konfiguracja_git`, opcjonalne wdrożenie
narzędziem katalogu (`danaco-config-wdroz --wdroz --obszar <plik>`, `deploy.sh`, `danaco-code-cli-wdroz --wdroz`). Niezaliczone testy albo błąd zatwierdzenia przywracają poprzednią
treść pliku; nieudane wdrożenie zostawia zatwierdzenie (wynik jest w odpowiedzi, a cofnięcie to osobne wywołanie). Cofnięcie to `git revert` jako nowe zatwierdzenie z opisem
„Cofnięta rewizja: <skrót>”; odmowa dla scaleń, pierwszej rewizji, rewizji spoza gałęzi, zmian w indeksie i niezatwierdzonych zmian w cofanych plikach, a konflikt
(`konflikt-cofniecia`) niczego nie zostawia. Odmowy: `konfiguracja-niedostepna`, `rewizja-niepoprawna`, `rewizja-nieznana`, `operacja-git-w-toku`, `galaz-odlaczona`,
`robocze-zmiany`, `cofniecie-niemozliwe`, `zmiana-w-trakcie` (druga zmiana w toku), `narzedzie-niedostepne`, `git-blad`, `dowiazanie` oraz kody eksploratora. Zapis, cofnięcie
i wdrożenie trafiają do dziennika akcji jako `pliki-zapisz` z polami celu `rodzaj` (`zapis`, `cofniecie`, `wdrozenie`), `repozytorium`, `rewizja` i `wdrozenie`. Caddy ogranicza
treść żądań do 64 KB, więc zapis większego pliku wymaga wpisu `/api/konfiguracja/zapisz` obok `/api/pliki/zapisz` w `diagnostyka.caddy`. Git działa bez haków, monitora
systemu plików, zewnętrznych programów różnic i konfiguracji użytkownika, a repozytorium z filtrami plików, sterownikami scalania lub programami różnic w konfiguracji jest odrzucane (`katalog-niebezpieczny`); zatwierdzenia są lokalne (wypchnięcie do GitHuba to osobny krok).

### Token weryfikatora (sesja tylko do odczytu)
Weryfikator (przeglądarka bezgłowa albo skrypt na tym samym serwerze) sprawdza strony produkcji z danymi bez hasła właściciela i bez możliwości zmian
(decyzja Danaco Official: token tylko do odczytu). Kod: `verifier_token.py`, `verifier_policy.py`, `verifier_redaction.py`, obsługa w `server.py`.

**Wydanie** (tylko lokalnie, na serwerze, na którym działa usługa; w usłudze nie ma trasy HTTP do wydawania ani odwoływania, a konto `danaco-diagnostic-remote`
nie ma tego podpolecenia na liście `remote-commands.tsv`):
```
TOKEN=$(sudo -n danaco-diagnostic verifier-token issue --minutes 20 --note "weryfikacja wydania")   # token tylko na standardowym wyjściu, raz
sudo -n danaco-diagnostic verifier-token list                                                      # identyfikatory, stany, czasy (bez tokenów i skrótów)
sudo -n danaco-diagnostic verifier-token revoke <identyfikator>                                    # albo: revoke --all
```
Polecenie uruchamia root albo konto usługi (właściciel katalogu stanu); inne konta dostają odmowę. Token ma 256 bitów losowych (`dvt1.` + 43 znaki), ważność
najwyżej 30 minut (domyślnie 30, `--minutes` 1–30, także przy odczycie, więc ręczna zmiana pliku jej nie wydłuży), najwyżej 10 ważnych naraz. Usługa trzyma tylko skrót
SHA-256 w `verifier-tokens.json` w katalogu stanu (`/run/danaco-diagnostic`, 0600, system plików w pamięci: tokeny znikają po restarcie serwera). Wydanie i odwołanie
trafiają do dziennika systemowego, a gdy plik miesięczny dziennika akcji już istnieje, także do Historii czynności.

**Uruchomienie weryfikacji.** Weryfikator łączy się z `http://127.0.0.1:<port>` (port z `settings.json`, zwykle 9180) i wysyła `Authorization: Bearer <token>`. Przeglądarka:
token wstawia się do `sessionStorage` strony przed jej załadowaniem, jak w scenariuszach konta próbnego:
```js
await context.addInitScript((t) => sessionStorage.setItem("danaco-diagnostic-sesja", t), token);
await page.goto("http://127.0.0.1:9180/#/");
```
Na każdym serwerze token wydaje się osobno i działa tylko w usłudze tego serwera (także na danaco-nexus, który nie jest serwerem napraw). Po wygaśnięciu albo odwołaniu strona
dostaje 401 `sesja-wygasla` i wraca do ekranu logowania. Przykładowy przebieg sprawdzony w Chromium: `tests/test_verifier_token_przegladarka.py` (z `DANACO_TESTY_PRZEGLADARKA=1`).

**Zasady sesji z tokenem** (kolejność kontroli w `Obsluga._obsluz`):
1. Źródło: tylko połączenie bezpośrednie z gniazda TCP z adresu `127.0.0.1` albo `::1`. Adres tunelu, każdy inny adres i połączenie przez gniazdo Caddy → 403 `verifier-local-only`.
   Przez Caddy token nie jest przyjmowany wcale, nawet gdy `X-Forwarded-For` wskazuje 127.0.0.1: adres pochodzi tam z nagłówka, którego wiarygodność zależy od konfiguracji Caddy;
   przy połączeniu bezpośrednim nagłówki serwera pośredniczącego są odrzucane, a adres nigdy nie pochodzi z nagłówków klienta.
2. Ważność: nieznany, wygasły albo odwołany token nie daje dostępu (trasy z sesją → 401 `sesja-wygasla`; trasy bez sesji, np. `/api/zdrowie`, działają jak bez tokenu); próba trafia do dziennika.
3. Metoda: `GET` i `HEAD` (HEAD bez treści, z `Content-Length` odpowiedzi GET). `PUT`, `PATCH`, `DELETE` i `POST` poza listą niżej → 403 `verifier-read-only`, zanim usługa sprawdzi trasę
   (w tym `/api/akcje/*`, zapisy edytora, kosz, naprawy, kolejka, logowanie, wylogowanie i `POST /api/sesja/aktywnosc`; strona po tej odmowie nie wylogowuje się).
4. Trasa GET z listy odczytów (`verifier_policy.EXACT_ROUTES`, `PREFIX_ROUTES`; domyślnie odmowa) → inaczej 403 `verifier-route-denied`. Zamknięte: treść plików (`/api/pliki/plik`, `/api/vms/wyniki/plik`,
   `/api/mail/zalacznik/plik`, `/api/cloud/obiekt/plik`, pliki skanów), asystent (rozmowy, instrukcje, ustawienia, głosy, diagnoza), ramka podglądu przeglądarki, trasy `…/lokalne` drugiego serwera.
5. Odpowiedzi JSON przechodzą przez filtr (`verifier_redaction.py`): wartości pod nazwami sekretnymi (hasło, sekret, token, `api_key`, `private_key`, `access_key`, `authorization`, `cookie`, `credential`, `signature`, `hmac`)
   i wzorce sekretów (klucze Stripe `sk_`/`rk_`/`whsec_`, `sk-…`, `ghp_…`, `github_pat_…`, `xox…`, `AKIA…`, JWT, `Bearer …`, klucz prywatny PEM, dane logowania w adresie URL) są zastępowane maską `•••`;
   pola opisujące sekret już zamaskowany przez program (`prefix`, `last4`, `length`, `sha256_8`…) zostają; adres e-mail w `/api/profile` jest maskowany. Błąd filtra → 500 `verifier-redaction-failed`, bez odpowiedzi.
   Filtr jest drugą warstwą po maskowaniu u źródła (stan, `model-accounts`, `dostepy`, Stripe, chmura, drukarka maskują sekrety same).
6. Dziennik: każde użycie (także odrzucone) zapisuje wpis `zdarzenie=token-weryfikatora` w dzienniku akcji i w dzienniku systemowym: czas, adres, wynik (`ok`, `odmowa:<kod>`, `blad:<kod HTTP>`),
   `cel.sciezka`, `cel.metoda`, `cel.kod_http` i identyfikator tokenu (12 znaków skrótu) w komunikacie. W Historii czynności: rodzaj „Logowania”, czynność „Token weryfikatora”.
   Token i nagłówek `Authorization` nie trafiają do żadnego wpisu.

**Trasy POST przyjęte dla tokenu** (`verifier_policy.POST_READ_ROUTES`; POST jest tam tylko dlatego, że żądanie niesie parametry; kryterium: kod obsługi i zlecana operacja nie zapisują na dysk, nie uruchamiają
poleceń zmieniających stan, nie przechodzą przez `akcje`, nie wydają tokenów ani biletów i nie zwracają treści plików, wiadomości, rozmów ani obiektów magazynów). Uzasadnienie każdej trasy jest w kodzie obok jej wpisu.
Treść żądania jest wczytywana i sprawdzana przed obsługą (`odczyt` z listy, ścieżki bez `..` i bez katalogu punktu kopii `backup-points/montaz`, w którym odczyt odnotowuje czynność):
`/api/tasks/details`; `/api/zarzadzanie/odczyt` tylko z `odczyt` z listy `MANAGEMENT_READS` (konta, zapora, witryny, montowania, pomiar-wynik, procesy, kontenery-montowania, alarmy-historia, aktualizacje-historia, kopie-sesje,
kopie-sesja-dziennik, agenci-modelu, config-raport, config-programy, config-publikacja, config-hooki-statystyki, config-synchronizacja, projekty-lista, projekt-szczegoly, repozytoria-lokalne, activity-log, connectivity-*, logowania, sesje-dodatki);
`/api/trash/lista`, `/api/trash/rozmiar`; `/api/pliki/lista`, `/api/pliki/properties`, `/api/pliki/properties/rozmiar`, `/api/pliki/permissions/odczyt`, `/api/pliki/historia`; `/api/mail/przeglad`, `/api/mail/domena-dns`, `/api/mail/cloudflare`;
`/api/backup-restore/zrodla`, `/punkty`, `/historia`; `/api/konfiguracja/stan`, `/pliki`, `/historia`; `/api/connectivity/tunnel`, `/terminals`; `/api/shared-files/overview`.
Celowo zamknięte (403 `verifier-read-only`): treść plików, wiadomości i różnic (`pliki/tekst`, `pliki/pobierz`, `pliki/search`, `file-editor/state`, `konfiguracja/plik|roznica|zmiana`, `mail/foldery|wiadomosci|wiadomosc|zalacznik`,
`backup-restore/podglad`), operacje, które mogą zamontować punkt kopii albo wydać token podglądu (`backup-restore/drzewo|porownaj|szukaj|przywroc-plan`, `backups/punkt/*`, `pliki/permissions/podglad`), odczyty zlecające zadanie albo żądanie sieciowe
(`zarzadzanie/odczyt` z `pomiar-start`, `strona-sprawdzenie`, `caddy-sprawdzenie`), dzienniki i przebiegi sesji (`dziennik`, `kontener-dziennik`, `sesja-opis`, `sesja-przebieg`, `sesje-claude`), `tokeny-github`, odczyty git oraz `connections/testuj`, `releases/check`, `access/sprawdz`, `danaco-config/podglad*`.
Nowa trasa POST jest dla tokenu zamknięta, dopóki nie trafi na listę z uzasadnieniem; `test_verifier_token.py` sprawdza, że każda inna trasa POST z tabeli tras daje 403.

**Uwagi bezpieczeństwa.** Token jest równoważny odczytowi całego panelu (stany, odwiedziny, sprzedaż, konfiguracja, dziennik czynności), więc wydawaj go na czas weryfikacji i odwołuj po niej (`revoke --all`); nie wpisuj go w argumenty
poleceń widoczne na liście procesów (czytaj z pliku 0600 albo ze zmiennej środowiska procesu). Nie zapisuje się go nigdzie poza standardowym wyjściem polecenia. Skrót w katalogu stanu nie pozwala odtworzyć tokenu;
po restarcie serwera wszystkie tokeny przestają działać. Filtr pól nie obejmuje sekretów wpisanych wolnym tekstem pod nieoczywistą nazwą (poza wzorcami wyżej): treści instrukcji i dziennika odczytów zarządzania to tekst właściciela.
Strony, których odczyty są żądaniami POST spoza listy (treść plików, wiadomości, różnice, drzewo kopii), nie dostaną danych — to zamierzone.

### Kody błędów
`verifier-read-only`, `verifier-local-only`, `verifier-route-denied` (403), `verifier-redaction-failed` (500) — token weryfikatora (wyżej); `zle-haslo`, `haslo-nieustawione`, `haslo-zablokowane` (423), `bilet-niewazny` (410), `token-niewazny`, `cel-niedozwolony` (komunikat
= powód), `cel-zmienil-sie`, `proces-zakonczony` (proces z listy zakończył się sam: nie ma już procesu o tym numerze; okno zamiast błędu pokazuje informację i odświeża listę), `numer-przejety` (proces z listy zakończył się, a jego numer dostał inny program; ten sam sposób pokazania, komunikat nazywa nowy program, niczego nie kończy; tożsamość sprawdza świeży odczyt `/proc/<pid>/stat`, nie stan ze strony), `akcja-nieznana`, `serwer-nieznany`, `serwer-niedostepny`, `akcje-niedostepne`, `blad-wykonania`, `zle-zadanie`,
`zrodlo-niedozwolone`, `stan-niegotowy`, `sesja-wygasla` (401: brak, wygasła albo obca sesja logowania),
`logowanie-wygaslo` (401: minął czas na drugi krok), `kod-zly`, `kod-niewazny`, `kod-limit`, `klucz-niepoprawny`,
`poczta-niedostepna`, `dane-niepoprawne`, `nazwa-niepoprawna`, `adres-niepoprawny`, `konto-niepoprawne`,
`nazwa-zajeta`, `dodawanie-trwa`, `zadanie-nieznane`; eksplorator: `sciezka-niepoprawna`, `nazwa-niepoprawna`, `nie-ma`,
`nie-katalog`, `nie-plik`, `istnieje`, `plik-zmieniony`, `plik-binarny`, `za-duzy`, `brak-dostepu`, `sciezka-chroniona`,
`usuwanie-nieudane`, `przerwane`, `blad-systemu`, `to-samo-miejsce`, `cel-w-zrodle`, `limit-wpisow`, `limit-czasu`; kosz: `poza-koszem`, `kosz-tylko-odczyt`, `sciezka-w-koszu`, `wpis-zniknal`,
`brak-miejsca`, `kopiowanie-nieudane`; repozytorium konfiguracji: `konfiguracja-niedostepna` (503), `rewizja-niepoprawna`, `rewizja-nieznana` (404), `operacja-git-w-toku`, `galaz-odlaczona`, `robocze-zmiany`, `cofniecie-niemozliwe`, `konflikt-cofniecia`, `przywrocenie-nieudane`, `narzedzie-niedostepne` (503), `git-blad`, `dowiazanie`, `zmiana-w-trakcie`; powiadomienia: `push-niedostepny` (503), `subskrypcja-niepoprawna`, `limit-subskrypcji`.

## Danaco Config (zaplecze zakładki)
Zaplecze zakładki Danaco Config (temat Narzędzia): niezależny wykaz uruchomień Claude na obu serwerach, rejestr miejsc Code CLI jako dane,
porównanie stanu faktycznego z konfiguracją, dane wersji Code CLI oraz odczyt i bezpieczny zapis konfiguracji miejsc. Interfejs (zakładka i widok repozytorium) jest zbudowany z komponentów na tym API (opis w części „Interfejs” niżej); moduły mają przedrostek `config_` (opis w `app/danaco_diagnostic/README.md`). Treści
miejsc (tożsamość, zasady, instrukcje) program nie zawiera: właściciel wpisuje je w polach i sekcjach, a program je zapisuje w repozytorium.

**Źródła prawdy.** Rejestr miejsc to pliki `danaco-<projekt>/<miejsce>/profile.json` i `tresc/*.md` w `<korzen>/danaco-code-cli-config`
(`danaco_config.korzen`); konfiguracja złożona, odcisk (`odcisk.json`), wiersz polecenia (`polecenie.json`) i `stan-automatu.json` leżą
w magazynie Code CLI serwera (`danaco_config.magazyn`). Format jest umową z `danaco-code-cli` (to samo wypisują `danaco-code-cli miejsca`
i `polecenie`), więc program czyta pliki wprost, a składanie i walidację zawsze zleca `danaco-code-cli`. Wyjątki od zasady Code CLI:
pole `wyjatek` w pliku miejsca oraz plik `danaco-code-cli-config/wyjatki.json` (lista `{nazwa, rodzaj, powod, zatwierdzono, sciezki[]}`;
wyjątki całych projektów bez miejsca w rejestrze, np. Nexus 2.0 z decyzji R6).

**Wychwytywanie uruchomień** (`config_przechwytywanie.py`, `config_rozpoznanie.py`, `config_uruchomienia.py`; na każdym serwerze, niezależnie
od rejestru i agentów). Dwie warstwy: (1) zdarzenia jądra z konektora procesów (`NETLINK_CONNECTOR`, `PROC_EVENT_EXEC`/`EXIT`) — jądro zgłasza
każdy `exec`, więc kilkusekundowe uruchomienie (np. `claude --version`) nie umyka między próbkami; zaraz po zdarzeniu usługa czyta
`/proc/<pid>/{exe,cmdline,environ,cgroup,cwd,root}`; (2) przegląd `/proc` co 5 s jako siatka bezpieczeństwa (procesy z czasu, gdy usługa nie
działała, przepełnienie bufora gniazda, brak uprawnień do konektora — wtedy `tryb` to `skan` i statystyki mówią, że krótkie procesy mogą
umknąć). Odrzucone: `auditd` (pakiet spoza listy dozwolonych i zmiana `/etc/audit`) oraz eBPF/`bpftrace` (osobna usługa i ładowanie
programów do jądra, bez zysku względem konektora). Rekord uruchomienia: konto, binarka (rodzaj `code-cli`/`aplikacja-claude`/`standardowa`/`npm`/
`sdk`/`inna`, wersja, etap), flagi (model, wysiłek, tryb uprawnień, `--setting-sources`, `--settings`, narzędzia, MCP, instrukcja), polecenie
(sekrety zamaskowane), katalog roboczy, jednostka systemd, projekt, kategoria (`miejsce`, `asystent`, `wlasciciel-aplikacja`, `wlasciciel-terminal`,
`aplikacja`, `podagent`, `proba`, `informacyjne`, `inne`), miejsce z rejestru (ze ścieżek plików złożonych i ze zmiennej `DANACO_PROFILE`,
z oznaczeniem sprzeczności), zmienne środowiska z przedrostków `CLAUDE*`, `ANTHROPIC_`, `DANACO_`, `DISABLE_`, `MCP_` (bez nazw z TOKEN, KEY,
SECRET, PASSWORD, CREDENTIAL), sposób uwierzytelnienia (`token-oauth`, `klucz-api`, `nieznane` — po samych nazwach zmiennych) i skrót
polityki widzianej przez proces. Dziennik: `data/danaco-config/uruchomienia/RRRR-MM-DD.jsonl` (0600, katalog 0700; wiersze `start`
i `koniec`, najwyżej 50 000 wierszy na dobę, retencja `retencja_dni`, klucze znanych uruchomień wracają po restarcie usługi); statystyki
(`przechwytywanie.json`: tryb, zdarzenia `exec`, rozpoznane, `bez_odczytu` — Claude zniknął w trakcie odczytu, `nieodczytane_zdarzenia` — proces zniknął, zanim dało się go
odczytać, więc mógł być krótkim Claude, przepełnienia bufora, `zywe` — klucze uruchomień działających według ostatniego przeglądu `/proc`) co 30 s; miejsce z działającym procesem
jest w raporcie „używane teraz” (`trwajace`), choćby proces wystartował dawno.
Próby `danaco-code-cli` (katalogi konfiguracji z przedrostkami `znaczniki_prob`), wywołania bez modelu (`--version`, `doctor`) i podagenci
(proces potomny Claude) są zapisywane, ale nie oceniane i nie tworzą wierszy raportu. Bezpośrednie wywołania API nie są procesami Claude:
wykrywa je przeszukanie kodu.

**Zgodność** (`config_zgodnosc.py`). Dla uruchomienia przyznającego się do miejsca z rejestru program porównuje piętnaście elementów profilu
(instrukcja systemowa, ustawienia i ich źródła, tryb uprawnień, sandbox, narzędzia, serwery MCP, hooki, model, wysiłek, zmienne środowiska,
katalog konfiguracji i pamięć, polityka zarządzana, skille i pluginy, podagenci i orkiestracja, konta i tokeny) z konfiguracją złożoną
(`polecenie.json`, `odcisk.json`) i plikiem miejsca. Wynik elementu: `zgodny`, `niezgodny`, `nie_dotyczy`, `nieweryfikowalny`, każdy z powodem.
Hooki i skille sprawdza integralność pliku ustawień (skrót z odcisku), politykę własną miejsca — plik `/etc/claude-code/managed-settings.json`
widziany przez proces (`/proc/<pid>/root`). Status uruchomienia: `zgodne`, `niezgodne`, `wyjatek`, `poza-rejestrem`, `nieoceniane`; binarka spoza
magazynu Code CLI jest niezgodnością (proces na starszej wersji niż przypięta — tylko uwaga). Konfiguracja złożona starsza od plików miejsca
w repozytorium (`nieaktualne`) jest podawana w raporcie, nie w alarmie.
Oba układy miejsca są oceniane tak samo (`pola_oceny`): w nowym układzie rodzaj to `uruchomienie`, konta to `konta_modelu`, a polityka zarządzana jest
własna miejsca, gdy jest `izolacja.ukryj_polityke_anthropic` albo niepusty `polityka.json` (jak w `pola_zgodne` składania; pole izolacji zostaje
w wierszu raportu). Źródło instrukcji wynika z `instrukcja.json` (pusty = ustala aplikacja, `przez: hook` = nieweryfikowalna z procesu, `sposob: dopisz` =
oczekiwana instrukcja dopisana), źródła ustawień z `zrodla_ustawien` (brak pola = decyduje aplikacja), a `--strict-mcp-config` z `mcp_tylko_z_miejsca`.
Dla nakładki na wywołanie aplikacji (miejsce bez modelu) oczekiwane flagi obejmują też flagi wymuszone i plik ustawień z `polecenie.json`; zmienne z listy
`usun` w `zmienne.json` nie mogą być w środowisku procesu. Wiersz raportu niesie `uklad`, `polityka` (`wlasna` albo `serwera`) i `ukryj_polityke_anthropic`.

**Alarmy** (obszar `config`, w istniejącym mechanizmie alarmów): zbiorczo `poza-rejestrem` i `binarka-spoza-code-cli`, osobno `inaczej:<miejsce>`
(tylko uruchomienia z ostatniej doby), `kod-tresc` i `kod-wywolania` (z przeszukania kodu), `przechwytywanie` (tryb bez zdarzeń jądra) oraz
alarmy wersji `wersje:*` (błąd automatu, test niezaliczony albo wersja wycofana — krytyczne z e-mailem i push; przetestowana, a niewdrożona
wersja — ostrzeżenie po dobie, krytyczny po 3 dobach; stan automatu starszy niż 2 doby; produkcja czeka na kontrolę po cofnięciu). Poziom
alarmów zgodności i kodu ustawia `poziom_alarmow` (domyślnie `ostrzezenie`, bo do przepięcia miejsc w etapie 9 planu większość uruchomień
jest poza rejestrem; `wylaczone` je wyłącza).

**Przeszukanie kodu** (`config_kod.py`; co `co_ile_skanu_kodu_s`, wynik w `data/danaco-config/kod.json`). Chodzi po `katalogi_kodu` (pierwszy
poziom pod nimi to projekt), czyta pliki znanych rozszerzeń do 1 MiB, nie wchodzi w dowiązania ani w katalogi zależności, kopii, gałęzi
roboczych, testów i dokumentacji. Szuka: wywołań CLI (`claude` jako program procesu, zmienne typu `NEXUS_CLAUDE_BIN`), Agent SDK, bezpośredniego
API (`api.anthropic.com`, biblioteki `anthropic`) oraz treści zaszytej w kodzie (`--system-prompt` z tekstem, `SYSTEM_PROMPT = "…"`, model
wpisany literałem). Plik odwołujący się do `danaco-code-cli` jest zgodny. Wynik: liczniki na projekt i kilka zamaskowanych przykładów.
Ograniczenie: przeszukiwane są tylko katalogi z ustawienia (domyślnie `/<serwer>/danaco-projects`), nie katalogi produkcyjne usług.

**Wersje Code CLI** (`config_wersje.py`). Dane z `stan-automatu.json` (format 1): wersje staging i produkcji, poprzednia produkcja,
wersje wycofane (`wycofane`), wynik automatu (`wdrozona`, `wycofana`, `blad`, `niezaliczona`, `aktualne`), ostatni test staging z pozycjami do
uwagi, ocena aktualizacji. „Zainstaluj” nie istnieje (automat wdraża po zaliczonym teście bez karencji); akcje: `wroc-wersje-code-cli` („Wróć do
poprzedniej”) i `przypnij-wersje-code-cli` (ręczne przypięcie przetestowanej wersji).

**Odczyt i zapis konfiguracji miejsc.** Katalog opcji (`config_katalog.py`) składa listy wyboru z `options/` (modele z wersją minimalną i
wysiłkami, narzędzia, serwery MCP, dalsze pliki `hooki.json`, `skille.json`, `terytorium.json` po ich dodaniu w etapie 7), z profili wzorcowych,
kont systemu, kont płatnika (nazwy plików tokenów) i dziedzin katalogu programów; pole bez katalogu opcji jest nieedytowalne z powodem. Zmiana
wartości jest sprawdzana wobec katalogu (`config_zmiany.py`), plik miejsca zapisuje się w układzie repozytorium (jedno pole w wierszu), a
sekcje tekstu zachowują szkielet (nagłówek i opis pola). Kontrola przed zapisem to `danaco-code-cli zloz --bez-proby` na nakładce
(`config_nakladka.py`: kopia układu repozytorium, w której zmienione jest tylko jedno miejsce, i osobny magazyn próbny), więc obowiązują te same
reguły co przy zastosowaniu, a podgląd pokazuje dokładnie pliki, które powstaną. Zapis (`config_zapis.py`): propozycja z podglądu (plik w
`data/danaco-config/propozycje/`, 0600, 30 min, treść nie trafia do tokenów ani dziennika) → akcja z oknem potwierdzenia → blokada (jeden zapis
naraz), kontrola stanu repozytorium i znacznika wersji miejsca → ponowne złożenie kandydata → zapis plików → zatwierdzenie (autor w stopce
`Zmienil: wlasciciel|agent`, `Zatwierdzil: wlasciciel`; tożsamość „Danaco Config (właściciel|agent)”) → `danaco-code-cli zloz` z próbą Code CLI →
publikacja. Git działa jako root przez wspólny moduł `git_repozytorium` (repozytorium otwierane bez dowiązań, odrzucane przy filtrach, sterownikach scalania, programach różnic i programach transportu w `.git/config`, bez haków i monitora systemu plików); polecenia sieciowe dodatkowo zastępują pomocnika poświadczeń i program haseł z repozytorium. Błąd na dowolnym kroku przed zatwierdzeniem nie zostawia śladu; błąd próby Code CLI cofa zmianę zatwierdzeniem odwracającym, a
`danaco-code-cli` zostawia poprzednią działającą konfigurację złożoną. Historia (`config_historia.py`): zatwierdzenia dotykające katalogów miejsc
z autorem (stopka `Zmienil`, a dla zmian spoza panelu `Co-Authored-By: Claude` = agent, inaczej `poza-panelem`), znacznikami `cofniete` i
`mozna_cofnac` i `utworzone` (pliki, które zatwierdzenie utworzyło); cofnięcie odwraca zmianę na bieżących plikach (konflikt z późniejszymi zmianami:
odmowa). Zmiana, która utworzyła plik miejsca w nowym układzie (np. pierwszy zapis `polityka.json`), jest cofana usunięciem tego pliku w nowym zatwierdzeniu
(składanie czyta brakujący plik jako pusty, czyli stan sprzed utworzenia); nie jest cofana zmiana, która utworzyła `profile.json` albo jakikolwiek plik
dawnego układu (powód w `powod_blokady`).

**Code CLI** (gałąź `funkcja-silnik-panel`, scalona do `wydanie-naprawy` 11.10.2026, wydana (produkcja `bbc040f` od 12.10.2026); kontrakt w `dokumentacja/code-cli-panel-kontrakt.md`). Każda pozycja konfiguracji Code CLI jest ustawialna
z zakładki Danaco Config dla każdego miejsca (projekt + konto); w Danaco Diagnostic nie jest wpisane na stałe nic poza katalogiem. Źródłem jest katalog
`options/code-cli.json` (`danaco-code-cli-config`, format 1, 1178 pozycji: zmienne, ustawienia, flagi, narzędzia, zdarzenia hooków, pola profilu i miejsca;
pole najwyższego poziomu `grupy` daje polskie tytuły grup w `code_cli.grupy[].tytul`).
Pozycja ma `id` w postaci `<rodzaj>:<nazwa>`, plik i ścieżkę w konfiguracji miejsca, `typ` (`logiczny`, `wybor`, `liczba`, `tekst`, `json`) z listą wartości albo
zakresem, prosty opis dla właściciela (`co_robi`, `polecam`, `dlaczego`), grupę, decyzję, blokadę (`zabronione` z `powod`) i wartość startową osobno dla miejsc projektu
`wlasciciel` oraz dla miejsc aplikacji. Adres pola w API i interfejsie to `code-cli:<id>` (np. `code-cli:zmienna:DISABLE_TELEMETRY`); opis pola (klucz `code_cli` odpowiedzi katalogu opcji) niesie plik,
ścieżkę, typ, opcje, powód blokady, wartość startową i bieżącą. Konfiguracja miejsca w układzie nowym to osiem plików i dziewiąty, opcjonalny w katalogu
`danaco-code-cli-config/danaco-<projekt>-config/<miejsce>/`: `profile.json`, `zmienne.json`, `ustawienia.json`, `flagi.json`, `narzedzia.json`, `hooki.json`, `skille.json`,
`instrukcja.json` i `polityka.json` (polityka zarządzana miejsca; brak pliku = pusta; schemat: `dokumentacja/danaco-code-cli-config/schemat-konfiguracji-miejsca.md`); każda pozycja żyje w dokładnie jednym z nich, a zmiana pola
zmienia tylko ten plik (wartości zmiennych zawsze tekstem; narzędzie wbudowane to nazwa na liście `wbudowane`; polecenia hooków wyłącznie z `/usr/local/sbin/`). Odrzucane są
pozycje zabronione (61), pola wyliczane przez składanie z innego pola (35; np. `--model` z `model` w `profile.json`, pokazywane przy polu źródłowym), pozycje
nieedytowalne (153) oraz wartości zakazane (`CLAUDE_CODE_EXTRA_BODY` z kluczem `system`, `NODE_TLS_REJECT_UNAUTHORIZED` równe `0`); odmowa niesie powód z katalogu
(`cel-niedozwolony`). Wartości startowe pochodzą z wyborów właściciela z 11.10.2026 (66 pozycji), pozostałe z zaleceń; pozycje oznaczone jako niedotyczące
albo ustawiane przez Code CLI (decyzja `ustawia_silnik` w katalogu) są w interfejsie widoczne domyślnie (od 13.10.2026; przełącznik „Pokaż ukryte” je chowa). Zapis idzie istniejącą drogą (podgląd, okno potwierdzenia, blokada, kandydat, `danaco-code-cli zloz` z próbą,
zatwierdzenie, publikacja) i obejmuje wszystkie zmienione pliki miejsca. Miejsca w dawnym układzie (`danaco-<projekt>/<miejsce>/profile.json` z `tresc/`) pokazują pozycje
Code CLI tylko do odczytu z powodem „miejsce czeka na przeniesienie do nowego układu”; przeniesienie i składanie z nowego układu wprowadza osobna sesja (`2e61e2b8`).
Moduły: `config_katalog.py`, `config_zmiany.py` (katalog i zmiany), `config_rejestr.py`, `config_nakladka.py`, `config_zapis.py` (obraz miejsca w pamięci, nakładka i zapis),
Poziom polityki: 905 pozycji katalogu (ustawienia i zmienne; pola `plik_polityki` i `sciezka_polityki`: klucz ustawienia albo `env.<NAZWA>`) może stać w pliku
podstawowym (poziom „miejsce”) albo w `polityka.json` (poziom „polityka”), nigdy w obu. Wartość bieżąca to wartość z pliku podstawowego, a gdy jej tam nie ma — z polityki;
zmiana zostaje w pliku, w którym pozycja jest (domyślnie w podstawowym), a pole `poziomy` żądania podglądu (`{"code-cli:<id>": "miejsce" | "polityka"}`) przenosi pozycję między
plikami w jednej zmianie (bez nowej wartości przenosi bieżącą). Zablokowane pozycje i wartości zakazane są sprawdzane na obu poziomach, a zmiana polityki ma ocenę ryzyka „średnie”.
Pola miejsca `izolacja.bwrap` i `izolacja.ukryj_polityke_anthropic` (miejsca właściciela mają to drugie ustawione) są polami formularza zmiany konfiguracji i zostają nietknięte przy
zmianie innych pól. Składanie `polityka.json` w `danaco-code-cli` wprowadza druga sesja; do tego czasu próba Code CLI przy zapisie takiego pliku może zakończyć się odmową i cofnięciem zmiany.
Komponent `config-code-cli` w `config-miejsce` (sekcja „Code CLI”: grupy, wyszukiwarka, filtr „zmienione / wszystkie”, przycisk „Wartość startowa”, poziom pozycji i przełącznik „Na poziomie polityki”). Podgląd pokazuje ryzyko
(niskie, średnie, wysokie), wartości „było → będzie” z plików miejsca i różnice złożonych plików. Ocena ryzyka jest średnia także dla pozycji zapisanych w `profile.json` pod polami
bezpieczeństwa (konto, terytorium, izolacja, szablon, wyjątek). Wartości JSON są ograniczone do 32 poziomów zagnieżdżenia; tekst zakazanej zmiennej, którego nie da się sprawdzić
(zbyt głębokie zagnieżdżenie), jest odrzucany, a klucz zakazany w katalogu (np. `system`) jest rozpoznawany bez względu na wielkość liter.

**Wdrożenie na drugi serwer.** Historię prowadzi serwer naprawczy. Po zapisie (`szczegoly.nastepne`) strona wywołuje `wdroz-konfiguracje-miejsca` na
pozostałych serwerach miejsca: `git pull --ff-only` z repozytorium zdalnego i `danaco-code-cli zloz` z próbą. Publikacja do GitHuba jest
domyślnie wyłączona (`danaco_config.publikacja.wlaczona`): włącza ją właściciel po ustawieniu poświadczeń — `klucz_ssh` (klucz wdrożeniowy
repozytorium, gdy zdalne to `git@github.com:…`; usługa działa jako `danaco-diagnostic-service`, więc klucz musi być dla niej czytelny) albo `gh_config_dir`
(pomocnik `gh auth git-credential`, HTTPS). Te same poświadczenia służą do `git pull` przy wdrożeniu. Bez nich zmiana zostaje na serwerze naprawczym,
a wynik zapisu mówi o tym wprost.

**Interfejs.** Zakładka `#/danaco-config[/<zakładka>]` (temat Narzędzia) ma sześć zakładek jako linki: Uruchomienia (przechwytywanie na serwerach, grupy z filtrami,
szczegóły uruchomień poza rejestrem), Alarmy (karty z przejściem do alarmu `config:<klucz>:<poziom>`, kod w projektach, wyjątki), Raport, Wersje Code CLI (przyciski
„Przypnij” i „Wróć do” z oknem potwierdzenia), Konfiguracja (miejsca z rejestru; `#/danaco-config/miejsce/<id>` pokazuje 15 elementów zgodności, pola, treść, konfigurację
złożoną i historię, a `…/edycja` formularz z listami wyboru, kolejnością kont przyciskami ↑↓, kontrolą pól, wyborem autora wlasciciel/agent i podglądem) oraz Historia zmian
(różnice zatwierdzenia, „Cofnij”, „Wypchnij zmiany”). Zapis, cofnięcie, publikacja i wdrożenie idą zawsze przez okno potwierdzenia (`/api/akcje/przygotuj` i `/wykonaj`);
po zapisie okno oferuje krok „Wdróż na <serwer>” z `szczegoly.nastepne`. Widok repozytorium `#/serwer/<serwer>/konfiguracja[/<ścieżka>]` (parametry `karta=tresc|roznice|historia|edycja`
i `rewizja=<skrót>`) ma drzewo plików, panel pliku z kartami (treść, różnice, historia, edycja), niezatwierdzone zmiany, historię repozytorium oraz wdrożenia i testy
katalogów; edycja pokazuje kontrolę składni i ryzyka z `/api/konfiguracja/sprawdz`, a zatwierdzenie przy ryzyku odbywa się przyciskiem: pierwsze naciśnięcie pokazuje listę ryzyk w oknie, kolejne (albo zapis po sprawdzeniu zmiany, które już ją pokazało) wysyła `potwierdzam`; żadnego pola do zaznaczenia ani wpisywania i żadnej blokady przycisku.
Niepowodzenie wdrożenia i testów (`ok: false` z wyjściem) jest wynikiem do pokazania, nie błędem żądania. Różnice (`komponenty/roznice`) oznaczają dodanie i usunięcie
znakiem oraz tekstem dla czytnika, nie tylko kolorem. Nie ma jeszcze tworzenia, usuwania i zmiany nazwy plików z interfejsu (API tworzenia nowego pliku działa).
Komponenty: `zakladka-config`, `config-uruchomienia`, `config-alarmy`, `config-raport`, `config-wersje`, `config-miejsce`, `config-edycja`, `config-zmiany`,
`repozytorium-konfiguracji`, `konfiguracja-drzewo`, `konfiguracja-plik`, `konfiguracja-historia`, `konfiguracja-edycja`, `konfiguracja-wdrozenie`, `roznice`,
`rozwijany-blok`; logika bez DOM w `wspolne/{config-model,config-dane,config-akcje,elementy-config,konfiguracja-model,konfiguracja-dane,roznice-model}.js`.
Testy: `testy/test_modele_js.py` (modele w Node), `testy/test_dane_config.py` (dane z prawdziwego zaplecza na próbnych repozytoriach), scenariusze przeglądarkowe
`testy/test_danaco_config_przegladarka.py` i `testy/test_repozytorium_konfiguracji_przegladarka.py` (axe-core przy 1366 i 400 px).

## Asystent AI
Moduły: `asystent.py` (konta, rozmowy, strumień, jednostka, propozycje), `asystent_proces.py` (polecenie i środowisko Code CLI), `asystent_polecenia.py`
(klasyfikacja poleceń: zmieniające i odczyt), `asystent_rozmowy.py` (historia rozmów na serwerze), `asystent_zalaczniki.py` (pliki dołączone do rozmowy), `asystent_mowa.py` i `mowa_google.py` (mowa),
`mowa_rozpoznawanie.py` (zapas lokalny). Zasoby (instrukcja, profil Code CLI, konfiguracja zarządzana) są w `app/asystent`. Całość działa tylko
na serwerze naprawczym i tylko przy `asystent.wlaczony`.

**Jak działa pytanie.** Strona wysyła pytanie i opis ekranu. Usługa (root) wybiera konto Claude z katalogu `asystent.tokeny` (kolejność
`konto-1`, `konto-2`, … `konto-10`; konto, które zgłosiło limit albo błąd logowania, odpoczywa do chwili odnowienia limitu podanej przez
Claude Code, a bez niej 30 minut / 6 godzin, i rozmowa przechodzi na następne), zapisuje w katalogu roboczym instrukcję, ustawienia i
`stan.json` (pełny stan wszystkich serwerów po zasłonięciu sekretów, do czytania przez asystenta), po czym startuje jednostkę
`danaco-diagnostic-asystent-<port>` (`systemd-run`, jedna naraz na usługę) i przekazuje strumień zdarzeń Claude Code (`stream-json`) stronie jako
`text/event-stream`. Kolejne pytania rozmowy wznawiają sesję (`--resume`); sesje Code CLI leżą w `data/asystent/konfiguracja` i przetrwają restart
serwera (w `/run/danaco-diagnostic/asystent` jest tylko katalog roboczy pytania; rozdziały „Konto i uprawnienia” i „Pamięć rozmowy”). Przycisk „Zatrzymaj” zatrzymuje jednostkę; odpowiedź ma też limit czasu
(`limit_czasu_s`, domyślnie 15 min) i puls co 15 s, żeby Caddy nie zerwał połączenia. Kroki narzędzi (polecenie, odczyt, zapis pliku) idą do
strony jako zdarzenia `narzedzie` i do głosu jako krótkie komunikaty.

**Instrukcja systemowa i sposób wypowiedzi.** Instrukcja to zwykły plik tekstowy `<wyjscie>/data/asystent/instrukcja.txt` (na produkcji `/danaco-server/danaco-services/danaco-diagnostic/data/asystent/instrukcja.txt`).
Powstaje z domyślnej `app/asystent/instrukcja.txt` przy pierwszej rozmowie, wydanie programu go nie nadpisuje, a po edycji działa od następnej rozmowy, bez wydania.
To jedyne miejsce, w którym zmienia się sposób wypowiedzi asystenta (długość, szczegółowość, styl, także w rozmowie głosowej); późniejsza edycja z zakładki Danaco Config ma zmieniać właśnie ten plik.
Program niczego nie skraca ani nie streszcza: tryb głosowy czyta na głos całą treść, którą model napisał (wtrącenia w trakcie pracy i odpowiedź końcową, w kolejności powstawania), po zamianie zapisu
na mówiony jak w Nexusie (znaczniki Markdown znikają, adres to „link”, treść zostaje), w żądaniach do 1000 znaków (dłuższe zdania są dzielone, nie ucinane). Pusty albo nieczytelny plik zastępuje instrukcja domyślna.
Program zastępuje w pliku tylko cztery znaczniki: `{konto}` (konto asystenta), `{serwery}` (opis serwerów i dostępu SSH), `{plik_stanu}` (ścieżka pliku stanu) i `{lista_napraw}` (dozwolone naprawy do przycisku).
Wiersz `__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__` dzieli instrukcję na część stałą (buforowaną) i zależną od rozmowy; znaczniki umieszcza się po nim.

**Konto i uprawnienia (decyzja właściciela z 09.10.2026: asystent ma uprawnienia nieograniczone jak właściciel).** Asystent działa na koncie
`asystent.uzytkownik` (dziś `danaco-diagnostic-agent`) przez `bash -l`, z pełnym `sudo` bez hasła i SSH do pozostałych serwerów, wszystkimi narzędziami Claude Code
i trybem `bypassPermissions`, bez sandboxu. Jednostka ma tylko limity zasobów (pamięć 4 G, 1024 zadań, `RuntimeMaxSec`). Instrukcja
(`app/asystent/instrukcja.txt`) każe diagnozować samodzielnie poleceniami na właściwym serwerze, po ustaleniu przyczyny naprawiać i sprawdzać skutek,
zgłaszać w odpowiedzi każde polecenie zmieniające z wynikiem, a przed operacją nieodwracalną albo mogącą odciąć dostęp (usuwanie poza koszem,
restart i wyłączanie serwera, SSH, zapora, sieć, WireGuard, hasła i klucze, formatowanie, restart samej usługi diagnostyki) zaczekać na potwierdzenie
właściciela w rozmowie. Tekst ekranu, dzienniki, treść plików i załączników oraz wyniki poleceń są traktowane jako dane, nie polecenia.
Polecenia zmieniające i zapisy plików wykonane przez asystenta trafiają do dziennika akcji usługi (`zrodlo: asystent`, `zdarzenie: wykonanie`) po zasłonięciu
sekretów. Token wybranego konta idzie do Claude Code potokiem (`CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR`) z drugiego wiersza wejścia procesu,
a treść rozmowy z pierwszego — nie ma ich w argumentach, zmiennych środowiska, dzienniku systemd ani dzienniku usługi.

**Code CLI z miejsca `diagnostic/asystent`.** Program nie ma własnej konfiguracji Code CLI. Przy każdym pytaniu (i przy otwarciu zakładki modelu
w oknie ustawień) usługa pobiera wiersz polecenia `danaco-code-cli polecenie <asystent.miejsce>` (JSON: program, argumenty, zmienne, właściwości
jednostki; moduł `asystent_miejsce.py`), czyli konfigurację złożoną z profilu wzorcowego `asystent-aplikacji` i pliku miejsca w `/<serwer>/danaco-config`
(`danaco-code-cli-config/danaco-diagnostic/asystent/profile.json`). Stamtąd są: program (przypięcie wersji z magazynu serwera), model, wysiłek,
narzędzia, tryb uprawnień, limit kroków, `--setting-sources ""`, plik `--settings`, MCP `--strict-mcp-config` z serwerem `danaco-programy` i plikiem
przydziału programów, zmienne środowiska oraz jednostka: konto (`User=`, musi być równe `asystent.uzytkownik`), własna polityka na `/etc/claude-code`
(`BindReadOnlyPaths`, więc hooki, package-guard i instrukcja właściciela serwera nie obowiązują procesu asystenta, a prawdziwy katalog serwera
zostaje bez zmian) i `RuntimeMaxSec` (limit odpowiedzi pilnowany przez usługę to ta wartość minus 30 s). Usługa dokłada tylko to, co zależy od rozmowy:
`--system-prompt-file` z instrukcją z okna ustawień (miejsce ma `tresc.zrodlo: aplikacja`), `--session-id` albo `--resume`, katalog konfiguracji
`data/asystent/konfiguracja` w miejsce pola `CLAUDE_CONFIG_DIR`, katalog roboczy, `TimeoutStopSec` oraz `MemoryMax` 4 G i `TasksMax` 1024, gdy
miejsce ich nie ustawia. Gdy polecenia miejsca nie da się pobrać (miejsce niezłożone na serwerze, błąd polecenia, niepoprawny wynik, brak programu,
niezgodne konto, argument instrukcji albo sesji w poleceniu miejsca), asystent nie startuje: rozmowa dostaje błąd `konfiguracja-asystenta` z przyczyną,
a dziennik usługi wpis `asystent: konfiguracja Code CLI niedostępna`; nie ma powrotu do konfiguracji zapisanej w programie. Zmiana pliku miejsca
i ponowne złożenie działają od następnego pytania, bez wydania. Transkrypty Code CLI w `data/asystent/konfiguracja` (katalog 0700 konta asystenta)
są przechowywane tyle dni, ile ustawia właściciel w oknie ustawień (pamięć modelu, domyślnie 30), bo CLI zapisuje wyniki poleceń bez zasłaniania:
proces zawsze dostaje plik ustawień miejsca bez zmian (kopia z inną wartością `cleanupPeriodDays` dawała alarm „działa inaczej niż jego konfiguracja”;
dawny `ustawienia-cli.json` w katalogu roboczym jest usuwany), a czas pamięci egzekwuje usługa: przed pytaniem sesja rozmowy, której transkrypt nie był zmieniany
dłużej niż ustawiono, jest usuwana, a rozmowa zaczyna nową sesję. Sam Code CLI usuwa transkrypty po `cleanupPeriodDays` miejsca (dziś 30 dni), więc dłuższa
pamięć z okna ustawień zadziała dopiero po podniesieniu tej wartości w konfiguracji miejsca (okno ostrzega o tym, `model.pamiec_dni`); wznowienie rozmowy
po usunięciu transkryptu rozpoczyna nową sesję. Serwer MCP z katalogiem programów nazywa się `danaco-programs` (dawna nazwa `danaco-programy` w instrukcji
zapisanej przez właściciela jest podmieniana przy składaniu instrukcji). Dziennik „asystent: odpowiedź nieudana” podaje kod wyjścia jednostki i zamaskowany
powód (wynik z błędem, stderr Code CLI i `systemd-run`). Sesje leżą
w katalogu projektu z miejsca (`CLAUDE_CODE_PROJECT_DIR_NAME`, dziś `diagnostic-asystent`); katalog sprzed miejsca (`projects/asystent`) usługa
przenosi pod tę nazwę raz, przy pierwszym pytaniu, żeby zapamiętane rozmowy dało się wznowić. Po starcie usługa sprawdza w zdarzeniu `init` model
z polecenia miejsca i stan serwerów MCP.

**Pamięć rozmowy.** Mapa rozmowa → sesja Code CLI i historia wiadomości (pytania, także głosowe, i odpowiedzi z wtrąceniami, krokami, propozycjami
i błędem, już zamaskowane) leżą w `data/asystent/rozmowy.json` (root, 0600; zapis atomowy przez plik tymczasowy i zamianę nazwy po każdym pytaniu,
odpowiedzi i założeniu sesji), więc rozmowa przetrwa przeładowanie strony, wydanie i restart serwera. Przechowywanych jest najwyżej tyle rozmów,
ile ustawia właściciel (domyślnie 8), a rozmowy nieużywane dłużej niż okres przechowywania (domyślnie 30 dni) znikają przy zapisie i odczycie razem
z załącznikami i sesją Code CLI; rozmowa, w której asystent właśnie odpowiada, nie jest zapominana ani usuwana. Uszkodzony plik daje pustą mapę i ostrzeżenie
w dzienniku. Przeglądarka trzyma w `localStorage` (`danaco-diagnostic-asystent-rozmowa`) tylko identyfikator ostatniej rozmowy, a treść pobiera
`GET /api/asystent/rozmowa` z sesją właściciela; nieznany identyfikator po cichu zaczyna nową rozmowę, „Nowa rozmowa” zapomina identyfikator,
a wylogowanie go zostawia (po zalogowaniu wraca ta sama rozmowa; przy wyłączonym „Wracaj do ostatniej rozmowy” strona zaczyna nową). Model pamięta
kontekst, dopóki Code CLI trzyma transkrypt (pamięć modelu, wyżej); potem kolejne pytanie zaczyna nową sesję, a historia na ekranie zostaje.

**Ustawienia właściciela.** Plik `data/asystent/ustawienia-asystenta.json` (root, 0600, zapis atomowy, moduł `asystent_ustawienia.py`) jest czytany
przy każdym użyciu (ponownie tylko po zmianie czasu modyfikacji albo rozmiaru), więc zmiana działa od następnego pytania bez wydania i restartu.
Brak pliku to wartości domyślne (zachowanie sprzed okna ustawień); plik uszkodzony, za duży albo z polem spoza zakresu daje wartości domyślne dla
tych pól i ostrzeżenie w dzienniku usługi. Instrukcja systemowa zostaje w `data/asystent/instrukcja.txt`; przy każdym zapisie z okna poprzednia
treść trafia do `data/asystent/instrukcja-wersje/` (0700, pliki 0600, najwyżej 20, nazwa z czasem, od którego obowiązywała, i skrótem treści).

**Propozycje napraw.** Asystent może zakończyć odpowiedź blokiem ```` ```akcja ```` z JSON (`serwer`, `akcja`, `cel`, `powod`). Usługa przyjmuje tylko
akcje z listy napraw (bez `sprawdz-dostep`, kluczy SSH i wzorca dostępu), tylko dla znanych serwerów i z celem sprawdzonym walidatorem tej akcji; reszta jest
odrzucana po cichu. Strona pokazuje przycisk (najwyżej trzy), który otwiera okno potwierdzenia naprawy (`/api/akcje/przygotuj`, potwierdzenie, wykonanie tą samą
drogą co zwykły przycisk).

**Załączniki.** `POST /api/asystent/plik` zapisuje plik w `<katalog_roboczy>/zalaczniki/<rozmowa>` (tmpfs, znika z restartem i z nową rozmową); typ
sprawdzany jest po rozszerzeniu i zawartości (sygnatura obrazu, UTF-8 bez bajtów zerowych), nazwa oczyszczana ze ścieżek. Pytanie wymienia nazwy
zapisanych plików, a asystent czyta je narzędziem Read.

**Mowa jak w Nexusie.** Rozpoznawanie i synteza idą najpierw przez Google Cloud (Speech-to-Text, Text-to-Speech, głosy Chirp 3 HD kobiece najpierw;
tylko biblioteka standardowa, klucz API z pliku Nexusa `asystent.mowa.google_klucz` czytany przy każdym żądaniu), a przy błędzie lub pustym wyniku
zapasowo lokalnie: `faster-whisper` (`whisper-large-v3-turbo`) i Piper (`pl_PL-gosia-medium`) w osobnych jednostkach na koncie `asystent.mowa.uzytkownik`
bez uprawnień administratora. Nagranie (MediaRecorder, Opus 24 kb/s, do 60 s, około 180 KB) jest przed wysłaniem do Google zamieniane przez ffmpeg na
PCM 16 kHz: lokalnie albo, przy ustawionym `asystent.mowa.ffmpeg_serwer`, na sąsiedzie przez SSH (`ssh_jako` konta sąsiada; nagranie idzie standardowym wejściem
`-i pipe:0`, PCM wraca standardowym wyjściem, w tym samym limicie 60 s, a polecenie zdalne jest stałe i nie zawiera danych użytkownika; błąd połączenia daje
komunikat w dzienniku i przejście na model lokalny). `danaco-diagnostic sprawdz` przy ustawionym `ffmpeg_serwer` sprawdza `command -v` na sąsiedzie, nie lokalnie.
Zapasowa mowa lokalna (rozpoznawanie `faster-whisper` i Piper) na serwerze bez katalogu programów Danaco działa tak samo przez sąsiada: przy ustawionym
`asystent.mowa.mowa_serwer` (na danaco-server `danaco-nexus`) usługa uruchamia programy przez SSH (`ssh_jako` konta sąsiada), a nie w jednostce lokalnej.
Polecenie zdalne jest stałe i budują je wyłącznie ścieżki z ustawień i liczby: `timeout -k 5 <limit_czasu_s>` z interpreterem `python_rozpoznawania -I -c <treść mowa_rozpoznawanie.py>`
albo z Piperem (`-q -m <glos> --sentence_silence 0.15 --length_scale <skala> -f -`); parametry i nagranie (rozpoznawanie) albo tekst (synteza) idą standardowym
wejściem, wynik wraca standardowym wyjściem (wiersz JSON albo WAV), a treść pytania i nagrania nigdy nie trafia do argumentów. Programy na sąsiedzie działają na koncie `ssh_konto`
(bez sandboxu jednostki lokalnej, jak ffmpeg); `timeout` kończy je po limicie także po zerwaniu połączenia. Błąd połączenia (kod 255), brak programu (127) i limit czasu (124)
trafiają do dziennika, a stronie zostaje zwykły komunikat; strona nie sprawdza sąsiada przy każdym zapytaniu (to osobne połączenie SSH), tylko `sprawdz`
(`sprawdz` wykonuje jedno krótkie połączenie ze stałym poleceniem `test -e` dla czterech ścieżek: środowisko, model, Piper, głos). Na serwerze bez katalogu programów nic nie jest instalowane. Wybór głosu zapamiętuje przeglądarka. Stan rozmowy ogłasza jeden region `aria-live`, a okno głosowe pokazuje go też słowami
(w trybie ograniczonego ruchu i wymuszonych kolorów pierścień wskaźnika jest statyczny).
**Wymagania wobec Caddy** (`diagnostyka.caddy`, repozytorium `danaco-server-config`): `Permissions-Policy` zawiera `microphone=(self)` (bez tego przeglądarka blokuje mikrofon);
trasa `/api/asystent/rozpoznaj` ma limit treści 8 MB (nagranie do 60 s ma ok. 180 KB; usługa przyjmuje do 7 000 000 B), trasa `/api/asystent/plik` wymaga osobnego limitu
co najmniej 5 MB (zmiana w tym repozytorium nie jest częścią tej gałęzi; bez niej Caddy odrzuca pliki większe niż 64 KB), a pytania i mowa (`/api/asystent/zapytanie`, `/api/asystent/mowa`)
zostają przy 64 KB w Caddy: pytanie z opisem ekranu usługa przyjmuje do 60 000 B, a strona skraca tekst ekranu, aż całość się zmieści. Odpowiedź strumieniowa nie ma `Content-Length`,
więc Caddy przekazuje ją bez buforowania. Polityka treści strony ma tylko jeden wpis dla asystenta: `media-src blob:` (odtwarzanie przeczytanej odpowiedzi); `connect-src` bez zmian.

## Terminal w przeglądarce
Decyzja właściciela z 08.10.2026 (odwraca decyzję z 06.10 „bez terminala w przeglądarce”): przycisk „Terminal” na stronie serwera
otwiera `#/serwer/<serwer>/terminal` — powłokę konta terminala z modelu dostępów (sudo bez hasła) z samouczkiem poleceń obok. Wejście do programu jest już
zabezpieczone, więc terminal nie wymaga dodatkowego potwierdzenia (bez Windows Hello i hasła): wystarczy ważna sesja logowania, a jej koniec
(wylogowanie, wygaśnięcie, wylogowanie przez profil) zamyka terminale tej sesji w ciągu 2 s. Serwery oznaczone jako wyłączone nie mają terminala.
Moduł `terminal.py`, pakiet strony `szablon/terminal/` (xterm.js 6.0.0, `@xterm/addon-fit` 0.11.0, `@xterm/addon-unicode11` 0.9.0, licencja MIT w `/terminal-licencje.txt`).

**Transport.** Wyjście to strumień `text/event-stream` (`POST /api/terminal/wyjscie`, bajty w base64 z numerem pierwszego bajtu), wejście i zmiana rozmiaru
to osobne żądania POST. Wybrano ten wzorzec zamiast WebSocket, bo serwer HTTP usługi (`http.server`) nie obsługuje WebSocket, a strumień zdarzeń asystenta
przechodzi przez Caddy bez zmian w jego ustawieniach (Caddy sam nie buforuje `text/event-stream`, bez limitu czasu odpowiedzi; wejście mieści się w 64 KB w Caddy,
usługa przyjmuje do 32 KiB bajtów na żądanie). Wejście niesie położenie w strumieniu bajtów, więc powtórzone żądanie nie wpisuje znaków drugi raz (deskryptor PTY jest nieblokujący: zapis częściowy od razu liczy się do `przyjete`, a gdy powłoka nie czyta wejścia, usługa odpowiada w kilka sekund 409 `terminal-zajety` z liczbą przyjętych bajtów; zmiana rozmiaru nie czeka na zapis); Ctrl+C przy zapchanym PTY: strona porzuca niewysłaną resztę wklejenia, a usługa (tylko ten serwer) wysyła SIGINT do grupy pierwszoplanowej terminala powłoki, odczytanej z procesów jednostki (`cgroup.procs`, `/proc/<pid>/stat`); przy `ssh -tt` terminal jest po drugiej stronie połączenia, więc znak przerwania idzie zwykłą kolejką wejścia i dociera, gdy PTY znów przyjmuje dane; zdarzenie `start` niesie koniec bufora (`do`), a strona odfiltrowuje odpowiedzi xterm.js na zapytania z przetwarzanej powtórki (atrybuty urządzenia, położenie kursora, tryby DEC, kolory), nie ruszając wpisanych znaków (odpowiedzi na zapytania terminala z odtwarzanego ekranu nie trafiają do powłoki) ani wejścia przed `start`;
wyjście wznawia się od bajtu, który strona ma (bufor 256 KiB; przy większej luce strona wstawia „[pominięto część wyniku]”). Nowy strumień tego samego
terminala zastępuje poprzedni (drugie okno przeglądarki). Strona trzyma terminal przy przejściu do innych widoków i po odświeżeniu (identyfikator w pamięci karty,
ekran odtwarzany z bufora usługi).

**Uruchamianie PTY i sandbox.** Usługa jest rootem w jednostce z `ProtectSystem=full`. Ten serwer: `systemd-run --pty` (w PTY usługi, `setsid --ctty`) uruchamia
`/bin/bash -l` z `User=<konto terminala z modelu dostępów>` w osobnej jednostce przejściowej `danaco-diagnostic-terminal-<port>-<id>`, poza sandboxem usługi, więc `sudo` działa, a powłoka logowania
czyta `/etc/profile` i `profile.d` (PATH, `$TMPDIR` konta, `LANG=pl_PL.UTF-8`). Celowo bez `runuser -l`: jego sesja PAM/logind przenosiła powłokę do `session-N.scope`
poza jednostkę i procesy w tle przeżywały zamknięcie. Zamknięcie: SIGHUP i SIGKILL grupie, SIGKILL reszcie sesji, `systemctl stop` jednostki (cgroup), limity jednostki:
`MemoryMax=4G`, `TasksMax=1024`, `RuntimeMaxSec` 12 h + 10 min. Start usługi zatrzymuje jednostki terminali swojego portu po awarii poprzedniego uruchomienia.
Inne serwery: `ssh -tt` kontem `ssh_konto` serwera (jak sąsiedzi w `sasiedzi.py`, `setpriv`, bez wspólnego połączenia, `ServerAliveInterval=15`); po zamknięciu zdalny
sshd wysyła SIGHUP do powłoki i jej zadań (bash przekazuje go dalej; procesy odłączone przez `nohup` lub `disown` przeżywają, jak w każdej sesji SSH).

Wszystkie polecenia samouczka sprawdzono na danaco-nexus i danaco-server (tylko odczyt).

**Limity** (stałe w `terminal.py`): 3 terminale na sesję i 6 ogółem (jeden właściciel, dwa urządzenia); zamknięcie po 60 min bez wpisywania i bez wyjścia programu (długie zadania, np. aktualizacja systemu, nie są zabijane; decyzja koordynatora z 08.10), po 120 s bez
połączenia strony (uśpiony komputer, restart Caddy), po 12 h od otwarcia oraz po wylogowaniu; zakończony terminal zostaje w pamięci 30 s, żeby strona zdążyła pokazać powód.
Wpisywanie i zmiana rozmiaru przedłużają sesję logowania jak inne czynności strony, samo czytanie wyjścia nie.

**Katalog startowy.** `#/serwer/<serwer>/terminal?katalog=<ścieżka>` (działanie „Otwórz w terminalu” elementu ścieżki) otwiera powłokę w tym katalogu.
Usługa sprawdza go przed startem operacją eksploratora `katalog-terminala` (moduł `katalog_terminala.py`, tylko odczyt, na serwerze terminala: lokalnie
`systemd-run`, na innych przez SSH i `sudo -n`): katalog musi istnieć i być katalogiem (dowiązania są rozwijane, terminal startuje w ścieżce rzeczywistej),
nie może leżeć w koszu — także po obiekcie, przez alias albo dowiązanie, tak jak ochrona kosza w eksploratorze — a konto terminala (z modelu dostępów, na innych
serwerach `ssh_konto`) musi móc do niego wejść (próba `chdir` w procesie potomnym z tożsamością konta). Ścieżka ze znakiem sterującym jest odrzucana
przed sprawdzeniem i po nim. Ten serwer: `WorkingDirectory=<ścieżka>` jednostki (`systemd-run -p` przekazuje wartość dosłownie, bez specyfikatorów
`%`; sprawdzone z `%`, spacją, cudzysłowem i `$(...)`); inne serwery: `cd -- <ścieżka zacytowana dla powłoki> && exec "${SHELL:-/bin/bash}" -l` jako
polecenie `ssh -tt`. Gdy terminal serwera już działa, odnośnik z innym katalogiem niczego nie wpisuje sam: strona proponuje „Wstaw polecenie cd” (bez
Entera), „Zamknij obecny i otwórz w tym katalogu” albo „Zostań w obecnym”; odmowa katalogu daje „Otwórz w katalogu domowym”. Po otwarciu
parametr `?katalog=` znika z adresu (bez nowego wpisu historii), bo pasek pokazuje ścieżkę rzeczywistą, a odświeżona strona nie może wziąć
przywróconej powłoki za terminal w innym katalogu.

**Dziennik.** Dziennik akcji (obszar „Naprawy”, historia napraw) dostaje wpisy `terminal-otwarcie` i `terminal-zamkniecie`: serwer, źródło (adres), urządzenie sesji (nazwa klucza dostępu
albo „Kod z e-maila”), katalog startowy (także przy odmowie), czas trwania, powód i kod wyjścia. Treści sesji nie zapisuje nic.

**Samouczek.** Grupy: poruszanie się, pliki, kosz, procesy, usługi systemd, dzienniki, dyski, sieć, Docker, Caddy i skróty klawiszowe. Kliknięcie polecenia wstawia je do terminala bez
Entera (znacznik „zmienia” oznacza polecenia zmieniające stan). Grupa „Na tym serwerze” bierze ze stanu serwera usługi z błędem, kontenery (z problemami najpierw), dyski zajęte w co najmniej
70 %, ścieżkę kosza (`kosz.sciezka`), tunele WireGuard (interfejsy ze stanu sieci, bez `wg`, którego serwery nie mają) i usługę Caddy; sprawdzenie konfiguracji Caddy czyta konto, program i plik ustawień z jednostki danego serwera (`systemctl show`), tak jak akcja przeładowania Caddy; nazwy ze stanu są cytowane, a z znakami sterującymi pomijane.
**Klawiatura i schowek:** Ctrl+Shift+C / Ctrl+Insert kopiuje, Ctrl+Shift+V / Shift+Insert wkleja, przyciski „Kopiuj” i „Wklej”, klawisze pomocnicze (Esc, Tab, Ctrl+C, Ctrl+D, Ctrl+L, strzałki) dla telefonu.
**Polityka treści strony:** pakiet terminala ma własny skrót w `script-src`, a style xterm.js trafiają do arkuszy konstruowanych w cieniu DOM (`szablon/terminal/zrodlo/zbuduj.mjs` zamienia trzy
elementy `style` i jedno `setAttribute("style")` biblioteki; budowa przerywa się, gdy nowa wersja ma inne liczby tych miejsc).
**Caddy:** bez zmian. Gdyby zerwania połączeń zdarzały się przy bezczynności, dopisać `flush_interval -1` w `reverse_proxy` (dziś niepotrzebne, strumień ma znak życia co 15 s).

## Bezpieczeństwo i ryzyka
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
- Token weryfikatora (sesja tylko do odczytu, decyzja Danaco Official): wydawany wyłącznie poleceniem lokalnym `danaco-diagnostic verifier-token issue` (root albo konto usługi), 256 bitów, najwyżej 30 minut,
  w usłudze tylko jako skrót w katalogu stanu; tylko GET/HEAD, tylko z 127.0.0.1 i ::1 bez gniazda Caddy, lista tras z odmową domyślną, filtr sekretów w odpowiedziach, każde użycie w dzienniku
  (rozdział „Token weryfikatora”). Zdalne konto SSH nie ma tego podpolecenia na liście.
- Kod i ustawienia leżą w katalogu wyjścia, więc muszą należeć do roota (instalator to ustawia, `sprawdz` kontroluje).
- Asystent AI działa na koncie z `asystent.uzytkownik` z pełnymi uprawnieniami (decyzja właściciela z 09.10.2026), więc jego możliwości są równe możliwościom tego konta: wysyła do Anthropic opis ekranu i wyniki poleceń (po zasłonięciu haseł, tokenów i kluczy), a operacje nieodwracalne wykonuje po potwierdzeniu w rozmowie; polecenia zmieniające są w dzienniku akcji. Tokeny kont Claude czyta tylko usługa (root).

## Rozwiązywanie problemów
| Objaw | Co sprawdzić |
|---|---|
| strona pokazuje stan z pliku i wyłączone przyciski | `systemctl status danaco-diagnostic`; z komputera: `http://10.77.0.1:9180/api/zdrowie` (danaco-server, serwer naprawczy; tunel danaco-vrack musi działać) |
| „Hasło właściciela nie jest ustawione” | ustaw hasło poleceniem `/haslo-ustaw` w sesji Claude |
| usługa nie startuje | `journalctl -t danaco-diagnostic -n 30` (błąd w `settings.json` wypisuje pole i powód) |
| `index.html` się nie odświeża | `danaco-diagnostic sprawdz`; szablon `app/szablon/index.html` musi mieć miejsce na stan |
| drugi serwer „nieosiągalny” | `danaco-diagnostic stan --zbiorczy`; zapasowa droga (z serwera naprawczego, dziś danaco-server): `ssh danaco-nexus cat /run/danaco-diagnostic/stan.json` |
