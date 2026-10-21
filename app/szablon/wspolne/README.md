# wspolne

## Cel
Moduły ES wspólne dla wielu komponentów, bez własnego arkusza stylów: stałe, formatowanie, budowanie i uzgadnianie drzewa DOM, katalog opisów, trasy,
rejestry uzupełniane przez komponenty i uruchomienie programu.

## Kto korzysta
Moduły komponentów (`../komponenty/*`) przez importy; `uruchomienie.js` jest ostatnim wpisem montującym w `index.html`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `asystent-stale.js` | stałe rozmowy głosowej asystenta | administrator | tak |
| `dla-obszarow.js` | stałe i funkcje wspólne dla obszarów serwera: ryzyko, role procesów, stan serwera | administrator | tak |
| `drzewo-dom.js` | budowanie drzewa DOM: dane wchodzą wyłącznie jako tekst | administrator | tak |
| `formatowanie.js` | formatowanie liczb, bajtów, czasu i dat w strefie Europe/Warsaw | administrator | tak |
| `historia-przegladarki.js` | historia przeglądarki: przewinięcie, listy i filtry każdego wpisu; stos tras aplikacji, `wstecz()` i `wGore()` (skróty Alt+← i `u`) | administrator | tak |
| `komunikacja.js` | komunikacja z usługą diagnostyki: pobieranie stanu i cykl odświeżania | administrator | tak |
| `oceny.js` | stopnie oceny, progi i ikony poziomów | administrator | tak |
| `opisy.js` | katalog opisów dymków, okien potwierdzeń i pomocy | administrator | tak |
| `pakiet-na-zadanie.js` | ładowanie pakietów widoków na żądanie (Wydania, Koszty, Danaco Config, Hooki, Drukarka): pobranie z `GET /api/pakiet` (pola `kod` i `arkusz`), wstawienie arkusza pakietu jako `<style id="arkusz-pakietu-<nazwa>">` (skrót arkusza jest w polityce treści strony), uruchomienie kodu z adresu blob:, rejestr nazw z programu głównego | administrator | tak |
| `rejestr-obszarow.js` | rejestr obszarów w kolejności wiążącej | administrator | tak |
| `rejestry-zarzadzania.js` | rejestry odczytów i kontekstów okien zarządzania uzupełniane przez obszary | administrator | tak |
| `rysowanie-widoku.js` | składanie i odświeżanie widoku; wspólny szkielet strony w `zlozWidok` (adapter z rejestru tras: pasek „Wstecz” i okruszki, świeżość z ⟳, akcje, karty; opis widoku może podać `back`, `freshness`, `refresh`, `actions`, `tabs`, a `false` wyłącza element) | administrator | tak |
| `serwery.js` | kolejność serwerów, ocena i kontekst | administrator | tak |
| `stale.js` | stałe programu, czasy odświeżania i obiekt stanu strony | administrator | tak |
| `route-registry.js` | rejestr tras jako dane (bez DOM i importów): zakładki menu (`TOPICS`), grupy Serwerów (`SERVER_GROUPS`), układ pełnej mapy (`MENU_LAYOUT`), trasy z adresem (`pattern`), tytułem, rodzicem, zakładką i grupą, kartami, widokiem, skrótem `g`, pakietem na żądanie i adresem próbnym; z niego powstają rozbiór adresu, menu i panel stron, okruszki, rodzic dla „Wstecz”, głębokość, tytuł dokumentu, paleta Ctrl+K, okno skrótów oraz listy tras testów dostępności i zrzutów ekranu; nowa trasa = jeden wpis | administrator | tak |
| `route-history.js` | własny stos 20 ostatnich tras aplikacji (numer wpisu historii przeglądarki, adres, tytuł, przewinięcie): „Wstecz” szkieletu wraca do poprzedniej trasy ze stosu, a bez niej do rodzica z rejestru; „Ostatnio” w palecie | administrator | tak |
| `freshness-model.js` | świeżość odczytu bez DOM: format „odczyt sprzed 8 s” / „dziś 11:57” i stany kropki (bieżący, ręczny, nieaktualny, brak połączenia) | administrator | tak |
| `labels.js` | słownik wspólnych etykiet czasowników (Wstecz, Odśwież, Spróbuj ponownie, Zastosuj, Przywróć wartości, Anuluj, Zamknij, Usuń) i nazw stanów odczytu; w etapie A używa go szkielet strony | administrator | tak |
| `trasy.js` | adresy w części # (budowniczowie adresów), parametry po „?” (`karta`, `q`, `panel`, `strona`, `katalog`, `plik`…) i rozbiór tras na podstawie rejestru | administrator | tak |
| `uruchomienie.js` | uruchomienie programu: przygotowanie strony i pierwszy cykl | administrator | tak |
| `widoki.js` | router widoków: adres w części # na widok strony (`zbudujWidok`); widoki z pakietów na żądanie wskazuje rejestr tras (`lazyPackage`, `loader`, `intro`) | administrator | tak |
| `uzgadnianie.js` | uzgadnianie drzewa DOM z zachowaniem fokusu, przewijania i podpowiedzi | administrator | tak |
| `zarzadzanie.js` | wspólne dla obszarów zarządzania serwerem: odczyty, formularze i wstępy | administrator | tak |
| `config-akcje.js` | konteksty okna potwierdzenia dla zapisu, cofnięcia, publikacji i wdrożenia konfiguracji miejsc | administrator | tak |
| `config-zasoby-akcje.js` | konteksty okna potwierdzenia dla zapisu, cofnięcia i wdrożenia zmian spoza katalogu miejsca (instrukcje, MCP, polityka serwera, nowe miejsce) oraz kroki po zapisie | administrator | tak |
| `config-hooks-data.js` | karta „Hooki”: adresy API, słowniki etykiet, odczyt reguł, dziennika i zasięgu oraz wywołania walidacji i prób reguły | administrator | tak |
| `config-zasoby-dane.js` | odczyty edytorów instrukcji, MCP, polityki, szablonów, historii i publikacji z pamięcią podręczną oraz podgląd zmiany | administrator | tak |
| `config-dane.js` | odczyty Danaco Config z pamięcią podręczną (błąd odczytu nie wywołuje ponowień bez przycisku, w historii wygrywa ostatnie żądanie) i podgląd zapisu | administrator | tak |
| `config-model.js` | logika bez DOM zakładki Danaco Config: trasy, statusy, filtry, formularz miejsca | administrator | tak |
| `elementy-config.js` | wspólne elementy widoków Danaco Config: ładowanie, błąd pobierania, wiek danych, plakietki | administrator | tak |
| `konfiguracja-dane.js` | odczyty i zmiany repozytorium konfiguracji przez trasy `/api/konfiguracja/*` | administrator | tak |
| `konfiguracja-model.js` | logika bez DOM repozytorium konfiguracji: trasy, drzewo, stan, ryzyka | administrator | tak |
| `roznice-model.js` | rozbiór różnic zunifikowanych na wiersze widoku różnic | administrator | tak |

## Rejestr tras i szkielet strony
Każda strona programu to jeden wpis w `route-registry.js` (`routes`): `id`, `pattern`, `title`, `parent`, `topic` (dokładnie jedna zakładka), `group` (grupa Serwerów albo `null`), `tabs`, `view`, `shortcut`, `lazyPackage`/`loader`, `menu` (`description` do 50 znaków, `order`, `label`, `scope`, `covers`), a głębokość wynika z łańcucha rodziców.
Dziesięć zakładek menu (identyfikatory): `pulpit`, `serwery` (grupy `hardware` Sprzęt, `system` System, `connectivity` Łączność, `security` Bezpieczeństwo), `maintenance` Utrzymanie, `files` Pliki, `witryny` Witryny, `statistics` Statystyka, `office` Biuro, `agents` Agenci, `configuration` Konfiguracja, `settings` Ustawienia.
Strony scalone w menu (adres zostaje, jedna pozycja): Naprawy = Centrum napraw (`area:naprawy` ma `menuInto: "area:centrum-napraw"`), Sesje = Sesje Claude (`area:agenci` ma `menuInto: "area:sesje"`); pozycja scalona podświetla się też na stronie scalonej (`menu.covers`).
Strony do zbudowania nie mają wpisu ani pozycji w menu (lista w README repozytorium).
Szkielet strony (`rysowanie-widoku.js` + `komponenty/page-header`, `freshness`, `action-menu`, `page-tabs`) daje każdemu widokowi bez przepisywania treści:
`[← Wstecz]` (poprzednia trasa ze stosu aplikacji, a bez niej rodzic z rejestru), okruszki z rejestru, tytuł dokumentu, świeżość odczytu z przyciskiem ⟳ „Odśwież”, jedno miejsce akcji (główna + „Więcej ▾”, akcje niszczące tylko tam,
czerwone) i karty w adresie. Stan widoku trafia do adresu wyłącznie po „?” (`?karta=`, `?q=`, `?panel=`, `?strona=`); istniejące adresy (`#/serwer/…`, `#/drukarka/…`, linki z e-maili i powiadomień) są niezmienne.
Skróty (nie działają w polach tekstowych): `u` w górę, `Alt+←` Wstecz, `r` odśwież, `[` i `]` karty, `g` + cyfra 1–9, 0 (zakładki) albo litera (najwyżej ~20 najczęstszych stron), `?` lista z rejestru; pozostałe strony przez Ctrl+K. Progi responsywne: tokeny `--prog-*` w `style/motyw.css` i `PROGI_RESPONSYWNE` w `stale.js`.

## Sprzątanie
Nic nie przyrasta.
