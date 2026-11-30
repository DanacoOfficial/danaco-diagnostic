// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy rejestru tras bez DOM: spójność danych (temat, rodzic, wzorce, skróty), rozbiór adresów jak dotąd, okruszki, rodzic, menu i adresy próbne.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as r from "../../template/common/route-registry.js";
import { PLANNED_PAGES, menuColumnHeights } from "./planned-pages.mjs";

const SERWER = "danaco-nexus";

function rozbierz(adres) {
  const [sciezka] = adres.replace(/^#/, "").split("?");
  const cz = sciezka.replace(/^\//, "").split("/").filter((x, i, t) => x !== "" || i < t.length - 1).map(decodeURIComponent);
  while (cz.length && cz[cz.length - 1] === "") cz.pop();
  const m = r.matchSegments(cz);
  return m ? r.routeStateFromMatch(m) : null;
}

test("każda trasa (poza „nie ma takiej strony”) ma dokładnie jeden temat, istniejącego rodzica i adres próbny", () => {
  const tematy = new Set(r.TOPICS.map((t) => t.id));
  for (const t of r.ROUTE_LIST) {
    if (t.id === "not-found") continue;
    assert.ok(tematy.has(t.topic), "temat trasy " + t.id);
    assert.ok(t.parent === null ? t.id === "dashboard" : !!r.routes[t.parent], "rodzic trasy " + t.id);
    assert.ok(t.example, "adres próbny trasy " + t.id);
    assert.equal(typeof t.view, "string", "widok trasy " + t.id);
  }
});

test("wzorce adresów są unikalne, a skróty „g” jednoznaczne", () => {
  const wzorce = r.ROUTE_LIST.filter((t) => t.pattern !== null).map((t) => t.pattern);
  assert.equal(new Set(wzorce).size, wzorce.length);
  const klawisze = r.gotoShortcuts().map((s) => s.key);
  assert.equal(new Set(klawisze).size, klawisze.length, klawisze.join());
  for (const k of klawisze) assert.match(k, /^[a-z0-9]$/);
  assert.ok(!klawisze.includes("g"));
  // Schemat: „g” + cyfra 1…9, 0 to dziesięć zakładek; „g” + litera tylko dla najczęstszych stron (najwyżej 20), reszta przez paletę Ctrl+K i okno „?”.
  const wg = Object.fromEntries(r.gotoShortcuts().map((s) => [s.key, s.id]));
  assert.deepEqual(r.TOPICS.map((t) => t.shortcut), ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]);
  for (const t of r.TOPICS) assert.ok(klawisze.includes(t.shortcut) && /^[0-9]$/.test(t.shortcut), "temat " + t.id);
  const litery = r.ROUTE_LIST.filter((t) => t.shortcut);
  assert.ok(litery.length <= 20, "liter: " + litery.length);
  for (const t of litery) assert.match(t.shortcut, /^[a-z]$/, t.id);
  assert.deepEqual([wg.p, wg.a, wg.u, wg.r, wg.d, wg.l, wg.t, wg.n, wg.z, wg.o, wg.b, wg.w, wg.h, wg.f],
    ["dashboard", "area:alarmy", "area:uslugi", "area:procesy", "area:dyski", "files", "terminal", "area:centrum-napraw", "orders", "mail", "printer", "releases", "help", "profile"]);
  // Litery zarezerwowane dla stron z listy do zbudowania (Historia czynności, Projekty, Git, Przeglądarka) nie są użyte przez żadną działającą stronę.
  for (const p of PLANNED_PAGES) if (p.shortcut) assert.ok(!klawisze.includes(p.shortcut), "litera zarezerwowana dla " + p.label);
  const wszystkieLitery = [...litery.map((t) => t.shortcut), ...PLANNED_PAGES.filter((p) => p.shortcut).map((p) => p.shortcut)];
  assert.equal(new Set(wszystkieLitery).size, wszystkieLitery.length);
  assert.ok(wszystkieLitery.length <= 20, "liter razem ze stronami do zbudowania: " + wszystkieLitery.length);
});

test("głębokość z łańcucha rodziców zgadza się z dotychczasową tablicą", () => {
  const stara = { pulpit: 0, wydania: 1, koszty: 1, "konta-modelu": 2, dostepy: 1, zlecenia: 1, serwer: 1, strony: 1, pomoc: 1, profil: 1, "dodaj-serwer": 1, odwiedziny: 1, poczta: 1, printer: 1, przywracanie: 1, przegladarka: 1, sprzedaz: 1, analityka: 1, chmura: 1, "chmura-dostawca": 2,
    "danaco-config": 1, brak: 1, obszar: 2, "cel-strony": 2, pliki: 2, konfiguracja: 2, "danaco-config-miejsce": 2, "danaco-config-edycja": 3, "odwiedziny-wizyta": 2, terminal: 2, logowania: 2,
    "poczta-konto": 2, "poczta-domena": 2, "poczta-skrzynka": 2, edycja: 3, projekty: 1, projekt: 2, repozytoria: 1, repozytorium: 2, "activity-log": 1, "ssh-tunnel": 2, terminals: 1,
    platforms: 1, platform: 2, "company-services": 1, scanner: 2, git: 1, "git-repo": 2, sessions: 1, session: 2, "shared-files": 1, examples: 1 };
  for (const t of r.ROUTE_LIST) {
    const oczekiwana = stara[t.view] === undefined ? 3 : stara[t.view];
    assert.equal(t.depth, oczekiwana, t.id);
  }
});

test("adresy próbne wszystkich tras rozbierają się na trasę o tym samym widoku i wracają do tego samego adresu", () => {
  const adresy = r.exampleAddresses({ server: SERWER });
  const trasy = new Set();
  for (const a of adresy) {
    const t = rozbierz(a.address);
    assert.ok(t, a.address);
    assert.equal(r.routeOfState(t).id, a.route, a.address);
    trasy.add(a.route);
    const params = r.paramsOfState(r.routes[a.route], t);
    assert.equal(r.routeAddress(a.route, params, r.tabOfState(r.routes[a.route], t)), a.address);
  }
  for (const t of r.ROUTE_LIST) if (t.example) assert.ok(trasy.has(t.id), "trasa bez adresu próbnego: " + t.id);
});

test("rozbiór adresu daje dotychczasowy kształt trasy i klucza", () => {
  assert.deepEqual(rozbierz("#/"), { widok: "pulpit", klucz: "pulpit" });
  assert.deepEqual(rozbierz("#/serwer/n"), { widok: "serwer", serwer: "n", klucz: "serwer|n" });
  assert.deepEqual(rozbierz("#/serwer/n/uslugi"), { widok: "obszar", serwer: "n", obszar: "uslugi", podwidok: null, klucz: "obszar|n|uslugi" });
  assert.deepEqual(rozbierz("#/serwer/n/pamiec"), { widok: "obszar", serwer: "n", obszar: "pamiec", podwidok: "grupy", klucz: "obszar|n|pamiec|grupy" });
  assert.deepEqual(rozbierz("#/serwer/n/pamiec/swap"), { widok: "obszar", serwer: "n", obszar: "pamiec", podwidok: "swap", klucz: "obszar|n|pamiec|swap" });
  assert.deepEqual(rozbierz("#/serwer/n/pamiec/grupy/a%3Ab"), { widok: "grupa", serwer: "n", obszar: "pamiec", id: "a:b", klucz: "grupa|n|a:b" });
  assert.deepEqual(rozbierz("#/serwer/n/uslugi/x.service"), { widok: "usluga", serwer: "n", obszar: "uslugi", id: "x.service", klucz: "usluga|n|x.service" });
  assert.deepEqual(rozbierz("#/serwer/n/pliki"), { widok: "pliki", serwer: "n", sciezka: "/", klucz: "pliki|n" });
  assert.deepEqual(rozbierz("#/serwer/n/pliki/%2Fsrv%2Fx"), { widok: "pliki", serwer: "n", sciezka: "/srv/x", klucz: "pliki|n" });
  assert.equal(rozbierz("#/serwer/n/pliki/srv"), null);
  assert.deepEqual(rozbierz("#/serwer/n/edycja/%2Fetc%2Fhosts"), { widok: "edycja", serwer: "n", sciezka: "/etc/hosts", klucz: "edycja|n|/etc/hosts" });
  assert.deepEqual(rozbierz("#/serwer/n/konfiguracja"), { widok: "konfiguracja", serwer: "n", sciezka: null, klucz: "konfiguracja|n" });
  assert.deepEqual(rozbierz("#/serwer/n/terminal"), { widok: "terminal", serwer: "n", klucz: "terminal|n" });
  assert.deepEqual(rozbierz("#/koszty"), { widok: "koszty", karta: "konta", klucz: "koszty|konta" });
  assert.deepEqual(rozbierz("#/koszty/limity"), { widok: "koszty", karta: "limity", klucz: "koszty|limity" });
  assert.deepEqual(rozbierz("#/drukarka/kopie"), { widok: "printer", karta: "kopie", klucz: "printer|kopie" });
  assert.deepEqual(rozbierz("#/pomoc/kolory"), { widok: "pomoc", rozdzial: "kolory", klucz: "pomoc" });
  assert.deepEqual(rozbierz("#/pomoc"), { widok: "pomoc", rozdzial: null, klucz: "pomoc" });
  assert.deepEqual(rozbierz("#/poczta/skrzynka/a%40b/INBOX"), { widok: "poczta-skrzynka", konto: "a@b", folder: "INBOX", wiadomosc: null, klucz: "poczta-skrzynka|a@b|INBOX" });
  assert.deepEqual(rozbierz("#/odwiedziny/wizyty/s:3"), { widok: "odwiedziny-wizyta", id: "s:3", klucz: "odwiedziny-wizyta|s:3" });
  assert.deepEqual(rozbierz("#/danaco-config/miejsce/a%2Fb/edycja"), { widok: "danaco-config-edycja", id: "a/b", klucz: "danaco-config-edycja|a/b" });
  for (const zly of ["#/nie/ma", "#/serwer/n/nie-ma", "#/serwer/n/uslugi/a/b", "#/koszty/nie-ma", "#/drukarka/x", "#/pomoc/x", "#/danaco-config/x", "#/odwiedziny/x", "#/poczta/konto", "#/serwer/n/pamiec/x"]) {
    assert.equal(rozbierz(zly), null, zly);
  }
});

test("okruszki: Pulpit, temat, łańcuch rodziców; karta nie jest poziomem; liść z tytułu widoku", () => {
  const t = (adres) => rozbierz(adres);
  assert.deepEqual(r.breadcrumbs(t("#/")).map((o) => o.label), ["Pulpit"]);
  assert.deepEqual(r.breadcrumbs(t("#/serwer/n/uslugi"), null, "n").map((o) => o.label), ["Pulpit", "Serwery", "n", "Usługi"]);
  assert.deepEqual(r.breadcrumbs(t("#/serwer/n/uslugi/x.service"), "x.service").map((o) => o.label), ["Pulpit", "Serwery", "n", "Usługi", "x.service"]);
  assert.deepEqual(r.breadcrumbs(t("#/drukarka/kopie")).map((o) => o.label), ["Pulpit", "Biuro", "Drukarka"]);
  assert.deepEqual(r.breadcrumbs(t("#/poczta")).map((o) => o.label), ["Pulpit", "Biuro", "Poczta"]);
  assert.deepEqual(r.breadcrumbs(t("#/dostepy")).map((o) => o.label), ["Pulpit", "Konfiguracja", "Dostępy"]);
  assert.deepEqual(r.breadcrumbs(t("#/konta-modelu")).map((o) => o.label), ["Pulpit", "Agenci", "Koszty i limity", "Konta modelu"]);
  assert.deepEqual(r.breadcrumbs(t("#/danaco-config/raport")).map((o) => o.label), ["Pulpit", "Konfiguracja", "Danaco Config"]);
  assert.deepEqual(r.breadcrumbs(t("#/odwiedziny/wizyty/s:3")).map((o) => o.label), ["Pulpit", "Statystyka", "Odwiedziny", "Wizyta"]);
  assert.deepEqual(r.breadcrumbs(t("#/serwer/n/alarmy"), null, "n").map((o) => o.label), ["Pulpit", "Utrzymanie", "n", "Alarmy"]);
  assert.deepEqual(r.breadcrumbs(t("#/serwer/n/kosz"), null, "n").map((o) => o.label), ["Pulpit", "Pliki", "n", "Kosz"]);
  assert.equal(r.breadcrumbs(t("#/serwer/n/alarmy"), null, "n")[1].address, "#/serwer/n/alarmy");
  const okr = r.breadcrumbs(t("#/serwer/n/uslugi"), null, "n");
  assert.equal(okr[okr.length - 1].address, null);
  assert.equal(okr[2].address, "#/serwer/n");
});

test("rodzic dla „Wstecz”: z rejestru, nie zawsze Pulpit", () => {
  assert.equal(r.parentAddress(rozbierz("#/")), "#/");
  assert.equal(r.parentAddress(rozbierz("#/serwer/n")), "#/");
  assert.equal(r.parentAddress(rozbierz("#/serwer/n/uslugi")), "#/serwer/n");
  assert.equal(r.parentAddress(rozbierz("#/serwer/n/uslugi/x.service")), "#/serwer/n/uslugi");
  assert.equal(r.parentAddress(rozbierz("#/serwer/n/pamiec/grupy/a%3Ab")), "#/serwer/n/pamiec");
  assert.equal(r.parentAddress(rozbierz("#/serwer/n/edycja/%2Fsrv%2Fx%2Fplik")), "#/serwer/n/pliki/%2Fsrv%2Fx");
  assert.equal(r.parentAddress(rozbierz("#/serwer/n/terminal")), "#/serwer/n");
  assert.equal(r.parentAddress(rozbierz("#/konta-modelu")), "#/koszty");
  assert.equal(r.parentAddress(rozbierz("#/strony/x")), "#/strony");
  assert.equal(r.parentAddress(rozbierz("#/odwiedziny/wizyty/s:3")), "#/odwiedziny/wizyty");
  assert.equal(r.parentAddress(rozbierz("#/danaco-config/miejsce/a%2Fb")), "#/danaco-config");
  assert.equal(r.parentAddress(rozbierz("#/dostepy")), "#/");
});

test("menu: 10 zakładek jednowyrazowych, grupy Serwerów, każda trasa w temacie, brak pustych zakładek", () => {
  assert.deepEqual(r.TOPICS.map((t) => t.id), ["pulpit", "serwery", "maintenance", "files", "witryny", "statistics", "office", "agents", "configuration", "settings"]);
  assert.deepEqual(r.TOPICS.map((t) => t.label), ["Pulpit", "Serwery", "Utrzymanie", "Pliki", "Witryny", "Statystyka", "Biuro", "Agenci", "Konfiguracja", "Ustawienia"]);
  for (const t of r.TOPICS) assert.ok(/^\S+$/u.test(t.label), "etykieta zakładki jest jednym słowem: " + t.label);
  assert.deepEqual(r.SERVER_GROUPS.map((g) => g.id), ["hardware", "system", "connectivity", "security"]);
  assert.deepEqual(r.SERVER_GROUPS.map((g) => g.label), ["Sprzęt", "System", "Łączność", "Bezpieczeństwo"]);
  const tematy = new Set(r.TOPICS.map((t) => t.id));
  const grupy = new Set(r.SERVER_GROUPS.map((g) => g.id));
  for (const t of r.ROUTE_LIST) {
    if (t.id === "not-found") continue;
    assert.ok(tematy.has(t.topic), "temat trasy " + t.id);
    // Grupa Serwerów tylko w zakładce Serwery; trasa z grupą nie wisi poza nią.
    if (t.group !== null) { assert.equal(t.topic, "serwery", "grupa poza zakładką Serwery: " + t.id); assert.ok(grupy.has(t.group), "grupa trasy " + t.id); }
    if (t.topic === "serwery" && t.menu) assert.ok(t.group !== null, "pozycja menu Serwerów bez grupy: " + t.id);
  }
  for (const t of r.TOPICS) assert.ok(r.menuRoutes(t.id).length > 0, "pusta zakładka " + t.id);
  for (const g of r.SERVER_GROUPS) assert.ok(r.menuRoutes("serwery", g.id).length > 0, "pusta grupa " + g.id);
});

test("menu: strony z menu mają temat zakładki, a scalone strony mają jedną pozycję i zachowują adres", () => {
  const wMenu = new Set();
  for (const t of r.TOPICS) for (const p of r.menuRoutes(t.id)) {
    assert.equal(p.route.topic, t.id);
    wMenu.add(p.route.id);
  }
  // Każdy obszar ma pozycję w menu albo jest scalony z inną (menuInto): Naprawy ← Centrum napraw, Sesje (strona #/sesje) ← obszary Sesje Claude i Agenci i konta modelu.
  const scalone = r.ROUTE_LIST.filter((t) => t.menuInto);
  assert.deepEqual(scalone.map((t) => t.id + ">" + t.menuInto), ["area:sesje>sessions", "area:agenci>sessions", "area:naprawy>area:centrum-napraw"]);
  for (const o of r.AREA_IDS) {
    const trasa = r.routes["area:" + o];
    assert.ok(wMenu.has(trasa.id) || (trasa.menuInto && wMenu.has(trasa.menuInto)), "obszar poza menu: " + o);
    if (trasa.menuInto) assert.ok(r.routes[trasa.menuInto].menu.covers.includes(trasa.id), "pozycja nie podświetla scalonej strony: " + o);
  }
  assert.equal(r.menuRoutes("maintenance").find((p) => p.route.id === "area:centrum-napraw").label, "Naprawy");
  assert.equal(r.menuRoutes("agents").find((p) => p.route.id === "sessions").label, "Sesje");
  assert.ok(!r.menuRoutes("agents").some((p) => p.route.id === "area:sesje"));
  assert.ok(!r.menuRoutes("maintenance").some((p) => p.route.id === "area:naprawy"));
  assert.ok(!r.menuRoutes("agents").some((p) => p.route.id === "area:agenci"));
  for (const id of ["dashboard", "sites", "mail", "printer", "orders", "costs", "model-accounts", "config", "access", "config-repository", "releases", "help", "profile", "add-server", "files", "terminal", "visits"]) {
    assert.ok(wMenu.has(id), "poza menu: " + id);
  }
  // Przypisanie istniejących stron do zakładek i grup według listy stron w specyfikacji nawigacji.
  const gdzie = (id) => r.routes[id].topic + "/" + (r.routes[id].group || "");
  for (const o of ["procesor", "pamiec", "dyski", "trend"]) assert.equal(gdzie("area:" + o), "serwery/hardware", o);
  for (const o of ["uslugi", "procesy", "zadania", "kontenery", "maszyny", "automatyzacje", "aktualizacje", "danaco-too"]) assert.equal(gdzie("area:" + o), "serwery/system", o);
  assert.equal(gdzie("area:polaczenia"), "serwery/connectivity");
  assert.equal(gdzie("area:siec"), "serwery/connectivity"); // przeniesiona ze Sprzętu, żeby kolumny menu różniły się najwyżej o 2 pozycje
  assert.equal(gdzie("terminal"), "serwery/connectivity");
  for (const o of ["dostep", "konta", "zapora", "uwierzytelnienia"]) assert.equal(gdzie("area:" + o), "serwery/security", o);
  for (const o of ["alarmy", "centrum-napraw", "naprawy", "dzienniki", "kopie"]) assert.equal(gdzie("area:" + o), "maintenance/", o);
  assert.equal(gdzie("area:kosz"), "files/");
  assert.equal(gdzie("files"), "files/");
  assert.equal(gdzie("area:witryny"), "witryny/");
  assert.equal(gdzie("sites"), "witryny/");
  assert.equal(gdzie("visits"), "statistics/");
  assert.equal(gdzie("mail"), "office/");
  assert.equal(gdzie("printer"), "office/");
  for (const id of ["orders", "costs", "model-accounts", "area:sesje", "area:agenci"]) assert.equal(gdzie(id), "agents/", id);
  for (const id of ["config", "access", "config-repository"]) assert.equal(gdzie(id), "configuration/", id);
  for (const id of ["profile", "releases", "add-server", "help"]) assert.equal(gdzie(id), "settings/", id);
  // Kolejność w grupach Serwerów.
  const kolejnosc = (g) => r.menuRoutes("serwery", g).map((p) => p.label).join("|");
  assert.equal(kolejnosc("hardware"), "Procesor|Pamięć|Dyski|Ostatnia godzina");
  assert.equal(kolejnosc("system"), "Usługi|Procesy|Zadania|Kontenery|Maszyny wirtualne|Automatyzacje|Aktualizacje|Danaco Too");
  assert.equal(kolejnosc("connectivity"), "Połączenia|Sieć|Tunel SSH|Terminal|Przeglądarka|Terminale");
  assert.equal(kolejnosc("security"), "Dostęp|Konta|Zapora|Uwierzytelnienia|Historia logowań");
  assert.equal(r.menuRoutes("maintenance").map((p) => p.label).join("|"), "Alarmy|Naprawy|Historia czynności|Dzienniki|Kopie zapasowe|Przywracanie");
  assert.equal(r.menuRoutes("statistics").map((p) => p.label).join("|"), "Odwiedziny|Wizyty|Google|Sprzedaż|Analityka");
  // Jedna pozycja „Sesje”: strona #/sesje; obszar serwera (#/serwer/<serwer>/sesje) nie ma własnej pozycji, a ta pozycja go podświetla.
  assert.equal(r.menuRoutes("agents").map((p) => p.label).join("|"), "Zlecenia|Sesje|Projekty|Repozytoria|Git|Koszty|Konta modelu");
});

test("opisy pozycji menu mają najwyżej 50 znaków i kończą się kropką; metafor i zakazanych określeń nie ma", () => {
  const opisy = [];
  for (const t of r.TOPICS) {
    if (t.description) opisy.push(["zakładka " + t.id, t.description]);
    for (const p of r.menuRoutes(t.id)) opisy.push([p.route.id + (p.tab ? ":" + p.tab : ""), p.description]);
  }
  for (const p of PLANNED_PAGES) opisy.push(["planowana " + p.label, p.description]);
  for (const [nazwa, opis] of opisy) {
    assert.ok(typeof opis === "string" && opis.length > 0, "brak opisu: " + nazwa);
    assert.ok([...opis].length <= 50, "opis dłuższy niż 50 znaków (" + [...opis].length + "): " + nazwa + " — " + opis);
    assert.ok(opis.endsWith("."), "opis bez kropki: " + nazwa);
    assert.ok(!/na żywo|silnik|strażnik|przedsion/i.test(opis), "zakazane określenie: " + nazwa);
  }
});

test("układ pełnej mapy menu: każda zakładka w jednej kolumnie, 5 kolumn, różnica wysokości najwyżej 2 pozycje", () => {
  const wszystkie = r.MENU_LAYOUT.flat();
  assert.deepEqual([...wszystkie].sort(), r.TOPICS.map((t) => t.id).sort());
  assert.equal(new Set(wszystkie).size, wszystkie.length);
  // Serwery zajmują dwie kolumny i stoją same; pozostałe kolumny po jednej (razem 5).
  const serwery = r.MENU_LAYOUT.find((k) => k.includes("serwery"));
  assert.deepEqual(serwery, ["serwery"]);
  assert.equal(r.MENU_LAYOUT.length - 1 + 2, 5);
  assert.deepEqual(r.SERVER_GROUP_COLUMNS.flat().sort(), r.SERVER_GROUPS.map((g) => g.id).sort());
  const wysokosci = menuColumnHeights(r, false);
  assert.equal(wysokosci.length, 5);
  // Najwyżej 2 pozycje: grupy Serwerów (Sprzęt 4, System 8, Łączność 6, Bezpieczeństwo 5) stoją w kolumnach 12 i 11; pozostałe zakładki dają 13, 13 i 12.
  assert.ok(Math.max(...wysokosci) - Math.min(...wysokosci) <= 2, "wysokości kolumn (działające strony): " + wysokosci.join(","));
  // Po dobudowaniu stron z listy układ trzeba przeliczyć; tu tylko granica, żeby nie rozjechał się niezauważenie.
  const docelowe = menuColumnHeights(r, true);
  assert.ok(Math.max(...docelowe) - Math.min(...docelowe) <= 5, "wysokości kolumn (z planowanymi stronami): " + docelowe.join(","));
});

test("strony do zbudowania nie są w menu (bez stron pozornych) i mają zakładkę oraz grupę", () => {
  const wMenu = new Set(r.TOPICS.flatMap((t) => r.menuRoutes(t.id).map((p) => t.id + "/" + p.label)));
  const nazwy = PLANNED_PAGES.map((p) => p.topic + "/" + p.label);
  assert.equal(nazwy.length, 0); // wszystkie strony z listy nawigacji są zbudowane i mają trasy w rejestrze
  assert.equal(new Set(nazwy).size, nazwy.length);
  const tematy = new Set(r.TOPICS.map((t) => t.id));
  for (const p of PLANNED_PAGES) {
    assert.ok(tematy.has(p.topic), p.label);
    assert.ok(p.topic === "serwery" ? r.SERVER_GROUPS.some((g) => g.id === p.group) : p.group === null, "grupa planowanej strony " + p.label);
    assert.ok(!wMenu.has(p.topic + "/" + p.label), "planowana strona jest już w menu: " + p.label);
  }
});

test("adresy istniejących stron są niezmienne względem wydania fac5fe72", () => {
  const oczekiwane = ["dashboard=/", "server=/serwer/:server", "area:alarmy=/serwer/:server/alarmy", "area:procesor=/serwer/:server/procesor", "area:pamiec=/serwer/:server/pamiec", "area:dyski=/serwer/:server/dyski",
    "area:uslugi=/serwer/:server/uslugi", "area:zadania=/serwer/:server/zadania", "area:automatyzacje=/serwer/:server/automatyzacje", "area:kontenery=/serwer/:server/kontenery", "area:procesy=/serwer/:server/procesy",
    "area:maszyny=/serwer/:server/maszyny", "area:siec=/serwer/:server/siec", "area:polaczenia=/serwer/:server/polaczenia", "area:sesje=/serwer/:server/sesje", "area:agenci=/serwer/:server/agenci", "area:kosz=/serwer/:server/kosz",
    "area:kopie=/serwer/:server/kopie", "area:aktualizacje=/serwer/:server/aktualizacje", "area:dostep=/serwer/:server/dostep", "area:uwierzytelnienia=/serwer/:server/uwierzytelnienia", "area:konta=/serwer/:server/konta",
    "area:zapora=/serwer/:server/zapora", "area:dzienniki=/serwer/:server/dzienniki", "area:witryny=/serwer/:server/witryny", "area:danaco-too=/serwer/:server/danaco-too", "area:trend=/serwer/:server/trend",
    "area:centrum-napraw=/serwer/:server/centrum-napraw", "area:naprawy=/serwer/:server/naprawy", "group=/serwer/:server/pamiec/grupy/:id", "detail:proces=/serwer/:server/procesy/:id", "detail:usluga=/serwer/:server/uslugi/:id",
    "detail:zadanie=/serwer/:server/zadania/:id", "detail:kontener=/serwer/:server/kontenery/:id", "detail:maszyna=/serwer/:server/maszyny/:id", "detail:sesja=/serwer/:server/sesje/:id", "detail:alarm=/serwer/:server/alarmy/:id",
    "files=/serwer/:server/pliki/:path?", "editor=/serwer/:server/edycja/:path", "shared-files=/pliki-wspolne", "terminal=/serwer/:server/terminal", "ssh-tunnel=/serwer/:server/tunel", "terminals=/terminale",
    "login-history=/serwer/:server/logowania", "preview-browser=/przegladarka", "sites=/strony", "site=/strony/:id", "visits=/odwiedziny", "visit=/odwiedziny/wizyty/:id", "platforms=/platformy", "platform=/platformy/:id",
    "company-services=/uslugi-firmy", "mail=/poczta",
    "mail-account=/poczta/konto/:id", "mail-domain=/poczta/domena/:id", "mailbox=/poczta/skrzynka/:account/:folder?/:message?", "printer=/drukarka", "scanner=/skaner", "cloud=/chmura", "cloud-provider=/chmura/:provider", "backup-restore=/przywracanie", "orders=/zlecenia", "costs=/koszty", "model-accounts=/konta-modelu",
    "config=/danaco-config", "config-place=/danaco-config/miejsce/:id", "config-place-edit=/danaco-config/miejsce/:id/edycja", "access=/dostepy", "config-repository=/serwer/:server/konfiguracja/:file?", "activity-log=/historia-czynnosci", "git=/git", "git-repo=/git/:repo", "sales=/sprzedaz", "analytics=/analityka", "releases=/wydania",
    "help=/pomoc", "profile=/profil", "add-server=/dodaj-serwer", "projects=/projekty", "project=/projekty/:id", "repositories=/repozytoria", "repository=/repozytoria/:id", "sessions=/sesje", "session=/sesje/:id",
    "components=/wzorce"];
  assert.deepEqual(r.ROUTE_LIST.filter((t) => t.pattern !== null).map((t) => t.id + "=" + t.pattern), oczekiwane);
});

test("temat bieżącej strony: zakładka podświetlana w pasku zgadza się z menu", () => {
  const temat = (adres) => r.topicOfState(rozbierz(adres));
  assert.equal(temat("#/dostepy"), "configuration");
  assert.equal(temat("#/danaco-config/raport"), "configuration");
  assert.equal(temat("#/serwer/n/konfiguracja"), "configuration");
  assert.equal(temat("#/konta-modelu"), "agents");
  assert.equal(temat("#/zlecenia"), "agents");
  assert.equal(temat("#/serwer/n/sesje"), "agents");
  assert.equal(temat("#/serwer/n/sesje/7101-8101"), "agents");
  assert.equal(temat("#/wydania"), "settings");
  assert.equal(temat("#/pomoc"), "settings");
  assert.equal(temat("#/drukarka"), "office");
  assert.equal(temat("#/poczta/skrzynka/a%40b"), "office");
  assert.equal(temat("#/odwiedziny/google"), "statistics");
  assert.equal(temat("#/strony"), "witryny");
  assert.equal(temat("#/serwer/n/kosz"), "files");
  assert.equal(temat("#/serwer/n/pliki"), "files");
  assert.equal(temat("#/serwer/n/edycja/%2Fetc%2Fhosts"), "files");
  assert.equal(temat("#/serwer/n/alarmy"), "maintenance");
  assert.equal(temat("#/serwer/n/naprawy"), "maintenance");
  assert.equal(temat("#/serwer/n/kopie"), "maintenance");
  assert.equal(temat("#/serwer/n/witryny"), "witryny");
  assert.equal(temat("#/serwer/n/uslugi"), "serwery");
  assert.equal(temat("#/serwer/n/terminal"), "serwery");
  assert.equal(temat("#/"), "pulpit");
});

test("adres główny zakładki: pierwsza pozycja, a pozycje serwera dostają wybrany serwer", () => {
  assert.equal(r.topicHome("pulpit"), "#/");
  assert.equal(r.topicHome("serwery", "n"), "#/serwer/n");
  assert.equal(r.topicHome("maintenance", "n"), "#/serwer/n/alarmy");
  assert.equal(r.topicHome("maintenance"), "#/historia-czynnosci"); // bez serwera pierwsza pozycja bez parametru serwera (Historia czynności)
  assert.equal(r.topicHome("files", "n"), "#/serwer/n/pliki");
  assert.equal(r.topicHome("witryny", "n"), "#/strony");
  assert.equal(r.topicHome("statistics"), "#/odwiedziny");
  assert.equal(r.topicHome("office"), "#/poczta");
  assert.equal(r.topicHome("agents"), "#/zlecenia");
  assert.equal(r.topicHome("configuration"), "#/danaco-config");
  assert.equal(r.topicHome("settings"), "#/profil");
});

test("budowa adresów: karta domyślna pomijana, parametry kodowane jak dotąd", () => {
  assert.equal(r.routeAddress("server", { server: "a b" }), "#/serwer/a%20b");
  assert.equal(r.routeAddress("area:pamiec", { server: "n" }, "grupy"), "#/serwer/n/pamiec");
  assert.equal(r.routeAddress("area:pamiec", { server: "n" }, "swap"), "#/serwer/n/pamiec/swap");
  assert.equal(r.routeAddress("area:uslugi", { server: "n" }), "#/serwer/n/uslugi");
  assert.equal(r.routeAddress("printer", {}, "stan"), "#/drukarka");
  assert.equal(r.routeAddress("printer", {}, "haslo"), "#/drukarka/haslo");
  assert.equal(r.routeAddress("visits", {}, "przeglad"), "#/odwiedziny");
  assert.equal(r.routeAddress("files", { server: "n", path: "/" }), "#/serwer/n/pliki");
  assert.equal(r.routeAddress("files", { server: "n", path: "/srv/a b" }), "#/serwer/n/pliki/%2Fsrv%2Fa%20b");
  assert.equal(r.routeAddress("config-place-edit", { id: "a/b" }), "#/danaco-config/miejsce/a%2Fb/edycja");
});

test("test dostępności tras bierze listę tras z rejestru (każda trasa i karta ma adres próbny)", async () => {
  const { readFile } = await import("node:fs/promises");
  const zrodlo = await readFile(new URL("../browser/route-accessibility.cjs", import.meta.url), "utf8");
  assert.match(zrodlo, /route-registry\.js/);
  assert.match(zrodlo, /exampleAddresses/);
  const adresy = r.exampleAddresses({ server: SERWER });
  for (const trasa of r.ROUTE_LIST) {
    if (!trasa.example) continue;
    assert.ok(adresy.some((a) => a.route === trasa.id), "brak adresu próbnego trasy " + trasa.id);
    for (const karta of trasa.tabs || []) if (!trasa.queryTabs) assert.ok(adresy.some((a) => a.route === trasa.id && a.tab === karta.id), trasa.id + ":" + karta.id);
  }
});

test("menu obszarów serwera: pięć grup z nagłówkami z jednego źródła, także Alarmy i Kosz (Utrzymanie)", async () => {
  const reg = await import("../../template/common/route-registry.js");
  const groups = reg.areaMenuGroups(reg.AREA_IDS);
  assert.deepEqual(groups.map((g) => g.label), ["Sprzęt", "System", "Łączność", "Bezpieczeństwo", "Utrzymanie"]);
  const byId = Object.fromEntries(groups.map((g) => [g.id, g.areas]));
  assert.deepEqual(byId.maintenance, ["alarmy", "centrum-napraw", "dzienniki", "kopie", "kosz"]);
  assert.ok(byId.system.includes("sesje") && byId.system.includes("agenci"));
  assert.ok(byId.connectivity.includes("witryny"));
  // Obszar scalony (Naprawy w Centrum napraw) nie ma własnej pozycji, a każdy inny obszar jest w dokładnie jednej grupie.
  const all = groups.flatMap((g) => g.areas);
  assert.ok(!all.includes("naprawy"));
  assert.equal(new Set(all).size, all.length);
  assert.equal(all.length, reg.AREA_IDS.length - 1);
  assert.deepEqual(["alarmy", "kosz", "uslugi", "dostep", "procesor", "witryny", "sesje", "nie-ma"].map(reg.areaMenuGroup), ["maintenance", "maintenance", "system", "security", "hardware", "connectivity", "system", "system"]);
  assert.deepEqual(reg.AREA_MENU_GROUPS.map((g) => g.id), ["hardware", "system", "connectivity", "security", "maintenance"]);
});

test("menu obszarów z rejestru daje to samo co spis w komponencie obszary (jedno źródło)", async () => {
  const reg = await import("../../template/common/route-registry.js");
  const model = await import("../../template/components/areas/areas-model.js");
  const fromModel = model.grupySpisuObszarow(reg.AREA_IDS).map((g) => ({ id: g.id, label: g.label, areas: g.obszary }));
  assert.deepEqual(reg.areaMenuGroups(reg.AREA_IDS), fromModel);
});

test("nadtytuł z rejestru: nazwa zakładki nawigacji dla stanu trasy i dla identyfikatora trasy, pusty tekst bez zakładki", async () => {
  const reg = await import("../../template/common/route-registry.js");
  assert.equal(reg.topicLabelOfRoute("dashboard"), "Pulpit");
  assert.equal(reg.topicLabelOfRoute("server"), "Serwery");
  assert.equal(reg.topicLabelOfRoute("area:alarmy"), "Utrzymanie");
  assert.equal(reg.topicLabelOfRoute("area:kosz"), "Pliki");
  assert.equal(reg.topicLabelOfRoute("area:witryny"), "Witryny");
  assert.equal(reg.topicLabelOfRoute("nie-ma-takiej"), "");
  assert.equal(reg.topicLabelOfState({ widok: "pulpit" }), "Pulpit");
  assert.equal(reg.topicLabelOfState({ widok: "serwer", serwer: "danaco-nexus" }), "Serwery");
  assert.equal(reg.topicLabelOfState({ widok: "obszar", serwer: "danaco-nexus", obszar: "alarmy" }), "Utrzymanie");
  assert.equal(reg.topicLabelOfState({ widok: "obszar", serwer: "danaco-nexus", obszar: "uslugi" }), "Serwery");
  assert.equal(reg.topicLabelOfState({ widok: "obszar", obszar: "nie-ma" }), "");
  assert.equal(reg.topicLabelOfState(null), "");
  // Każda trasa z zakładką dostaje etykietę dokładnie z TOPICS.
  for (const route of reg.ROUTE_LIST) {
    const topic = reg.TOPICS.find((t) => t.id === route.topic);
    assert.equal(reg.topicLabelOfRoute(route.id), topic ? topic.label : "", route.id);
  }
});
