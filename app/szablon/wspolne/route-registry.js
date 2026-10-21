/* ---------- Rejestr tras jako dane (czysta logika bez DOM i bez importów; testy w node) ----------
   Jedno źródło prawdy o stronach programu: adres (`pattern`), tytuł, rodzic (okruszki i „Wstecz”), temat menu, karty, widok, skrót `g`, pakiet na żądanie.
   Z rejestru powstają: rozbiór adresu (`matchSegments`), menu główne i panel stron, okruszki, rodzic dla „Wstecz”, głębokość, tytuł dokumentu,
   paleta Ctrl+K, okno skrótów, lista tras testu dostępności i zrzutów ekranu. Adresy istniejące są niezmienne; nowy stan widoku idzie tylko po „?”.
   Wzorzec: segmenty literalne, `:nazwa` (jeden segment), `:nazwa?` (opcjonalny, ostatni). Karty (`tabs`) dopisują własny segment po wzorcu. */

export const TOPICS = [
  { id: "pulpit", label: "Pulpit", description: "Stan wszystkich serwerów.", shortcut: "1" },
  { id: "serwery", label: "Serwery", description: "Stan, usługi, utrzymanie, pliki i bezpieczeństwo wybranego serwera.", shortcut: "2" },
  { id: "witryny", label: "Witryny i ruch", short: "Witryny", description: "Strony firmy, odwiedziny i Caddy.", shortcut: "3" },
  { id: "poczta", label: "Poczta", description: "Domeny, konta i skrzynki.", shortcut: "4" },
  { id: "devices", label: "Urządzenia", description: "Drukarka biurowa: stan, kopie, drukowanie i ustawienia.", shortcut: "5" },
  { id: "agents", label: "Agenci i Config", description: "Zlecenia, koszty, konta modelu, Danaco Config i dostępy.", shortcut: "6" },
  { id: "program", label: "Program", description: "Wydania, pomoc, profil i dodawanie serwerów.", shortcut: "7" },
];

/* Grupy tematu „Serwery”: „Pliki” i „Bezpieczeństwo” są jego grupami, nie osobnymi tematami. */
export const SERVER_GROUPS = [
  { id: "stan", label: "Stan" },
  { id: "uslugi", label: "Usługi" },
  { id: "utrzymanie", label: "Utrzymanie" },
  { id: "pliki", label: "Pliki" },
  { id: "bezpieczenstwo", label: "Bezpieczeństwo" },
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
  { id: "danaco-too", title: "Danaco Too", group: "uslugi", order: 8, description: "Rdzeń Danaco Too: stan, wydania i dziennik.", lazyPackage: "obszary" },
  { id: "trend", title: "Ostatnia godzina", group: "stan", order: 6, description: "Procesor i pamięć co minutę." },
  { id: "centrum-napraw", title: "Centrum napraw", group: "utrzymanie", order: 3, description: "Problemy z gotową naprawą: pojedynczo albo hurtem." },
  { id: "naprawy", title: "Naprawy", group: "utrzymanie", order: 2, description: "Bezpieczne naprawy i ich historia." },
];

/* Skróty „g” + litera (stare zostają bez zmian); tematy mają cyfry 1–7. */
const AREA_SHORTCUTS = { "centrum-napraw": "n", polaczenia: "c", automatyzacje: "a", uwierzytelnienia: "u", sesje: "s", naprawy: "r" };

/* Szczegóły elementu obszaru: widok, parametr identyfikatora (adres #/serwer/<serwer>/<obszar>/<id>). */
const DETAIL_VIEWS = { procesy: "proces", uslugi: "usluga", zadania: "zadanie", kontenery: "kontener", maszyny: "maszyna", sesje: "sesja", alarmy: "alarm" };

const ID_MIEJSCA = /^[a-z0-9]+(?:-[a-z0-9]+)*\/[a-z0-9]+(?:-[a-z0-9]+)*$/;
const ZNAKI_STERUJACE = /[\u0000-\u001f\u007f]/;
const MAKS_DLUGOSC_SCIEZKI_PLIKU = 4096;

function sciezkaBezwzgledna(s) {
  return typeof s === "string" && s.startsWith("/");
}

/* Ścieżka pliku w repozytorium konfiguracji jest względna, bez „.” i „..”, bez pustych członów i znaków sterujących. */
function sciezkaRepozytorium(s) {
  if (typeof s !== "string" || !s || s.length > MAKS_DLUGOSC_SCIEZKI_PLIKU || s.startsWith("/") || ZNAKI_STERUJACE.test(s)) return false;
  return s.split("/").every((czlon) => czlon !== "" && czlon !== "." && czlon !== "..");
}

function katalogNadrzedny(sciezka) {
  const i = String(sciezka || "").lastIndexOf("/");
  return i <= 0 ? "/" : sciezka.slice(0, i);
}

/* Definicje tras. Pola: id, pattern, title (tekst albo funkcja parametrów), parent (id), topic, group (grupa „Serwery”), tabs, view (nazwa widoku w `app.trasa.widok`),
   lazyPackage + loader (widok w pakiecie na żądanie), shortcut (litera po „g”), menu ({ description, order, label, scope: "server" }), fields (parametr → pole trasy),
   fixed (stałe pola trasy), key (klucz rysowania), check (walidacja parametrów), leaf ("h1": ostatni okruszek bierze tytuł widoku), example (parametry próbne). */
const DEFINITIONS = [
  { id: "dashboard", pattern: "/", title: "Pulpit", parent: null, topic: "pulpit", view: "pulpit", shortcut: "p", example: {} },
  { id: "server", pattern: "/serwer/:server", title: (p) => p.server, parent: "dashboard", topic: "serwery", view: "serwer", fields: { server: "serwer" },
    key: (p) => "serwer|" + p.server, example: { server: "$server" } },
];

for (const a of AREAS) {
  DEFINITIONS.push({
    id: "area:" + a.id, pattern: "/serwer/:server/" + a.id, title: a.title, parent: "server", topic: a.topic || "serwery", group: a.group, view: "obszar", fields: { server: "serwer" },
    fixed: { obszar: a.id, podwidok: null }, tabs: a.tabs ? a.tabs.map((k) => Object.assign({}, k)) : null, defaultTab: a.tabs ? "grupy" : null, tabField: "podwidok",
    menu: { description: a.description, order: a.order, label: a.menuLabel || null, scope: "server" }, shortcut: AREA_SHORTCUTS[a.id] || null, lazyPackage: a.lazyPackage || null,
    areaId: a.id,
    key: (p, tab) => "obszar|" + p.server + "|" + a.id + (a.tabs ? "|" + (tab || "grupy") : ""), example: { server: "$server" },
  });
}

DEFINITIONS.push(
  { id: "group", pattern: "/serwer/:server/pamiec/grupy/:id", title: (p) => p.id, parent: "area:pamiec", parentTab: "grupy", topic: "serwery", group: "stan", view: "grupa", fields: { server: "serwer" },
    fixed: { obszar: "pamiec" }, leaf: "h1", key: (p) => "grupa|" + p.server + "|" + p.id, example: { server: "$server", id: "systemd:ssh.service" } },
);

for (const [obszar, widok] of Object.entries(DETAIL_VIEWS)) {
  DEFINITIONS.push({
    id: "detail:" + widok, pattern: "/serwer/:server/" + obszar + "/:id", title: (p) => p.id, parent: "area:" + obszar, topic: "serwery", group: AREAS.find((a) => a.id === obszar).group, view: widok,
    fields: { server: "serwer" }, fixed: { obszar }, leaf: "h1", key: (p) => widok + "|" + p.server + "|" + p.id, example: { server: "$server", id: "$" + widok },
  });
}

DEFINITIONS.push(
  { id: "files", pattern: "/serwer/:server/pliki/:path?", title: "Pliki", parent: "server", topic: "serwery", group: "pliki", view: "pliki", fields: { server: "serwer", path: "sciezka" },
    check: { path: sciezkaBezwzgledna }, defaults: { path: "/" }, shortcut: "l", menu: { description: "Przeglądanie i edycja plików.", order: 1, label: "Eksplorator", scope: "server" },
    key: (p) => "pliki|" + p.server, example: { server: "$server", path: "/srv/dane" } },
  { id: "editor", pattern: "/serwer/:server/edycja/:path", title: (p) => p.path, parent: "files", parentParams: (p) => ({ server: p.server, path: katalogNadrzedny(p.path) }), topic: "serwery", group: "pliki",
    view: "edycja", fields: { server: "serwer", path: "sciezka" }, check: { path: sciezkaBezwzgledna }, leaf: "h1", key: (p) => "edycja|" + p.server + "|" + p.path,
    example: { server: "$server", path: "/etc/hosts" } },
  { id: "terminal", pattern: "/serwer/:server/terminal", title: "Terminal", parent: "server", topic: "serwery", group: "utrzymanie", view: "terminal", fields: { server: "serwer" }, shortcut: "t",
    menu: { description: "Powłoka konta właściciela z samouczkiem poleceń.", order: 6, scope: "server", special: "terminal" }, key: (p) => "terminal|" + p.server, example: { server: "$server" } },
  { id: "sites", pattern: "/strony", title: "Strony", parent: "dashboard", topic: "witryny", view: "strony", shortcut: "y", menu: { description: "Czy strony firmy działają.", order: 1 }, key: () => "strony", example: {} },
  { id: "site", pattern: "/strony/:id", title: (p) => p.id, parent: "sites", topic: "witryny", view: "cel-strony", leaf: "h1", key: (p) => "cel-strony|" + p.id, example: { id: "danaco-group-pl" } },
  { id: "visits", pattern: "/odwiedziny", title: "Odwiedziny", parent: "dashboard", topic: "witryny", view: "odwiedziny", shortcut: "i", defaultTab: "przeglad", tabField: "podwidok",
    tabs: [{ id: "przeglad", label: "Przegląd", segment: "", explicit: false, menu: { label: "Odwiedziny", description: "Ilu gości i skąd przychodzą.", order: 2 } },
      { id: "wizyty", label: "Wizyty", segment: "wizyty", menu: { label: "Wizyty", description: "Pojedyncze wizyty i eksport.", order: 3 } },
      { id: "google", label: "Google", segment: "google", menu: { label: "Google", description: "Wyniki wyszukiwania Google.", order: 4 } }],
    key: (p, tab) => "odwiedziny|" + (tab || "przeglad"), example: {} },
  { id: "visit", pattern: "/odwiedziny/wizyty/:id", title: "Wizyta", parent: "visits", parentTab: "wizyty", topic: "witryny", view: "odwiedziny-wizyta", leaf: "h1", key: (p) => "odwiedziny-wizyta|" + p.id,
    example: { id: "danaco-server:1" } },
  { id: "mail", pattern: "/poczta", title: "Poczta", parent: "dashboard", topic: "poczta", view: "poczta", shortcut: "o", menu: { description: "Domeny, konta i skrzynki.", order: 1 }, key: () => "poczta", example: {} },
  { id: "mail-account", pattern: "/poczta/konto/:id", title: (p) => p.id, parent: "mail", topic: "poczta", view: "poczta-konto", leaf: "h1", key: (p) => "poczta-konto|" + p.id, example: { id: "$mail-account" } },
  { id: "mail-domain", pattern: "/poczta/domena/:id", title: (p) => p.id, parent: "mail", topic: "poczta", view: "poczta-domena", leaf: "h1", key: (p) => "poczta-domena|" + p.id, example: { id: "$mail-domain" } },
  { id: "mailbox", pattern: "/poczta/skrzynka/:account/:folder?/:message?", title: (p) => p.account, parent: "mail", topic: "poczta", view: "poczta-skrzynka", fields: { account: "konto", folder: "folder", message: "wiadomosc" },
    leaf: "h1", key: (p) => "poczta-skrzynka|" + [p.account, p.folder, p.message].filter((x) => x !== null && x !== undefined).join("|"), example: { account: "$mail-account" } },
  { id: "printer", pattern: "/drukarka", title: "Drukarka", parent: "dashboard", topic: "devices", view: "printer", lazyPackage: "printer", loader: "printerView", shortcut: "b", defaultTab: "stan", tabField: "karta",
    tabs: [{ id: "stan", label: "Stan", segment: "stan" }, { id: "kopie", label: "Kopie", segment: "kopie" }, { id: "drukowanie", label: "Drukowanie", segment: "drukowanie" },
      { id: "konfiguracja", label: "Konfiguracja", segment: "konfiguracja" }, { id: "haslo", label: "Hasło", segment: "haslo" }],
    menu: { description: "Stan, kopie i drukowanie.", order: 1 }, key: (p, tab) => "printer|" + (tab || "stan"), example: {} },
  { id: "orders", pattern: "/zlecenia", title: "Zlecenia", parent: "dashboard", topic: "agents", view: "zlecenia", lazyPackage: "narzedzia", loader: "widokZlecen", shortcut: "z",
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
    check: { id: (v) => ID_MIEJSCA.test(v) }, leaf: "h1", key: (p) => "danaco-config-miejsce|" + p.id, example: { id: "danaco-official/danaco-official" } },
  { id: "config-place-edit", pattern: "/danaco-config/miejsce/:id/edycja", title: "Zmiana konfiguracji", parent: "config-place", topic: "agents", view: "danaco-config-edycja", lazyPackage: "config", loader: "widokEdycjiConfig",
    check: { id: (v) => ID_MIEJSCA.test(v) }, key: (p) => "danaco-config-edycja|" + p.id, example: { id: "danaco-official/danaco-official" } },
  { id: "access", pattern: "/dostepy", title: "Dostępy", parent: "dashboard", topic: "agents", view: "dostepy", lazyPackage: "narzedzia", loader: "widokDostepow", shortcut: "e",
    menu: { description: "Terminal, asystent i konta automatów.", order: 5 }, key: () => "dostepy", example: {} },
  { id: "config-repository", pattern: "/serwer/:server/konfiguracja/:file?", title: "Repozytorium konfiguracji", parent: "config", topic: "agents", view: "konfiguracja", fields: { server: "serwer", file: "sciezka" },
    check: { file: sciezkaRepozytorium }, defaults: { file: null }, shortcut: "x", menu: { description: "Pliki, historia i zmiany w danaco-config.", order: 6, scope: "server" },
    key: (p) => "konfiguracja|" + p.server + (p.file ? "|" + p.file : ""), example: { server: "$server" } },
  { id: "releases", pattern: "/wydania", title: "Wydania", parent: "dashboard", topic: "program", view: "wydania", lazyPackage: "narzedzia", loader: "widokWydania", shortcut: "w",
    menu: { description: "Wydanie, cofnięcie i push.", order: 1 }, key: () => "wydania", example: {} },
  { id: "help", pattern: "/pomoc", title: "Pomoc", parent: "dashboard", topic: "program", view: "pomoc", shortcut: "h", defaultTab: null, tabField: "rozdzial", shellTabs: false,
    tabs: [{ id: "czytanie", label: "Jak czytać tę stronę", segment: "czytanie" }, { id: "kolory", label: "Kolory i znaczki", segment: "kolory" }, { id: "naprawy", label: "Naprawy i ryzyko", segment: "naprawy" },
      { id: "slowniczek", label: "Słowniczek", segment: "slowniczek" }, { id: "klawiatura", label: "Klawiatura", segment: "klawiatura" }],
    menu: { description: "Jak czytać tę stronę.", order: 2 }, key: () => "pomoc", example: {} },
  { id: "profile", pattern: "/profil", title: "Profil", parent: "dashboard", topic: "program", view: "profil", shortcut: "f", menu: { description: "Hasło, e-mail i logowanie.", order: 3 }, key: () => "profil", example: {} },
  { id: "add-server", pattern: "/dodaj-serwer", title: "Dodaj serwer", parent: "dashboard", topic: "program", view: "dodaj-serwer", shortcut: "j",
    menu: { description: "Podłącz kolejny serwer.", order: 4, special: "add-server" }, key: () => "dodaj-serwer", example: {} },
  { id: "not-found", pattern: null, title: "Nie ma takiej strony", parent: "dashboard", topic: null, view: "brak", example: null },
);

function segmentyWzorca(pattern) {
  return pattern === null ? [] : pattern.split("/").filter((x) => x !== "").map((x) => (x.startsWith(":") ? { param: x.replace(/^:|\?$/g, ""), optional: x.endsWith("?") } : { lit: x }));
}

export const routes = {};
for (const d of DEFINITIONS) {
  routes[d.id] = Object.assign({ shortcut: null, menu: null, tabs: null, defaultTab: null, tabField: null, fields: {}, fixed: {}, check: {}, defaults: {}, lazyPackage: null, loader: null,
    leaf: null, group: null, example: null, shellTabs: true, key: null, parentParams: null, parentTab: null, areaId: null }, d, { segments: segmentyWzorca(d.pattern) });
}

/* Głębokość strony = długość łańcucha rodziców (Pulpit 0); steruje kierunkiem animacji przejścia. */
for (const r of Object.values(routes)) {
  let glebokosc = 0;
  for (let p = r.parent; p; p = routes[p].parent) glebokosc += 1;
  r.depth = glebokosc;
}

export const ROUTE_LIST = Object.values(routes);

/* ---------- Rozbiór adresu ---------- */
function dopasujSegmenty(r, czesci, tabSegment) {
  const wzorzec = r.segments;
  const params = {};
  const ileWymaganych = wzorzec.filter((s) => !s.optional).length;
  if (czesci.length < ileWymaganych || czesci.length > wzorzec.length) return null;
  for (let i = 0; i < wzorzec.length; i += 1) {
    const s = wzorzec[i];
    const c = czesci[i];
    if (s.lit !== undefined) {
      if (c !== s.lit) return null;
    } else if (c === undefined) {
      params[s.param] = r.defaults[s.param] === undefined ? null : r.defaults[s.param];
    } else {
      if (c === "" || ZNAKI_STERUJACE.test(c)) return null;
      if (r.check[s.param] && !r.check[s.param](c)) return null;
      params[s.param] = c;
    }
  }
  return params;
}

function dopasujKarte(r, reszta) {
  if (!r.tabs) return reszta.length === 0 ? { tab: r.defaultTab } : null;
  if (reszta.length === 0) return { tab: r.defaultTab };
  if (reszta.length > 1) return null;
  const k = r.tabs.find((x) => x.segment === reszta[0] && x.explicit !== false && x.segment !== "");
  return k ? { tab: k.id } : null;
}

/* Najpierw trasy o dłuższym wzorcu (konkretniejsze), potem krótsze; karta dopisuje segment po wzorcu. */
const POSORTOWANE = ROUTE_LIST.filter((r) => r.pattern !== null).sort((a, b) => b.segments.length - a.segments.length);

export function matchSegments(czesci) {
  for (const r of POSORTOWANE) {
    const maks = r.segments.length;
    // Trasa z kartą: segment karty leży po wzorcu (do jednego segmentu).
    const wariantyDlugosci = r.tabs ? [maks, maks + 1] : [maks, maks - 1, maks - 2].filter((n) => n >= 0 && n >= r.segments.filter((s) => !s.optional).length);
    for (const n of wariantyDlugosci) {
      if (n > czesci.length) continue;
      const wlasne = czesci.slice(0, n);
      const params = dopasujSegmenty(r, wlasne.slice(0, Math.min(n, maks)), null);
      if (!params) continue;
      const reszta = czesci.slice(Math.min(n, maks));
      const karta = dopasujKarte(r, n > maks ? czesci.slice(maks, n) : []);
      if (!karta || (n === maks && czesci.length !== maks && !r.tabs) || (n !== czesci.length && !(r.tabs && n === czesci.length))) {
        if (n !== czesci.length) continue;
      }
      if (n !== czesci.length) continue;
      void reszta;
      if (!karta) continue;
      return { route: r, params, tab: karta.tab };
    }
  }
  return null;
}

/* Trasa w dotychczasowym kształcie (`app.trasa`): pola widoku wynikają z `fields`, `fixed` i karty. */
export function trasaZDopasowania(m) {
  const r = m.route;
  const t = { widok: r.view };
  for (const [param, pole] of Object.entries(r.fields)) t[pole] = m.params[param];
  for (const [param, wartosc] of Object.entries(m.params)) if (!(param in r.fields) && param !== "server") t[param] = wartosc;
  Object.assign(t, r.fixed);
  if (r.tabField) t[r.tabField] = m.tab;
  if (r.id === "help") t.rozdzial = m.tab;
  t.klucz = r.key ? r.key(m.params, m.tab) : r.view;
  t.trasa = r.id;
  return t;
}

/* ---------- Adresy ---------- */
export function segmentAdresu(t) {
  return encodeURIComponent(String(t));
}

/* Adres „#/…” trasy z rejestru: parametry kodowane jak dotąd (jeden segment na parametr), karta tylko gdy nie jest domyślna. */
export function routeAddress(idTrasy, params, tab) {
  const r = routes[idTrasy];
  if (!r || r.pattern === null) return "#/";
  const p = params || {};
  const czesci = [];
  for (const s of r.segments) {
    if (s.lit !== undefined) { czesci.push(s.lit); continue; }
    const w = p[s.param] === undefined ? r.defaults[s.param] : p[s.param];
    if (w === null || w === undefined || (s.optional && w === r.defaults[s.param] && s.param === "path")) continue;
    czesci.push(segmentAdresu(w));
  }
  if (tab !== null && tab !== undefined && tab !== r.defaultTab && r.tabs) {
    const k = r.tabs.find((x) => x.id === tab);
    if (k && k.segment) czesci.push(k.segment);
  }
  return "#/" + czesci.join("/");
}

/* Trasa z rejestru dla trasy w kształcie `app.trasa`. */
export function routeOfTrasa(t) {
  if (!t) return routes["not-found"];
  if (t.trasa && routes[t.trasa]) return routes[t.trasa];
  if (t.widok === "pulpit") return routes.dashboard;
  if (t.widok === "obszar") return routes["area:" + t.obszar] || routes["not-found"];
  return ROUTE_LIST.find((r) => r.view === t.widok) || routes["not-found"];
}

export function paramsOfTrasa(r, t) {
  const p = {};
  for (const s of r.segments) {
    if (s.param === undefined) continue;
    const pole = r.fields[s.param] || s.param;
    p[s.param] = t[pole] === undefined ? null : t[pole];
  }
  return p;
}

export function tabOfTrasa(r, t) {
  return r.tabField ? (t[r.tabField] || null) : null;
}

function tytulTrasy(r, params) {
  return typeof r.title === "function" ? String(r.title(params)) : r.title;
}

/* Rodzic z rejestru: adres, do którego prowadzi „Wstecz” bez historii i okruszek poprzedni. */
export function parentRoute(t) {
  const r = routeOfTrasa(t);
  if (!r.parent) return null;
  const rodzic = routes[r.parent];
  const params = paramsOfTrasa(r, t);
  const doRodzica = r.parentParams ? r.parentParams(params) : params;
  return { route: rodzic, params: doRodzica, tab: r.parentTab, adres: routeAddress(rodzic.id, doRodzica, r.parentTab), tytul: tytulTrasy(rodzic, doRodzica) };
}

export function parentAddress(t) {
  const rodzic = parentRoute(t);
  return rodzic ? rodzic.adres : "#/";
}

export function topicOfTrasa(t) {
  const r = routeOfTrasa(t);
  return r.topic;
}

/* Adres główny tematu: pierwsza pozycja menu tematu bez parametru serwera (Serwery: strona wybranego serwera, ustawia wywołujący). */
export function topicHome(idTematu, serwer) {
  if (idTematu === "pulpit") return "#/";
  if (idTematu === "serwery") return serwer ? routeAddress("server", { server: serwer }) : "#/";
  const pierwsza = menuRoutes(idTematu).find((x) => x.route.menu.scope !== "server");
  return pierwsza ? pierwsza.adres : "#/";
}

/* Okruszki z rejestru: Pulpit, temat (gdy inny niż Pulpit), łańcuch rodziców; ostatni okruszek to bieżąca strona (`etykietaLiscia` z widoku dla tras z `leaf`).
   Karta nie jest poziomem okruszków: wpisuje się w tytuł („Drukarka · Kopie”). */
export function breadcrumbs(t, etykietaLiscia, serwer) {
  const r = routeOfTrasa(t);
  const params = paramsOfTrasa(r, t);
  const lancuch = [];
  let bierzacy = r;
  let bieznaceParams = params;
  let bieznacaKarta = tabOfTrasa(r, t);
  const wpisy = [{ route: r, params, tab: bieznacaKarta }];
  while (bierzacy.parent) {
    const doRodzica = bierzacy.parentParams ? bierzacy.parentParams(bieznaceParams) : bieznaceParams;
    const rodzic = routes[bierzacy.parent];
    wpisy.unshift({ route: rodzic, params: doRodzica, tab: bierzacy.parentTab });
    bierzacy = rodzic;
    bieznaceParams = doRodzica;
  }
  void lancuch;
  void bieznacaKarta;
  const wynik = [];
  const temat = r.topic ? TOPICS.find((x) => x.id === r.topic) : null;
  wpisy.forEach((w, i) => {
    const ostatni = i === wpisy.length - 1;
    const tekst = ostatni && etykietaLiscia && r.leaf === "h1" ? etykietaLiscia : tytulTrasy(w.route, w.params);
    if (i === 1 && temat && temat.id !== "pulpit") wynik.push({ tekst: temat.label, adres: topicHome(temat.id, serwer || w.params.server), temat: temat.id });
    wynik.push({ tekst, adres: ostatni ? null : routeAddress(w.route.id, w.params, w.tab) });
  });
  if (wpisy.length === 1 && temat && temat.id !== "pulpit") wynik.unshift({ tekst: "Pulpit", adres: "#/" });
  return wynik;
}

/* ---------- Menu ---------- */
/* Pozycje menu tematu (w kolejności `menu.order`); karty z `menu` (Odwiedziny) dają osobne pozycje. */
export function menuRoutes(idTematu, grupa) {
  const wynik = [];
  for (const r of ROUTE_LIST) {
    if (r.topic !== idTematu || !r.menu) continue;
    if (grupa !== undefined && r.group !== grupa) continue;
    const kartyMenu = r.tabs ? r.tabs.filter((k) => k.menu) : [];
    if (kartyMenu.length) {
      for (const k of kartyMenu) wynik.push({ route: r, tab: k.id, label: k.menu.label, description: k.menu.description, order: k.menu.order, adres: routeAddress(r.id, {}, k.id), group: r.group });
    } else {
      wynik.push({ route: r, tab: null, label: r.menu.label || (typeof r.title === "string" ? r.title : r.id), description: r.menu.description, order: r.menu.order, adres: routeAddress(r.id, {}, null), group: r.group });
    }
  }
  return wynik.sort((a, b) => a.order - b.order);
}

/* ---------- Skróty „g” + litera i okno skrótów ---------- */
export function gotoShortcuts() {
  const wynik = [];
  for (const t of TOPICS) wynik.push({ key: t.shortcut, label: t.label, kind: "topic", id: t.id });
  for (const r of ROUTE_LIST) {
    if (!r.shortcut) continue;
    const opis = r.menu && r.menu.scope === "server" ? typeof r.title === "string" ? r.title : (r.areaId ? r.title : r.id) : (typeof r.title === "string" ? r.title : r.id);
    wynik.push({ key: r.shortcut, label: opis, kind: "route", id: r.id, scope: r.pattern && r.pattern.includes(":server") ? "server" : "global" });
  }
  return wynik;
}

/* ---------- Próbne adresy wszystkich tras (test dostępności, zrzuty ekranu) ---------- */
const PROBKI = { "$proces": "7002-8002", "$usluga": "danaco-zapis-kontrola.service", "$zadanie": "danaco-aio-kopia.timer", "$kontener": "nexus-minio-1", "$maszyna": "linux-1", "$sesja": "7101-8101",
  "$alarm": "usluga:danaco-zapis-kontrola.service:ostrzezenie" };

export function exampleAddresses(opcje) {
  const o = Object.assign({ server: "danaco-nexus", mailAccount: "j@danaco-group.pl", mailDomain: "danaco-group.pl" }, opcje || {});
  const wynik = [];
  for (const r of ROUTE_LIST) {
    if (!r.example) continue;
    const params = {};
    for (const [k, v] of Object.entries(r.example)) {
      let w = v;
      if (w === "$server") w = o.server;
      else if (w === "$mail-account") w = o.mailAccount;
      else if (w === "$mail-domain") w = o.mailDomain;
      else if (typeof w === "string" && w.startsWith("$")) w = PROBKI[w] || w;
      params[k] = w;
    }
    if (r.tabs && r.shellTabs !== false || r.tabs) {
      for (const k of r.tabs) wynik.push({ route: r.id, tab: k.id, adres: routeAddress(r.id, params, k.id) });
      if (r.defaultTab === null) wynik.push({ route: r.id, tab: null, adres: routeAddress(r.id, params, null) });
    } else {
      wynik.push({ route: r.id, tab: null, adres: routeAddress(r.id, params, null) });
    }
  }
  return wynik;
}
