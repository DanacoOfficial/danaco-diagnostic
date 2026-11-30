// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
/* Rejestr tras jako dane (bez DOM i importów; testy w node): adres, tytuł, rodzic (okruszki, „Wstecz”), zakładka i grupa menu, karty, widok, skrót `g`, pakiet na żądanie.
   Adresy istniejących stron są niezmienne; stan widoku idzie tylko po „?”. Wzorzec: segmenty literalne, `:nazwa`, `:nazwa?` (opcjonalny, ostatni); karty dopisują segment po wzorcu.
   „Stan trasy” to dotychczasowy kształt `app.trasa` (widok, serwer, obszar, karta, klucz…). */

export const TOPICS = [
  { id: "pulpit", label: "Pulpit", shortcut: "1" },
  { id: "serwery", label: "Serwery", shortcut: "2" },
  { id: "maintenance", label: "Utrzymanie", shortcut: "3" },
  { id: "files", label: "Pliki", shortcut: "4" },
  { id: "witryny", label: "Witryny", shortcut: "5" },
  { id: "statistics", label: "Statystyka", shortcut: "6" },
  { id: "office", label: "Biuro", shortcut: "7" },
  { id: "agents", label: "Agenci", shortcut: "8" },
  { id: "configuration", label: "Konfiguracja", shortcut: "9" },
  { id: "settings", label: "Ustawienia", shortcut: "0" },
];

const CLOUD = { ovh: "OVH", cloudflare: "Cloudflare", huggingface: "Hugging Face", magazyny: "Magazyny sieciowe" };

/* Grupy zakładki „Serwery”. */
export const SERVER_GROUPS = [
  { id: "hardware", label: "Sprzęt" },
  { id: "system", label: "System" },
  { id: "connectivity", label: "Łączność" },
  { id: "security", label: "Bezpieczeństwo" },
];

/* Pełna mapa: 5 kolumn (Serwery na dwie), zakładki jedna pod drugą; kolumny różnią się najwyżej o 2 pozycje (test); Sieć stoi w grupie Łączność, bo przy czterech grupach (4, 8, 6, 5) tylko tak Serwery dają kolumny 12 i 11. */
export const MENU_LAYOUT = [["pulpit", "files", "witryny", "office"], ["serwery"], ["maintenance", "agents"], ["statistics", "configuration", "settings"]];
export const SERVER_GROUP_COLUMNS = [["hardware", "system"], ["connectivity", "security"]];

/* Obszary serwera (#/serwer/<serwer>/<id>). Menu: topic, group, order, menuLabel; menuInto — scalona z pozycją innej strony (id obszaru albo trasy, np. „sessions”), covers — strony podświetlane przez pozycję. */
const AREAS = [
  { id: "alarmy", title: "Alarmy", topic: "maintenance", order: 1, description: "Co na serwerze wymaga uwagi." },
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
  { id: "siec", title: "Sieć", group: "connectivity", order: 1.5, description: "Interfejsy i ruch sieciowy." },
  { id: "polaczenia", title: "Połączenia", group: "connectivity", order: 1, description: "Test SSH, tunelu, DNS, GitHub i Danaco Too." },
  { id: "sesje", title: "Sesje Claude", topic: "agents", menuGroup: "system", menuInto: "sessions" },
  { id: "agenci", title: "Agenci i konta modelu", topic: "agents", menuGroup: "system", menuInto: "sessions" },
  { id: "kosz", title: "Kosz", topic: "files", menuGroup: "maintenance", order: 3, description: "Usunięte pliki i ich przywracanie." },
  { id: "kopie", title: "Kopie zapasowe", topic: "maintenance", order: 5, description: "Ostatnie przebiegi i zadania kopii." },
  { id: "aktualizacje", title: "Aktualizacje", group: "system", order: 7, description: "Poprawki systemu i instalacja." },
  { id: "dostep", title: "Dostęp", group: "security", order: 1, description: "Prawa dostępu i wzorzec do przywrócenia." },
  { id: "uwierzytelnienia", title: "Uwierzytelnienia", group: "security", order: 4, description: "Tokeny GitHub i ich ważność." },
  { id: "konta", title: "Konta", group: "security", order: 2, description: "Konta systemowe i grupy." },
  { id: "zapora", title: "Zapora", group: "security", order: 3, description: "Stan zapory i jej reguły." },
  { id: "dzienniki", title: "Dzienniki", topic: "maintenance", order: 4, description: "Dziennik systemowy z filtrami." },
  { id: "witryny", title: "Witryny", topic: "witryny", menuGroup: "connectivity", order: 4, description: "Caddy i witryny serwera.", menuLabel: "Witryny Caddy" },
  { id: "danaco-too", title: "Danaco Too", group: "system", order: 8, description: "Stan, wydania i dziennik Danaco Too." },
  { id: "trend", title: "Ostatnia godzina", group: "hardware", order: 5, description: "Procesor i pamięć co minutę." },
  { id: "centrum-napraw", title: "Centrum napraw", topic: "maintenance", order: 2, menuLabel: "Naprawy", description: "Gotowe naprawy i historia wykonanych.", covers: ["area:naprawy"] },
  { id: "naprawy", title: "Naprawy", topic: "maintenance", menuInto: "centrum-napraw" },
];

/* Skróty „g”: cyfry 1–9 i 0 to zakładki; litery tylko dla najczęstszych stron (reszta przez Ctrl+K i „?”). */
const AREA_SHORTCUTS = { alarmy: "a", uslugi: "u", procesy: "r", dyski: "d", "centrum-napraw": "n" };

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

/* Definicje tras. Pola: id, pattern, title, parent, topic, group, tabs, view, lazyPackage + loader (pakiet na żądanie), shortcut (litera po „g”), menu ({ description, order, label, scope }),
   fields (parametr → pole stanu), fixed, key (klucz rysowania), check, leaf ("h1": ostatni okruszek z tytułu widoku), example (parametry próbne). */
const DEFINITIONS = [
  { id: "dashboard", pattern: "/", title: "Pulpit", parent: null, topic: "pulpit", view: "pulpit", shortcut: "p", menu: { description: "Stan wszystkich serwerów.", order: 1 }, example: {} },
  { id: "server", pattern: "/serwer/:server", title: (p) => p.server, parent: "dashboard", topic: "serwery", view: "serwer", fields: { server: "serwer" },
    key: (p) => "serwer|" + p.server, example: { server: "$server" } },
];

for (const area of AREAS) {
  DEFINITIONS.push({
    id: "area:" + area.id, pattern: "/serwer/:server/" + area.id, title: area.title, parent: "server", topic: area.topic || "serwery", group: area.group || null, view: "obszar", fields: { server: "serwer" },
    fixed: { obszar: area.id, podwidok: null }, tabs: area.tabs ? area.tabs.map((tab) => Object.assign({}, tab)) : null, defaultTab: area.tabs ? "grupy" : null, tabField: "podwidok",
    menu: area.menuInto ? null : { description: area.description, order: area.order, label: area.menuLabel || null, scope: "server", covers: area.covers || [] },
    menuInto: area.menuInto ? (AREAS.some((a) => a.id === area.menuInto) ? "area:" : "") + area.menuInto : null, shortcut: AREA_SHORTCUTS[area.id] || null,
    lazyPackage: LAZY_AREAS.includes(area.id) ? "obszary" : null, areaId: area.id,
    key: (p, tab) => "obszar|" + p.server + "|" + area.id + (area.tabs ? "|" + (tab || "grupy") : ""), example: { server: "$server" },
  });
}

DEFINITIONS.push(
  { id: "group", pattern: "/serwer/:server/pamiec/grupy/:id", title: (p) => p.id, parent: "area:pamiec", parentTab: "grupy", topic: "serwery", group: "hardware", view: "grupa", fields: { server: "serwer" },
    fixed: { obszar: "pamiec" }, leaf: "h1", key: (p) => "grupa|" + p.server + "|" + p.id, example: { server: "$server", id: "systemd:ssh.service" } },
);

for (const [areaId, view] of Object.entries(DETAIL_VIEWS)) {
  const owner = AREAS.find((a) => a.id === areaId);
  DEFINITIONS.push({
    id: "detail:" + view, pattern: "/serwer/:server/" + areaId + "/:id", title: (p) => p.id, parent: "area:" + areaId, topic: owner.topic || "serwery", group: owner.group || null, view,
    fields: { server: "serwer" }, fixed: { obszar: areaId }, leaf: "h1", key: (p) => view + "|" + p.server + "|" + p.id, example: { server: "$server", id: "$" + view },
  });
}

DEFINITIONS.push(
  { id: "files", pattern: "/serwer/:server/pliki/:path?", title: "Pliki", parent: "server", topic: "files", group: null, view: "pliki", fields: { server: "serwer", path: "sciezka" },
    check: { path: absolutePath }, defaults: { path: "/" }, shortcut: "l", menu: { description: "Przeglądanie i edycja plików.", order: 1, label: "Eksplorator", scope: "server" },
    key: (p) => "pliki|" + p.server, example: { server: "$server", path: "/srv/dane" } },
  { id: "editor", pattern: "/serwer/:server/edycja/:path", title: (p) => p.path, parent: "files", parentParams: (p) => ({ server: p.server, path: parentDirectory(p.path) }), topic: "files", group: null,
    view: "edycja", fields: { server: "serwer", path: "sciezka" }, check: { path: absolutePath }, leaf: "h1", key: (p) => "edycja|" + p.server + "|" + p.path,
    lazyPackage: "file-editor", loader: "fileEditorView", example: { server: "$server", path: "/etc/hosts" } },
  { id: "shared-files", pattern: "/pliki-wspolne", title: "Repozytorium plików", parent: "dashboard", topic: "files", view: "shared-files", lazyPackage: "shared-files", loader: "sharedFilesView",
    menu: { description: "Wspólny magazyn plików Danaco.", order: 4 }, key: () => "shared-files", example: {} },
  { id: "terminal", pattern: "/serwer/:server/terminal", title: "Terminal", parent: "server", topic: "serwery", group: "connectivity", view: "terminal", fields: { server: "serwer" }, shortcut: "t",
    menu: { description: "Powłoka konta właściciela z samouczkiem poleceń.", order: 3, scope: "server", special: "terminal" }, key: (p) => "terminal|" + p.server, example: { server: "$server" } },
  { id: "ssh-tunnel", pattern: "/serwer/:server/tunel", title: "Tunel SSH", parent: "server", topic: "serwery", group: "connectivity", view: "ssh-tunnel", lazyPackage: "connectivity", loader: "tunnelView",
    fields: { server: "serwer" }, menu: { description: "WireGuard, tunele i klucze SSH.", order: 2, scope: "server" }, key: (p) => "tunnel|" + p.server, example: { server: "$server" } },
  { id: "terminals", pattern: "/terminale", title: "Terminale", parent: "dashboard", topic: "serwery", group: "connectivity", view: "terminals", lazyPackage: "connectivity", loader: "terminalsView",
    menu: { description: "Terminale Diagnostic, tmux i screen.", order: 5 }, key: () => "terminals", example: {} },
  { id: "login-history", pattern: "/serwer/:server/logowania", title: "Historia logowań", parent: "server", topic: "serwery", group: "security", view: "logowania", fields: { server: "serwer" },
    lazyPackage: "login-history", loader: "loginHistoryView", menu: { description: "Kto i skąd logował się na serwer.", order: 5, scope: "server" },
    intro: { h1: "Historia logowań", lead: "Kto i skąd łączył się z serwerem: SSH, konsola, Diagnostic oraz sudo i su.", noConnection: "Historia logowań jest dostępna, gdy strona ma połączenie z usługą diagnostyki." },
    key: (p) => "logowania|" + p.server, example: { server: "$server" } },
  { id: "preview-browser", pattern: "/przegladarka", title: "Przeglądarka", parent: "dashboard", topic: "serwery", group: "connectivity", view: "przegladarka", lazyPackage: "preview-browser", loader: "previewBrowserView",
    shortcut: "v", menu: { description: "Podgląd produkcji i stagingu.", order: 4, label: "Przeglądarka" }, key: () => "przegladarka", example: {} },
  { id: "sites", pattern: "/strony", title: "Strony", parent: "dashboard", topic: "witryny", view: "strony", menu: { description: "Czy strony firmy działają.", order: 1 }, key: () => "strony", example: {} },
  { id: "site", pattern: "/strony/:id", title: (p) => p.id, parent: "sites", topic: "witryny", view: "cel-strony", leaf: "h1", key: (p) => "cel-strony|" + p.id, example: { id: "danaco-group-pl" } },
  { id: "visits", pattern: "/odwiedziny", title: "Odwiedziny", parent: "dashboard", topic: "statistics", view: "odwiedziny", defaultTab: "przeglad", tabField: "podwidok",
    menu: { order: 1 },
    tabs: [{ id: "przeglad", label: "Przegląd", segment: "", explicit: false, menu: { label: "Odwiedziny", description: "Odwiedziny, goście i źródła ruchu.", order: 1 } },
      { id: "wizyty", label: "Wizyty", segment: "wizyty", menu: { label: "Wizyty", description: "Pojedyncze wizyty i eksport.", order: 2 } },
      { id: "google", label: "Google", segment: "google", menu: { label: "Google", description: "Wyniki wyszukiwania Google.", order: 3 } }],
    key: (p, tab) => "odwiedziny|" + (tab || "przeglad"), example: {} },
  { id: "visit", pattern: "/odwiedziny/wizyty/:id", title: "Wizyta", parent: "visits", parentTab: "wizyty", topic: "statistics", view: "odwiedziny-wizyta", leaf: "h1", key: (p) => "odwiedziny-wizyta|" + p.id,
    example: { id: "danaco-server:1" } },
  { id: "platforms", pattern: "/platformy", title: "Platformy", parent: "dashboard", topic: "witryny", view: "platforms", lazyPackage: "platforms", loader: "platformsView",
    menu: { description: "Stan platform firmy.", order: 2 }, key: () => "platforms", example: {} },
  { id: "platform", pattern: "/platformy/:id", title: (p) => p.id, parent: "platforms", topic: "witryny", view: "platform", lazyPackage: "platforms", loader: "platformView", leaf: "h1",
    check: { id: (v) => /^[a-z0-9-]+$/.test(v) }, key: (p) => "platform|" + p.id, example: { id: "e-kancelaria" } },
  { id: "company-services", pattern: "/uslugi-firmy", title: "Usługi firmy", parent: "dashboard", topic: "witryny", view: "company-services", lazyPackage: "platforms", loader: "companyServicesView",
    menu: { description: "MCP, API, poczta i worker.", order: 3 }, key: () => "company-services", example: {} },
  { id: "mail", pattern: "/poczta", title: "Poczta", parent: "dashboard", topic: "office", view: "poczta", shortcut: "o", menu: { description: "Domeny, konta i skrzynki.", order: 1 }, key: () => "poczta", example: {} },
  { id: "mail-account", pattern: "/poczta/konto/:id", title: (p) => p.id, parent: "mail", topic: "office", view: "poczta-konto", leaf: "h1", key: (p) => "poczta-konto|" + p.id, example: { id: "$mail-account" } },
  { id: "mail-domain", pattern: "/poczta/domena/:id", title: (p) => p.id, parent: "mail", topic: "office", view: "poczta-domena", leaf: "h1", key: (p) => "poczta-domena|" + p.id, example: { id: "$mail-domain" } },
  { id: "mailbox", pattern: "/poczta/skrzynka/:account/:folder?/:message?", title: (p) => p.account, parent: "mail", topic: "office", view: "poczta-skrzynka", fields: { account: "konto", folder: "folder", message: "wiadomosc" },
    leaf: "h1", key: (p) => "poczta-skrzynka|" + [p.account, p.folder, p.message].filter((x) => x !== null && x !== undefined).join("|"), example: { account: "$mail-account" } },
  { id: "printer", pattern: "/drukarka", title: "Drukarka", parent: "dashboard", topic: "office", view: "printer", lazyPackage: "printer", loader: "printerView", shortcut: "b", defaultTab: "stan", tabField: "karta",
    tabs: [{ id: "stan", label: "Stan", segment: "stan" }, { id: "kopie", label: "Kopie konfiguracji", segment: "kopie" }, { id: "drukowanie", label: "Drukowanie", segment: "drukowanie" },
      { id: "konfiguracja", label: "Konfiguracja", segment: "konfiguracja" }, { id: "haslo", label: "Hasło administratora", segment: "haslo" }],
    menu: { description: "Stan, kopie i drukowanie.", order: 2 }, key: (p, tab) => "printer|" + (tab || "stan"), example: {} },
  { id: "scanner", pattern: "/skaner", title: "Skaner", parent: "printer", topic: "office", view: "scanner", lazyPackage: "scanner", loader: "scannerView",
    menu: { description: "Skanuj i przeglądaj zeskanowane dokumenty.", order: 3 }, key: () => "skaner", example: {} },
  { id: "cloud", pattern: "/chmura", title: "Chmura", parent: "dashboard", topic: "files", view: "chmura", lazyPackage: "cloud", loader: "cloudView", defaultTab: "przeglad", tabField: "karta", queryTabs: true,
    tabs: [{ id: "przeglad", label: "Przegląd" }, { id: "alarmy", label: "Alarmy" }, { id: "koszty", label: "Koszty" }, { id: "limity", label: "Limity" }],
    menu: { description: "OVH, Cloudflare i magazyny.", order: 5 }, key: () => "chmura", example: {} },
  { id: "cloud-provider", pattern: "/chmura/:provider", title: (p) => CLOUD[p.provider] || p.provider, parent: "cloud", topic: "files", view: "chmura-dostawca", lazyPackage: "cloud", loader: "cloudProviderView",
    fields: { provider: "dostawca" }, check: { provider: (v) => Object.hasOwn(CLOUD, v) }, shellTabs: false, key: (p) => "chmura-dostawca|" + p.provider, example: { provider: "ovh" } },
  { id: "backup-restore", pattern: "/przywracanie", title: "Przywracanie", parent: "dashboard", topic: "maintenance", view: "przywracanie", lazyPackage: "backup-restore", loader: "widokPrzywracania",
    menu: { description: "Kopie, przeglądanie i przywracanie plików.", order: 6 }, example: {} },
  { id: "orders", pattern: "/zlecenia", title: "Zlecenia", parent: "dashboard", topic: "agents", view: "zlecenia", lazyPackage: "narzedzia", loader: "widokZlecen", shortcut: "z",
    tabField: "karta", defaultTab: "zlecenia", shellTabs: true, queryTabs: true,
    tabs: [{ id: "zlecenia", label: "Zlecenia", segment: "zlecenia" }, { id: "agenci", label: "Agenci", segment: "agenci" }, { id: "decyzje", label: "Decyzje", segment: "decyzje" }],
    menu: { description: "Agenci w tle i zespoły.", order: 1 }, key: () => "zlecenia", example: {} },
  { id: "costs", pattern: "/koszty", title: "Koszty i limity", parent: "dashboard", topic: "agents", view: "koszty", lazyPackage: "narzedzia", loader: "widokKoszty", defaultTab: "konta", tabField: "karta",
    tabs: [{ id: "konta", label: "Konta", segment: "konta" }, { id: "zuzycie", label: "Zużycie", segment: "zuzycie" }, { id: "limity", label: "Limity", segment: "limity" }],
    menu: { description: "Zużycie kont modelu i limity.", order: 6, label: "Koszty" }, key: (p, tab) => "koszty|" + (tab || "konta"), example: {} },
  { id: "model-accounts", pattern: "/konta-modelu", title: "Konta modelu", parent: "costs", topic: "agents", view: "konta-modelu", lazyPackage: "narzedzia", loader: "widokKontModelu",
    menu: { description: "Stan i tokeny kont modelu z bramy API.", order: 7 }, key: () => "konta-modelu", example: {} },
  { id: "config", pattern: "/danaco-config", title: "Danaco Config", parent: "dashboard", topic: "configuration", view: "danaco-config", lazyPackage: "config", loader: "widokZakladkiConfig", defaultTab: "uruchomienia",
    tabField: "karta", tabs: [{ id: "uruchomienia", label: "Uruchomienia", segment: "uruchomienia" }, { id: "alarmy", label: "Alarmy", segment: "alarmy" }, { id: "raport", label: "Raport", segment: "raport" },
      { id: "wersje", label: "Wersje Code CLI", segment: "wersje" }, { id: "konfiguracja", label: "Konfiguracja", segment: "konfiguracja" }, { id: "zasoby", label: "Instrukcje i polityka", segment: "zasoby" },
      { id: "historia", label: "Historia zmian", segment: "historia" }, { id: "hooki", label: "Hooki", segment: "hooki" }],
    menu: { description: "Konfiguracja Code CLI, uruchomienia i wersje.", order: 1 }, key: (p, tab) => "danaco-config|" + (tab || "uruchomienia"), example: {} },
  { id: "config-place", pattern: "/danaco-config/miejsce/:id", title: (p) => p.id, parent: "config", topic: "configuration", view: "danaco-config-miejsce", lazyPackage: "config", loader: "widokMiejscaConfig",
    check: { id: (v) => PLACE_ID_PATTERN.test(v) }, leaf: "h1", key: (p) => "danaco-config-miejsce|" + p.id, example: { id: "danaco-official/danaco-official" } },
  { id: "config-place-edit", pattern: "/danaco-config/miejsce/:id/edycja", title: "Zmiana konfiguracji", parent: "config-place", topic: "configuration", view: "danaco-config-edycja", lazyPackage: "config", loader: "widokEdycjiConfig",
    check: { id: (v) => PLACE_ID_PATTERN.test(v) }, key: (p) => "danaco-config-edycja|" + p.id, example: { id: "danaco-official/danaco-official" } },
  { id: "access", pattern: "/dostepy", title: "Dostępy", parent: "dashboard", topic: "configuration", view: "dostepy", lazyPackage: "narzedzia", loader: "widokDostepow",
    menu: { description: "Terminal, asystent i konta automatów.", order: 2 }, key: () => "dostepy", example: {} },
  { id: "config-repository", pattern: "/serwer/:server/konfiguracja/:file?", title: "Repozytorium konfiguracji", parent: "config", topic: "configuration", view: "konfiguracja", fields: { server: "serwer", file: "sciezka" },
    check: { file: repositoryPath }, defaults: { file: null }, menu: { description: "Pliki, historia i zmiany w danaco-config.", order: 3, scope: "server" },
    key: (p) => "konfiguracja|" + p.server + (p.file ? "|" + p.file : ""), example: { server: "$server" } },
  { id: "activity-log", pattern: "/historia-czynnosci", title: "Historia czynności", parent: "dashboard", topic: "maintenance", view: "activity-log", lazyPackage: "activity-log", loader: "widokHistoriiCzynnosci", shortcut: "c",
    menu: { description: "Co zrobiono na serwerach i przez kogo.", order: 3 }, key: () => "activity-log", example: {} },
  { id: "git", pattern: "/git", title: "Git", parent: "dashboard", topic: "agents", view: "git", lazyPackage: "git", loader: "gitListView", shortcut: "i",
    menu: { description: "Klony, zmiany i zatwierdzanie commitów.", order: 5 }, key: () => "git", example: {} },
  { id: "git-repo", pattern: "/git/:repo", title: (p) => p.repo, parent: "git", topic: "agents", view: "git-repo", lazyPackage: "git", loader: "gitRepoView", defaultTab: "kolejka", tabField: "karta",
    shellTabs: false, queryTabs: true, check: { repo: (v) => /^[A-Za-z0-9][A-Za-z0-9._-]{0,140}$/.test(v) }, leaf: "h1", key: (p) => "git-repo|" + p.repo, example: { repo: "danaco-server.projekt-danaco-diagnostic" } },
  { id: "sales", pattern: "/sprzedaz", title: "Sprzedaż", parent: "dashboard", topic: "statistics", view: "sprzedaz", lazyPackage: "sales", loader: "salesView", defaultTab: "przeglad", tabField: "karta",
    tabs: [{ id: "przeglad", label: "Przegląd", segment: "przeglad" }, { id: "transakcje", label: "Transakcje", segment: "transakcje" }, { id: "subskrypcje", label: "Subskrypcje", segment: "subskrypcje" },
      { id: "zrodla", label: "Źródła", segment: "zrodla" }],
    menu: { description: "Przychód, transakcje, subskrypcje.", order: 4 }, key: (p, tab) => "sprzedaz|" + (tab || "przeglad"), example: {} },
  { id: "analytics", pattern: "/analityka", title: "Analityka", parent: "dashboard", topic: "statistics", view: "analityka", lazyPackage: "sales", loader: "analyticsView",
    menu: { description: "Odwiedziny, wizyty, Google i sprzedaż.", order: 5, label: "Analityka" }, key: () => "analityka", example: {} },
  { id: "releases", pattern: "/wydania", title: "Wydania", parent: "dashboard", topic: "settings", view: "wydania", lazyPackage: "narzedzia", loader: "widokWydania", shortcut: "w",
    menu: { description: "Wydanie, cofnięcie i push.", order: 3 }, key: () => "wydania", example: {} },
  { id: "help", pattern: "/pomoc", title: "Pomoc", parent: "dashboard", topic: "settings", view: "pomoc", shortcut: "h", defaultTab: null, tabField: "rozdzial", shellTabs: false,
    tabs: [{ id: "czytanie", label: "Jak czytać tę stronę", segment: "czytanie" }, { id: "kolory", label: "Kolory i znaczki", segment: "kolory" }, { id: "naprawy", label: "Naprawy i ryzyko", segment: "naprawy" },
      { id: "slowniczek", label: "Słowniczek", segment: "slowniczek" }, { id: "klawiatura", label: "Klawiatura", segment: "klawiatura" }],
    menu: { description: "Jak czytać tę stronę.", order: 5 }, key: () => "pomoc", example: {} },
  { id: "profile", pattern: "/profil", title: "Profil", parent: "dashboard", topic: "settings", view: "profil", shortcut: "f", menu: { description: "Hasło, e-mail i logowanie.", order: 1 }, key: () => "profil", example: {} },
  { id: "add-server", pattern: "/dodaj-serwer", title: "Dodaj serwer", parent: "dashboard", topic: "settings", view: "dodaj-serwer",
    menu: { description: "Podłącz kolejny serwer.", order: 4, special: "add-server" }, key: () => "dodaj-serwer", example: {} },
  { id: "projects", pattern: "/projekty", title: "Projekty", parent: "dashboard", topic: "agents", view: "projekty", lazyPackage: "projects", loader: "projectsView",
    shortcut: "j", menu: { description: "Wersje, kandydaci i adresy projektów.", order: 3 }, key: () => "projekty", example: {} },
  { id: "project", pattern: "/projekty/:id", title: (p) => p.id, parent: "projects", topic: "agents", view: "projekt", lazyPackage: "projects", loader: "projectView", leaf: "h1",
    key: (p) => "projekt|" + p.id, example: { id: "danaco-diagnostic" } },
  { id: "repositories", pattern: "/repozytoria", title: "Repozytoria", parent: "dashboard", topic: "agents", view: "repozytoria", lazyPackage: "projects", loader: "repositoriesView",
    menu: { description: "GitHub, klony, PR, CI i rozjazd z originem.", order: 4 }, key: () => "repozytoria", example: {} },
  { id: "repository", pattern: "/repozytoria/:id", title: (p) => p.id, parent: "repositories", topic: "agents", view: "repozytorium", lazyPackage: "projects", loader: "repositoryView", leaf: "h1",
    key: (p) => "repozytorium|" + p.id, example: { id: "danaco-diagnostic" } },
  { id: "sessions", pattern: "/sesje", title: "Sesje", parent: "dashboard", topic: "agents", view: "sessions", lazyPackage: "sessions", loader: "sessionsView", tabField: "karta", defaultTab: "drzewo",
    queryTabs: true, tabs: [{ id: "drzewo", label: "Drzewo" }, { id: "sesje", label: "Sesje" }, { id: "podagenci", label: "Podagenci" }], menu: { description: "Sesje i podagenci obu serwerów.", order: 2, label: "Sesje", covers: ["area:sesje", "area:agenci"] }, example: {} },
  { id: "session", pattern: "/sesje/:id", title: (p) => p.id, parent: "sessions", topic: "agents", view: "session", lazyPackage: "sessions", loader: "sessionView", leaf: "h1", key: (p) => "session|" + p.id, example: { id: "proces:1:1" } },
  { id: "components", pattern: "/wzorce", title: "Klocki widoków", parent: "dashboard", topic: "settings", view: "examples", defaultTab: "zasob", tabField: "karta",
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
    leaf: null, group: null, example: null, shellTabs: true, queryTabs: false, key: null, parentParams: null, parentTab: null, areaId: null, intro: null, menuInto: null }, definition, { segments: patternSegments(definition.pattern) });
}

/* Wprowadzenie widoku ładowanego z pakietu na żądanie: nagłówek strony do czasu, aż pakiet się załaduje (potem nagłówek rysuje sam widok). */
const PLATFORMS_OFFLINE = "Dostępne po połączeniu z usługą diagnostyki.";
const INTRODUCTIONS = {
  releases: { h1: "Wydania", lead: "Staging i produkcja: kontrola, podgląd, wydanie z kontrolą pamięci i cofnięcie jednym przyciskiem." },
  orders: { h1: "Centrum zleceń", lead: "Agenci w tle i zespoły: stan, koszt, wiadomości i sprawy do rozstrzygnięcia." },
  costs: { h1: "Koszty i limity", lead: "Zużycie kont modelu i sesji, limity pracy agentów i alarmy 80 % / 100 %." },
  "model-accounts": { h1: "Konta modelu", lead: "Stan i zużycie kont modelu z pomiaru bramy API, organizacje oraz zakładanie nowych tokenów." },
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
  "backup-restore": { h1: "Przywracanie", lead: "Kopie obu serwerów: oś czasu, przeglądanie, szukanie i przywracanie." },
  printer: { h1: "Drukarka", lead: "Stan, kopie konfiguracji, drukowanie i ustawienia drukarki biurowej.", noConnection: "Drukarka jest dostępna, gdy strona ma połączenie z usługą diagnostyki." },
  "ssh-tunnel": { h1: "Tunel SSH", lead: "Tunel WireGuard, tunele i klucze SSH." },
  terminals: { h1: "Terminale", lead: "Terminale Diagnostic, tmux i screen." },
  platforms: { h1: "Platformy", lead: "Stan platform firmy.", noConnection: PLATFORMS_OFFLINE },
  platform: { h1: "Platforma", lead: "Stan, usługi, bazy i wydania platformy.", noConnection: PLATFORMS_OFFLINE },
  "company-services": { h1: "Usługi firmy", lead: "MCP, API, poczta, worker.", noConnection: PLATFORMS_OFFLINE },
  scanner: { h1: "Skaner", lead: "Skanowanie na drukarce biurowej oraz zeskanowane dokumenty.", noConnection: "Skaner jest dostępny, gdy strona ma połączenie z usługą diagnostyki." },
  sessions: { h1: "Sesje", lead: "Sesje i podagenci obu serwerów.", noConnection: "Sesje są dostępne po połączeniu z usługą diagnostyki." },
  "preview-browser": { h1: "Przeglądarka", lead: "Podgląd produkcji i stagingu projektów bez wychodzenia z Diagnostic.", noConnection: "Przeglądarka jest dostępna, gdy strona ma połączenie z usługą diagnostyki." },
  session: { h1: "Sesja", lead: "Sesja albo podagent.", noConnection: "Sesja jest dostępna po połączeniu z usługą diagnostyki." },
  visits: { h1: "Odwiedziny", lead: "Ilu gości i skąd przychodzą na witryny i usługi firmy.", noConnection: "Statystyki odwiedzin są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  sales: { h1: "Sprzedaż", lead: "Przychód i subskrypcje platform firmy." },
  analytics: { h1: "Analityka", lead: "Odwiedziny i sprzedaż razem." },
  cloud: { h1: "Chmura", lead: "OVH, Cloudflare, Hugging Face i magazyny sieciowe.", noConnection: "Chmura wymaga połączenia z usługą diagnostyki." },
  visit: { h1: "Odwiedziny", lead: "Ilu gości i skąd przychodzą na witryny i usługi firmy.", noConnection: "Statystyki odwiedzin są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
};
/* Poczta (pakiet „poczta”) i Repozytorium konfiguracji (pakiet „konfiguracja”): widoki dostępne tylko z połączeniem, więc poza stroną główną. */
const MAIL_NO_CONNECTION = "Poczta jest dostępna, gdy strona ma połączenie z usługą diagnostyki.";
INTRODUCTIONS["cloud-provider"] = INTRODUCTIONS.cloud;
Object.assign(INTRODUCTIONS, {
  mail: { h1: "Poczta", lead: null, noConnection: MAIL_NO_CONNECTION },
  "mail-account": { h1: "Konto pocztowe", lead: null, noConnection: MAIL_NO_CONNECTION },
  "mail-domain": { h1: "Domena pocztowa", lead: null, noConnection: MAIL_NO_CONNECTION },
  mailbox: { h1: "Skrzynka", lead: null, noConnection: MAIL_NO_CONNECTION },
  terminal: { h1: "Terminal", lead: null, noConnection: "Terminal jest dostępny po zalogowaniu, gdy strona ma połączenie z usługą diagnostyki." },
  "add-server": { h1: "Dodaj serwer", lead: "Podłącz kolejny serwer: program sprawdzi dostęp SSH, zainstaluje diagnostykę i pobierze pierwszy odczyt.", noConnection: "Serwery można dodawać, gdy strona ma połączenie z usługą diagnostyki." },
  profile: { h1: "Profil", lead: null, noConnection: "Profil jest dostępny po zalogowaniu, gdy strona ma połączenie z usługą diagnostyki." },
  components: { h1: "Klocki widoków", lead: "Przykłady użycia wspólnych klocków widoków: jedna karta na klocek.", noConnection: "Przykłady klocków są dostępne, gdy strona ma połączenie z usługą diagnostyki." },
  "config-repository": { h1: "Repozytorium konfiguracji", lead: "Pliki konfiguracji i dokumentacji serwera z historią gita. Zmiany widać na czerwono i zielono, a zapis zatwierdza się w historii z opisem.",
    noConnection: "Repozytorium konfiguracji jest dostępne, gdy strona ma połączenie z usługą diagnostyki." },
});
/* Widoki w pakietach (pakiet i funkcja widoku): Odwiedziny w „narzedzia”, Poczta w „poczta”, Repozytorium konfiguracji w „konfiguracja”. */
const VIEW_PACKAGES = {
  visits: ["narzedzia", "widokOdwiedziny"], visit: ["narzedzia", "widokWizytyOdwiedzin"],
  mail: ["poczta", "widokPoczta"], "mail-account": ["poczta", "widokKontaPoczty"], "mail-domain": ["poczta", "widokDomenyPoczty"], mailbox: ["poczta", "widokSkrzynki"],
  "add-server": ["server-add", "serverAddView"], profile: ["profile", "profileView"],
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

/* ---------- Menu boczne obszarów serwera: nagłówki grup z jednego źródła ----------
   Każdy widok obszaru (Alarmy, Kosz, Usługi…) pokazuje to samo menu z nagłówkami Sprzęt, System, Łączność, Bezpieczeństwo, Utrzymanie. Grupa obszaru: `group` trasy, a bez niego `menuGroup`
   z definicji obszaru (Kosz, Sesje, Agenci, Witryny stoją w grupie innej niż zakładka), a dla zakładki „Utrzymanie” grupa „Utrzymanie”; reszta to „System”. */
export const AREA_MENU_GROUPS = SERVER_GROUPS.concat([{ id: "maintenance", label: "Utrzymanie" }]);

export function areaMenuGroup(areaId) {
  const area = AREAS.find((candidate) => candidate.id === areaId);
  if (!area) return "system";
  if (area.group) return area.group;
  if (area.menuGroup) return area.menuGroup;
  return area.topic === "maintenance" ? "maintenance" : "system";
}

/* Obszar scalony w menu z pozycją innego obszaru (np. Naprawy w Centrum napraw) nie ma własnej pozycji. */
export function areaMergedIntoArea(areaId) {
  const route = routes["area:" + areaId];
  return !!route && typeof route.menuInto === "string" && route.menuInto.startsWith("area:");
}

function areaMenuOrder(areaId) {
  const route = routes["area:" + areaId];
  const order = route && route.menu && Number.isFinite(route.menu.order) ? route.menu.order : 99;
  return order + (route && !route.group && route.topic !== "maintenance" ? 100 : 0);
}

/* Spis obszarów w grupach menu: grupy w kolejności `AREA_MENU_GROUPS`, w grupie obszary według `menu.order`; obszary scalone pomijane; puste grupy pomijane. `ids` — obszary w kolejności rejestru. */
export function areaMenuGroups(ids) {
  return AREA_MENU_GROUPS.map((group) => ({
    id: group.id, label: group.label,
    areas: ids.filter((id) => !areaMergedIntoArea(id) && areaMenuGroup(id) === group.id).sort((a, b) => areaMenuOrder(a) - areaMenuOrder(b)),
  })).filter((group) => group.areas.length);
}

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

/* Nazwa zakładki nawigacji (`TOPICS.label`) według identyfikatora zakładki; pusty tekst, gdy zakładki nie ma. */
function topicLabel(topicId) {
  const topic = TOPICS.find((candidate) => candidate.id === topicId);
  return topic ? topic.label : "";
}

/* Jedno źródło nadtytułów (kicker) wszystkich widoków: nazwa zakładki nawigacji dla stanu trasy (`app.trasa`) albo identyfikatora trasy (np. „dashboard”, „server”, „area:alarmy”);
   pusty tekst, gdy trasa nie ma zakładki. */
export function topicLabelOfState(state) {
  return topicLabel(routeOfState(state).topic);
}

export function topicLabelOfRoute(routeId) {
  const route = routes[routeId];
  return route ? topicLabel(route.topic) : "";
}

/* Adres główny zakładki: jej pierwsza pozycja (pozycje serwera dostają podany serwer; bez serwera — pierwsza pozycja bez serwera albo Pulpit). */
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
