# Asystent AI
Moduły: `domeny/asystent/usluga.py` (konta, rozmowy, strumień, jednostka, propozycje), `domeny/asystent/proces.py` (polecenie i środowisko Code CLI), `domeny/asystent/polecenia.py`
(klasyfikacja poleceń: zmieniające i odczyt), `domeny/asystent/rozmowy.py` (historia rozmów na serwerze), `domeny/asystent/zalaczniki.py` (pliki dołączone do rozmowy), `domeny/asystent/miejsce.py`
(polecenie miejsca Code CLI asystenta), `domeny/asystent/ustawienia.py` (ustawienia właściciela z okna ustawień), `domeny/asystent/mowa.py` i `domeny/asystent/mowa_google.py` (mowa),
`domeny/asystent/mowa_rozpoznawanie.py` (zapas lokalny) oraz `domeny/asystent/mowa_zdalna.py` (mowa na innym serwerze Danaco). W `app/asystent` leży tylko domyślna instrukcja (`instrukcja.txt`) i opis katalogu;
profil Code CLI i konfiguracja zarządzana są w repozytorium konfiguracji (miejsce `danaco-official/asystent`, [Danaco Config](danaco-config.md)). Całość działa tylko
na serwerze naprawczym i tylko przy `asystent.wlaczony`.

## Jak działa pytanie
Strona wysyła pytanie i opis ekranu. Usługa (konto usługi) wybiera konto Claude z katalogu `asystent.tokeny` (kolejność
`konto-1`, `konto-2`, … `konto-10`; konto, które zgłosiło limit albo błąd logowania, odpoczywa do chwili odnowienia limitu podanej przez
Claude Code, a bez niej 30 minut / 6 godzin, i rozmowa przechodzi na następne), zapisuje w katalogu roboczym instrukcję, ustawienia i
`stan.json` (pełny stan wszystkich serwerów po zasłonięciu sekretów, do czytania przez asystenta), po czym startuje jednostkę
`danaco-diagnostic-asystent-<port>` (`systemd-run`, jedna naraz na usługę) i przekazuje strumień zdarzeń Claude Code (`stream-json`) stronie jako
`text/event-stream`. Kolejne pytania rozmowy wznawiają sesję (`--resume`); sesje Code CLI leżą w `data/asystent/konfiguracja` i przetrwają ponowne uruchomienie
serwera (w `/run/danaco-diagnostic/asystent` jest tylko katalog roboczy pytania; rozdziały [Konto i uprawnienia](#konto-i-uprawnienia) i [Pamięć rozmowy](#pamięć-rozmowy)). Przycisk „Zatrzymaj” zatrzymuje jednostkę; odpowiedź ma też limit czasu
(`limit_czasu_s`, domyślnie 15 min) i puls co 15 s, żeby Caddy nie zerwał połączenia. Kroki narzędzi (polecenie, odczyt, zapis pliku) idą do
strony jako zdarzenia `narzedzie` i do głosu jako krótkie komunikaty.

## Instrukcja systemowa i sposób wypowiedzi
Instrukcja to zwykły plik tekstowy `<wyjscie>/data/asystent/instrukcja.txt` (na produkcji `/danaco-server/danaco-services/danaco-diagnostic/data/asystent/instrukcja.txt`).
Powstaje z domyślnej `app/asystent/instrukcja.txt` przy pierwszej rozmowie, wydanie programu go nie nadpisuje, a po edycji działa od następnej rozmowy, bez wydania.
To jedyne miejsce, w którym zmienia się sposób wypowiedzi asystenta (długość, szczegółowość, styl, także w rozmowie głosowej); późniejsza edycja z zakładki Danaco Config ma zmieniać właśnie ten plik.
Program niczego nie skraca ani nie streszcza: tryb głosowy czyta na głos całą treść, którą model napisał (wtrącenia w trakcie pracy i odpowiedź końcową, w kolejności powstawania), po zamianie zapisu
na mówiony jak w Nexusie (znaczniki Markdown znikają, adres to „link”, treść zostaje), w żądaniach do 1000 znaków (dłuższe zdania są dzielone, nie ucinane). Pusty albo nieczytelny plik zastępuje instrukcja domyślna.
Program zastępuje w pliku tylko cztery znaczniki: `{konto}` (konto asystenta), `{serwery}` (opis serwerów i dostępu SSH), `{plik_stanu}` (ścieżka pliku stanu) i `{lista_napraw}` (dozwolone naprawy do przycisku).
Wiersz `__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__` dzieli instrukcję na część stałą (buforowaną) i zależną od rozmowy; znaczniki umieszcza się po nim.

## Konto i uprawnienia
Decyzja D-116: asystent ma uprawnienia nieograniczone jak właściciel. Asystent działa na koncie
`asystent.uzytkownik` przez `bash -l`, z pełnym `sudo` bez hasła i SSH do pozostałych serwerów, wszystkimi narzędziami Claude Code
i trybem `bypassPermissions`, bez sandboxu. Pole `asystent.uzytkownik` nie ma wartości domyślnej: konto wybiera [ekran Dostępy](ekran-dostepy.md) (w instalacji Danaco
to `danaco-diagnostic-agent`), a włączony asystent bez konta zatrzymuje start usługi. Konto `root` jest dopuszczalne (decyzja D-122). Jednostka ma tylko limity zasobów (pamięć 4 G, 1024 zadań, `RuntimeMaxSec`). Instrukcja
(`app/asystent/instrukcja.txt`) każe diagnozować samodzielnie poleceniami na właściwym serwerze, po ustaleniu przyczyny naprawiać i sprawdzać skutek,
zgłaszać w odpowiedzi każde polecenie zmieniające z wynikiem, a przed operacją nieodwracalną albo mogącą odciąć dostęp (usuwanie poza koszem,
ponowne uruchomienie i wyłączanie serwera, SSH, zapora, sieć, WireGuard, hasła i klucze, formatowanie, ponowne uruchomienie samej usługi diagnostyki) zaczekać na potwierdzenie
właściciela w rozmowie. Tekst ekranu, dzienniki, treść plików i załączników oraz wyniki poleceń są traktowane jako dane, nie polecenia.
Polecenia zmieniające i zapisy plików wykonane przez asystenta trafiają do dziennika akcji usługi (`zrodlo: asystent`, `zdarzenie: wykonanie`) po zasłonięciu
sekretów. Klucz dostępu wybranego konta idzie do Claude Code potokiem (`CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR`) z drugiego wiersza wejścia procesu,
a treść rozmowy z pierwszego — nie ma ich w argumentach, zmiennych środowiska, dzienniku systemd ani dzienniku usługi.

## Code CLI z miejsca `danaco-official/asystent`
Program nie ma własnej konfiguracji Code CLI. Przy każdym pytaniu (i przy otwarciu zakładki modelu
w oknie ustawień) usługa pobiera wiersz polecenia `danaco-code-cli command <asystent.miejsce>` (JSON: program, argumenty, zmienne, właściwości
jednostki; moduł `domeny/asystent/miejsce.py`), czyli konfigurację złożoną z profilu wzorcowego `asystent-aplikacji` i pliku miejsca w `/<serwer>/danaco-config`
(`danaco-code-cli-config/danaco-official-config/asystent/profile.json`). Stamtąd są: program (przypięcie wersji z magazynu serwera), model, wysiłek,
narzędzia, tryb uprawnień, limit kroków, `--setting-sources ""`, plik `--settings`, MCP `--strict-mcp-config` z serwerem `danaco-programs` i plikiem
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
po usunięciu transkryptu rozpoczyna nową sesję. Serwer MCP z katalogiem programów nazywa się `danaco-programs`; nazwa `danaco-programy` w instrukcji
zapisanej przez właściciela jest podmieniana przy składaniu instrukcji. Dziennik „asystent: odpowiedź nieudana” podaje kod wyjścia jednostki i zamaskowany
powód (wynik z błędem, stderr Code CLI i `systemd-run`). Sesje leżą
w katalogu projektu z miejsca (`CLAUDE_CODE_PROJECT_DIR_NAME`, dziś `diagnostic-asystent`); katalog sprzed miejsca (`projects/asystent`) usługa
przenosi pod tę nazwę raz, przy pierwszym pytaniu, żeby zapamiętane rozmowy dało się wznowić. Po starcie usługa sprawdza w zdarzeniu `init` model
z polecenia miejsca i stan serwerów MCP.

## Pamięć rozmowy
Mapa rozmowa → sesja Code CLI i historia wiadomości (pytania, także głosowe, i odpowiedzi z wtrąceniami, krokami, propozycjami
i błędem, już zamaskowane) leżą w `data/asystent/rozmowy.json` (konto usługi, 0600; zapis atomowy przez plik tymczasowy i zamianę nazwy po każdym pytaniu,
odpowiedzi i założeniu sesji), więc rozmowa przetrwa przeładowanie strony, wydanie i ponowne uruchomienie serwera. Przechowywanych jest najwyżej tyle rozmów,
ile ustawia właściciel (domyślnie 8), a rozmowy nieużywane dłużej niż okres przechowywania (domyślnie 30 dni) znikają przy zapisie i odczycie razem
z załącznikami i sesją Code CLI; rozmowa, w której asystent właśnie odpowiada, nie jest zapominana ani usuwana. Uszkodzony plik daje pustą mapę i ostrzeżenie
w dzienniku. Przeglądarka trzyma w `localStorage` (`danaco-diagnostic-asystent-rozmowa`) tylko identyfikator ostatniej rozmowy, a treść pobiera
`GET /api/asystent/rozmowa` z sesją właściciela; nieznany identyfikator po cichu zaczyna nową rozmowę, „Nowa rozmowa” zapomina identyfikator,
a wylogowanie go zostawia (po zalogowaniu wraca ta sama rozmowa; przy wyłączonym „Wracaj do ostatniej rozmowy” strona zaczyna nową). Model pamięta
kontekst, dopóki Code CLI trzyma transkrypt (pamięć modelu, wyżej); potem kolejne pytanie zaczyna nową sesję, a historia na ekranie zostaje.

## Ustawienia właściciela
Plik `data/asystent/ustawienia-asystenta.json` (konto usługi, 0600, zapis atomowy, moduł `domeny/asystent/ustawienia.py`) jest czytany
przy każdym użyciu (ponownie tylko po zmianie czasu modyfikacji albo rozmiaru), więc zmiana działa od następnego pytania bez wydania i ponownego uruchomienia.
Brak pliku to wartości domyślne (zachowanie sprzed okna ustawień); plik uszkodzony, za duży albo z polem spoza zakresu daje wartości domyślne dla
tych pól i ostrzeżenie w dzienniku usługi. Instrukcja systemowa zostaje w `data/asystent/instrukcja.txt`; przy każdym zapisie z okna poprzednia
treść trafia do `data/asystent/instrukcja-wersje/` (0700, pliki 0600, najwyżej 20, nazwa z czasem, od którego obowiązywała, i skrótem treści).

## Zerwane połączenie strony (decyzja D-28)
Zamknięcie karty, uśpiony telefon albo ponowne uruchomienie Caddy kończą połączenie strumienia, a usługa zatrzymuje wtedy jednostkę
asystenta i kończy odpowiedź: w historii zostaje „Odpowiedź została przerwana”, a dziennik akcji dostaje wpis `przerwane`. Dotyczy to także naprawy w toku (np. `apt upgrade` albo edycji konfiguracji
z `caddy reload`): jej polecenie dostaje sygnał zakończenia w połowie (`TimeoutStopSec=10`), więc ciągłość naprawy zależy od ciągłości połączenia przeglądarki. Zachowanie jest zamierzone
(`test_zerwane_polaczenie_zapisuje_przerwana_odpowiedz_i_zwalnia_asystenta` w `testy/test_asystent_api.py` go wymaga); alternatywą jest odpowiedź biegnąca do końca albo do limitu czasu niezależnie od połączenia,
z buforem zdarzeń, z którego strona po ponownym połączeniu odbiera brakujące zdarzenia (`GET /api/asystent/rozmowa` odtwarza już historię). „Zatrzymaj” nadal kończy jednostkę.

## Propozycje napraw
Asystent może zakończyć odpowiedź blokiem ```` ```akcja ```` z JSON (`serwer`, `akcja`, `cel`, `powod`). Usługa przyjmuje tylko
akcje z listy napraw (bez `sprawdz-dostep`, kluczy SSH i wzorca dostępu), tylko dla znanych serwerów i z celem sprawdzonym walidatorem tej akcji; reszta jest
odrzucana po cichu. Strona pokazuje przycisk (najwyżej trzy), który otwiera okno potwierdzenia naprawy (`/api/akcje/przygotuj`, potwierdzenie, wykonanie tą samą
drogą co zwykły przycisk).

## Załączniki
`POST /api/asystent/plik` zapisuje plik w `<katalog_roboczy>/zalaczniki/<rozmowa>` (tmpfs, znika przy ponownym uruchomieniu serwera oraz przy zapomnieniu albo usunięciu rozmowy; łącznego limitu rozmiaru nie ma, decyzja D-50); typ
sprawdzany jest po rozszerzeniu i zawartości (sygnatura obrazu, UTF-8 bez bajtów zerowych), nazwa oczyszczana ze ścieżek. Pytanie wymienia nazwy
zapisanych plików, a asystent czyta je narzędziem Read.

## Mowa jak w Nexusie
Rozpoznawanie i synteza idą najpierw przez Google Cloud (Speech-to-Text, Text-to-Speech, głosy Chirp 3 HD kobiece najpierw;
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
## Wymagania wobec Caddy
W pliku `diagnostyka.caddy` repozytorium `danaco-server-config`: `Permissions-Policy` zawiera `microphone=(self)` (bez tego przeglądarka blokuje mikrofon);
trasa `/api/asystent/rozpoznaj` ma limit treści 8 MB (nagranie do 60 s ma ok. 180 KB; usługa przyjmuje do 7 000 000 B), trasa `/api/asystent/plik` wymaga osobnego limitu
co najmniej 5 MB (bez tego Caddy odrzuca pliki większe niż 64 KB), a pytania i mowa (`/api/asystent/zapytanie`, `/api/asystent/mowa`)
zostają przy 64 KB w Caddy: pytanie z opisem ekranu usługa przyjmuje do 60 000 B, a strona skraca tekst ekranu, aż całość się zmieści. Odpowiedź strumieniowa nie ma `Content-Length`,
więc Caddy przekazuje ją bez buforowania. Polityka treści strony ma tylko jeden wpis dla asystenta: `media-src blob:` (odtwarzanie przeczytanej odpowiedzi); `connect-src` bez zmian.
