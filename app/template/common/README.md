<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# wspolne

## Cel
Moduły ES wspólne dla wielu komponentów, bez własnego arkusza stylów: stałe, formatowanie, budowanie i uzgadnianie drzewa DOM, katalog opisów, trasy,
rejestry uzupełniane przez komponenty i uruchomienie programu.

## Kto korzysta
Moduły komponentów (`../components/*`) przez importy; `launch.js` jest ostatnim wpisem montującym w `index.html`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `assistant-constants.js` | stałe rozmowy głosowej asystenta | administrator | tak |
| `for-areas.js` | stałe i funkcje wspólne dla obszarów serwera: ryzyko, role procesów, stan serwera | administrator | tak |
| `dom-tree.js` | budowanie drzewa DOM: dane wchodzą wyłącznie jako tekst | administrator | tak |
| `formatting.js` | formatowanie liczb, bajtów, czasu i dat w strefie Europe/Warsaw | administrator | tak |
| `browser-history.js` | historia przeglądarki: przewinięcie, listy i filtry każdego wpisu; stos tras aplikacji, `wstecz()` i `wGore()` (skróty Alt+← i `u`) | administrator | tak |
| `communication.js` | komunikacja z usługą diagnostyki: pobieranie stanu i cykl odświeżania | administrator | tak |
| `service-connection.js` | wspólny predykat połączenia strony z usługą (`serviceConnected(state = app)`); zastępuje lokalne `printerConnected`, `cloudConnected`, `viewConnected` i ich kopie | administrator | tak |
| `service-error.js` | wspólny opis błędu odpowiedzi usługi (`describeServiceError(response, options)` z tablicą komunikatów kodów); zastępuje `cloudError`, `printerError`, `scannerError`, `previewError`, `projectsError`, `salesError` | administrator | tak |
| `server-action.js` | czynność serwera bez DOM: pętla przygotuj → wykonaj (`runServerAction`), fakty okna, tekst sukcesu, przejście ze starego kontekstu Drukarki i Skanera (`serverActionFromContext`) | administrator | tak |
| `confirm-server-action.js` | `confirmServerAction(spec)`: okno klocka `confirm`, a po zgodzie czynność serwera i komunikat wyniku (zgłoszenie wspólnego klocka czynności serwera); zastępuje `printerConfirm` i `scannerConfirm` | administrator | tak |
| `ratings.js` | stopnie oceny, progi i ikony poziomów | administrator | tak |
| `descriptions.js` | katalog opisów dymków, okien potwierdzeń i pomocy | administrator | tak |
| `on-demand-package.js` | ładowanie pakietów widoków na żądanie (narzedzia: Wydania, Zlecenia, Koszty, Konta modelu, Dostępy, Odwiedziny; config, hooki, obszary, printer, poczta, konfiguracja, examples, terminal [samouczek i terminal przeglądarkowy]): pobranie z `GET /api/pakiet` (pola `kod` i `arkusz`), wstawienie arkusza pakietu jako `<style id="arkusz-pakietu-<nazwa>">` (skrót arkusza jest w polityce treści strony), uruchomienie kodu z adresu blob:, rejestr nazw z programu głównego | administrator | tak |
| `areas-registry.js` | rejestr obszarów w kolejności wiążącej | administrator | tak |
| `management-registries.js` | rejestry odczytów i kontekstów okien zarządzania uzupełniane przez obszary | administrator | tak |
| `view-rendering.js` | składanie i odświeżanie widoku; wspólny szkielet strony w `zlozWidok` (adapter z rejestru tras: pasek „Wstecz” i okruszki, świeżość z ⟳, akcje, karty; opis widoku może podać `back`, `freshness`, `refresh`, `actions`, `tabs`, a `false` wyłącza element) | administrator | tak |
| `servers.js` | kolejność serwerów, ocena i kontekst | administrator | tak |
| `stale.js` | stałe programu, czasy odświeżania i obiekt stanu strony | administrator | tak |
| `route-registry.js` | rejestr tras jako dane (bez DOM i importów): zakładki menu (`TOPICS`), menu boczne obszarów serwera z nagłówkami grup z jednego źródła (`AREA_MENU_GROUPS`, `areaMenuGroup`, `areaMenuGroups`), nadtytuły z jednego źródła (`topicLabelOfState`, `topicLabelOfRoute`), grupy Serwerów (`SERVER_GROUPS`), układ pełnej mapy (`MENU_LAYOUT`), trasy z adresem (`pattern`), tytułem, rodzicem, zakładką i grupą, kartami, widokiem, skrótem `g`, pakietem na żądanie i adresem próbnym; z niego powstają rozbiór adresu, menu i panel stron, okruszki, rodzic dla „Wstecz”, głębokość, tytuł dokumentu, paleta Ctrl+K, okno skrótów oraz listy tras testów dostępności i zrzutów ekranu; nowa trasa = jeden wpis | administrator | tak |
| `route-history.js` | własny stos 20 ostatnich tras aplikacji (numer wpisu historii przeglądarki, adres, tytuł, przewinięcie): „Wstecz” szkieletu wraca do poprzedniej trasy ze stosu, a bez niej do rodzica z rejestru; „Ostatnio” w palecie | administrator | tak |
| `freshness-model.js` | świeżość odczytu bez DOM: format „odczyt sprzed 8 s” / „dziś 11:57” i stany kropki (bieżący, ręczny, nieaktualny, brak połączenia) | administrator | tak |
| `resource-model.js` | zasób z danymi bez DOM (klocek stanów zasobu): `Resource { state: idle / loading / refreshing / ready / empty / error / offline, data, error, fetchedAt, source }`, przejścia stanów (`beginLoad`, `resolveLoad`, `rejectLoad`, `goOffline`, `goOnline`), odrzucanie spóźnionych odpowiedzi, `loadResource` i `bindResource`, wiek danych („dane sprzed 3 min”); render stanów: `components/resource-state` | administrator | tak |
| `confirm-model.js` | opis okna potwierdzenia bez DOM (klocek potwierdzenia): normalizacja (czasownik, ryzyko, „Czy da się cofnąć”), podgląd „było → będzie” (`changeRows`), opis toastu „Cofnij” | administrator | tak |
| `form-model.js` | formularz bez DOM (klocek formularza): opis pól i sekcji, stan, walidacja przy opuszczeniu pola, licznik zmian, reset, zapis, podgląd zmian | administrator | tak |
| `leave-guard.js` | ochrona przed utratą zmian: rejestr niezapisanych formularzy; zmiana strony pyta w oknie potwierdzenia (`browser-history.js`), zamknięcie karty — `beforeunload` | administrator | tak |
| `list-state.js` | stan listy w adresie po „?” (`q`, `f`, `sort`, `view`, `more`, `row`, `panel`), filtrowanie listy, liczby przy chipach, porcje „Pokaż kolejne” (klocek listy z filtrem) | administrator | tak |
| `tile-group-model.js` | kafelki pogrupowane bez DOM (klocek kafelków pogrupowanych): kolejność stanów, ukrywanie „w normie”, filtry, sortowanie, zaznaczanie grupowe | administrator | tak |
| `data-table-model.js` | tabela danych bez DOM (klocek tabeli danych): sortowanie (polskie, naturalne, puste na końcu), cykl nagłówka, zaznaczanie, ruch fokusu | administrator | tak |
| `labels.js` | słownik wspólnych etykiet czasowników (Wstecz, Odśwież, Spróbuj ponownie, Zastosuj, Przywróć wartości, Anuluj, Zamknij, Usuń, Cofnij, Bieżący…), nazw stanów odczytu i stanów oceny (`STATE_LABELS`), komunikatów klocków (`MESSAGES`: zasób, formularz, liczniki), nazw zespołu agentów i oceny reguł (`TEAM_LABELS`, `HOOK_LABELS`) oraz `pluralPl`; używają go szkielet strony i klocki widoków | administrator | tak |
| `routes.js` | adresy w części # (budowniczowie adresów), parametry po „?” (`karta`, `q`, `panel`, `strona`, `katalog`, `plik`…) i rozbiór tras na podstawie rejestru | administrator | tak |
| `launch.js` | uruchomienie programu: przygotowanie strony i pierwszy cykl | administrator | tak |
| `views.js` | router widoków: adres w części # na widok strony (`zbudujWidok`); widoki z pakietów na żądanie wskazuje rejestr tras (`lazyPackage`, `loader`, `intro`) | administrator | tak |
| `package-model.js` | stan widoku z pakietu na żądanie bez DOM: `packageStatus` (ready, offline, error, loading) i teksty „Brak połączenia z usługą” dla obszarów i widoków; `on-demand-package.js` pokazuje je zamiast wiecznego „Wczytuję…” | administrator | tak |
| `notification-model.js` | scalanie identycznych powiadomień w oknie 5 s z licznikiem „×N” (bez DOM) | administrator | tak |
| `redraw-deferral.js` | bramka przerysowania (bez DOM): `odswiezWidok` w trakcie wciśnięcia przycisku myszy czeka na zwolnienie i idzie raz, po kliknięciu; limit 2 s, gdy zwolnienie nie nadejdzie | administrator | tak |
| `negotiation.js` | uzgadnianie drzewa DOM z zachowaniem fokusu, przewijania i podpowiedzi | administrator | tak |
| `management.js` | wspólne dla obszarów zarządzania serwerem: odczyty, formularze i wstępy | administrator | tak |
| `config-actions.js` | konteksty okna potwierdzenia dla zapisu, cofnięcia, publikacji i wdrożenia konfiguracji miejsc | administrator | tak |
| `config-resources-actions.js` | konteksty okna potwierdzenia dla zapisu, cofnięcia i wdrożenia zmian spoza katalogu miejsca (instrukcje, MCP, polityka serwera, nowe miejsce) oraz kroki po zapisie | administrator | tak |
| `config-hooks-data.js` | karta „Hooki”: adresy API, słowniki etykiet, odczyt reguł, dziennika i zasięgu oraz wywołania walidacji i prób reguły | administrator | tak |
| `config-resources-data.js` | odczyty edytorów instrukcji, MCP, polityki, szablonów, historii i publikacji z pamięcią podręczną oraz podgląd zmiany | administrator | tak |
| `config-data.js` | odczyty Danaco Config z pamięcią podręczną (błąd odczytu nie wywołuje ponowień bez przycisku, w historii wygrywa ostatnie żądanie) i podgląd zapisu | administrator | tak |
| `config-model.js` | logika bez DOM zakładki Danaco Config: trasy, statusy, filtry, formularz miejsca | administrator | tak |
| `elements-config.js` | wspólne elementy widoków Danaco Config: ładowanie, błąd pobierania, wiek danych, plakietki | administrator | tak |
| `configuration-data.js` | odczyty i zmiany repozytorium konfiguracji przez trasy `/api/konfiguracja/*` | administrator | tak |
| `configuration-model.js` | logika bez DOM repozytorium konfiguracji: trasy, drzewo, stan, ryzyka | administrator | tak |
| `differences-model.js` | rozbiór różnic zunifikowanych na wiersze widoku różnic | administrator | tak |

## Rejestr tras i szkielet strony
Każda strona programu to jeden wpis w `route-registry.js` (`routes`): `id`, `pattern`, `title`, `parent`, `topic` (dokładnie jedna zakładka), `group` (grupa Serwerów albo `null`), `tabs`, `view`, `shortcut`, `lazyPackage`/`loader`, `menu` (`description` do 50 znaków, `order`, `label`, `scope`, `covers`), a głębokość wynika z łańcucha rodziców.
Dziesięć zakładek menu (identyfikatory): `pulpit`, `serwery` (grupy `hardware` Sprzęt, `system` System, `connectivity` Łączność, `security` Bezpieczeństwo), `maintenance` Utrzymanie, `files` Pliki, `witryny` Witryny, `statistics` Statystyka, `office` Biuro, `agents` Agenci, `configuration` Konfiguracja, `settings` Ustawienia.
Strony scalone w menu (adres zostaje, jedna pozycja): Naprawy = Centrum napraw (`area:naprawy` ma `menuInto: "area:centrum-napraw"`), Sesje = Sesje Claude (`area:agenci` ma `menuInto: "area:sesje"`); pozycja scalona podświetla się też na stronie scalonej (`menu.covers`).
Strony do zbudowania nie mają wpisu ani pozycji w menu (lista w README repozytorium).
Szkielet strony (`view-rendering.js` + `components/page-header`, `freshness`, `action-menu`, `page-tabs`) daje każdemu widokowi bez przepisywania treści:
`[← Wstecz]` (poprzednia trasa ze stosu aplikacji, a bez niej rodzic z rejestru), okruszki z rejestru, tytuł dokumentu, świeżość odczytu z przyciskiem ⟳ „Odśwież”, jedno miejsce akcji (główna + „Więcej ▾”, akcje niszczące tylko tam,
czerwone) i karty w adresie. Stan widoku trafia do adresu wyłącznie po „?” (`?karta=`, `?q=`, `?panel=`, `?strona=`); istniejące adresy (`#/serwer/…`, `#/drukarka/…`, linki z e-maili i powiadomień) są niezmienne.
Skróty (nie działają w polach tekstowych): `u` w górę, `Alt+←` Wstecz, `r` odśwież, `[` i `]` karty, `g` + cyfra 1–9, 0 (zakładki) albo litera (najwyżej ~20 najczęstszych stron), `?` lista z rejestru; pozostałe strony przez Ctrl+K. Progi responsywne: tokeny `--prog-*` w `style/theme.css` i `PROGI_RESPONSYWNE` w `stale.js`.

## Klocki widoków
Wspólne klocki leżą w programie głównym (`components/<klocek>/`), a ich logika bez DOM w tym katalogu (testy w `tests/js_models`). Jeden widok przykładowy `#/wzorce` (pakiet „examples”, bez menu) pokazuje każdy klocek w użyciu:
| Klocek | Zastępuje | Interfejs | Stan w adresie / skróty |
|---|---|---|---|
| `resource-state` + `resource-model.js` | `ladowanie`, `bladPobierania`, `pustyKomunikat`, 4 implementacje zasobu | `createResource`, `loadResource`, `bindResource`, `resourceView(resource, { what, emptyWhat, height, render, nextStep })` | stany idle, loading, refreshing, ready, empty, error, offline |
| `confirm` + `confirm-model.js` | `okno-naprawy` i 5 okien | `confirmAction({ verb, title, risk, reversible, preview, onConfirm })`, `undoableAction` | Esc anuluje; fokus wraca na element |
| `form` + `form-actions` + `form-model.js`, `leave-guard.js` | `pole`, formularze Config/Poczty/Drukarki | `ensureForm`, `formView`, `formActions`, `applyForm` | `Ctrl+Enter` = „Zastosuj”; niezapisane zmiany: okno przy zmianie strony |
| `section` | `blok`, nagłówki ręczne | `section({ key, title, subtitle, actions, collapsible, resource, render })` | zwijanie (`aria-expanded`) |
| `fact-list` | `fakty-wiersze`, `kartaSkrotu`, `dl` ręczne | `factRow`, `factList` | — |
| `page-tabs` („tabs”) | 8 stylów kart | `pageTabs`, `queryTabs` | `?karta=`, `[` i `]` |
| `data-table` + `data-table-model.js` | `tabela` i 11 własnych | `dataTable({ columns, rows, select, actions, expand })` | `?sort=`, `?row=`; ↑ ↓ j k → ← x |
| `filter-list` + `list-state.js` | `filtry`, pasek zaznaczania, `lista-stopniowa` | `filterList({ items, text, dimensions, render })` | `?q=`, `?f=` |
| `detail-panel` | strony szczegółów, okna Właściwości | `detailPanel`, `detailLayout`, `openDetailPanel` | `?panel=`, Esc |
| `tile-group` + `tile-group-model.js` | kafelki obszarów | `tileGroup({ key, tiles, groups, repair })` | `?q=`, `?f=`, `?sort=`, `?view=`, `?more=` |
Stan list (`list-state.js`) idzie wyłącznie po „?”, a adresy tras w części „#/…” są niezmienne. Klocki w nowych widokach i w pakietach na żądanie importują się z programu głównego; nazwy najwyższego poziomu są unikalne w całej stronie.

## Wspólne narzędzia usługi
Trzy zestawy zastępują kopie w komponentach (zamiana należy do części, która jest właścicielem komponentu). Nazwy najwyższego poziomu są unikalne w całej stronie; moduły są zwykłymi modułami ES.

### Połączenie z usługą (`service-connection.js`)
- `serviceConnected(state = app)` → `boolean`: tryb „na żywo”, sesja i adres usługi (`state.tryb === "na-zywo" && !!state.sesja && !!state.adres`), czytane przy każdym wywołaniu; bez argumentu dotyczy stanu strony (`app`), z argumentem podanego obiektu (testy w Node).
- Zamiana: `function printerConnected() { return app.tryb === … }` → `import { serviceConnected } from "../../common/service-connection.js";` i `serviceConnected()` w miejscu wywołań (albo `export const printerConnected = serviceConnected;`, gdy inny moduł importuje starą nazwę).

### Opis błędu odpowiedzi (`service-error.js`)
- `describeServiceError(response, options)` → `{ code, text }`. `response` ma kształt klienta API `{ network, timeout, status, data }` (kształt `{ siec, przerwane, status, dane }` z `zadanieJson` też jest przyjmowany).
- Kolejność: brak sieci (`code: "network"`, tekst „na czas” przy limicie czasu) → komunikat usługi i tablica kodów → dodatkowe pola tekstu → status z `statusCodes` → HTTP 404 (`not_found`) → odpowiedź nierozumiana (`unexpected`, „… (HTTP n).”).
- `options.codes`: `{ kod: "tekst" }`; `options.tableFirst`: tablica wygrywa z `komunikat` usługi (domyślnie wygrywa `komunikat`); `options.codeKeys` (domyślnie `["kod"]`); `options.extraMessageKeys` (np. `["message"]`);
  `options.statusCodes` (`{ 503: "kod" }`, tekst z `codes`); `options.notFound`: tekst dla HTTP 404.
- Stałe teksty: `SERVICE_ERROR_TEXTS` (`noTime`, `noConnection`, `notFound`, `unexpected`).
- Ustawienia zgodne z dawnymi funkcjami (sprawdza je `tests/js_models/service-error.test.mjs` na tej samej macierzy odpowiedzi):

| Dawna funkcja | `options` |
|---|---|
| `printerError` | `{ codes: PRINTER_ERRORS, tableFirst: true, codeKeys: ["error", "kod"], extraMessageKeys: ["message"], statusCodes: { 503: "printer_unavailable", 501: "not_implemented" }, notFound: "…modułu drukarki." }` |
| `scannerError` | `{ codes: SCANNER_ERRORS, codeKeys: ["error", "kod"], extraMessageKeys: ["message"], statusCodes: { 503: "printer_unavailable", 501: "not_implemented" }, notFound: "…modułu skanera." }` |
| `cloudError` | `{ codes: CLOUD_ERRORS, notFound: "…strony Chmura." }` |
| `previewError` | `{ codes: PREVIEW_ERRORS, tableFirst: true, notFound: "…modułu Przeglądarka." }` |
| `projectsError` | `{ codes: PROJECTS_ERRORS, notFound: "…tej strony (starsza wersja programu)." }` |
| `salesError` | `{ notFound: "…strony „Sprzedaż”…" }`; pole `keyProblem` widok dodaje sam z wyniku (`Object.assign(opis, { keyProblem: KODY.includes(opis.code) })`) |

Wzór użycia w kliencie API (zamiast własnej funkcji): `const PRINTER_ERROR_OPTIONS = { codes: PRINTER_ERRORS, … }; export const printerError = (response) => describeServiceError(response, PRINTER_ERROR_OPTIONS);`.
`connectivityError` (kody `siec`, `limit-czasu`) i `bladZOdpowiedzi` z `okno-naprawy` (kształt `{ komunikat, pomoc, kod, dziennik }`) mają inny wynik i zostają osobno.

### Czynność serwera z potwierdzeniem (`server-action.js`, `confirm-server-action.js`)
- `confirmServerAction(spec)` → obietnica: `true` po wykonaniu, `false` po „Anuluj”. Otwiera okno klocka `confirm`; dopiero po zgodzie woła usługę (`actionPrepare` → `actionExecute`), po sukcesie pokazuje powiadomienie,
  woła `onSuccess` i unieważnia odczyt dziennika czynności (`app.dziennik.pobrano = 0`). Kilka czynności w `actions` to jedno okno; po błędzie ten sam przycisk ponawia tylko niewykonane.
- `spec`: `client` (obowiązkowy: `{ actionPrepare(action), actionExecute(token) }` zwracające `{ ok, data }` / `{ ok: false, error: { code, text } }`, jak `printerApiClient` i `scannerApiClient`);
  `action` `{ akcja, cel }` albo `actions` (lista); `verb` (przycisk), `title`, `target`, `facts` (`[[etykieta, wartość, "mono"?]]`), `effects` (zdania → fakt „Co się stanie”), `warnings` (zdania → fakt „Uwaga”),
  `risk` `{ level, reason }`, `reversible` `{ value: "yes" | "partly" | "no", note }`, `preview` (`[{ label, before, after }]`), `danger`; `server` (dodaje `serwer` do czynności), `errorTexts` (kod → tekst, np. `KOMUNIKATY_BLEDOW`),
  `onError(error)` (przed rzuceniem błędu usługi, np. `printerHandleError`), `successMessage` (tekst powiadomienia, gdy usługa nie podała `komunikat`), `onSuccess(wynik)` (jedna czynność — odpowiedź usługi, kilka — tablica).
- Bez DOM (`server-action.js`): `runServerAction(client, action, options)` (odpowiednik `printerRunAction`/`scannerRunAction`), `serverActionDetails(data)` (zamiast `printerActionDetails`/`scannerActionDetails`), `serverActionFacts`, `serverActionNotice`,
  `serverActionList`, `serverActionError`, `serverActionFromContext(context)` — opis ze starego kontekstu (`tytul`, `przycisk`, `fakty`, `coSieStanie`, `ostrzezenia`, `ryzyko`, `odwracalne`, `cofniecie`, `podglad`, `akcje`, `poSukcesie`) na `spec`.
- Zamiana w `printer-actions.js` i `scanner-actions.js`: `printerConfirm(context)` → `confirmServerAction(Object.assign({ client: printerClient, errorTexts: KOMUNIKATY_BLEDOW, onError: printerHandleError }, serverActionFromContext(context)))`.
  Różnica: tekst powiadomienia przy jednej czynności bez `komunikat` usługi to `successMessage` (tytuł sukcesu), jak w skanerze; Drukarka dawała tu tekst domyślny.
- Moduły są wspólne dla pakietów `printer` i `scanner`, więc składanie strony umieści je w programie głównym (moduł z dwóch pakietów).

## Sprzątanie
Nic nie przyrasta.
