/* ---------- Rejestr tras jako dane (czysta logika bez DOM i bez importów; testy w node) ----------
   Jedno źródło prawdy o stronach programu: adres (`pattern`), tytuł, rodzic (okruszki i „Wstecz”), temat menu, karty, widok, skrót `g`, pakiet na żądanie.
   Z rejestru powstają: rozbiór adresu (`matchSegments`), menu główne i panel stron, okruszki, rodzic dla „Wstecz”, głębokość, tytuł dokumentu,
   paleta Ctrl+K, okno skrótów, lista tras testu dostępności i zrzutów ekranu. Adresy istniejące są niezmienne; nowy stan widoku idzie tylko po „?”.
   Wzorzec: segmenty literalne, `:nazwa` (jeden segment), `:nazwa?` (opcjonalny, ostatni). Karty (`tabs`) dopisują własny segment po wzorcu.
   Trasa w dotychczasowym kształcie (`app.trasa`: widok, serwer, obszar, karta, klucz…) to „stan trasy” (state). */

export const TOPICS = [
  { id: "pulpit", label: "Pulpit", description: "Stan wszystkich serwerów.", shortcut: "1" },
  { id: "serwery", label: "Serwery", description: "Stan, usługi, utrzymanie, pliki i bezpieczeństwo wybranego serwera.", shortcut: "2" },
  { id: "witryny", label: "Witryny i ruch", short: "Witryny", description: "Strony firmy, odwiedziny i Caddy.", shortcut: "3" },
  { id: "poczta", label: "Poczta", description: "Domeny, konta i skrzynki.", shortcut: "4" },
  { id: "devices", label: "Urządzenia", description: "Drukarka biurowa: stan, kopie, drukowanie i ustawienia.", shortcut: "5" },
  { id: "office", label: "Biuro", description: "Skaner biurowy i zeskanowane dokumenty.", shortcut: "8" },
  { id: "agents", label: "Agenci i Config", short: "Agenci", description: "Zlecenia, koszty, konta modelu, Danaco Config i dostępy.", shortcut: "6" },
  { id: "program", label: "Program", description: "Wydania, pomoc, profil i dodawanie serwerów.", shortcut: "7" },
];

/* Grupy tematu „Serwery”: „Pliki” i „Bezpieczeństwo” są jego grupami, nie osobnymi tematami. */
export const SERVER_GROUPS = [
  { id: "stan", label: "Stan" },
  { id: "uslugi", label: "Usługi" },
  { id: "utrzymanie", label: "Utrzymanie" },
  { id: "pliki", label: "Pliki" },
  { id: "bezpieczenstwo", label: "Bezpieczeństwo" },
  { id: "connectivity", label: "Łączność" },
];

/* Obszary serwera w kolejności wiążącej (adres #/serwer/<serwer>/<id>); `order` to kolejność w grupie menu. */
const AREAS = [
  { id: "alarmy", title: "Alarmy", group: "utrzymanie", order: 4, description: "Co na serwerze wymaga uwagi." },
  { id: "procesor", title: "Procesor", group: "stan", order: 1, description: "Obciążenie i najcięższe procesy." },
  { id: "pamiec", title: "Pamięć", group: "stan", order: 2, description: "Pamięć, swap i grupy procesów.",
    tabs: [{ id: "grupy", label: "Grupy", segment: "grupy" }, { id: "procesy", label: "Największe procesy", segment: "procesy" }, { id: "swap", label: "Swap", segment: "swap" }] },
  { id: "dyski", title: "Dyski", group: "stan", order: 3, description: "Miejsce, montowania i stan dysków." },
  { id: "uslugi", title: "Usługi", group: "uslugi", order: 1, description: "Stan, start i restart usług." },
  { id: "zadania", title: "Zadania", group: "uslugi", order: 2, description: "Harmonogram i historia zadań." },
  { id: "automatyzacje", title: "Automatyzacje", group: "uslugi", order: 7, description: "Synchronizacja konfiguracji i naprawy według harmonogramu." },
  { id: "kontenery", title: "Kontenery", group: "uslugi", order: 3, description: "Stan i kontrola kontenerów." },
  { id: "procesy", title: "Procesy", group: "uslugi", order: 5, description: "Procesy, procesor i pamięć." },
  { id: "maszyny", title: "Maszyny wirtualne", group: "uslugi", order: 4, description: "Działające maszyny wirtualne." },
  { id: "siec", title: "Sieć", group: "stan", order: 4, description: "Interfejsy i ruch sieciowy." },
  { id: "polaczenia", title: "Połączenia", group: "stan", order: 5, description: "Test połączeń: SSH, tunel, DNS, GitHub i Danaco Too." },
  { id: "sesje", title: "Sesje Claude", group: "uslugi", order: 6, description: "Sesje Claude na serwerze." },
  { id: "agenci", title: "Agenci i konta modelu", group: "utrzymanie", order: 5, description: "Podagenci, konta modelu i sesje miejsc." },
  { id: "kosz", title: "Kosz", group: "pliki", order: 2, description: "Usunięte pliki i ich przywracanie." },
  { id: "kopie", title: "Kopie zapasowe", group: "pliki", order: 3, description: "Ostatnie przebiegi i zadania kopii." },
  { id: "aktualizacje", title: "Aktualizacje", group: "utrzymanie", order: 1, description: "Poprawki systemu i instalacja." },
  { id: "dostep", title: "Dostęp", group: "bezpieczenstwo", order: 1, description: "Prawa dostępu i wzorzec do przywrócenia." },
  { id: "uwierzytelnienia", title: "Uwierzytelnienia", group: "bezpieczenstwo", order: 5, description: "Tokeny GitHub i ich ważność." },
  { id: "konta", title: "Konta", group: "bezpieczenstwo", order: 2, description: "Konta systemowe i grupy." },
  { id: "zapora", title: "Zapora", group: "bezpieczenstwo", order: 3, description: "Stan zapory i jej reguły." },
  { id: "dzienniki", title: "Dzienniki", group: "bezpieczenstwo", order: 4, description: "Dziennik systemowy z filtrami." },
  { id: "witryny", title: "Witryny", topic: "witryny", group: null, order: 5, description: "Caddy i witryny serwera.", menuLabel: "Witryny Caddy" },
  { id: "danaco-too", title: "Danaco Too", group: "uslugi", order: 8, description: "Rdzeń Danaco Too: stan, wydania i dziennik." },
  { id: "trend", title: "Ostatnia godzina", group: "stan", order: 6, description: "Procesor i pamięć co minutę." },
  { id: "centrum-napraw", title: "Centrum napraw", group: "utrzymanie", order: 3, description: "Problemy z gotową naprawą: pojedynczo albo hurtem." },
  { id: "naprawy", title: "Naprawy", group: "utrzymanie", order: 2, description: "Bezpieczne naprawy i ich historia." },
];

/* Skróty „g” + litera (stare zostają bez zmian); tematy mają cyfry 1–7. */
const AREA_SHORTCUTS = { "centrum-napraw": "n", polaczenia: "c", automatyzacje: "a", uwierzytelnienia: "u", sesje: "s", naprawy: "r" };

/* Obszary ładowane z pakietu na żądanie „obszary” (ocena kafla zostaje w programie głównym). */
const LAZY_AREAS = ["danaco-too", "centrum-napraw", "polaczenia", "uwierzytelnienia", "automatyzacje", "zapora", "konta", "agenci"];

/* Szczegóły elementu obszaru: widok w adresie #/serwer/<serwer>/<obszar>/<id>. */
const DETAIL_VIEWS = { procesy: "proces", uslugi: "usluga", zadania: "zadanie", kontenery: "kontener", maszyny: "maszyna", sesje: "sesja", alarmy: "alarm" };

const PLACE_ID_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*\/[a-z0-9]+(?:-[a-z0-9]+)*$/;const ADDRESS_CONTROL_CHARS = /[\u0000-\u001f\u007f]/;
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
  { id: "dashboard", pattern: "/", title: "Pulpit", parent: null, topic: "pulpit", view: "pulpit", shortcut: "p", example: {} },
  { id: "server", pattern: "/serwer/:server", title: (p) => p.server, parent: "dashboard", topic: "serwery", view: "serwer", fields: { server: "serwer" },
    key: (p) => "serwer|" + p.server, example: { server: "$server" } },
];

for (const area of AREAS) {
  DEFINITIONS.push({
    id: "area:" + area.id, pattern: "/serwer/:server/" + area.id, title: area.title, parent: "server", topic: area.topic || "serwery", group: area.group, view: "obszar", fields: { server: "serwer" },
    fixed: { obszar: area.id, podwidok: null }, tabs: area.tabs ? area.tabs.map((tab) => Object.assign({}, tab)) : null, defaultTab: area.tabs ? "grupy" : null, tabField: "podwidok",
    menu: { description: area.description, order: area.order, label: area.menuLabel || null, scope: "server" }, shortcut: AREA_SHORTCUTS[area.id] || null,
    lazyPackage: LAZY_AREAS.includes(area.id) ? "obszary" : null, areaId: area.id,
    key: (p, tab) => "obszar|" + p.server + "|" + area.id + (area.tabs ? "|" + (tab || "grupy") : ""), example: { server: "$server" },
  });
}

DEFINITIONS.push(
  { id: "group", pattern: "/serwer/:server/pamiec/grupy/:id", title: (p) => p.id, parent: "area:pamiec", parentTab: "grupy", topic: "serwery", group: "stan", view: "grupa", fields: { server: "serwer" },
    fixed: { obszar: "pamiec" }, leaf: "h1", key: (p) => "grupa|" + p.server + "|" + p.id, example: { server: "$server", id: "systemd:ssh.service" } },
);

for (const [areaId, view] of Object.entries(DETAIL_VIEWS)) {
  DEFINITIONS.push({
    id: "detail:" + view, pattern: "/serwer/:server/" + areaId + "/:id", title: (p) => p.id, parent: "area:" + areaId, topic: "serwery", group: AREAS.find((a) => a.id === areaId).group, view,
    fields: { server: "serwer" }, fixed: { obszar: areaId }, leaf: "h1", key: (p) => view + "|" + p.server + "|" + p.id, example: { server: "$server", id: "$" + view },
  });
}

DEFINITIONS.push(
  { id: "files", pattern: "/serwer/:server/pliki/:path?", title: "Pliki", parent: "server", topic: "serwery", group: "pliki", view: "pliki", fields: { server: "serwer", path: "sciezka" },
    check: { path: absolutePath }, defaults: { path: "/" }, shortcut: "l", menu: { description: "Przeglądanie i edycja plików.", order: 1, label: "Eksplorator", scope: "server" },
    key: (p) => "pliki|" + p.server, example: { server: "$server", path: "/srv/dane" } },
  { id: "editor", pattern: "/serwer/:server/edycja/:path", title: (p) => p.path, parent: "files", parentParams: (p) => ({ server: p.server, path: parentDirectory(p.path) }), topic: "serwery", group: "pliki",
    view: "edycja", fields: { server: "serwer", path: "sciezka" }, check: { path: absolutePath }, leaf: "h1", key: (p) => "edycja|" + p.server + "|" + p.path,
    lazyPackage: "file-editor", loader: "fileEditorView", example: { server: "$server", path: "/etc/hosts" } },
  // Docelowy temat to `files` (etap A′ dodaje go do listy tematów); do czasu scalenia trasa leży w istniejącym temacie „Program” (`targetTopic` wskazuje, co zmienić przy scaleniu).
  { id: "shared-files", pattern: "/pliki-wspolne", title: "Repozytorium plików", parent: "dashboard", topic: "program", targetTopic: "files", view: "shared-files", lazyPackage: "shared-files", loader: "sharedFilesView",
    menu: { description: "Wspólny magazyn plików Danaco.", order: 5 }, key: () => "shared-files", example: {} },
  { id: "terminal", pattern: "/serwer/:server/terminal", title: "Terminal", parent: "server", topic: "serwery", group: "utrzymanie", view: "terminal", fields: { server: "serwer" }, shortcut: "t",
    menu: { description: "Powłoka konta właściciela z samouczkiem poleceń.", order: 6, scope: "server", special: "terminal" }, key: (p) => "terminal|" + p.server, example: { server: "$server" } },
  { id: "ssh-tunnel", pattern: "/serwer/:server/tunel", title: "Tunel SSH", parent: "server", topic: "serwery", group: "connectivity", view: "ssh-tunnel", lazyPackage: "connectivity", loader: "tunnelView",
    fields: { server: "serwer" }, menu: { description: "WireGuard, tunele i klucze SSH.", order: 7, scope: "server" }, key: (p) => "tunnel|" + p.server, example: { server: "$server" } },
  { id: "terminals", pattern: "/terminale", title: "Terminale", parent: "dashboard", topic: "serwery", group: "connectivity", view: "terminals", lazyPackage: "connectivity", loader: "terminalsView", shortcut: "9",
    menu: { description: "Terminale Diagnostic, tmux i screen.", order: 8 }, key: () => "terminals", example: {} },
  { id: "login-history", pattern: "/serwer/:server/logowania", title: "Historia logowań", parent: "server", topic: "serwery", group: "bezpieczenstwo", view: "logowania", fields: { server: "serwer" },
    lazyPackage: "login-history", loader: "loginHistoryView", menu: { description: "Kto i skąd logował się na serwer.", order: 6, scope: "server" },
    intro: { h1: "Historia logowań", lead: "Kto i skąd łączył się z serwerem: SSH, konsola, Diagnostic oraz sudo i su.", noConnection: "Historia logowań jest dostępna, gdy strona ma połączenie z usługą diagnostyki." },
    key: (p) => "logowania|" + p.server, example: { server: "$server" } },
  { id: "sites", pattern: "/strony", title: "Strony", parent: "dashboard", topic: "witryny", view: "strony", shortcut: "y", menu: { description: "Czy strony firmy działają.", order: 1 }, key: () => "strony", example: {} },
  { id: "site", pattern: "/strony/:id", title: (p) => p.id, parent: "sites", topic: "witryny", view: "cel-strony", leaf: "h1", key: (p) => "cel-strony|" + p.id, example: { id: "danaco-group-pl" } },
  { id: "visits", pattern: "/odwiedziny", title: "Odwiedziny", parent: "dashboard", topic: "witryny", view: "odwiedziny", shortcut: "i", defaultTab: "przeglad", tabField: "podwidok",
    menu: { order: 2, description: "Statystyki odwiedzin." },
    tabs: [{ id: "przeglad", label: "Przegląd", segment: "", explicit: false, menu: { label: "Odwiedziny", description: "Ilu gości i skąd przychodzą.", order: 2 } },
      { id: "wizyty", label: "Wizyty", segment: "wizyty", menu: { label: "Wizyty", description: "Pojedyncze wizyty i eksport.", order: 3 } },
      { id: "google", label: "Google", segment: "google", menu: { label: "Google", description: "Wyniki wyszukiwania Google.", order: 4 } }],
    key: (p, tab) => "odwiedziny|" + (tab || "przeglad"), example: {} },
  { id: "visit", pattern: "/odwiedziny/wizyty/:id", title: "Wizyta", parent: "visits", parentTab: "wizyty", topic: "witryny", view: "odwiedziny-wizyta", leaf: "h1", key: (p) => "odwiedziny-wizyta|" + p.id,
    example: { id: "danaco-server:1" } },
  { id: "platforms", pattern: "/platformy", title: "Platformy", parent: "dashboard", topic: "witryny", view: "platforms", lazyPackage: "platforms", loader: "platformsView", shortcut: "0",
    menu: { description: "Stan platform firmy.", order: 5 }, key: () => "platforms", example: {} },
  { id: "platform", pattern: "/platformy/:id", title: (p) => p.id, parent: "platforms", topic: "witryny", view: "platform", lazyPackage: "platforms", loader: "platformView", leaf: "h1",
    check: { id: (v) => /^[a-z0-9-]+$/.test(v) }, key: (p) => "platform|" + p.id, example: { id: "e-kancelaria" } },
  { id: "company-services", pattern: "/uslugi-firmy", title: "Usługi firmy", parent: "dashboard", topic: "witryny", view: "company-services", lazyPackage: "platforms", loader: "companyServicesView",
    menu: { description: "MCP, API, poczta i worker.", order: 6 }, key: () => "company-services", example: {} },
  { id: "mail", pattern: "/poczta", title: "Poczta", parent: "dashboard", topic: "poczta", view: "poczta", shortcut: "o", menu: { description: "Domeny, konta i skrzynki.", order: 1 }, key: () => "poczta", example: {} },
  { id: "mail-account", pattern: "/poczta/konto/:id", title: (p) => p.id, parent: "mail", topic: "poczta", view: "poczta-konto", leaf: "h1", key: (p) => "poczta-konto|" + p.id, example: { id: "$mail-account" } },
  { id: "mail-domain", pattern: "/poczta/domena/:id", title: (p) => p.id, parent: "mail", topic: "poczta", view: "poczta-domena", leaf: "h1", key: (p) => "poczta-domena|" + p.id, example: { id: "$mail-domain" } },
  { id: "mailbox", pattern: "/poczta/skrzynka/:account/:folder?/:message?", title: (p) => p.account, parent: "mail", topic: "poczta", view: "poczta-skrzynka", fields: { account: "konto", folder: "folder", message: "wiadomosc" },
    leaf: "h1", key: (p) => "poczta-skrzynka|" + [p.account, p.folder, p.message].filter((x) => x !== null && x !== undefined).join("|"), example: { account: "$mail-account" } },
  { id: "printer", pattern: "/drukarka", title: "Drukarka", parent: "dashboard", topic: "devices", view: "printer", lazyPackage: "printer", loader: "printerView", shortcut: "b", defaultTab: "stan", tabField: "karta",
    tabs: [{ id: "stan", label: "Stan", segment: "stan" }, { id: "kopie", label: "Kopie konfiguracji", segment: "kopie" }, { id: "drukowanie", label: "Drukowanie", segment: "drukowanie" },
      { id: "konfiguracja", label: "Konfiguracja", segment: "konfiguracja" }, { id: "haslo", label: "Hasło administratora", segment: "haslo" }],
    menu: { description: "Stan, kopie i drukowanie.", order: 1 }, key: (p, tab) => "printer|" + (tab || "stan"), example: {} },
  { id: "scanner", pattern: "/skaner", title: "Skaner", parent: "printer", topic: "office", view: "scanner", lazyPackage: "scanner", loader: "scannerView",
    menu: { description: "Skanuj i przeglądaj zeskanowane dokumenty.", order: 1 }, key: () => "skaner", example: {} },
  { id: "orders", pattern: "/zlecenia", title: "Zlecenia", parent: "dashboard", topic: "agents", view: "zlecenia", lazyPackage: "narzedzia", loader: "widokZlecen", shortcut: "z",
    tabField: "karta", defaultTab: "zlecenia", shellTabs: true, queryTabs: true,
    tabs: [{ id: "zlecenia", label: "Zlecenia", segment: "zlecenia" }, { id: "agenci", label: "Agenci", segment: "agenci" }, { id: "decyzje", label: "Decyzje", segment: "decyzje" }],
    menu: { description: "Agenci w tle i zespoły.", order: 1 }, key: () => "zlecenia", example: {} },
  { id: "costs", pattern: "/koszty", title: "Koszty i limity", parent: "dashboard", topic: "agents", view: "koszty", lazyPackage: "narzedzia", loader: "widokKoszty", shortcut: "k", defaultTab: "konta", tabField: "karta",
    tabs: [{ id: "konta", label: "Konta", segment: "konta" }, { id: "zuzycie", label: "Zużycie", segment: "zuzycie" }, { id: "limity", label: "Limity", segment: "limity" }],
    menu: { description: "Konta modelu i limity.", order: 2, label: "Koszty" }, key: (p, tab) => "koszty|" + (tab || "konta"), example: {} },
  { id: "model-accounts", pattern: "/konta-modelu", title: "Konta modelu", parent: "costs", topic: "agents", view: "konta-modelu", lazyPackage: "narzedzia", loader: "widokKontModelu", shortcut: "m",
    menu: { description: "Tokeny kont modelu i reguły przełączania.", order: 3 }, key: () => "konta-modelu", example: {} },
  { id: "config", pattern: "/danaco-config", title: "Danaco Config", parent: "dashboard", topic: "agents", view: "danaco-config", lazyPackage: "config", loader: "widokZakladkiConfig", shortcut: "d", defaultTab: "uruchomienia",
    tabField: "karta", tabs: [{ id: "uruchomienia", label: "Uruchomienia", segment: "uruchomienia" }, { id: "alarmy", label: "Alarmy", segment: "alarmy" }, { id: "raport", label: "Raport", segment: "raport" },
      { id: "wersje", label: "Wersje Code CLI", segment: "wersje" }, { id: "konfiguracja", label: "Konfiguracja", segment: "konfiguracja" }, { id: "zasoby", label: "Instrukcje i polityka", segment: "zasoby" },
      { id: "historia", label: "Historia zmian", segment: "historia" }, { id: "hooki", label: "Hooki", segment: "hooki" }],
    menu: { description: "Konfiguracja Code CLI, uruchomienia i wersje.", order: 4 }, key: (p, tab) => "danaco-config|" + (tab || "uruchomienia"), example: {} },
  { id: "config-place", pattern: "/danaco-config/miejsce/:id", title: (p) => p.id, parent: "config", topic: "agents", view: "danaco-config-miejsce", lazyPackage: "config", loader: "widokMiejscaConfig",
    check: { id: (v) => PLACE_ID_PATTERN.test(v) }, leaf: "h1", key: (p) => "danaco-config-miejsce|" + p.id, example: { id: "danaco-official/danaco-official" } },
  { id: "config-place-edit", pattern: "/danaco-config/miejsce/:id/edycja", title: "Zmiana konfiguracji", parent: "config-place", topic: "agents", view: "danaco-config-edycja", lazyPackage: "config", loader: "widokEdycjiConfig",
    check: { id: (v) => PLACE_ID_PATTERN.test(v) }, key: (p) => "danaco-config-edycja|" + p.id, example: { id: "danaco-official/danaco-official" } },
  { id: "access", pattern: "/dostepy", title: "Dostępy", parent: "dashboard", topic: "agents", view: "dostepy", lazyPackage: "narzedzia", loader: "widokDostepow", shortcut: "e",
    menu: { description: "Terminal, asystent i konta automatów.", order: 5 }, key: () => "dostepy", example: {} },
  { id: "config-repository", pattern: "/serwer/:server/konfiguracja/:file?", title: "Repozytorium konfiguracji", parent: "config", topic: "agents", view: "konfiguracja", fields: { server: "serwer", file: "sciezka" },
    check: { file: repositoryPath }, defaults: { file: null }, shortcut: "x", menu: { description: "Pliki, historia i zmiany w danaco-config.", order: 6, scope: "server" },
    key: (p) => "konfiguracja|" + p.server + (p.file ? "|" + p.file : ""), example: { server: "$server" } },
  { id: "activity-log", pattern: "/historia-czynnosci", title: "Historia czynności", parent: "dashboard", topic: "maintenance", view: "activity-log", lazyPackage: "activity-log", loader: "widokHistoriiCzynnosci",
    menu: { description: "Co zrobiono na serwerach i przez kogo.", order: 5 }, key: () => "activity-log", example: {} },
  { id: "git", pattern: "/git", title: "Git", parent: "dashboard", topic: "agents", view: "git", lazyPackage: "git", loader: "gitListView",
    menu: { description: "Klony, zmiany i zatwierdzanie commitów.", order: 7 }, key: () => "git", example: {} },
  { id: "git-repo", pattern: "/git/:repo", title: (p) => p.repo, parent: "git", topic: "agents", view: "git-repo", lazyPackage: "git", loader: "gitRepoView", defaultTab: "kolejka", tabField: "karta",
    shellTabs: false, queryTabs: true, check: { repo: (v) => /^[A-Za-z0-9][A-Za-z0-9._-]{0,140}$/.test(v) }, leaf: "h1", key: (p) => "git-repo|" + p.repo, example: { repo: "danaco-server.projekt-danaco-diagnostic" } },
  { id: "releases", pattern: "/wydania", title: "Wydania", parent: "dashboard", topic: "program", view: "wydania", lazyPackage: "narzedzia", loader: "widokWydania", shortcut: "w",
    menu: { description: "Wydanie, cofnięcie i push.", order: 1 }, key: () => "wydania", example: {} },
  { id: "help", pattern: "/pomoc", title: "Pomoc", parent: "dashboard", topic: "program", view: "pomoc", shortcut: "h", defaultTab: null, tabField: "rozdzial", shellTabs: false,
    tabs: [{ id: "czytanie", label: "Jak czytać tę stronę", segment: "czytanie" }, { id: "kolory", label: "Kolory i znaczki", segment: "kolory" }, { id: "naprawy", label: "Naprawy i ryzyko", segment: "naprawy" },
      { id: "slowniczek", label: "Słowniczek", segment: "slowniczek" }, { id: "klawiatura", label: "Klawiatura", segment: "klawiatura" }],
    menu: { description: "Jak czytać tę stronę.", order: 2 }, key: () => "pomoc", example: {} },
  { id: "profile", pattern: "/profil", title: "Profil", parent: "dashboard", topic: "program", view: "profil", shortcut: "f", menu: { description: "Hasło, e-mail i logowanie.", order: 3 }, key: () => "profil", example: {} },
  { id: "add-server", pattern: "/dodaj-serwer", title: "Dodaj serwer", parent: "dashboard", topic: "program", view: "dodaj-serwer", shortcut: "j",
    menu: { description: "Podłącz kolejny serwer.", order: 4, special: "add-server" }, key: () => "dodaj-serwer", example: {} },
  { id: "projects", pattern: "/projekty", title: "Projekty", parent: "dashboard", topic: "agents", view: "projekty", lazyPackage: "projects", loader: "projectsView",
    shortcut: "q", menu: { description: "Wersje, kandydaci i adresy projektów.", order: 7 }, key: () => "projekty", example: {} },
  { id: "project", pattern: "/projekty/:id", title: (p) => p.id, parent: "projects", topic: "agents", view: "projekt", lazyPackage: "projects", loader: "projectView", leaf: "h1",
    key: (p) => "projekt|" + p.id, example: { id: "danaco-diagnostic" } },
  { id: "repositories", pattern: "/repozytoria", title: "Repozytoria", parent: "dashboard", topic: "agents", view: "repozytoria", lazyPackage: "projects", loader: "repositoriesView",
    shortcut: "v", menu: { description: "GitHub, klony, PR, CI i rozjazd z originem.", order: 8 }, key: () => "repozytoria", example: {} },
  { id: "repository", pattern: "/repozytoria/:id", title: (p) => p.id, parent: "repositories", topic: "agents", view: "repozytorium", lazyPackage: "projects", loader: "repositoryView", leaf: "h1",
    key: (p) => "repozytorium|" + p.id, example: { id: "danaco-diagnostic" } },
  { id: "sessions", pattern: "/sesje", title: "Sesje", parent: "dashboard", topic: "agents", view: "sessions", lazyPackage: "sessions", loader: "sessionsView", tabField: "karta", defaultTab: "drzewo",
    queryTabs: true, tabs: [{ id: "drzewo", label: "Drzewo" }, { id: "sesje", label: "Sesje" }, { id: "podagenci", label: "Podagenci" }], menu: { description: "Sesje i podagenci obu serwerów.", order: 1.5 }, example: {} },
  { id: "session", pattern: "/sesje/:id", title: (p) => p.id, parent: "sessions", topic: "agents", view: "session", lazyPackage: "sessions", loader: "sessionView", leaf: "h1", key: (p) => "session|" + p.id, example: { id: "proces:1:1" } },
  { id: "components", pattern: "/wzorce", title: "Klocki widoków", parent: "dashboard", topic: "program", view: "examples", defaultTab: "zasob", tabField: "karta",
    tabs: [{ id: "zasob", label: "Stany zasobu", segment: "zasob" }, { id: "potwierdzenie", label: "Potwierdzenie", segment: "potwierdzenie" }, { id: "formularz", label: "Formularz", segment: "formularz" },
      { id: "sekcja", label: "Sekcja", segment: "sekcja" }, { id: "fakty", label: "Fakty", segment: "fakty" }, { id: "kafelki", label: "Kafelki grup", segment: "kafelki" }, { id: "karty", label: "Karty", segment: "karty" },
      { id: "tabela", label: "Tabela", segment: "tabela" }, { id: "lista", label: "Lista z filtrem", segment: "lista" }, { id: "panel", label: "Panel szczegółów", segment: "panel" }],
    key: (p, tab) => "examples|" + (tab || "zasob"), example: {} },
  { id: "not-found", pattern: null, title: "Nie ma takiej strony", parent: "dashboard", topic: null, view: "brak", example: null },
);

function patternSegments(pattern) {
  return pattern === null ? [] : pattern.split("/").filter((x) => x !== "").map((x) => (x.startsWith(":") ? { param: x.replace(/^:|\?$/g, ""), optional: x.endsWith("?") } : { lit: x }));
}

export const routes = {};
for (const definition of DEFINITIONS) {
  routes[definition.id] = Object.assign({ shortcut: null, menu: null, tabs: null, defaultTab: null, tabField: null, fields: {}, fixed: {}, check: {}, defaults: {}, lazyPackage: null, loader: null,
    leaf: null, group: null, example: null, shellTabs: true, queryTabs: false, key: null, parentParams: null, parentTab: null, areaId: null, intro: null }, definition, { segments: patternSegments(definition.pattern) });
}

/* Wprowadzenie widoku ładowanego z pakietu na żądanie: nagłówek strony do czasu, aż pakiet się załaduje (potem nagłówek rysuje sam widok). */
const PLATFORMS_OFFLINE = "Dostępne po połączeniu z usługą diagnostyki.";
const INTRODUCTIONS = {
  releases: { h1: "Wydania", lead: "Przedsionek i produkcja: kontrola, podgląd, wydanie z kontrolą pamięci i cofnięcie jednym przyciskiem." },
  orders: { h1: "Centrum zleceń", lead: "Agenci w tle i zespoły: stan, koszt, wiadomości i sprawy do rozstrzygnięcia." },
  costs: { h1: "Koszty i limity", lead: "Zużycie kont modelu i sesji, limity pracy agentów i alarmy 80 % / 100 %." },
  "model-accounts": { h1: "Konta modelu", lead: "Stan, organizacje i tokeny kont modelu oraz reguły ich przełączania." },
  access: { h1: "Dostępy", lead: "Terminal i asystent panelu oraz konta techniczne automatów — polami wyboru, ze skutkami w danaco-config." },
  config: { h1: "Danaco Config", lead: "Konfiguracja Code CLI na obu serwerach: miejsca, uruchomienia, zasoby, hooki i historia zmian." },
  "config-place": { h1: "Danaco Config", lead: "Konfiguracja Code CLI na obu serwerach: miejsca, uruchomienia, zasoby, hooki i historia zmian." },
  "config-place-edit": { h1: "Danaco Config", lead: "Konfiguracja Code CLI na obu serwerach: miejsca, uruchomienia, zasoby, hooki i historia zmian." },
  projects:{ h1: "Projekty", lead: "Wersja produkcji, kandydaci ze stagingu, adresy, usługi i sesje projektów obu serwerów.", noConnection: "Projekty są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  project: { h1: "Projekt", lead: "Wersja produkcji, wydania, kandydaci, usługi i sesje projektu.", noConnection: "Projekt jest dostępny, gdy strona ma połączenie z usługą diagnostyki." },
  repositories: { h1: "Repozytoria", lead: "Repozytoria DanacoGroup z GitHuba i ich lokalne klony na serwerach.", noConnection: "Repozytoria są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  repository: { h1: "Repozytorium", lead: "Stan repozytorium na GitHubie i w lokalnych klonach.", noConnection: "Repozytorium jest dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  "activity-log": { h1: "Historia czynności", lead: "Co zrobiono na obu serwerach i przez kogo: naprawy, pliki, kosz, Danaco Config, drukarka, polecenia między serwerami, logowania i wydania.",
    noConnection: "Historia czynności jest dostępna, gdy strona ma połączenie z usługą diagnostyki." },
  git: { h1: "Git", lead: "Klony projektów i agentów: zmiany, historia i zatwierdzanie commitów." },
  "git-repo": { h1: "Git", lead: "Zmiany, historia i kolejka zatwierdzania klonu." },
  "shared-files": { h1: "Repozytorium plików", lead: "Wspólny magazyn plików Danaco: katalogi z ustawień, szukanie po nazwie i treści, wysyłanie, pobieranie i ulubione.", noConnection: "Repozytorium plików jest dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  printer: { h1: "Drukarka", lead: "Stan, kopie konfiguracji, drukowanie i ustawienia drukarki biurowej.", noConnection: "Drukarka jest dostępna, gdy strona ma połączenie z usługą diagnostyki." },
  "ssh-tunnel": { h1: "Tunel SSH", lead: "Tunel WireGuard, tunele i klucze SSH." },
  terminals: { h1: "Terminale", lead: "Terminale Diagnostic, tmux i screen." },
  platforms: { h1: "Platformy", lead: "Stan platform firmy.", noConnection: PLATFORMS_OFFLINE },
  platform: { h1: "Platforma", lead: "Stan, usługi, bazy i wydania platformy.", noConnection: PLATFORMS_OFFLINE },
  "company-services": { h1: "Usługi firmy", lead: "MCP, API, poczta, worker.", noConnection: PLATFORMS_OFFLINE },
  scanner: { h1: "Skaner", lead: "Skanowanie na drukarce biurowej oraz zeskanowane dokumenty.", noConnection: "Skaner jest dostępny, gdy strona ma połączenie z usługą diagnostyki." },
  sessions: { h1: "Sesje", lead: "Sesje i podagenci obu serwerów.", noConnection: "Sesje są dostępne po połączeniu z usługą diagnostyki." },
  session: { h1: "Sesja", lead: "Sesja albo podagent.", noConnection: "Sesja jest dostępna po połączeniu z usługą diagnostyki." },
  visits: { h1: "Odwiedziny", lead: "Ilu gości i skąd przychodzą na witryny i usługi firmy.", noConnection: "Statystyki odwiedzin są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  visit: { h1: "Odwiedziny", lead: "Ilu gości i skąd przychodzą na witryny i usługi firmy.", noConnection: "Statystyki odwiedzin są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
};
/* Poczta (pakiet „poczta”) i Repozytorium konfiguracji (pakiet „konfiguracja”): widoki dostępne tylko z połączeniem, więc poza stroną główną. */
const MAIL_NO_CONNECTION = "Poczta jest dostępna, gdy strona ma połączenie z usługą diagnostyki.";
Object.assign(INTRODUCTIONS, {
  mail: { h1: "Poczta", lead: null, noConnection: MAIL_NO_CONNECTION },
  "mail-account": { h1: "Konto pocztowe", lead: null, noConnection: MAIL_NO_CONNECTION },
  "mail-domain": { h1: "Domena pocztowa", lead: null, noConnection: MAIL_NO_CONNECTION },
  mailbox: { h1: "Skrzynka", lead: null, noConnection: MAIL_NO_CONNECTION },
  terminal: { h1: "Terminal", lead: null, noConnection: "Terminal jest dostępny po zalogowaniu, gdy strona ma połączenie z usługą diagnostyki." },
  components: { h1: "Klocki widoków", lead: "Przykłady użycia wspólnych klocków widoków: jedna karta na klocek.", noConnection: "Przykłady klocków są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  "config-repository": { h1: "Repozytorium konfiguracji", lead: "Pliki konfiguracji i dokumentacji serwera z historią gita. Zmiany widać na czerwono i zielono, a zapis zatwierdza się w historii z opisem.",
    noConnection: "Repozytorium konfiguracji jest dostępne, gdy strona ma połączenie z usługą diagnostyki." },
});
/* Widoki w pakietach (pakiet i funkcja widoku): Odwiedziny w „narzedzia”, Poczta w „poczta”, Repozytorium konfiguracji w „konfiguracja”. */
const VIEW_PACKAGES = {
  visits: ["narzedzia", "widokOdwiedziny"], visit: ["narzedzia", "widokWizytyOdwiedzin"],
  mail: ["poczta", "widokPoczta"], "mail-account": ["poczta", "widokKontaPoczty"], "mail-domain": ["poczta", "widokDomenyPoczty"], mailbox: ["poczta", "widokSkrzynki"],
  "config-repository": ["konfiguracja", "widokKonfiguracji"], components: ["examples", "viewExamplesView"], terminal: ["terminal", "widokTerminal"],
};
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

/* Adres główny tematu: pierwsza pozycja menu tematu bez parametru serwera (Serwery: strona wybranego serwera, gdy podano serwer). */
export function topicHome(topicId, server) {
  if (topicId === "pulpit") return "#/";
  if (topicId === "serwery") return server ? routeAddress("server", { server }) : "#/";
  const first = menuRoutes(topicId).find((x) => x.route.menu.scope !== "server");
  return first ? first.address : "#/";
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
