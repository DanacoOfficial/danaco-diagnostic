# komponenty

## Cel
Komponenty interfejsu programu diagnostycznego: panele, okna, paski, widoki i podstawowe elementy. Każdy komponent ma własny katalog z arkuszem stylów,
modułem ES (gdy ma własną logikę), opisem i — gdy ma stałe znaczniki w `index.html` — z fragmentem `.html`. Nowy panel to nowy katalog i wpisy
montujące w `index.html`.

Kolejność wpisów `<link rel="stylesheet">` w `index.html` ma znaczenie: reguły komponentów leżą w jednej warstwie, więc przy równej specyficzności
wygrywa arkusz wpisany później. Komponent rozszerzający element podstawowy (np. `kosz` rozszerza `tabela-plikow`) stoi po nim; obecna kolejność
odtwarza kolejność reguł dawnego, jednoplikowego arkusza. Zmianę wyglądu cudzego elementu zapisuje się zmienną CSS (np. `--przycisk-wyrownanie`),
nie regułą na cudzej klasie.

## Kto korzysta
`szablon/index.html` (wpisy montujące), `danaco_diagnostic/skladanie_interfejsu.py` (składanie w jedną stronę), walidator interfejsu
(program `danaco-straznik-interfejsu`), testy przeglądarkowe.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `aktualizacje/` | Obszar „Aktualizacje”: dostępne aktualizacje systemu, ich instalacja, wstrzymanie pakietów i historia instalacji. | administrator | tak |
| `alarm/` | Karta jednego alarmu: poziom, treść, rada, odnośniki do elementu i działania (wyciszenie). | administrator | tak |
| `alarmy/` | Obszar „Alarmy”: lista alarmów serwera i odnośniki do historii. | administrator | tak |
| `alarmy-dzialania/` | Wyciszanie alarmów, szybkie działania na alarmach, historia i informacje o wyciszeniach na pulpicie. | administrator | tak |
| `asystent/` | Asystent AI: panel boczny, pływający pasek z polem pytania, dyktowaniem i rozmową głosową, rozmowa z modelem i jego propozycje napraw. | administrator | tak |
| `asystent-plik-wejscie/` | Ukryte pole wyboru plików dla załączników rozmowy z asystentem. | administrator | tak |
| `automatyzacje/` | Obszar „Automatyzacje”: synchronizacja danaco-config serwer ↔ GitHub ↔ drugi serwer ze złożeniem miejsc Code CLI jednym przyciskiem oraz automatyczne naprawy i synchronizacje z harmonogramem (włącz, wyłącz, uruchom teraz). | administrator | tak |
| `baner/` | Baner nad treścią: brak połączenia, błąd usługi, nieaktualne dane, różne wersje strony i usługi. | administrator | tak |
| `bez-javascriptu/` | Komunikat dla przeglądarki z wyłączonym JavaScriptem. | administrator | tak |
| `blok/` | Blok treści z nagłówkiem, opisem i poleceniem do skopiowania; budulec widoków obszarów. | administrator | tak |
| `config-alarmy/` | Zakładka „Alarmy” w Danaco Config: naruszenia zasady Code CLI, kod w projektach i wyjątki. | administrator | tak |
| `config-edycja/` | Zmiana konfiguracji miejsca Code CLI: lista miejsc i formularz z podglądem i zapisem przez okno potwierdzenia. | administrator | tak |
| `config-miejsce/` | Strona jednego miejsca Code CLI: zgodność na serwerach, pola, treść, konfiguracja złożona i historia. | administrator | tak |
| `config-raport/` | Zakładka „Raport” w Danaco Config: wszystkie miejsca obu serwerów w jednej tabeli. | administrator | tak |
| `config-code-cli/` | Sekcja „Code CLI” na stronie miejsca Code CLI: pozycje katalogu Code CLI z prostym opisem, kontrolką, wartością startową i zapisem przez podgląd. | administrator | tak |
| `config-uruchomienia/` | Zakładka „Uruchomienia” w Danaco Config: wychwytywanie uruchomień Claude, grupy z filtrami i szczegóły. | administrator | tak |
| `config-wersje/` | Zakładka „Wersje Code CLI” w Danaco Config: produkcja, staging, przypięcie i powrót do wersji. | administrator | tak |
| `config-zmiany/` | Zakładka „Historia zmian” w Danaco Config: autorzy, różnice zatwierdzeń, cofnięcie i wypchnięcie. | administrator | tak |
| `config-zasoby/` | Karta „Instrukcje i polityka” w Danaco Config: powłoka z podkartami edytorów spoza katalogu miejsca. | administrator | tak |
| `confirm-adapter/` | Adapter potwierdzeń widoków Danaco Config i narzędzi do klocków: stan odczytu jako `Resource` i akcje usługi przez okno potwierdzenia `confirm` (przygotuj → potwierdź → wykonaj); w programie głównym. | administrator | tak |
| `config-podglad-zasobu/` | Wspólny podgląd zmiany (Danaco Config i narzędzia): ryzyko, różnice, złożone pliki miejsc, kontroler podglądu liczonego samego i blok z „Zapisz zmianę…” przez okno potwierdzenia. | administrator | tak |
| `config-instrukcja/` | Okno „Instrukcja”: treść podstawy, dopisek i bloki miejsca oraz edycja bloków wspólnych. | administrator | tak |
| `config-mcp/` | Okno „Narzędzia MCP i programy”: wybór serwerów, narzędzi, dziedzin i programów miejsca. | administrator | tak |
| `config-podagenci/` | Okno „Podagenci w tle”: modele i limity podagentów (`agenci.json`) z podglądem i zapisem; konta i miejsca tylko do odczytu. | administrator | tak |
| `config-orders/` | Widok „Centrum zleceń” (`#/zlecenia`): zlecenia i agenci w tle (karty w adresie, tabele z filtrami, panel szczegółów), koszt na bieżąco, wiadomość, zatrzymanie, przejęcie, sprawy do rozstrzygnięcia i zapis nowego zlecenia w kolejce zespołu; w pakiecie na żądanie. | administrator | tak |
| `config-releases/` | Widok „Wydania” (`#/wydania`): kontrola, przygotowanie, podgląd, wydanie z kontrolą pamięci, cofnięcie jednym przyciskiem i push main po potwierdzeniu. | administrator | tak |
| `config-costs/` | Widok „Koszty i limity” (`#/koszty`): konta modelu, zużycie sesji i agentów, limity ze schematu części A z alarmami 80 % / 100 %. | administrator | tak |
| `config-hooks/` | Karta „Hooki” w Danaco Config: reguły hooków jako dane (lista z przełącznikami, formularz, podgląd różnic, próby, dziennik, wyłącznik awaryjny); kod ładowany na żądanie jako pakiet `hooki` (`GET /api/pakiet?nazwa=hooki`). | administrator | tak |
| `config-polityka/` | Okno „Polityka serwera”: zmienne, język, wykluczenia i hooki polityki zarządzanej z blokadami i wdrożeniem. | administrator | tak |
| `config-nowe-miejsce/` | Okno „Nowe miejsce”: zakładanie miejsca Code CLI z szablonu. | administrator | tak |
| `config-historia-zasobow/` | Historia zmian instrukcji, bloków, MCP, polityki i nowych miejsc z różnicami i cofaniem. | administrator | tak |
| `config-publikacja/` | Stan wysyłania zmian konfiguracji na drugi serwer i powody blokady. | administrator | tak |
| `danaco-too/` | Obszar „Danaco Too”: rdzeń i usługi, wydania, kolejka kont modelu i rotacja, urządzenia, dziennik, połączenie panelu z rdzeniem i rozmowa z asystentem Too. | administrator | tak |
| `dostep/` | Obszar „Dostęp”: klucze SSH, ustawienia SSH i tunel do komputera. | administrator | tak |
| `dymek/` | Dymki z opisami przy najechaniu i przy fokusie z klawiatury oraz opisy elementów z katalogu opisów. | administrator | tak |
| `dyski/` | Obszar „Dyski”: punkty montowania, największe katalogi, macierze RAID i zdrowie dysków. | administrator | tak |
| `dziennik-zadania/` | Blok z wierszami dziennika (wynik zadania, usługi, kontenera) o stałej wysokości z przewijaniem. | administrator | tak |
| `dzienniki/` | Obszar „Dzienniki”: wpisy dziennika systemowego z filtrami i stronicowaniem. | administrator | tak |
| `edytor/` | Edytor plików: edytor kodu ładowany przy otwarciu pliku, szkic niezapisanych zmian i pytanie przy opuszczaniu edytora. | administrator | tak |
| `eksplorator/` | Eksplorator plików serwera na wspólnych klockach (data-table, filter-list, detail-panel, confirm): pasek akcji w szkielecie, lista katalogu, ścieżka, wysyłanie, operacje na plikach i zbiorcze; widok i czynności w pakiecie na żądanie `files`. | administrator | tak |
| `file-editor/` | Widok edytora plików w pakiecie na żądanie: karty na page-tabs, zapis w oknie potwierdzenia z różnicami, wykrycie zmiany pliku, formatowanie JSON i YAML. | danaco-official | tak |
| `shared-files/` | Repozytorium plików (`#/pliki-wspolne`) w pakiecie na żądanie: katalogi, wyniki szukania i ulubione na data-table, wysyłanie z limitem. | danaco-official | tak |
| `element-sciezki/` | Pełna ścieżka pliku albo katalogu z działaniami (kopiowanie, otwarcie w eksploratorze, edytorze i terminalu). | administrator | tak |
| `fakty-wiersze/` | Lista faktów w wierszach (nazwa i wartość) na stronach szczegółów. | administrator | tak |
| `filtry/` | Filtry list: przyciski wyboru wymiaru, pole wyszukiwania i dopasowanie wierszy do filtra. | administrator | tak |
| `formularz-zarzadzania/` | Wspólny układ formularzy działań zarządzających serwerem (konta, zapora, dzienniki, kontenery, dyski). | administrator | tak |
| `historia-napraw/` | Historia napraw z dziennika usługi, naprawy całego serwera i ich opisy. | administrator | tak |
| `kafelek/` | Kafelki pulpitu i stron obszaru: serwer, obszar, strony firmy, werdykt i mini mierniki. | administrator | tak |
| `komunikat/` | Komunikat w bloku (uwaga, informacja, błąd) i pusty stan listy. | administrator | tak |
| `komunikat-aplikacji/` | Komunikaty aplikacji u dołu ekranu: nowa wersja programu i propozycja powiadomień. | administrator | tak |
| `konfiguracja-drzewo/` | Drzewo plików repozytorium konfiguracji ze znacznikami zmian. | administrator | tak |
| `konfiguracja-edycja/` | Edytor pliku repozytorium konfiguracji: kontrola składni i ryzyk, zapis przez okno potwierdzenia. | administrator | tak |
| `konfiguracja-historia/` | Historia pliku i repozytorium konfiguracji z różnicami i cofnięciem zmiany. | administrator | tak |
| `konfiguracja-plik/` | Panel pliku repozytorium konfiguracji: treść, różnice, historia i edycja w kartach. | administrator | tak |
| `konfiguracja-wdrozenie/` | Wdrożenia i testy katalogów repozytorium konfiguracji z wynikiem narzędzia. | administrator | tak |
| `konta/` | Obszar „Konta”: konta użytkowników serwera, ich grupy, hasła i blokady. | administrator | tak |
| `kontenery/` | Obszar „Kontenery”: stan kontenerów, uruchamianie, zatrzymywanie, restart, dziennik oraz woluminy i katalogi. | administrator | tak |
| `kopie/` | Obszar „Kopie”: stan kopii zapasowych, starsze sesje i dziennik sesji kopii. | administrator | tak |
| `kosz/` | Kosz: podsumowanie obszaru, przeglądanie i przywracanie wpisów oraz opróżnianie jednym działaniem. | administrator | tak |
| `ladowanie/` | Stan ładowania: napis z kręcącym się znacznikiem. | administrator | tak |
| `link-akcji/` | Odnośnik w postaci tekstu wykonujący działanie na wierszu tabeli. | administrator | tak |
| `link-strzalka/` | Odnośnik z napisem i strzałką. | administrator | tak |
| `lista-stopniowa/` | Lista pokazywana stopniowo: „Pokaż kolejne”, „Pokaż wszystkie”, „Zwiń listę”. | administrator | tak |
| `logowanie/` | Logowanie do programu: karta logowania, sesja, wylogowanie i wygaśnięcie sesji. | administrator | tak |
| `maszyny/` | Obszar „Maszyny wirtualne”: strefy, start w strefie i pobranie wyników przed zatrzymaniem. | administrator | tak |
| `miernik/` | Miernik poziomu z progami: pasek wypełnienia w kolorze stanu. | administrator | tak |
| `naglowek/` | Nagłówek aplikacji: logo, nawigacja główna, przyciski, stan połączenia i przewijanie. | administrator | tak |
| `szukaj/` | Wyszukiwanie po wszystkim: lupa w nagłówku i skrót „/”, indeks z danych już załadowanych, wynik to adres trasy. | administrator | tak |
| `page-header/` | Szkielet strony: pasek „Wstecz” i okruszki (z rejestru tras), pasmo z tytułem, świeżością i ⟳, akcją główną i menu „Więcej ▾”, karty i karta „w skrócie”. | administrator | tak |
| `freshness/` | Świeżość odczytu („odczyt sprzed 8 s”, stan kropki) i przycisk ⟳ „Odśwież” w prawym górnym rogu strony. | administrator | tak |
| `action-menu/` | Menu „Więcej ▾” szkieletu strony: akcje drugorzędne i niszczące (czerwone, przez okno potwierdzenia). | administrator | tak |
| `page-tabs/` | Karty strony jednego typu (klocek „tabs”): podkreślenie, karta w adresie (`?karta=`, `queryTabs` dla kart wewnątrz strony), przewijanie poziome na telefonie. | administrator | tak |
| `resource-state/` | Render stanów zasobu `Resource` (etap B1): szkielet o docelowej wysokości, odświeżanie z paskiem, błąd z „Spróbuj ponownie” i starymi danymi, brak danych z następnym krokiem. | administrator | tak |
| `confirm/` | Jedno okno potwierdzenia (etap B2): czasownik i „Anuluj”, ryzyko, „Czy da się cofnąć”, podgląd „było → będzie”; `undoableAction` z „Cofnij” w toaście. | administrator | tak |
| `form/` | Formularz (etap B3): sekcje w jednej kolumnie, walidacja przy opuszczeniu pola, „Zaawansowane”, ochrona przed utratą zmian. | administrator | tak |
| `form-actions/` | Przyklejony pasek akcji formularza: licznik zmian, „Przywróć wartości”, „Zastosuj” z oknem potwierdzenia (etap B3). | administrator | tak |
| `section/` | Sekcja strony (etap B4): tytuł, podtytuł, akcje, zwijanie, własny zasób i własna świeżość. | administrator | tak |
| `fact-list/` | Wiersze faktów (etap B5): etykieta, wartość, podpowiedź, stan, kopiowanie, link do szczegółu. | administrator | tak |
| `tile-group/` | Kafelki pogrupowane z licznikiem stanów, filtrami, sortowaniem, przełącznikiem Kafelki/Lista i naprawą zbiorczą (etap B10). | administrator | tak |
| `data-table/` | Tabela danych (etap B7): kolumny z priorytetem, karty, sortowanie, zaznaczanie, „Działania”, wiersz rozwijany. | administrator | tak |
| `filter-list/` | Lista z filtrami (etap B8): szukanie, chipy, „N z M”, stan w adresie, „Pokaż kolejne”. | administrator | tak |
| `detail-panel/` | Panel szczegółów obok listy (etap B9): `?panel=`, Esc, fokus na element, „Otwórz jako stronę”. | administrator | tak |
| `view-examples/` | Widok przykładowy klocków widoków `#/wzorce` (pakiet na żądanie „examples”): jedna karta na klocek. | administrator | tak |
| `nowa-wersja/` | Wykrywanie nowej wersji programu i przeładowanie strony. | administrator | tak |
| `obszary/` | Panel obszarów serwera: wybór serwera i spis obszarów w grupach zgodnych z menu (Sprzęt, System, Łączność, Bezpieczeństwo, Utrzymanie) z licznikami uwag; model grup i kafelków bez DOM. | administrator | tak |
| `odwiedziny/` | Obszar „Odwiedziny”: statystyki witryn i usług firmy oraz wyniki w Google. | administrator | tak |
| `okno/` | Powłoka okna dialogowego: nagłówek, treść, stopka i komunikaty w oknie. | administrator | tak |
| `okno-naprawy/` | Okno potwierdzenia naprawy: ocena ryzyka, ostrzeżenia, hasło i wykonanie naprawy. | administrator | tak |
| `pamiec/` | Obszar „Pamięć”: wykorzystanie pamięci i wymiany, procesy zajmujące pamięć. | administrator | tak |
| `panel-akcji/` | Panel działań na stronie szczegółów: przyciski napraw i powód ich blokady. | administrator | tak |
| `panel-nawigacji/` | Panel ze wszystkimi stronami programu wysuwany pod nagłówkiem. | administrator | tak |
| `pasek-wierzch/` | Pasek rozmowy głosowej w osobnym oknie zawsze na wierzchu (Document Picture-in-Picture). | administrator | tak |
| `plakietka/` | Plakietka stanu z ikoną w kolorze poziomu (w normie, uwaga, krytyczne, informacja, neutralna). | administrator | tak |
| `poczta/` | Obszar „Poczta”: domeny, konta, skrzynki, wiadomości i przekazywanie. | administrator | tak |
| `uwierzytelnienia/` | Obszar „Uwierzytelnienia”: tokeny i klucze GitHub z testem ważności i stan tokenów kont modelu (bez wartości), z przejściem do odnowienia i przełączenia kont. | administrator | tak |
| `polaczenia/` | Obszar „Połączenia”: test na żywo połączeń serwera (SSH, sieć prywatna, tunel, usługi sieciowe, Danaco Too z WebSocket) i naprawa jednym kliknięciem z dziennikiem kroków. | administrator | tak |
| `pole/` | Pola formularzy: etykieta, pole tekstowe, lista wyboru, wyszukiwanie i podpowiedzi. | administrator | tak |
| `pomin-do-tresci/` | Odnośnik pomijający nawigację dla czytników ekranu i klawiatury. | administrator | tak |
| `pomoc/` | Widok pomocy (etap C8): rozdziały jako karty strony, sekcje, fakty (skróty z rejestru tras), tabela napraw. | administrator | tak |
| `not-found/` | Widok „Nie ma takiej strony” (etap C8): Wstecz, okruszki, fakty z wpisanym adresem, podobne strony z rejestru tras; ekran awaryjny błędu rysowania. | administrator | tak |
| `powiadomienie/` | Powiadomienia przemijające i ogłoszenia dla czytników ekranu. | administrator | tak |
| `preview-browser/` | Strona „Przeglądarka”: lista projektów z produkcją, stagingiem i kandydatami, podgląd w ramce przez proxy Diagnostic albo zrzut z Chrome na nexusie, porównanie obok siebie, pasek adresu z historią i szerokości urządzeń (pakiet na żądanie). | administrator | tak |
| `procesor/` | Obszar „Procesor”: obciążenie, oczekiwanie i zdania oceny. | administrator | tak |
| `procesy/` | Obszar „Procesy”: procesy wymagające uwagi, porządek procesów i sesji, pełna lista na żądanie. | administrator | tak |
| `profil/` | Profil właściciela (etap C8; pakiet „profile”): karty Konto, Urządzenia, Powiadomienia na `form`, `data-table` i `confirm`; wielkość tekstu w programie głównym. | administrator | tak |
| `propozycja-powiadomien/` | Propozycja włączenia powiadomień po instalacji aplikacji. | administrator | tak |
| `przegladanie-opisow/` | Przeglądanie opisów strzałkami w statystykach i legendach. | administrator | tak |
| `przycisk/` | Przyciski akcji i ikon, grupy przycisków i powód blokady przycisku. | administrator | tak |
| `przywracanie-kopii/` | Okno przywracania plików z punktu kopii: zamontowana kopia, różnice i przywrócenie. | administrator | tak |
| `pulpit/` | Pulpit: równe karty serwerów i stron, „Co wymaga uwagi” (grupy, filtry, zaznaczanie z jednym oknem działań, panel alarmu), licznik „Do zatwierdzenia” i ostatnie naprawy; działania zbiorcze w pakiecie „szczegoly”. | administrator | tak |
| `repozytorium-konfiguracji/` | Widok repozytorium `/<serwer>/danaco-config`: stan, niezatwierdzone zmiany, drzewo i panel pliku. | administrator | tak |
| `roznice/` | Widok różnic gita: wiersze dodane i usunięte oznaczone znakiem i tekstem dla czytnika, przejście między seriami zmian. | administrator | tak |
| `rozwijany-blok/` | Blok z nagłówkiem otwieranym i zamykanym przyciskiem, zapamiętujący stan otwarcia. | administrator | tak |
| `samouczek/` | Widok Terminal (akcje w szkielecie strony, stan sesji jako Resource) i samouczek (etap C8): grupy poleceń ogólnych i właściwych dla serwera jako zwijane sekcje, skróty jako fakty. | administrator | tak |
| `serwery-dodawanie/` | Dodawanie i usuwanie serwerów (etap C8): widok w pakiecie „server-add” (formularz, postęp kroków, klucz publiczny), akcje strony serwera przez `confirm` w programie głównym. | administrator | tak |
| `sessions/` | Strona „Sesje”: wszystkie sesje Code CLI i podagenci obu serwerów (drzewo, filtry, działania zbiorcze, szczegóły bez treści rozmów); pakiet na żądanie. | administrator | tak |
| `sesje-claude/` | Sesje Claude: procesy ze stanu, sesje zapisane na dysku, opis i przebieg rozmowy oraz przejęcie. | administrator | tak |
| `agenci-modelu/` | Agenci i konta modelu (P5.c): podagenci w tle, zapas kont modelu, znaczniki sesji miejsc, zakresy systemd i historia uruchomień. | administrator | tak |
| `siec/` | Obszar „Sieć”: interfejsy, drogi i role. | administrator | tak |
| `stan-polaczenia/` | Plakietka stanu połączenia w nagłówku („Bieżący odczyt”, „Brak połączenia”). | administrator | tak |
| `statystyki/` | Pasmo statystyk na stronie: liczby z podpisami i odnośnikami. | administrator | tak |
| `stopka/` | Stopka programu: logo, teksty o stanie i odnośniki. | administrator | tak |
| `strona-obszaru/` | Widok strony obszaru serwera. | administrator | tak |
| `strona-serwera/` | Widok strony serwera: werdykt, metryki jako lista faktów, alarmy jako tabela z rozwijaniem i panelem, obszary w grupach menu. | administrator | tak |
| `strony/` | Obszar „Strony i usługi firmy”: sprawdzanie z zewnątrz przez oba serwery. | administrator | tak |
| `symbole-ikon/` | Zestaw symboli ikon SVG wstawianych odwołaniem. | administrator | tak |
| `szczegoly/` | Strony szczegółów (proces, usługa, kontener, maszyna, sesja, alarm, grupa) i panel szczegółów obok list (`?panel=`, „Otwórz jako stronę”); widoki w pakiecie „szczegoly”, pomoce wspólne w programie głównym. | administrator | tak |
| `tabela/` | Tabela danych z priorytetami kolumn, trybem kart na wąskim ekranie i nawigacją strzałkami. | administrator | tak |
| `tabela-plikow/` | Tabela plików i wpisów z kolumnami nazwy, daty, uprawnień, liczby i działań. | administrator | tak |
| `telefon/` | Instalacja aplikacji na telefonie i powiadomienia z przeglądarki; sekcja widoku (`phone-view.js`) w pakiecie „profile”. | administrator | tak |
| `terminal/` | Terminal w przeglądarce: połączenie, klawisze dodatkowe i wznawianie sesji. | administrator | tak |
| `tresc/` | Obszar treści strony, w którym rysowany jest widok. | administrator | tak |
| `uprawnienia/` | Karta uprawnień pliku i katalogu: bity, właściciel, grupa i zmiana rekurencyjna. | administrator | tak |
| `uslugi/` | Obszar „Usługi”: usługi systemowe, ich projekty, ważność i dziennik usługi. | administrator | tak |
| `ustawienia-asystenta/` | Okno ustawień asystenta (etap C8): zakładki w oknie, treść na `form`, `section`, `fact-list`, `data-table`, `confirm` i `Resource`. | administrator | tak |
| `witryny/` | Obszar „Witryny”: witryny i certyfikaty serwera WWW oraz sprawdzenia odnośników. | administrator | tak |
| `wlasciwosci/` | Właściwości pliku lub katalogu: panel szczegółów w eksploratorze (fakty, suma kontrolna, historia, czynności) i okno edytora uprawnień. | administrator | tak |
| `wstega/` | Wstęga ostatniej godziny: stan w każdej minucie. | administrator | tak |
| `wykres/` | Wykresy ostatniej godziny: linie, pola, siatka, legenda i oś czasu. | administrator | tak |
| `zadania/` | Obszar „Zadania”: zadania zaplanowane (timery systemd), przebiegi i dzienniki. | administrator | tak |
| `zakladka-config/` | Powłoka zakładki Danaco Config: nagłówek, statystyki raportu, osiem kart (rysuje je szkielet strony) i menu „Więcej ▾” ze złożeniem miejsc. | administrator | tak |
| `zapora/` | Obszar „Zapora”: reguły zapory UFW i blokady Fail2ban. | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Komponenty niepotrzebne usuwa się razem z wpisami w `index.html`.
