# komponenty

## Cel
Komponenty interfejsu programu: ekrany, karty, okna, paski i podstawowe elementy. Każdy komponent ma własny katalog `komponenty/<nazwa>/` z arkuszem stylów
(`<nazwa>.css`), modułem ES (`<nazwa>.js`, gdy ma własną logikę), opisem `README.md` i — gdy ma stałe znaczniki w `index.html` — fragmentem `<nazwa>.html`.
Nazwa komponentu (nazwa katalogu) jest jego jedyną tożsamością: klasy CSS i identyfikatory elementów zaczynają się od `<nazwa>-`, kontener w `index.html`
ma `data-komponent="<nazwa>"`, a wpisy w `manifest.json` wskazują komponent po nazwie, nie po ścieżce. Nazwy są unikalne w całym drzewie.

Słownik nazw w opisach komponentów: ekran — pozycja nawigacji (Odwiedziny, Poczta, Dostępy, Danaco Config); karta — zakładka wewnątrz ekranu (Uruchomienia, Alarmy,
Raport…); podkarta — zakładka wewnątrz karty (Instrukcje, Polityka serwera…); panel — element boczny albo wysuwany (panel nawigacji, panel asystenta); okno —
okno dialogowe; obszar — część strony serwera (Procesy, Dyski, Kontenery…); blok — fragment treści z nagłówkiem.

Grupy: każdy komponent należy do jednej z 14 grup (pole `grupa` w `manifest.json`, sprawdzane przez `danaco_diagnostic/interfejs/manifest.py`; wykaz niżej jest
podzielony według grup). Katalogi na razie leżą płasko; przegrupowanie na `komponenty/<grupa>/<nazwa>/` jest osobną pracą po próbie walidatora interfejsu, więc
grupa nie zmienia dziś żadnej ścieżki ani nazwy klasy.

Reguły punktów styku (to, co komponentom wolno robić z cudzym kodem):
- Klasa CSS i identyfikator komponentu zaczynają się od jego nazwy; klasa bez takiego przedrostka jest wspólna i leży w warstwach ogólnych (`style/`: `k-*`, `mono`,
  `ikona`, `tylko-czytnik`). Przedrostki sprawdza walidator interfejsu (program `danaco-straznik-interfejsu`).
- Zmianę wyglądu cudzego elementu zapisuje się zmienną CSS (np. `--przycisk-wyrownanie`, `--plakietka-*`, `--miernik-*`), nie regułą na cudzej klasie. Dwie klasy
  z różnych arkuszy na jednym elemencie rozstrzyga kolejność arkuszy w `manifest.json`; zamierzone pary są wypisane w `szablon/README.md`.
- Importy między modułami: `podstawa` importuje tylko moduły wspólne i inne elementy podstawy, `szkielet` nie importuje komponentów domenowych, a komponent
  domenowy importuje podstawę, szkielet, moduły wspólne i własną grupę. Wyjątki oraz importy komponentów z modułów wspólnych są zamrożone w
  `testy/architektura/importy-interfejsu.json` (zapadka: lista nie rośnie, nowy import wymaga świadomego wpisu).
- Dane trafiają do drzewa DOM wyłącznie jako tekst (nigdy jako HTML), kolory pochodzą ze zmiennych motywu, a teksty dla właściciela są po polsku i bez żargonu.
- Części zmienne README komponentu (kto go importuje, jakie eksporty ma) oraz wykaz poniżej generuje `python3 narzedzia/interfejs/readme_komponentow.py`; resztę
  (Cel, Dane, Punkty styku, wykaz plików) pisze człowiek. Pierwsze zdanie sekcji „Cel” jest rolą komponentu w wykazie, więc ma być krótkie.
- Nowy komponent: katalog z plikami i `README.md` (Cel, Kto korzysta, Wykaz, Sprzątanie), wpisy w `manifest.json` (`arkusze`, `moduly` albo `pakiety_na_zadanie`,
  `kontenery`, `grupa`), potem `python3 narzedzia/interfejs/generuj_index.py` i `python3 narzedzia/interfejs/readme_komponentow.py`. Zmianę nazwy komponentu
  wykonuje `narzedzia/interfejs/przenies_komponent.py` (katalog, pliki, klasy, importy, wpisy manifestu, selektory testów).

## Kto korzysta
`szablon/index.html` (wpisy montujące generowane z `manifest.json`), `danaco_diagnostic/interfejs/` (składanie w jedną stronę), walidator interfejsu
(program `danaco-straznik-interfejsu`), testy przeglądarkowe, `testy/architektura/test_importy_interfejsu.py` i `testy/jednostkowe/interfejs/test_readme_komponentow.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis i wykaz komponentów po grupach (poniżej) | administrator | tak |

<!-- generowane: wykaz -->
Generuje je `python3 narzedzia/interfejs/readme_komponentow.py --wykaz` z pola `grupa` manifestu i pierwszego zdania sekcji „Cel” README każdego komponentu; nie edytuj ich ręcznie.

### podstawa (25)
Elementy wielokrotnego użytku bez wiedzy o domenie programu; importują tylko moduły wspólne i inne elementy podstawy.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `blok/` | Blok treści z nagłówkiem, opisem i poleceniem do skopiowania; budulec widoków obszarów. | administrator | tak |
| `dymek/` | Dymki z opisami przy najechaniu i przy fokusie z klawiatury oraz opisy elementów z katalogu opisów. | administrator | tak |
| `dziennik-zadania/` | Blok z wierszami dziennika (wynik zadania, usługi, kontenera) o stałej wysokości z przewijaniem. | administrator | tak |
| `fakty-wiersze/` | Lista faktów w wierszach (nazwa i wartość) na stronach szczegółów. | administrator | tak |
| `filtry/` | Filtry list: zwarty pasek z polem szukania i listami rozwijanymi, liczbą pozycji przy opcjach i zapamiętaniem ustawień w przeglądarce. | administrator | tak |
| `kafelek/` | Kafelki pulpitu i stron obszaru: serwer, obszar, strony firmy, werdykt i mini mierniki. | administrator | tak |
| `komunikat/` | Komunikat w bloku (uwaga, informacja, błąd) i pusty stan listy. | administrator | tak |
| `ladowanie/` | Stan ładowania: napis z kręcącym się znacznikiem. | administrator | tak |
| `link-akcji/` | Odnośnik w postaci tekstu wykonujący działanie na wierszu tabeli. | administrator | tak |
| `link-strzalka/` | Odnośnik z napisem i strzałką. | administrator | tak |
| `lista-stopniowa/` | Lista pokazywana stopniowo: „Pokaż kolejne”, „Pokaż wszystkie”, „Zwiń listę”. | administrator | tak |
| `miernik/` | Miernik poziomu z progami: pasek wypełnienia w kolorze stanu. | administrator | tak |
| `okno/` | Powłoka okna dialogowego: nagłówek, treść, stopka i komunikaty w oknie. | administrator | tak |
| `plakietka/` | Plakietka stanu z ikoną w kolorze poziomu: w normie, ostrzeżenie, krytyczne, informacja albo neutralna. | administrator | tak |
| `pole/` | Pola formularzy: etykieta, pole tekstowe, lista wyboru, wyszukiwanie i podpowiedzi. | administrator | tak |
| `powiadomienie/` | Powiadomienia przemijające i ogłoszenia dla czytników ekranu. | administrator | tak |
| `przegladanie-opisow/` | Przeglądanie opisów strzałkami w statystykach i legendach. | administrator | tak |
| `przycisk/` | Przyciski akcji i ikon, grupy przycisków oraz powód wyłączenia przycisku napraw. | administrator | tak |
| `roznice/` | Widok różnic tekstu: dodane i usunięte wiersze oznaczone znakiem i opisem dla czytnika ekranu, z przejściem między seriami zmian. | administrator | tak |
| `rozwijany-blok/` | Blok z nagłówkiem, który użytkownik rozwija i zwija; stan otwarcia przetrwa odświeżenie widoku (strona przerysowuje się co kilka sekund). | administrator | tak |
| `statystyki/` | Pasmo statystyk na stronie: liczby z podpisami i odnośnikami. | administrator | tak |
| `symbole-ikon/` | Zestaw symboli ikon SVG wstawianych odwołaniem. | administrator | tak |
| `tabela/` | Tabela danych z priorytetami kolumn, trybem kart na wąskim ekranie i nawigacją strzałkami. | administrator | tak |
| `wstega/` | Wstęga ostatniej godziny: stan w każdej minucie. | administrator | tak |
| `zaznaczanie-hurtowe/` | Zaznaczanie hurtowe w tabelach i listach: pole w nagłówku, pasek akcji na zaznaczonych pozycjach, okno potwierdzenia i wykonywanie po kolei z postępem. | administrator | tak |

### szkielet (22)
Ramy strony: nagłówek, nawigacja, pulpit, strony serwera i obszaru, okna wspólne, szczegóły elementów i instalacja aplikacji na telefonie.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `baner/` | Baner nad treścią: brak połączenia, błąd usługi, nieaktualne dane, różne wersje strony i usługi. | administrator | tak |
| `bez-javascriptu/` | Komunikat dla przeglądarki z wyłączonym JavaScriptem. | administrator | tak |
| `komunikat-aplikacji/` | Komunikaty aplikacji u dołu ekranu: nowa wersja programu i propozycja powiadomień. | administrator | tak |
| `naglowek/` | Nagłówek aplikacji: logo, nawigacja główna, przyciski, stan połączenia i przewijanie. | administrator | tak |
| `naglowek-strony/` | Pasmo nagłówka strony: okruszki, tytuł, opis, akcje i karta „w skrócie”. | administrator | tak |
| `nowa-wersja/` | Wykrywanie nowej wersji programu i przeładowanie strony. | administrator | tak |
| `obszary/` | Panel obszarów serwera: lista obszarów z licznikami uwag i przełącznik serwera. | administrator | tak |
| `okno-naprawy/` | Okno potwierdzenia naprawy (okno skutków): ocena ryzyka, ostrzeżenia, hasło i wykonanie naprawy; tą samą drogą idą inne działania przez okno skutków (Danaco Config, Dostępy, paleta poleceń). | administrator | tak |
| `panel-akcji/` | Panel działań na stronie szczegółów: przyciski napraw i powód ich blokady. | administrator | tak |
| `panel-nawigacji/` | Panel ze wszystkimi stronami programu wysuwany pod nagłówkiem. | administrator | tak |
| `pomin-do-tresci/` | Odnośnik pomijający nawigację dla czytników ekranu i klawiatury. | administrator | tak |
| `pomoc/` | Ekran „Pomoc”: rozdziały, słowniczek i strona „brak strony”. | administrator | tak |
| `propozycja-powiadomien/` | Propozycja włączenia powiadomień po instalacji aplikacji. | administrator | tak |
| `pulpit/` | Pulpit: kafelki serwerów i stron, alarmy i ostatnie naprawy. | administrator | tak |
| `stan-polaczenia/` | Plakietka stanu połączenia w nagłówku. | administrator | tak |
| `stopka/` | Stopka programu: logo, teksty o stanie i odnośniki. | administrator | tak |
| `strona-obszaru/` | Widok strony obszaru serwera. | administrator | tak |
| `strona-serwera/` | Widok strony serwera: werdykt, alarmy i kafelki obszarów. | administrator | tak |
| `szczegoly/` | Strony szczegółów: proces, usługa, kontener, maszyna, sesja, alarm i grupa. | administrator | tak |
| `szukaj/` | Wyszukiwanie i paleta poleceń: lupa w nagłówku, skrót „/” i Ctrl+K (Cmd+K) otwierają okno z polem. | administrator | tak |
| `telefon/` | Instalacja aplikacji na telefonie i powiadomienia z przeglądarki. | administrator | tak |
| `tresc/` | Obszar treści strony, w którym rysowany jest widok. | administrator | tak |

### wlasciciel (2)
Logowanie i profil właściciela.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `logowanie/` | Logowanie do programu: karta logowania, sesja, wylogowanie i wygaśnięcie sesji. | administrator | tak |
| `profil/` | Profil właściciela: dane, zmiana hasła, urządzenia i powiadomienia. | administrator | tak |

### serwery (1)
Dodawanie i usuwanie serwerów Danaco.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `serwery-dodawanie/` | Dodawanie i usuwanie serwerów: formularz, postęp kroków i klucz publiczny. | administrator | tak |

### obszary (29)
Obszary serwera z rejestru obszarów oraz alarmy i wspólny układ formularzy zarządzania serwerem.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `aktualizacje/` | Obszar „Aktualizacje”: dostępne aktualizacje systemu, ich instalacja, wstrzymanie pakietów i historia instalacji. | administrator | tak |
| `alarm/` | Karta jednego alarmu: poziom, treść, rada, odnośniki do elementu i działania (wyciszenie). | administrator | tak |
| `alarmy/` | Obszar „Alarmy”: lista alarmów serwera i odnośniki do historii. | administrator | tak |
| `alarmy-dzialania/` | Wyciszanie alarmów, szybkie działania na alarmach, historia i informacje o wyciszeniach na pulpicie. | administrator | tak |
| `automatyzacje/` | Obszar serwera „Automatyzacje”: synchronizacja konfiguracji danaco-config z GitHubem na wszystkich serwerach jednym przyciskiem oraz zadania automatyczne z harmonogramem. | administrator | tak |
| `centrum-napraw/` | Obszar serwera „Centrum napraw”: problemy wykryte w stanie serwera, dla których jest gotowa naprawa z zamkniętej listy. | administrator | tak |
| `danaco-too/` | Obszar „Danaco Too” serwera danaco-server: rdzeń i usługi, wydania, kolejka kont modelu, urządzenia, dziennik, połączenie programu z rdzeniem i rozmowa z asystentem Too. | administrator | tak |
| `dostep/` | Obszar „Dostęp”: klucze SSH, ustawienia SSH i tunel do komputera. | administrator | tak |
| `dyski/` | Obszar „Dyski”: punkty montowania, największe katalogi, macierze RAID i zdrowie dysków. | administrator | tak |
| `dzienniki/` | Obszar „Dzienniki”: wpisy dziennika systemowego z filtrami i stronicowaniem. | administrator | tak |
| `formularz-zarzadzania/` | Wspólny układ formularzy działań zarządzających serwerem (konta, zapora, dzienniki, kontenery, dyski). | administrator | tak |
| `historia-napraw/` | Historia napraw z dziennika usługi, naprawy całego serwera i ich opisy. | administrator | tak |
| `konta/` | Obszar „Konta”: konta użytkowników serwera, ich grupy, hasła i blokady. | administrator | tak |
| `kontenery/` | Obszar „Kontenery”: stan kontenerów, uruchamianie, zatrzymywanie, restart, wstrzymywanie i wznawianie, usuwanie (także działającego, po zatrzymaniu), dziennik oraz woluminy i katalogi. | administrator | tak |
| `kopie/` | Obszar „Kopie”: stan kopii zapasowych, starsze sesje i dziennik sesji kopii. | administrator | tak |
| `kosz/` | Kosz: podsumowanie obszaru, przeglądanie i przywracanie wpisów oraz opróżnianie jednym działaniem. | administrator | tak |
| `maszyny/` | Obszar „Maszyny wirtualne”: strefy, start w strefie i pobranie wyników przed zatrzymaniem. | administrator | tak |
| `pamiec/` | Obszar „Pamięć”: wykorzystanie pamięci i wymiany, procesy zajmujące pamięć. | administrator | tak |
| `polaczenia/` | Obszar serwera „Połączenia”: test na żywo połączeń serwera (SSH, sieć prywatna, tunel, usługi sieciowe, Danaco Too) i naprawa jednym kliknięciem. | administrator | tak |
| `procesor/` | Obszar „Procesor”: obciążenie, oczekiwanie i zdania oceny. | administrator | tak |
| `procesy/` | Obszar „Procesy”: procesy wymagające uwagi, porządek procesów i sesji, pełna lista na żądanie. | administrator | tak |
| `sesje-claude/` | Sesje Claude: procesy ze stanu, sesje zapisane na dysku, opis i przebieg rozmowy oraz przejęcie. | administrator | tak |
| `siec/` | Obszar „Sieć”: interfejsy, drogi i role. | administrator | tak |
| `uslugi/` | Obszar „Usługi”: usługi systemowe, ich projekty, ważność i dziennik usługi. | administrator | tak |
| `uwierzytelnienia/` | Obszar serwera „Uwierzytelnienia”: klucze dostępu i klucze SSH GitHuba ze sprawdzeniem ważności oraz stan kluczy dostępu kont modelu. | administrator | tak |
| `witryny/` | Obszar „Witryny”: witryny i certyfikaty serwera WWW oraz sprawdzenia odnośników. | administrator | tak |
| `wykres/` | Wykresy ostatniej godziny: linie, pola, siatka, legenda i oś czasu. | administrator | tak |
| `zadania/` | Obszar „Zadania”: zadania zaplanowane (timery systemd), przebiegi i dzienniki. | administrator | tak |
| `zapora/` | Obszar „Zapora”: reguły zapory UFW i blokady Fail2ban. | administrator | tak |

### pliki (7)
Eksplorator plików serwera, edytor oraz okna właściwości, uprawnień i przywracania z kopii.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `edytor/` | Edytor plików: edytor kodu ładowany przy otwarciu pliku, szkic niezapisanych zmian i pytanie przy opuszczaniu edytora. | administrator | tak |
| `eksplorator/` | Eksplorator plików serwera: lista katalogu, ścieżka, wysyłanie, operacje na plikach i zbiorcze. | administrator | tak |
| `element-sciezki/` | Pełna ścieżka pliku albo katalogu z działaniami (kopiowanie, otwarcie w eksploratorze, edytorze i terminalu). | administrator | tak |
| `przywracanie-kopii/` | Okno przywracania plików z punktu kopii: zamontowana kopia, różnice i przywrócenie. | administrator | tak |
| `tabela-plikow/` | Tabela plików i wpisów z kolumnami nazwy, daty, uprawnień, liczby i działań. | administrator | tak |
| `uprawnienia/` | Karta uprawnień pliku i katalogu: bity, właściciel, grupa i zmiana rekurencyjna. | administrator | tak |
| `wlasciwosci/` | Okno właściwości pliku lub katalogu: informacje, suma kontrolna, historia i karty. | administrator | tak |

### terminal (2)
Terminal w przeglądarce i samouczek poleceń.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `samouczek/` | Samouczek terminala: polecenia ogólne i właściwe dla serwera oraz skróty. | administrator | tak |
| `terminal/` | Terminal w przeglądarce: połączenie, klawisze dodatkowe i wznawianie sesji. | administrator | tak |

### asystent (4)
Asystent AI: panel, pasek na wierzchu, ustawienia i pole wyboru załączników.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `asystent/` | Asystent AI: panel boczny, pływający pasek z polem pytania, dyktowaniem i rozmową głosową, rozmowa z modelem i jego propozycje napraw. | administrator | tak |
| `asystent-plik-wejscie/` | Ukryte pole wyboru plików dla załączników rozmowy z asystentem. | administrator | tak |
| `pasek-wierzch/` | Pasek rozmowy głosowej w osobnym oknie zawsze na wierzchu (Document Picture-in-Picture). | administrator | tak |
| `ustawienia-asystenta/` | Okno ustawień asystenta: historia i pamięć rozmów, głos, mikrofon, instrukcja systemowa, podgląd modelu z miejsca Code CLI i diagnoza toru rozmowy głosowej. | administrator | tak |

### poczta (1)
Ekran „Poczta”.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `poczta/` | Ekran „Poczta”: domeny, konta, skrzynki, wiadomości i przekazywanie. | administrator | tak |

### strony (1)
Ekran „Strony i usługi firmy”.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `strony/` | Ekran „Strony i usługi firmy”: sprawdzanie z zewnątrz przez serwery Danaco. | administrator | tak |

### odwiedziny (1)
Ekran „Odwiedziny”.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `odwiedziny/` | Ekran „Odwiedziny”: statystyki witryn i usług firmy oraz wyniki w Google. | administrator | tak |

### repozytorium-konfiguracji (6)
Repozytorium konfiguracji `/<serwer>/danaco-config`: widok, drzewo plików, karty pliku, historia, edycja i wdrożenie.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `konfiguracja-drzewo/` | Drzewo plików repozytorium konfiguracji ze znacznikami niezatwierdzonych zmian i wyszukiwaniem po fragmencie ścieżki. | administrator | tak |
| `konfiguracja-edycja/` | Edytor pliku repozytorium konfiguracji: kontrola składni i ryzyk, zapis z zatwierdzeniem w historii i usuwanie pliku przez okno skutków. | administrator | tak |
| `konfiguracja-historia/` | Historia zmian repozytorium konfiguracji z gita: dla jednego pliku (ze śledzeniem zmiany nazwy i wpisami sprzed połączenia katalogów) albo dla całego repozytorium z listą plików każdego zatwierdzenia. | administrator | tak |
| `konfiguracja-plik/` | Widok jednego pliku repozytorium konfiguracji w czterech kartach: treść, różnice, historia i edycja. | administrator | tak |
| `konfiguracja-wdrozenie/` | Wdrożenia i testy katalogów repozytorium konfiguracji z wynikiem narzędzia wdrożenia. | administrator | tak |
| `repozytorium-konfiguracji/` | Ekran repozytorium konfiguracji `/<serwer>/danaco-config` w temacie „Narzędzia”: stan, drzewo plików, widok pliku, historia, edycja i wdrożenie. | administrator | tak |

### konfiguracja-code-cli (20)
Ekran „Danaco Config”: powłoka z kartami (uruchomienia, alarmy, raport, wersje, konfiguracja, instrukcje i polityka, historia zmian, hooki) i ich okna.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `config-alarmy/` | Karta „Alarmy” na ekranie Danaco Config: naruszenia zasady Code CLI, wynik przeszukania kodu projektów i wyjątki zatwierdzone przez właściciela. | administrator | tak |
| `config-code-cli/` | Sekcja „Code CLI” na stronie miejsca Code CLI: pozycje katalogu opcji jako zwarty formularz z opisem, kontrolką i zapisem przez podgląd. | administrator | tak |
| `config-edycja/` | Zmiana konfiguracji miejsc Code CLI: lista miejsc do zmiany (karta „Konfiguracja”) i formularz miejsca (`#/danaco-config/miejsce/<projekt>/<miejsce>/edycja`). | administrator | tak |
| `config-historia-zasobow/` | Podkarta „Historia” karty „Instrukcje i polityka”: zmiany instrukcji, narzędzi Danaco, polityki i nowych miejsc z różnicami i cofaniem. | administrator | tak |
| `config-instrukcja/` | Podkarta „Instrukcje” karty „Instrukcje i polityka”: treść podstawy, dopisek i bloki miejsca oraz edycja bloków wspólnych. | administrator | tak |
| `config-mcp/` | Podkarta „Narzędzia Danaco” karty „Instrukcje i polityka”: wybór serwerów narzędzi (MCP), narzędzi, dziedzin i programów dostępnych w sesji miejsca. | administrator | tak |
| `config-miejsce/` | Strona jednego miejsca Code CLI: zgodność na serwerach, wartości pól, treść sekcji, konfiguracja złożona i ostatnie zmiany. | administrator | tak |
| `config-nowe-miejsce/` | Okno „Nowe miejsce” w zakładce Danaco Config: założenie miejsca Code CLI z szablonu z katalogu `danaco-code-cli-config/szablony`. | administrator | tak |
| `config-podagenci/` | Podkarta „Podagenci w tle” karty „Instrukcje i polityka”: modele i limity podagentów w tle z podglądem i zapisem przez okno potwierdzenia. | administrator | tak |
| `config-podglad-zasobu/` | Wspólny podgląd zmiany spoza katalogu miejsca: ryzyko, różnice, złożone pliki miejsc i przycisk zapisu z oknem potwierdzenia. | administrator | tak |
| `config-polityka/` | Podkarta „Polityka serwera” karty „Instrukcje i polityka”: ustawienia środowiska, język odpowiedzi, wykluczenia i hooki polityki zarządzanej. | administrator | tak |
| `config-publikacja/` | Podkarta „Wysyłanie na inny serwer” karty „Instrukcje i polityka”: stan wysyłania zmian konfiguracji do GitHuba i na inny serwer Danaco oraz powody blokady. | administrator | tak |
| `config-raport/` | Karta „Raport” na ekranie Danaco Config: wszystkie miejsca wszystkich serwerów w jednej tabeli. | administrator | tak |
| `config-uruchomienia/` | Karta „Uruchomienia” na ekranie Danaco Config: wychwytywanie uruchomień Claude, grupy z filtrami i szczegóły. | administrator | tak |
| `config-wersje/` | Karta „Wersje Code CLI” na ekranie Danaco Config: produkcja, staging, przypięcie i powrót do poprzedniej wersji. | administrator | tak |
| `config-zasoby/` | Karta „Instrukcje i polityka” na ekranie Danaco Config: powłoka z podkartami edytorów konfiguracji spoza katalogu miejsca. | administrator | tak |
| `config-zmiany/` | Karta „Historia zmian” na ekranie Danaco Config: autorzy, różnice zatwierdzeń, cofnięcie zmiany i wysłanie zaległych zatwierdzeń do GitHuba. | administrator | tak |
| `config-zmienne-danaco/` | Podkarta „Zmienne Danaco” karty „Instrukcje i polityka”: zasady wydań Code CLI i rejestr zmiennych Danaco. | administrator | tak |
| `hooki/` | Karta „Hooki” na ekranie Danaco Config: reguły hooków (skryptów uruchamianych przez Code CLI przy zdarzeniach) jako dane — lista, formularz, próby i dziennik. | administrator | tak |
| `zakladka-config/` | Powłoka ekranu Danaco Config w temacie „Narzędzia”: nagłówek strony, karty (lista `KARTY_CONFIG`), pasek ponownego składania miejsc, stany ładowania i błędu oraz liczby w skrócie. | administrator | tak |

### narzedzia (5)
Ekrany z tematu „Narzędzia”: wydania, koszty i limity, zlecenia, konta modelu, dostępy.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `dostepy/` | Ekran „Dostępy” (`#/dostepy`): konta i konsole terminala, dostęp asystenta oraz konta techniczne automatów między serwerami. | administrator | tak |
| `konta-modelu/` | Ekran „Konta modelu” (`#/konta-modelu`): tabela kont modelu, klucze dostępu, logowanie do subskrypcji i reguły przełączania kont. | administrator | tak |
| `koszty/` | Ekran „Koszty i limity” (`#/koszty`): konta modelu, zużycie sesji i agentów oraz limity pracy agentów z alarmami od 80 % i od 100 %. | administrator | tak |
| `wydania/` | Ekran „Wydania” (`#/wydania`): wydanie programu ze strony w pięciu krokach, od kontroli po sprawdzenie produkcji. | administrator | tak |
| `zlecenia/` | Ekran „Centrum zleceń” (`#/zlecenia`): podgląd i sterowanie zespołem agentów w tle. | administrator | tak |
<!-- koniec -->

## Sprzątanie
Nic nie przyrasta. Komponent niepotrzebny usuwa się razem z wpisami w `manifest.json` (w tym z polem `grupa`); wpisy `index.html` i wykaz powyżej odtwarzają generatory.
