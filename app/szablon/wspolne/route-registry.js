/* ---------- Rejestr tras jako dane (czysta logika bez DOM i bez importów; testy w node) ----------
   Jedno źródło prawdy o stronach programu: adres (`pattern`), tytuł, rodzic (okruszki i „Wstecz”), temat menu, karty, widok, skrót `g`, pakiet na żądanie.
   Z rejestru powstają: rozbiór adresu (`matchSegments`), menu główne i panel stron, okruszki, rodzic dla „Wstecz”, głębokość, tytuł dokumentu,
   paleta Ctrl+K, okno skrótów, lista tras testu dostępności i zrzutów ekranu. Adresy istniejące są niezmienne; nowy stan widoku idzie tylko po „?”.
   Wzorzec: segmenty literalne, `:nazwa` (jeden segment), `:nazwa?` (opcjonalny, ostatni). Karty (`tabs`) dopisują własny segment po wzorcu.
   Trasa w dotychczasowym kształcie (`app.trasa`: widok, serwer, obszar, karta, klucz…) to „stan trasy” (state). */

export const TOPICS = [
  { id: "pulpit", label: "Pulpit", description: "Stan wszystkich serwerów.", shortcut: "1" },
  { id: "serwery", label: "Serwery", description: "Sprzęt, system, łączność i bezpieczeństwo serwera.", shortcut: "2" },
  { id: "maintenance", label: "Utrzymanie", description: "Alarmy, naprawy, dzienniki i kopie zapasowe.", shortcut: "3" },
  { id: "files", label: "Pliki", description: "Eksplorator i kosz serwera.", shortcut: "4" },
  { id: "witryny", label: "Witryny", description: "Strony firmy i witryny Caddy.", shortcut: "5" },
  { id: "statistics", label: "Statystyka", description: "Odwiedziny, wizyty i wyniki w Google.", shortcut: "6" },
  { id: "office", label: "Biuro", description: "Poczta i drukarka biurowa.", shortcut: "7" },
  { id: "agents", label: "Agenci", description: "Zlecenia, sesje, koszty i konta modelu.", shortcut: "8" },
  { id: "configuration", label: "Konfiguracja", description: "Pełna konfiguracja, dostępy i repozytorium.", shortcut: "9" },
  { id: "settings", label: "Ustawienia", description: "Profil, asystent, wydania, nowy serwer i pomoc.", shortcut: "0" },
];

/* Grupy tematu „Serwery”: Sprzęt, System, Łączność i Bezpieczeństwo. „Pliki” i „Utrzymanie” są osobnymi zakładkami, ale ich strony też dotyczą wybranego serwera. */
export const SERVER_GROUPS = [
  { id: "hardware", label: "Sprzęt" },
  { id: "system", label: "System" },
  { id: "connectivity", label: "Łączność" },
  { id: "security", label: "Bezpieczeństwo" },
];

/* Układ pełnej mapy menu: kolumny panelu (5 równych kolumn, Serwery na dwie), w kolumnie zakładki jedna pod drugą. Dobór pozycji: różnica wysokości kolumn
   (liczba pozycji) najwyżej 2 przy stronach działających dziś; po dobudowaniu stron z `PLANNED_PAGES` układ przeliczyć (`menuColumnHeights`).
   Grupy Serwerów układają się w dwóch podkolumnach tej samej wysokości (Sprzęt + Bezpieczeństwo, System + Łączność). */
export const MENU_LAYOUT = [
  { topics: ["pulpit", "maintenance", "files", "office"] },
  { topics: ["serwery"], span: 2, groupColumns: [["hardware", "security"], ["system", "connectivity"]] },
  { topics: ["witryny", "statistics", "configuration"] },
  { topics: ["agents", "settings"] },
];

/* Pozycje menu bez własnej trasy: otwierają okno (nie stronę), więc nie mają adresu `#/…`; działanie podaje panel menu (`akcja` po `id`). */
export const MENU_ACTIONS = [
  { id: "assistant-settings", topic: "settings", order: 2, label: "Asystent", description: "Historia rozmów, głos i instrukcja." },
];

/* Strony do zbudowania (jeszcze ich nie ma): NIE trafiają do menu — rejestr trzyma je tylko jako dane do liczenia układu i listę prac.
   Gdy strona powstaje, dostaje trasę z `menu` o tym samym temacie, grupie i kolejności, a wpis stąd znika. */
export const PLANNED_PAGES = [
  { label: "Tunel SSH", topic: "serwery", group: "connectivity", order: 2, description: "Stan tunelu SSH i ponowne połączenie." },
  { label: "Przeglądarka", topic: "serwery", group: "connectivity", order: 4, description: "Wbudowana przeglądarka: produkcja i przedsionek." },
  { label: "Historia logowań", topic: "serwery", group: "security", order: 5, description: "Kto i skąd logował się na serwer." },
  { label: "Historia czynności", topic: "maintenance", group: null, order: 3, description: "Wszystkie czynności i naprawy z wynikiem." },
  { label: "Przywracanie", topic: "maintenance", group: null, order: 6, description: "Przywracanie plików i usług z kopii." },
  { label: "Edytor", topic: "files", group: null, order: 2, description: "Edytor plików serwera z podglądem zmian." },
  { label: "Repozytorium plików", topic: "files", group: null, order: 4, description: "Pliki firmy w jednym repozytorium." },
  { label: "Chmura", topic: "files", group: null, order: 5, description: "Pliki w chmurze: przeglądanie i synchronizacja." },
  { label: "Platformy", topic: "witryny", group: null, order: 2, description: "E-kancelaria, Lex, Nexus i inne platformy firmy." },
  { label: "Usługi", topic: "witryny", group: null, order: 3, description: "Usługi publiczne firmy i ich dostępność." },
  { label: "Sprzedaż", topic: "statistics", group: null, order: 4, description: "Zamówienia i przychody." },
  { label: "Skaner", topic: "office", group: null, order: 3, description: "Skanowanie z drukarki biurowej (eSCL)." },
  { label: "Projekty", topic: "agents", group: null, order: 3, description: "Projekty agentów: katalogi, stan i zlecenia." },
  { label: "Repozytoria", topic: "agents", group: null, order: 4, description: "Repozytoria projektów i ich gałęzie." },
  { label: "Git", topic: "agents", group: null, order: 5, description: "Zmiany i zatwierdzanie commitów." },
];

/* Obszary serwera w kolejności wiążącej (adres #/serwer/<serwer>/<id>); `order` to kolejność w grupie menu. */
/* Pola przypisania do menu: `topic` (domyślnie „serwery”), `group` (grupa Serwerów albo null), `menuLabel` (nazwa pozycji menu, gdy inna niż tytuł strony), `order` (kolejność w grupie lub zakładce),
   `menuInto` (strona bez własnej pozycji: scalona z pozycją innej strony — adres zostaje, menu ma jedną pozycję), `covers` (strony, które ta pozycja podświetla jako bieżące). */
const AREAS = [
  { id: "alarmy", title: "Alarmy", topic: "maintenance", group: null, order: 1, description: "Co na serwerze wymaga uwagi." },
  { id: "procesor", title: "Procesor", group: "hardware", order: 1, description: "Obciążenie i najcięższe procesy." },
  { id: "pamiec", title: "Pamięć", group: "hardware", order: 2, description: "Pamięć, swap i grupy procesów.",
    tabs: [{ id: "grupy", label: "Grupy", segment: "grupy" }, { id: "procesy", label: "Największe procesy", segment: "procesy" }, { id: "swap", label: "Swap", segment: "swap" }] },
  { id: "dyski", title: "Dyski", group: "hardware", order: 3, description: "Miejsce, montowania i stan dysków." },
  { id: "uslugi", title: "Usługi", group: "system", order: 1, description: "Stan, start i restart usług." },
  { id: "zadania", title: "Zadania", group: "system", order: 3, description: "Harmonogram i historia zadań." },
  { id: "automatyzacje", title: "Automatyzacje", group: "system", order: 6, description: "Synchronizacja i naprawy według harmonogramu." },
  { id: "kontenery", title: "Kontenery", group: "system", order: 4, description: "Stan i kontrola kontenerów." },
  { id: "procesy", title: "Procesy", group: "system", order: 2, description: "Procesy, procesor i pamięć." },
  { id: "maszyny", title: "Maszyny wirtualne", group: "system", order: 5, description: "Działające maszyny wirtualne." },
  { id: "siec", title: "Sieć", group: "hardware", order: 4, description: "Interfejsy i ruch sieciowy." },
  { id: "polaczenia", title: "Połączenia", group: "connectivity", order: 1, description: "Test SSH, tunelu, DNS, GitHub i Danaco Too." },
  { id: "sesje", title: "Sesje Claude", topic: "agents", group: null, order: 2, menuLabel: "Sesje", description: "Sesje Claude, agenci i konta modelu.", covers: ["area:agenci"] },
  { id: "agenci", title: "Agenci i konta modelu", topic: "agents", group: null, order: 2, description: "Podagenci, konta modelu i sesje miejsc.", menuInto: "sesje" },
  { id: "kosz", title: "Kosz", topic: "files", group: null, order: 3, description: "Usunięte pliki i ich przywracanie." },
  { id: "kopie", title: "Kopie zapasowe", topic: "maintenance", group: null, order: 5, description: "Ostatnie przebiegi i zadania kopii." },
  { id: "aktualizacje", title: "Aktualizacje", group: "system", order: 7, description: "Poprawki systemu i instalacja." },
  { id: "dostep", title: "Dostęp", group: "security", order: 1, description: "Prawa dostępu i wzorzec do przywrócenia." },
  { id: "uwierzytelnienia", title: "Uwierzytelnienia", group: "security", order: 4, description: "Tokeny GitHub i ich ważność." },
  { id: "konta", title: "Konta", group: "security", order: 2, description: "Konta systemowe i grupy." },
  { id: "zapora", title: "Zapora", group: "security", order: 3, description: "Stan zapory i jej reguły." },
  { id: "dzienniki", title: "Dzienniki", topic: "maintenance", group: null, order: 4, description: "Dziennik systemowy z filtrami." },
  { id: "witryny", title: "Witryny", topic: "witryny", group: null, order: 4, description: "Caddy i witryny serwera.", menuLabel: "Witryny Caddy" },
  { id: "danaco-too", title: "Danaco Too", group: "system", order: 8, description: "Stan, wydania i dziennik Danaco Too." },
  { id: "trend", title: "Ostatnia godzina", group: "hardware", order: 5, description: "Procesor i pamięć co minutę." },
  { id: "centrum-napraw", title: "Centrum napraw", topic: "maintenance", group: null, order: 2, menuLabel: "Naprawy", description: "Gotowe naprawy i historia wykonanych.", covers: ["area:naprawy"] },
  { id: "naprawy", title: "Naprawy", topic: "maintenance", group: null, order: 2, description: "Bezpieczne naprawy i ich historia.", menuInto: "centrum-napraw" },
];

/* Skróty „g” + litera (stare zostają bez zmian); tematy mają cyfry 1–9 i 0. */
const AREA_SHORTCUTS = { "centrum-napraw": "n", polaczenia: "c", automatyzacje: "a", uwierzytelnienia: "u", sesje: "s", naprawy: "r" };

/* Obszary ładowane z pakietu na żądanie „obszary” (ocena kafla zostaje w programie głównym). */
const LAZY_AREAS = ["danaco-too", "centrum-napraw", "polaczenia", "uwierzytelnienia", "automatyzacje"];

/* Szczegóły elementu obszaru: widok w adresie #/serwer/<serwer>/<obszar>/<id>. */
const DETAIL_VIEWS = { procesy: "proces", uslugi: "usluga", zadania: "zadanie", kontenery: "kontener", maszyny: "maszyna", sesje: "sesja", alarmy: "alarm" };

const PLACE_ID_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*\/[a-z0-9]+(?:-[a-z0-9]+)*$/;
const ADDRESS_CONTROL_CHARS = /[\u0000-\u001f\u007f]/;
const MAX_REGISTRY_PATH_LENGTH = 4096;

function absolutePath(value) {
  return typeof value === "string" && value.startsWith("/");
}

/* Ścieżka pliku w repozytorium konfiguracji jest względna, bez „.” i „..”, bez pustych członów i znaków sterujących. */
function repositoryPath(value) {
  if (typeof value !== "string" || !value || value.length > MAX_REGISTRY_PATH_LENGTH || value.startsWith("/") || ADDRESS_CONTROL_CHARS.test(value)) return false;
  return value.split("/").every((part) => part !== "" && part !== "." && part !== "..");
}

function parentDirectory(path) {
  const index = String(path || "").lastIndexOf("/");
  return index <= 0 ? "/" : path.slice(0, index);
}

/* Definicje tras. Pola: id, pattern, title (tekst albo funkcja parametrów), parent (id), topic, group (grupa „Serwery”), tabs, view (nazwa widoku w `app.trasa.widok`),
   lazyPackage + loader (widok w pakiecie na żądanie), shortcut (litera po „g”), menu ({ description, order, label, scope: "server" }), fields (parametr → pole stanu trasy),
   fixed (stałe pola stanu), key (klucz rysowania), check (walidacja parametrów), leaf ("h1": ostatni okruszek bierze tytuł widoku), example (parametry próbne). */
const DEFINITIONS = [
  { id: "dashboard", pattern: "/", title: "Pulpit", parent: null, topic: "pulpit", view: "pulpit", shortcut: "p", menu: { description: "Stan wszystkich serwerów.", order: 1 }, example: {} },
  { id: "server", pattern: "/serwer/:server", title: (p) => p.server, parent: "dashboard", topic: "serwery", view: "serwer", fields: { server: "serwer" },
    key: (p) => "serwer|" + p.server, example: { server: "$server" } },
];

for (const area of AREAS) {
  DEFINITIONS.push({
    id: "area:" + area.id, pattern: "/serwer/:server/" + area.id, title: area.title, parent: "server", topic: area.topic || "serwery", group: area.group, view: "obszar", fields: { server: "serwer" },
    fixed: { obszar: area.id, podwidok: null }, tabs: area.tabs ? area.tabs.map((tab) => Object.assign({}, tab)) : null, defaultTab: area.tabs ? "grupy" : null, tabField: "podwidok",
    menu: area.menuInto ? null : { description: area.description, order: area.order, label: area.menuLabel || null, scope: "server", covers: area.covers || [] },
    menuInto: area.menuInto ? "area:" + area.menuInto : null, description: area.description, shortcut: AREA_SHORTCUTS[area.id] || null,
    lazyPackage: LAZY_AREAS.includes(area.id) ? "obszary" : null, areaId: area.id,
    key: (p, tab) => "obszar|" + p.server + "|" + area.id + (area.tabs ? "|" + (tab || "grupy") : ""), example: { server: "$server" },
  });
}

DEFINITIONS.push(
  { id: "group", pattern: "/serwer/:server/pamiec/grupy/:id", title: (p) => p.id, parent: "area:pamiec", parentTab: "grupy", topic: "serwery", group: "hardware", view: "grupa", fields: { server: "serwer" },
    fixed: { obszar: "pamiec" }, leaf: "h1", key: (p) => "grupa|" + p.server + "|" + p.id, example: { server: "$server", id: "systemd:ssh.service" } },
);

for (const [areaId, view] of Object.entries(DETAIL_VIEWS)) {
  DEFINITIONS.push({
    id: "detail:" + view, pattern: "/serwer/:server/" + areaId + "/:id", title: (p) => p.id, parent: "area:" + areaId, topic: AREAS.find((a) => a.id === areaId).topic || "serwery", group: AREAS.find((a) => a.id === areaId).group, view,
    fields: { server: "serwer" }, fixed: { obszar: areaId }, leaf: "h1", key: (p) => view + "|" + p.server + "|" + p.id, example: { server: "$server", id: "$" + view },
  });
}

DEFINITIONS.push(
  { id: "files", pattern: "/serwer/:server/pliki/:path?", title: "Pliki", parent: "server", topic: "files", group: null, view: "pliki", fields: { server: "serwer", path: "sciezka" },
    check: { path: absolutePath }, defaults: { path: "/" }, shortcut: "l", menu: { description: "Przeglądanie i edycja plików.", order: 1, label: "Eksplorator", scope: "server" },
    key: (p) => "pliki|" + p.server, example: { server: "$server", path: "/srv/dane" } },
  { id: "editor", pattern: "/serwer/:server/edycja/:path", title: (p) => p.path, parent: "files", parentParams: (p) => ({ server: p.server, path: parentDirectory(p.path) }), topic: "files", group: null,
    view: "edycja", fields: { server: "serwer", path: "sciezka" }, check: { path: absolutePath }, leaf: "h1", key: (p) => "edycja|" + p.server + "|" + p.path,
    example: { server: "$server", path: "/etc/hosts" } },
  { id: "terminal", pattern: "/serwer/:server/terminal", title: "Terminal", parent: "server", topic: "serwery", group: "connectivity", view: "terminal", fields: { server: "serwer" }, shortcut: "t",
    menu: { description: "Powłoka konta właściciela z samouczkiem poleceń.", order: 3, scope: "server", special: "terminal" }, key: (p) => "terminal|" + p.server, example: { server: "$server" } },
  { id: "sites", pattern: "/strony", title: "Strony", parent: "dashboard", topic: "witryny", view: "strony", shortcut: "y", menu: { description: "Czy strony firmy działają.", order: 1 }, key: () => "strony", example: {} },
  { id: "site", pattern: "/strony/:id", title: (p) => p.id, parent: "sites", topic: "witryny", view: "cel-strony", leaf: "h1", key: (p) => "cel-strony|" + p.id, example: { id: "danaco-group-pl" } },
  { id: "visits", pattern: "/odwiedziny", title: "Analityka", parent: "dashboard", topic: "statistics", view: "odwiedziny", shortcut: "i", defaultTab: "przeglad", tabField: "podwidok",
    menu: { order: 1, description: "Odwiedziny, goście i źródła ruchu." },
    tabs: [{ id: "przeglad", label: "Przegląd", segment: "", explicit: false, menu: { label: "Analityka", description: "Odwiedziny, goście i źródła ruchu.", order: 1 } },
      { id: "wizyty", label: "Wizyty", segment: "wizyty", menu: { label: "Wizyty", description: "Pojedyncze wizyty i eksport.", order: 2 } },
      { id: "google", label: "Google", segment: "google", menu: { label: "Google", description: "Wyniki wyszukiwania Google.", order: 3 } }],
    key: (p, tab) => "odwiedziny|" + (tab || "przeglad"), example: {} },
  { id: "visit", pattern: "/odwiedziny/wizyty/:id", title: "Wizyta", parent: "visits", parentTab: "wizyty", topic: "statistics", view: "odwiedziny-wizyta", leaf: "h1", key: (p) => "odwiedziny-wizyta|" + p.id,
    example: { id: "danaco-server:1" } },
  { id: "mail", pattern: "/poczta", title: "Poczta", parent: "dashboard", topic: "office", view: "poczta", shortcut: "o", menu: { description: "Domeny, konta i skrzynki.", order: 1 }, key: () => "poczta", example: {} },
  { id: "mail-account", pattern: "/poczta/konto/:id", title: (p) => p.id, parent: "mail", topic: "office", view: "poczta-konto", leaf: "h1", key: (p) => "poczta-konto|" + p.id, example: { id: "$mail-account" } },
  { id: "mail-domain", pattern: "/poczta/domena/:id", title: (p) => p.id, parent: "mail", topic: "office", view: "poczta-domena", leaf: "h1", key: (p) => "poczta-domena|" + p.id, example: { id: "$mail-domain" } },
  { id: "mailbox", pattern: "/poczta/skrzynka/:account/:folder?/:message?", title: (p) => p.account, parent: "mail", topic: "office", view: "poczta-skrzynka", fields: { account: "konto", folder: "folder", message: "wiadomosc" },
    leaf: "h1", key: (p) => "poczta-skrzynka|" + [p.account, p.folder, p.message].filter((x) => x !== null && x !== undefined).join("|"), example: { account: "$mail-account" } },
  { id: "printer", pattern: "/drukarka", title: "Drukarka", parent: "dashboard", topic: "office", view: "printer", lazyPackage: "printer", loader: "printerView", shortcut: "b", defaultTab: "stan", tabField: "karta",
    tabs: [{ id: "stan", label: "Stan", segment: "stan" }, { id: "kopie", label: "Kopie konfiguracji", segment: "kopie" }, { id: "drukowanie", label: "Drukowanie", segment: "drukowanie" },
      { id: "konfiguracja", label: "Konfiguracja", segment: "konfiguracja" }, { id: "haslo", label: "Hasło administratora", segment: "haslo" }],
    menu: { description: "Stan, kopie i drukowanie.", order: 2 }, key: (p, tab) => "printer|" + (tab || "stan"), example: {} },
  { id: "orders", pattern: "/zlecenia", title: "Zlecenia", parent: "dashboard", topic: "agents", view: "zlecenia", lazyPackage: "narzedzia", loader: "widokZlecen", shortcut: "z",
    tabField: "karta", defaultTab: "zlecenia", shellTabs: true, queryTabs: true,
    tabs: [{ id: "zlecenia", label: "Zlecenia", segment: "zlecenia" }, { id: "agenci", label: "Agenci", segment: "agenci" }, { id: "decyzje", label: "Decyzje", segment: "decyzje" }],
    menu: { description: "Agenci w tle i zespoły.", order: 1 }, key: () => "zlecenia", example: {} },
  { id: "costs", pattern: "/koszty", title: "Koszty i limity", parent: "dashboard", topic: "agents", view: "koszty", lazyPackage: "narzedzia", loader: "widokKoszty", shortcut: "k", defaultTab: "konta", tabField: "karta",
    tabs: [{ id: "konta", label: "Konta", segment: "konta" }, { id: "zuzycie", label: "Zużycie", segment: "zuzycie" }, { id: "limity", label: "Limity", segment: "limity" }],
    menu: { description: "Zużycie kont modelu i limity.", order: 6, label: "Koszty" }, key: (p, tab) => "koszty|" + (tab || "konta"), example: {} },
  { id: "model-accounts", pattern: "/konta-modelu", title: "Konta modelu", parent: "costs", topic: "agents", view: "konta-modelu", lazyPackage: "narzedzia", loader: "widokKontModelu", shortcut: "m",
    menu: { description: "Tokeny kont modelu i reguły przełączania.", order: 7 }, key: () => "konta-modelu", example: {} },
  { id: "config", pattern: "/danaco-config", title: "Danaco Config", parent: "dashboard", topic: "configuration", view: "danaco-config", lazyPackage: "config", loader: "widokZakladkiConfig", shortcut: "d", defaultTab: "uruchomienia",
    tabField: "karta", tabs: [{ id: "uruchomienia", label: "Uruchomienia", segment: "uruchomienia" }, { id: "alarmy", label: "Alarmy", segment: "alarmy" }, { id: "raport", label: "Raport", segment: "raport" },
      { id: "wersje", label: "Wersje Code CLI", segment: "wersje" }, { id: "konfiguracja", label: "Konfiguracja", segment: "konfiguracja" }, { id: "zasoby", label: "Instrukcje i polityka", segment: "zasoby" },
      { id: "historia", label: "Historia zmian", segment: "historia" }, { id: "hooki", label: "Hooki", segment: "hooki" }],
    menu: { description: "Konfiguracja Code CLI, uruchomienia i wersje.", order: 1 }, key: (p, tab) => "danaco-config|" + (tab || "uruchomienia"), example: {} },
  { id: "config-place", pattern: "/danaco-config/miejsce/:id", title: (p) => p.id, parent: "config", topic: "configuration", view: "danaco-config-miejsce", lazyPackage: "config", loader: "widokMiejscaConfig",
    check: { id: (v) => PLACE_ID_PATTERN.test(v) }, leaf: "h1", key: (p) => "danaco-config-miejsce|" + p.id, example: { id: "danaco-official/danaco-official" } },
  { id: "config-place-edit", pattern: "/danaco-config/miejsce/:id/edycja", title: "Zmiana konfiguracji", parent: "config-place", topic: "configuration", view: "danaco-config-edycja", lazyPackage: "config", loader: "widokEdycjiConfig",
    check: { id: (v) => PLACE_ID_PATTERN.test(v) }, key: (p) => "danaco-config-edycja|" + p.id, example: { id: "danaco-official/danaco-official" } },
  { id: "access", pattern: "/dostepy", title: "Dostępy", parent: "dashboard", topic: "configuration", view: "dostepy", lazyPackage: "narzedzia", loader: "widokDostepow", shortcut: "e",
    menu: { description: "Terminal, asystent i konta automatów.", order: 2 }, key: () => "dostepy", example: {} },
  { id: "config-repository", pattern: "/serwer/:server/konfiguracja/:file?", title: "Repozytorium konfiguracji", parent: "config", topic: "configuration", view: "konfiguracja", fields: { server: "serwer", file: "sciezka" },
    check: { file: repositoryPath }, defaults: { file: null }, shortcut: "x", menu: { description: "Pliki, historia i zmiany w danaco-config.", order: 3, scope: "server" },
    key: (p) => "konfiguracja|" + p.server + (p.file ? "|" + p.file : ""), example: { server: "$server" } },
  { id: "releases", pattern: "/wydania", title: "Wydania", parent: "dashboard", topic: "settings", view: "wydania", lazyPackage: "narzedzia", loader: "widokWydania", shortcut: "w",
    menu: { description: "Wydanie, cofnięcie i push.", order: 3 }, key: () => "wydania", example: {} },
  { id: "help", pattern: "/pomoc", title: "Pomoc", parent: "dashboard", topic: "settings", view: "pomoc", shortcut: "h", defaultTab: null, tabField: "rozdzial", shellTabs: false,
    tabs: [{ id: "czytanie", label: "Jak czytać tę stronę", segment: "czytanie" }, { id: "kolory", label: "Kolory i znaczki", segment: "kolory" }, { id: "naprawy", label: "Naprawy i ryzyko", segment: "naprawy" },
      { id: "slowniczek", label: "Słowniczek", segment: "slowniczek" }, { id: "klawiatura", label: "Klawiatura", segment: "klawiatura" }],
    menu: { description: "Jak czytać tę stronę.", order: 5 }, key: () => "pomoc", example: {} },
  { id: "profile", pattern: "/profil", title: "Profil", parent: "dashboard", topic: "settings", view: "profil", shortcut: "f", menu: { description: "Hasło, e-mail i logowanie.", order: 1 }, key: () => "profil", example: {} },
  { id: "add-server", pattern: "/dodaj-serwer", title: "Dodaj serwer", parent: "dashboard", topic: "settings", view: "dodaj-serwer", shortcut: "j",
    menu: { description: "Podłącz kolejny serwer.", order: 4, special: "add-server" }, key: () => "dodaj-serwer", example: {} },
  { id: "not-found", pattern: null, title: "Nie ma takiej strony", parent: "dashboard", topic: null, view: "brak", example: null },
);

function patternSegments(pattern) {
  return pattern === null ? [] : pattern.split("/").filter((x) => x !== "").map((x) => (x.startsWith(":") ? { param: x.replace(/^:|\?$/g, ""), optional: x.endsWith("?") } : { lit: x }));
}

export const routes = {};
for (const definition of DEFINITIONS) {
  routes[definition.id] = Object.assign({ shortcut: null, menu: null, tabs: null, defaultTab: null, tabField: null, fields: {}, fixed: {}, check: {}, defaults: {}, lazyPackage: null, loader: null,
    leaf: null, group: null, example: null, shellTabs: true, queryTabs: false, key: null, parentParams: null, parentTab: null, areaId: null, intro: null, menuInto: null, description: null }, definition, { segments: patternSegments(definition.pattern) });
}

/* Wprowadzenie widoku ładowanego z pakietu na żądanie: nagłówek strony do czasu, aż pakiet się załaduje (potem nagłówek rysuje sam widok). */
const INTRODUCTIONS = {
  releases: { h1: "Wydania", lead: "Przedsionek i produkcja: kontrola, podgląd, wydanie z kontrolą pamięci i cofnięcie jednym przyciskiem." },
  orders: { h1: "Centrum zleceń", lead: "Agenci w tle i zespoły: stan, koszt, wiadomości i sprawy do rozstrzygnięcia." },
  costs: { h1: "Koszty i limity", lead: "Zużycie kont modelu i sesji, limity pracy agentów i alarmy 80 % / 100 %." },
  "model-accounts": { h1: "Konta modelu", lead: "Stan, organizacje i tokeny kont modelu oraz reguły ich przełączania." },
  access: { h1: "Dostępy", lead: "Terminal i asystent panelu oraz konta techniczne automatów — polami wyboru, ze skutkami w danaco-config." },
  config: { h1: "Danaco Config", lead: "Konfiguracja Code CLI na obu serwerach: miejsca, uruchomienia, zasoby, hooki i historia zmian." },
  "config-place": { h1: "Danaco Config", lead: "Konfiguracja Code CLI na obu serwerach: miejsca, uruchomienia, zasoby, hooki i historia zmian." },
  "config-place-edit": { h1: "Danaco Config", lead: "Konfiguracja Code CLI na obu serwerach: miejsca, uruchomienia, zasoby, hooki i historia zmian." },
  printer: { h1: "Drukarka", lead: "Stan, kopie konfiguracji, drukowanie i ustawienia drukarki biurowej.", noConnection: "Drukarka jest dostępna, gdy strona ma połączenie z usługą diagnostyki." },
  visits: { h1: "Analityka", lead: "Ilu gości i skąd przychodzą na witryny i usługi firmy.", noConnection: "Statystyki odwiedzin są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  visit: { h1: "Analityka", lead: "Ilu gości i skąd przychodzą na witryny i usługi firmy.", noConnection: "Statystyki odwiedzin są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
};
/* Odwiedziny: widoki w pakiecie „narzedzia” (pakiet i funkcja widoku). */
const VIEW_PACKAGES = { visits: ["narzedzia", "widokOdwiedziny"], visit: ["narzedzia", "widokWizytyOdwiedzin"] };
for (const [routeId, introduction] of Object.entries(INTRODUCTIONS)) {
  routes[routeId].intro = introduction;
  if (VIEW_PACKAGES[routeId]) Object.assign(routes[routeId], { lazyPackage: VIEW_PACKAGES[routeId][0], loader: VIEW_PACKAGES[routeId][1] });
}

/* Głębokość strony = długość łańcucha rodziców (Pulpit 0); steruje kierunkiem animacji przejścia. */
for (const route of Object.values(routes)) {
  let depth = 0;
  for (let parent = route.parent; parent; parent = routes[parent].parent) depth += 1;
  route.depth = depth;
}

export const ROUTE_LIST = Object.values(routes);

/* Identyfikatory obszarów serwera w kolejności wiążącej i identyfikatory kart trasy (adresy #/serwer/<serwer>/<obszar>, #/drukarka/<karta>). */
export const AREA_IDS = AREAS.map((a) => a.id);

export function tabIds(routeId) {
  return routes[routeId].tabs.map((tab) => tab.id);
}

/* ---------- Rozbiór adresu ---------- */
function matchRouteSegments(route, parts) {
  const pattern = route.segments;
  const params = {};
  const required = pattern.filter((s) => !s.optional).length;
  if (parts.length < required || parts.length > pattern.length) return null;
  for (let i = 0; i < pattern.length; i += 1) {
    const segment = pattern[i];
    const part = parts[i];
    if (segment.lit !== undefined) {
      if (part !== segment.lit) return null;
    } else if (part === undefined) {
      params[segment.param] = route.defaults[segment.param] === undefined ? null : route.defaults[segment.param];
    } else {
      if (part === "" || ADDRESS_CONTROL_CHARS.test(part)) return null;
      if (route.check[segment.param] && !route.check[segment.param](part)) return null;
      params[segment.param] = part;
    }
  }
  return params;
}

function matchTab(route, rest) {
  if (!route.tabs) return rest.length === 0 ? { tab: route.defaultTab } : null;
  if (rest.length === 0) return { tab: route.defaultTab };
  if (rest.length > 1) return null;
  const tab = route.tabs.find((x) => x.segment === rest[0] && x.explicit !== false && x.segment !== "");
  return tab ? { tab: tab.id } : null;
}

/* Najpierw trasy o dłuższym wzorcu (konkretniejsze), potem krótsze; karta dopisuje segment po wzorcu. Trasy z kartą tylko w zapytaniu (`queryTabs`) nie mają segmentu karty. */
const ROUTES_BY_DEPTH = ROUTE_LIST.filter((r) => r.pattern !== null).sort((a, b) => b.segments.length - a.segments.length);

export function matchSegments(parts) {
  for (const route of ROUTES_BY_DEPTH) {
    const max = route.segments.length;
    const required = route.segments.filter((s) => !s.optional).length;
    const hasPathTabs = route.tabs && !route.queryTabs;
    // Trasa z kartą w ścieżce: segment karty leży po wzorcu (jeden segment).
    const routeLength = parts.length - (hasPathTabs && parts.length > max ? 1 : 0);
    if (routeLength < required || routeLength > max) continue;
    const params = matchRouteSegments(route, parts.slice(0, routeLength));
    if (!params) continue;
    const tab = hasPathTabs ? matchTab(route, parts.slice(routeLength)) : (parts.length === routeLength ? { tab: route.defaultTab } : null);
    if (tab) return { route, params, tab: tab.tab };
  }
  return null;
}

/* Stan trasy w dotychczasowym kształcie (`app.trasa`): pola widoku wynikają z `fields`, `fixed` i karty. */
export function routeStateFromMatch(match) {
  const route = match.route;
  const state = { widok: route.view };
  for (const [param, field] of Object.entries(route.fields)) state[field] = match.params[param];
  for (const [param, value] of Object.entries(match.params)) if (!(param in route.fields) && param !== "server") state[param] = value;
  Object.assign(state, route.fixed);
  if (route.tabField) state[route.tabField] = match.tab;
  state.klucz = route.key ? route.key(match.params, match.tab) : route.view;
  return state;
}

/* ---------- Adresy ---------- */
export function addressSegment(value) {
  return encodeURIComponent(String(value));
}

/* Adres „#/…” trasy z rejestru: parametry kodowane jak dotąd (jeden segment na parametr), karta tylko gdy nie jest domyślna. */
export function routeAddress(routeId, params, tab) {
  const route = routes[routeId];
  if (!route || route.pattern === null) return "#/";
  const values = params || {};
  const parts = [];
  for (const segment of route.segments) {
    if (segment.lit !== undefined) { parts.push(segment.lit); continue; }
    const value = values[segment.param] === undefined ? route.defaults[segment.param] : values[segment.param];
    if (value === null || value === undefined || (segment.optional && value === route.defaults[segment.param] && segment.param === "path")) continue;
    parts.push(addressSegment(value));
  }
  if (tab !== null && tab !== undefined && tab !== route.defaultTab && route.tabs && !route.queryTabs) {
    const found = route.tabs.find((x) => x.id === tab);
    if (found && found.segment) parts.push(found.segment);
  }
  return "#/" + parts.join("/");
}

/* Trasa z rejestru dla stanu trasy w kształcie `app.trasa`. */
export function routeOfState(state) {
  if (!state) return routes["not-found"];
  if (state.widok === "pulpit") return routes.dashboard;
  if (state.widok === "obszar") return routes["area:" + state.obszar] || routes["not-found"];
  return ROUTE_LIST.find((r) => r.view === state.widok) || routes["not-found"];
}

export function paramsOfState(route, state) {
  const params = {};
  for (const segment of route.segments) {
    if (segment.param === undefined) continue;
    const field = route.fields[segment.param] || segment.param;
    params[segment.param] = state[field] === undefined ? null : state[field];
  }
  return params;
}

export function tabOfState(route, state) {
  return route.tabField ? (state[route.tabField] || null) : null;
}

function routeTitle(route, params) {
  return typeof route.title === "function" ? String(route.title(params)) : route.title;
}

/* Tytuł strony z rejestru: nazwa trasy, karta spoza domyślnej („Drukarka · Kopie”) i serwer („Usługi · danaco-nexus”); tytuł dokumentu i wpis historii tras. */
export function titleOfState(state) {
  const route = routeOfState(state);
  const params = paramsOfState(route, state);
  const tab = tabOfState(route, state);
  const tabInfo = route.tabs && tab && tab !== route.defaultTab ? route.tabs.find((x) => x.id === tab) : null;
  const base = routeTitle(route, params) + (tabInfo ? " · " + tabInfo.label : "");
  return params.server && route.id !== "server" ? base + " · " + params.server : base;
}

/* Rodzic z rejestru: adres, do którego prowadzi „Wstecz” bez historii, i poprzedni okruszek. */
export function parentRoute(state) {
  const route = routeOfState(state);
  if (!route.parent) return null;
  const parent = routes[route.parent];
  const params = paramsOfState(route, state);
  const parentParams = route.parentParams ? route.parentParams(params) : params;
  return { route: parent, params: parentParams, tab: route.parentTab, address: routeAddress(parent.id, parentParams, route.parentTab), title: routeTitle(parent, parentParams) };
}

export function parentAddress(state) {
  const parent = parentRoute(state);
  return parent ? parent.address : "#/";
}

export function topicOfState(state) {
  return routeOfState(state).topic;
}

/* Adres główny tematu: pierwsza pozycja menu tematu (Serwery: strona wybranego serwera). Pozycje serwera (Utrzymanie, Pliki) dostają podany serwer; bez serwera zakładka prowadzi do pierwszej pozycji bez serwera albo na Pulpit. */
export function topicHome(topicId, server) {
  if (topicId === "pulpit") return "#/";
  if (topicId === "serwery") return server ? routeAddress("server", { server }) : "#/";
  const first = menuRoutes(topicId).find((x) => x.route.menu.scope !== "server" || server);
  if (!first) return "#/";
  return first.route.menu.scope === "server" ? routeAddress(first.route.id, { server }, first.tab) : first.address;
}

/* Łańcuch od Pulpitu do bieżącej strony: [{ route, params, tab }]; rodzic dostaje parametry dziecka (albo z `parentParams`) i kartę z `parentTab`. */
export function routeChain(state) {
  let current = routeOfState(state);
  let params = paramsOfState(current, state);
  const chain = [{ route: current, params, tab: tabOfState(current, state) }];
  while (current.parent) {
    params = current.parentParams ? current.parentParams(params) : params;
    const parent = routes[current.parent];
    chain.unshift({ route: parent, params, tab: current.parentTab });
    current = parent;
  }
  return chain;
}

/* Okruszki z rejestru: Pulpit, temat (gdy inny niż Pulpit), łańcuch rodziców; ostatni okruszek to bieżąca strona (`leafLabel` z widoku dla tras z `leaf`).
   Karta nie jest poziomem okruszków: wpisuje się w tytuł („Drukarka · Kopie”). */
export function breadcrumbs(state, leafLabel, server) {
  const route = routeOfState(state);
  const chain = routeChain(state);
  const result = [];
  const topic = route.topic ? TOPICS.find((x) => x.id === route.topic) : null;
  chain.forEach((entry, index) => {
    const last = index === chain.length - 1;
    const label = last && leafLabel && route.leaf === "h1" ? leafLabel : routeTitle(entry.route, entry.params);
    // Temat o tej samej nazwie co następna strona („Poczta / Poczta”) nie dubluje okruszka.
    if (index === 1 && topic && topic.id !== "pulpit" && topic.label !== label) result.push({ label: topic.label, address: topicHome(topic.id, server || entry.params.server), topic: topic.id });
    result.push({ label, address: last ? null : routeAddress(entry.route.id, entry.params, entry.tab) });
  });
  return result;
}

/* ---------- Menu ---------- */
/* Pozycje menu tematu (w kolejności `menu.order`); karty z `menu` (Odwiedziny) dają osobne pozycje. */
export function menuRoutes(topicId, group) {
  const result = [];
  for (const route of ROUTE_LIST) {
    if (route.topic !== topicId || !route.menu) continue;
    if (group !== undefined && route.group !== group) continue;
    const menuTabs = route.tabs ? route.tabs.filter((tab) => tab.menu) : [];
    if (menuTabs.length) {
      for (const tab of menuTabs) result.push({ route, tab: tab.id, label: tab.menu.label, description: tab.menu.description, order: tab.menu.order, address: routeAddress(route.id, {}, tab.id), group: route.group });
    } else {
      result.push({ route, tab: null, label: route.menu.label || (typeof route.title === "string" ? route.title : route.id), description: route.menu.description, order: route.menu.order,
        address: routeAddress(route.id, {}, null), group: route.group });
    }
  }
  return result.sort((a, b) => a.order - b.order);
}

/* Wysokość kolumn pełnej mapy menu w pozycjach (dobór `MENU_LAYOUT` i test równości): kolumny według `MENU_LAYOUT`, Serwery jako dwie podkolumny grup;
   `includePlanned` dolicza strony z `PLANNED_PAGES`. */
export function menuColumnHeights(includePlanned) {
  const count = (topicId, group) => menuRoutes(topicId, group).length + MENU_ACTIONS.filter((action) => action.topic === topicId).length
    + (includePlanned ? PLANNED_PAGES.filter((page) => page.topic === topicId && (group === undefined || page.group === group)).length : 0);
  const result = [];
  for (const column of MENU_LAYOUT) {
    if (column.groupColumns) for (const groups of column.groupColumns) result.push(groups.reduce((sum, group) => sum + count("serwery", group), 0));
    else result.push(column.topics.reduce((sum, topicId) => sum + count(topicId), 0));
  }
  return result;
}

/* ---------- Skróty „g” + litera i okno skrótów ---------- */
export function gotoShortcuts() {
  const result = [];
  for (const topic of TOPICS) result.push({ key: topic.shortcut, label: topic.label, kind: "topic", id: topic.id });
  for (const route of ROUTE_LIST) {
    if (!route.shortcut) continue;
    result.push({ key: route.shortcut, label: typeof route.title === "string" ? route.title : route.id, kind: "route", id: route.id, scope: route.pattern && route.pattern.includes(":server") ? "server" : "global" });
  }
  return result;
}

/* ---------- Próbne adresy wszystkich tras (test dostępności, zrzuty ekranu) ---------- */
const SAMPLE_PARAMS = { $proces: "7002-8002", $usluga: "danaco-zapis-kontrola.service", $zadanie: "danaco-aio-kopia.timer", $kontener: "nexus-minio-1", $maszyna: "linux-1", $sesja: "7101-8101",
  $alarm: "usluga:danaco-zapis-kontrola.service:ostrzezenie" };

export function exampleAddresses(options) {
  const config = Object.assign({ server: "danaco-nexus", mailAccount: "j@danaco-group.pl", mailDomain: "danaco-group.pl" }, options || {});
  const result = [];
  for (const route of ROUTE_LIST) {
    if (!route.example) continue;
    const params = {};
    for (const [name, sample] of Object.entries(route.example)) {
      let value = sample;
      if (value === "$server") value = config.server;
      else if (value === "$mail-account") value = config.mailAccount;
      else if (value === "$mail-domain") value = config.mailDomain;
      else if (typeof value === "string" && value.startsWith("$")) value = SAMPLE_PARAMS[value] || value;
      params[name] = value;
    }
    if (route.tabs && !route.queryTabs) {
      for (const tab of route.tabs) result.push({ route: route.id, tab: tab.id, address: routeAddress(route.id, params, tab.id) });
      if (route.defaultTab === null) result.push({ route: route.id, tab: null, address: routeAddress(route.id, params, null) });
    } else {
      result.push({ route: route.id, tab: null, address: routeAddress(route.id, params, null) });
    }
  }
  return result;
}
