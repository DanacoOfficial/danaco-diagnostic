# app/testy/przegladarka

## Cel
Scenariusze testu strony w przeglądarce (Playwright, Node.js): sprawdzają `index.html` z osadzonym stanem
otwarty z dysku i w trybie na żywo na wszystkich trasach (`#/…`), przejścia między podstronami i „wstecz” (przewinięcie,
filtr, liczba wierszy), stopniowe „Pokaż więcej”, brak poziomego przewijania, wystających tabel, przyciętych komórek,
ściśniętej kolumny z nazwą i nakładania w nagłówku przy 400, 820, 1366 i 1920 px przy jasnym i ciemnym ustawieniu systemu (strona ma tylko jasny wygląd) oraz przy szerokościach
pośrednich 560–1460 px (stan próbny ma długie nazwy kontenerów jak na danaco-nexus), osadzone kroje, okna potwierdzenia
wszystkich napraw, historię napraw, zadania zaplanowane (lista z filtrami, szczegóły z historią przebiegów i dziennikiem, uruchomienie, włączanie i wyłączanie), dymki z opisami, zarządzanie serwerem (konta, zapora, dzienniki, kontenery, witryny i dyski z odczytami na żądanie),
kosz w eksploratorze (lista, sortowanie, filtry, przywracanie, konflikt nazw, usuwanie na stałe, podgląd tylko do odczytu, układ w telefonie),
okno uprawnień (odczyt, prawa i zapis ósemkowy, ACL, rekurencja z podglądem i drugim potwierdzeniem, wiele wpisów, odmowa dla plików systemowych, telefon, dostępność),
kopie zapasowe (lista punktów przywracania z uwagą o retencji, montowanie, podgląd kopii tylko do odczytu w eksploratorze, widoku pliku i we Właściwościach, okno przywracania: dawne miejsce, zastąpienie z koszem, nowa nazwa, brak kosza, plik krytyczny, katalog wpisany ręcznie, porównanie wersji, błąd FUSE, jeden punkt na serwer, samoczynne odmontowanie, telefon, axe-core),
okno właściwości (zakładki z klawiaturą, dane pliku i katalogu, rozmiar i suma SHA-256 na żądanie z wynikiem częściowym i błędem, kopiowanie ścieżki z awaryjnym zaznaczeniem, uprawnienia w zakładce, zmiana nazwy, przeniesienie, kopiowanie z konfliktem nazwy, ZIP, usunięcie do kosza, zamknięcie w trakcie operacji, historia, wpis chroniony i z kosza, telefon, dostępność; zrzuty do katalogu z `DANACO_ZRZUTY_WLASCIWOSCI`),
edytor plików (przycisk „Edytuj”, nowy plik, kolorowanie składni, szukaj i zamień, cofnij, Ctrl+S, ostrzeżenie o niezapisanych zmianach, konflikt, limit 2 MiB, tryb awaryjny bez pakietu, dostępność),
zakładkę Odwiedziny (przegląd ze zmianą względem poprzedniego okresu, wykresem z drugim przebiegiem, „Teraz na stronach” i zestawieniem witryn z informacją o braku dziennika, wizyty, karta wizyty, eksport CSV listy wizyt i zestawień, Google, filtry, stany ładowania, pusty i błędu, telefon, zwijane filtry, karta najważniejszych wniosków i „Co liczymy jako ludzi?”),
hierarchię domen w odwiedzinach (witryny z aliasami, zwijane usługi pod domeną, sekcje testowe, techniczne i zaparkowane, hosty bez dziennika, wizyty niepewne, próby robotów, przypis o zmianie źródła danych),
obsługę klawiatury, nagłówek (tematy główne w pasku i panel ze wszystkimi stronami: najechanie z opóźnieniami, dotyk, klawiatura, aria, telefon, ograniczony ruch, axe-core), aplikację na telefon (manifest, rejestracja service workera, sekcja „Telefon i powiadomienia” z atrapą subskrypcji push, instrukcja dla iPhone'a),
zakładka Poczta (domeny, konta, hasła pokazywane raz, usuwanie z wpisaniem adresu, skrzynka z treścią HTML w piaskownicy, załączniki, przekazywanie Cloudflare, brak tokenu, telefon), porządek procesów i sesji (grupy, pozostałości z dowodem końca sesji, filtry projektu i ważności, zakończenie z podglądem i słowem potwierdzenia), opis usług i stan sesji, dane zatrute (XSS), niepełne i znikające, odporność na uszkodzony stan oraz audyt
dostępności axe-core. Uruchamia je `test_strona_przegladarka.py`, pomijany, gdy brak Node.js, modułu Playwright albo
przeglądarki Chromium (scenariusze kończą się wtedy kodem wyjścia 3). Zmienna `DANACO_SCENARIUSZE` (nazwy funkcji
scenariuszy rozdzielone przecinkami) ogranicza przebieg do wybranych scenariuszy. Zmienna `DANACO_KOLEJKA` (wspólny katalog) dzieli
scenariusze `scenariusze.cjs`, `asystent.cjs` i `aktualizacja.cjs` między równoległe procesy (`../rownolegle.py`): scenariusz wykonuje ten proces, który
pierwszy założy jego znacznik. Każdy scenariusz otwiera własną kartę i nie zależy od poprzednich; długie przebiegi są podzielone na niezależne
scenariusze (trasy z pliku i na żywo, układ i dwie grupy szerokości pośrednich, dane zatrute i niepełne, dwie połowy 120 uszkodzonych stanów).
Po każdym scenariuszu wypisywany jest wiersz `CZAS  <scenariusz> <sekundy> s`. Ciemne ustawienie systemu jest sprawdzane w układzie i dostępności
na wszystkich szerokościach tylko wtedy, gdy strona ma reguły `prefers-color-scheme`; bez nich wystarcza jedno sprawdzenie wyglądu przy 1366 px. Zmienna `DANACO_ZRZUTY` (katalog) włącza zapis zrzutów ekranu nagłówka ze scenariusza nagłówka.

## Kto korzysta
Konto `admin` przy weryfikacji strony; test jest pomijany w środowisku bez przeglądarki.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `scenariusze.cjs` | scenariusze Playwright: trasy, przejścia, listy, układ, jasny wygląd, kroje, okna napraw, dymki, klawiatura, dane, dostępność | admin | tak |
| `dostep-probny.json` | odpowiedzi „sprawdź dostęp” (warianty nie-zapisany, zgodny, roznice) zapisane z prawdziwego kodu; kształt pilnuje `test_dostep.py` | admin | tak |
| `asystent.cjs` | scenariusze asystenta AI w Chromium: jedna pływająca forma (pasek i pigułka bez gwiazdki w dymku), menu „+”, wysyłanie z paska do panelu, załączniki (wybór, walidacja, odmowa 413, znaczniki, nazwy w pytaniu), dyktowanie z atrapą mikrofonu, panel boczny (strumień, zatrzymanie, nowa rozmowa, szerokość, kontekst ekranu, bezpieczny Markdown, przycisk naprawy otwierający okno potwierdzenia), przełączanie trybów, okno głosowe (podgląd „Kontekst” równy wysłanemu obiektowi, fokus nie jest zaznaczeniem, przeciąganie, róg, klawiatura, brak nakładania na nagłówek, terminal i panel stron, 400 / 1366 / 1920 px), brak mowy i niedostępność, wylogowanie, ruch ograniczony i kolory wymuszone, axe-core; scenariusze rozmowy głosowej są w `asystent-glos.cjs`; zrzuty trafiają do `DANACO_ZRZUTY`; uruchamia je `../test_asystent_przegladarka.py` | admin | tak |
| `asystent-glos.cjs` | scenariusze rozmowy głosowej asystenta: pełny obieg (słuchanie, rozpoznanie, odpowiedź zdanie po zdaniu, brak `speechSynthesis`, ogłaszanie stanu), start z paska i pigułki, wybór głosu (lista z usługi, zapamiętanie, głos w żądaniu mowy), wtrącenia modelu czytane na głos (bez etykiet kroków, bez powtórzeń), wypełniacz „Odpowiem za moment.” raz na pytanie, przerwanie głosem w czasie czytania, „Zatrzymaj” w słuchaniu, przetwarzaniu i rozpoznawaniu, brak zgody na mikrofon i błąd syntezy | admin | tak |
| `asystent-pomoce.cjs` | wspólne pomoce scenariuszy asystenta: otwieranie strony z atrapami mikrofonu i odtwarzania, selektory paska, pigułki i okna, pomiary, wynik sprawdzeń, axe-core | admin | tak |
| `stub-asystent.cjs` | atrapa tras `/api/asystent/*` dla `stub-api.cjs`: stan, strumień zdarzeń w wariantach (zwykła, praca z krokami, wolna, długa, błąd, zajęty, wygasła sesja), rozpoznawanie (także wolne), lista głosów, przyjmowanie plików (także odmowa 413) i synteza mowy o ustawianej długości dźwięku | admin | tak |
| `terminal.cjs` | scenariusze terminala w Chromium: otwarcie, samouczek (wstawianie bez Entera), wpisywanie i polskie znaki, kolory przy polityce treści, schowek, zmiana rozmiaru, 400 i 1366 px, limit, zerwanie połączenia, powrót do widoku, odświeżenie strony, wylogowanie, axe-core (`DANACO_SCENARIUSZE`, zrzuty do `DANACO_ZRZUTY`) | admin | tak |
| `stub-terminal.cjs` | atrapa tras `/api/terminal/*` dla `stub-api.cjs`: powłoka próbna ze strumieniem zdarzeń z numerami bajtów, wejściem z położeniem, rozmiarem i zamknięciem; warianty: limit, wyłączony serwer, zerwanie strumienia | admin | tak |
| `kolejka.cjs` | podział scenariuszy jednego pliku między równoległe procesy (`DANACO_KOLEJKA`, znacznik `mkdir` na scenariusz) | admin | tak |
| `stub-api.cjs` | atrapa API usługi (pakiet edytora `/edytor.js` i `/_plik` do zmiany pliku poza stroną, `/api/procesy/porzadek` z odpowiedzią z `porzadek.json` zapisanego przez test, `/api/zdrowie`, `/api/stan`, `/api/akcje/dziennik`, `/api/zadania/szczegoly`, `/api/strony/szczegoly` z pliku `szczegoly-stron.json` obok stanu, akcje, pliki, uprawnienia, właściwości, przenoszenie, kopiowanie, ZIP i historia ścieżki, kosz, powiadomienia, poczta, Cloudflare i odczyty zarządzania serwerem) dla testu na żywo bez prawdziwej usługi; serwuje też stronę i pliki aplikacji, żeby service worker miał kontekst bezpieczny | admin | tak |
| `aktualizacja.cjs` | scenariusze samoczynnej aktualizacji strony w Chromium: bezczynna strona po zmianie wersji w usłudze przeładowuje się na tę samą trasę, edytor z niezapisanym tekstem, okno potwierdzenia, działający terminal i rozmowa z asystentem (tekstowa i głosowa) tylko pokazują komunikat i przeładowują po zakończeniu, powrót na pierwszy plan (widoczność karty, `pageshow`, `focus`) uruchamia sprawdzenie, brak pętli przeładowań, service worker po aktualizacji, subskrypcja push po przeładowaniu, propozycja powiadomień w zainstalowanej aplikacji; uruchamia je `../test_aktualizacja_przegladarka.py` | admin | tak |
| `service-worker.cjs` | test skryptu service workera (push, kliknięcie w powiadomienie, brak połączenia) w Node.js bez przeglądarki; uruchamia go `../test_service_worker.py` | admin | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; test pisze wyłącznie do katalogów tymczasowych usuwanych po zakończeniu.
