# wspolne

## Cel
Moduły ES wspólne dla wielu komponentów, bez własnego arkusza stylów: stałe, formatowanie, budowanie i uzgadnianie drzewa DOM, katalog opisów, trasy,
rejestry uzupełniane przez komponenty i uruchomienie programu.

## Kto korzysta
Moduły komponentów (`../komponenty/*`) przez importy; `uruchomienie.js` jest ostatnim wpisem montującym w `index.html` i jedynym miejscem, w którym moduły wspólne
`trasy.js` i `historia-przegladarki.js` dostają funkcje komponentów (rejestr rozbiorów tras, wywołania zwrotne historii). Zasada: `stale`, `drzewo-dom`, `uzgadnianie`,
`formatowanie`, `oceny`, `opisy`, `trasy`, `historia-przegladarki` nie importują komponentów (P0 D.2); pozostałe moduły to kompozycja strony i mogą je importować.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `asystent-stale.js` | stałe rozmowy głosowej asystenta | administrator | tak |
| `dla-obszarow.js` | stałe i funkcje wspólne dla obszarów serwera: ryzyko, role procesów, stan serwera | administrator | tak |
| `drzewo-dom.js` | budowanie drzewa DOM: dane wchodzą wyłącznie jako tekst; polskie klucze atrybutów `klasa`, `rola`, `etykieta`, `odwolanieOpisu`, `wartosc` (dawne `class`, `role`, `aria-label`, `opisRef` działają, a `wlaczOstrzezeniaODawnychKluczach` włącza ostrzeżenia w testach) | administrator | tak |
| `formatowanie.js` | formatowanie liczb, bajtów, czasu i dat w strefie Europe/Warsaw | administrator | tak |
| `historia-przegladarki.js` | historia przeglądarki: przewinięcie, listy i filtry każdego wpisu; wywołania zwrotne komponentów (`ustawWywolaniaHistorii`, bez importu komponentów) | administrator | tak |
| `komunikacja.js` | komunikacja z usługą diagnostyki: pobieranie stanu i cykl odświeżania | administrator | tak |
| `oceny.js` | stopnie oceny, progi i ikony poziomów | administrator | tak |
| `opisy.js` | katalog opisów dymków, okien potwierdzeń i pomocy | administrator | tak |
| `pakiet-na-zadanie.js` | ładowanie czterech pakietów na żądanie (`narzedzia`, `hooki`, `obszary`, `config`): pobranie z `GET /api/pakiet`, porównanie wersji z wersją strony, uruchomienie z adresu blob:, rejestr nazw z programu głównego (`SYMBOLE_PAKIETOW`) | administrator | tak |
| `rejestr-obszarow.js` | rejestr obszarów w kolejności wiążącej | administrator | tak |
| `rejestry-zarzadzania.js` | rejestry odczytów i kontekstów okien zarządzania uzupełniane przez obszary | administrator | tak |
| `rysowanie-widoku.js` | składanie i odświeżanie widoku | administrator | tak |
| `serwery.js` | kolejność serwerów, ocena i kontekst | administrator | tak |
| `stale.js` | stałe programu, czasy odświeżania, obiekt stanu strony (`app`) i predykat `polaczonyZUsluga()` | administrator | tak |
| `trasy.js` | adresy w części # i rozbiór tras; rejestr rozbiorów komponentów (`zarejestrujRozbior`, bez importu komponentów) | administrator | tak |
| `uruchomienie.js` | uruchomienie programu: przygotowanie strony i pierwszy cykl | administrator | tak |
| `widoki.js` | router widoków: adres w części # na widok strony (`zbudujWidok`) | administrator | tak |
| `uzgadnianie.js` | uzgadnianie drzewa DOM z zachowaniem fokusu, przewijania i podpowiedzi; wartość pola i wybór listy ustawione przez program (klucz `wartosc`, atrybut `selected`) trafiają do istniejącego węzła, o ile pole nie ma fokusu | administrator | tak |
| `zarzadzanie.js` | wspólne dla obszarów zarządzania serwerem: odczyty, formularze, wstępy, akapit ładowania (`ladowanieZarzadzania`), przycisk „Spróbuj ponownie” (`przyciskPonow`) i blok dziennika (`dziennikZadania`) | administrator | tak |
| `config-akcje.js` | konteksty okna potwierdzenia dla zapisu, cofnięcia, publikacji i wdrożenia konfiguracji miejsc | administrator | tak |
| `config-zasoby-akcje.js` | konteksty okna potwierdzenia dla zapisu, cofnięcia i wdrożenia zmian spoza katalogu miejsca (instrukcje, MCP, polityka serwera, nowe miejsce) oraz kroki po zapisie | administrator | tak |
| `hooki-dane.js` | karta „Hooki”: adresy API, słowniki etykiet, odczyt reguł, dziennika i zasięgu oraz wywołania walidacji i prób reguły | administrator | tak |
| `config-zasoby-dane.js` | odczyty edytorów instrukcji, MCP, polityki, szablonów, historii i publikacji z pamięcią podręczną oraz podgląd zmiany | administrator | tak |
| `config-dane.js` | odczyty Danaco Config z pamięcią podręczną (błąd odczytu nie wywołuje ponowień bez przycisku, w historii wygrywa ostatnie żądanie) i podgląd zapisu | administrator | tak |
| `config-model.js` | logika bez DOM ekranu Danaco Config: karty (`KARTY_CONFIG`), trasy, statusy, filtry, formularz miejsca (`rownaWartosc` i `bladPola` są wyeksportowane tylko dla testów modeli) | administrator | tak |
| `elementy-config.js` | wspólne elementy widoków Danaco Config: ładowanie i błąd pobierania (te same elementy co w obszarach zarządzania), wiek danych, plakietki, plakietka ryzyka zmiany, wybór autora zmiany i uwaga o przycięciu różnic do 64 KB | administrator | tak |
| `konfiguracja-dane.js` | odczyty i zmiany repozytorium konfiguracji przez trasy `/api/konfiguracja/*` | administrator | tak |
| `konfiguracja-model.js` | logika bez DOM repozytorium konfiguracji: trasy, drzewo, stan, ryzyka | administrator | tak |
| `roznice-model.js` | rozbiór różnic zunifikowanych na wiersze widoku różnic | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
