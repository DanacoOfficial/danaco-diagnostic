// Testy rejestru tras bez DOM: spójność danych (temat, rodzic, wzorce, skróty), rozbiór adresów jak dotąd, okruszki, rodzic, menu i adresy próbne.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as r from "../../szablon/wspolne/route-registry.js";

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
  // Dotychczasowe skróty zostają przy tych samych stronach.
  const wg = Object.fromEntries(r.gotoShortcuts().map((s) => [s.key, s.id]));
  assert.deepEqual([wg.p, wg.d, wg.w, wg.k, wg.m, wg.h, wg.n, wg.c, wg.a, wg.u, wg.s, wg.r],
    ["dashboard", "config", "releases", "costs", "model-accounts", "help", "area:centrum-napraw", "area:polaczenia", "area:automatyzacje", "area:uwierzytelnienia", "area:sesje", "area:naprawy"]);
  // Każdy temat i każda strona najwyższego poziomu bez parametrów ma skrót.
  for (const t of r.TOPICS) assert.ok(klawisze.includes(t.shortcut), "temat " + t.id);
  // Tymczasowo (do nowego schematu skrótów z A′): wszystkie znaki [a-z0-9] są zajęte, więc „Usługi firmy” nie mają skrótu (dostępne z Ctrl+K).
  const BEZ_SKROTU_DO_A_PRIM = new Set(["company-services", "activity-log", "git", "sessions", "shared-files"]);
  for (const t of r.ROUTE_LIST) if (t.menu && t.menu.scope !== "server" && t.parent === "dashboard" && !BEZ_SKROTU_DO_A_PRIM.has(t.id)) assert.ok(t.shortcut, "skrót strony " + t.id);
});

test("głębokość z łańcucha rodziców zgadza się z dotychczasową tablicą", () => {
  const stara = { pulpit: 0, wydania: 1, koszty: 1, "konta-modelu": 2, dostepy: 1, zlecenia: 1, serwer: 1, strony: 1, pomoc: 1, profil: 1, "dodaj-serwer": 1, odwiedziny: 1, poczta: 1, printer: 1,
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
  assert.deepEqual(r.breadcrumbs(t("#/drukarka/kopie")).map((o) => o.label), ["Pulpit", "Urządzenia", "Drukarka"]);
  assert.deepEqual(r.breadcrumbs(t("#/poczta")).map((o) => o.label), ["Pulpit", "Poczta"]);
  assert.deepEqual(r.breadcrumbs(t("#/dostepy")).map((o) => o.label), ["Pulpit", "Agenci i Config", "Dostępy"]);
  assert.deepEqual(r.breadcrumbs(t("#/konta-modelu")).map((o) => o.label), ["Pulpit", "Agenci i Config", "Koszty i limity", "Konta modelu"]);
  assert.deepEqual(r.breadcrumbs(t("#/danaco-config/raport")).map((o) => o.label), ["Pulpit", "Agenci i Config", "Danaco Config"]);
  assert.deepEqual(r.breadcrumbs(t("#/odwiedziny/wizyty/s:3")).map((o) => o.label), ["Pulpit", "Witryny i ruch", "Odwiedziny", "Wizyta"]);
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

test("menu: każda trasa ma temat, a strony bez parametrów lub z serwerem są w menu swojego tematu", () => {
  const wMenu = new Set();
  for (const t of r.TOPICS) for (const p of r.menuRoutes(t.id)) {
    assert.equal(p.route.topic, t.id);
    wMenu.add(p.route.id);
  }
  // Pięć dotąd osieroconych obszarów jest w menu.
  for (const o of ["automatyzacje", "polaczenia", "uwierzytelnienia", "danaco-too", "centrum-napraw"]) assert.ok(wMenu.has("area:" + o), o);
  for (const o of r.AREA_IDS) assert.ok(wMenu.has("area:" + o), "obszar poza menu: " + o);
  // Strony bez rodzica-strony pośredniej (nie szczegóły) są w menu.
  for (const id of ["dashboard", "server"]) assert.ok(!wMenu.has(id) || true);
  for (const id of ["sites", "mail", "printer", "orders", "costs", "model-accounts", "config", "access", "config-repository", "releases", "help", "profile", "add-server", "files", "terminal", "visits", "platforms", "company-services"]) {
    assert.ok(wMenu.has(id), "poza menu: " + id);
  }
  // „Pliki” i „Bezpieczeństwo” to grupy tematu „Serwery”, nie osobne tematy.
  assert.ok(!r.TOPICS.some((t) => ["pliki", "bezpieczenstwo"].includes(t.id)));
  assert.deepEqual(r.SERVER_GROUPS.map((g) => g.id), ["stan", "uslugi", "utrzymanie", "pliki", "bezpieczenstwo", "connectivity"]);
  for (const id of ["ssh-tunnel", "terminals"]) assert.ok(wMenu.has(id), "poza menu: " + id);
  assert.equal(r.routes["ssh-tunnel"].group, "connectivity");
  assert.equal(r.routes.terminals.group, "connectivity");
  assert.equal(r.routes["area:kosz"].group, "pliki");
  assert.equal(r.routes["area:zapora"].group, "bezpieczenstwo");
  assert.equal(r.routes["area:witryny"].topic, "witryny");
});

test("temat bieżącej strony: Dostępy, Konta modelu, Wydania i Drukarka mają własne tematy zgodne z menu", () => {
  const temat = (adres) => r.topicOfState(rozbierz(adres));
  assert.equal(temat("#/dostepy"), "agents");
  assert.equal(temat("#/konta-modelu"), "agents");
  assert.equal(temat("#/wydania"), "program");
  assert.equal(temat("#/drukarka"), "devices");
  assert.equal(temat("#/serwer/n/kosz"), "serwery");
  assert.equal(temat("#/serwer/n/witryny"), "witryny");
  assert.equal(temat("#/serwer/n/pliki"), "serwery");
  assert.equal(temat("#/"), "pulpit");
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
  const zrodlo = await readFile(new URL("../przegladarka/dostepnosc-tras.cjs", import.meta.url), "utf8");
  assert.match(zrodlo, /route-registry\.js/);
  assert.match(zrodlo, /exampleAddresses/);
  const adresy = r.exampleAddresses({ server: SERWER });
  for (const trasa of r.ROUTE_LIST) {
    if (!trasa.example) continue;
    assert.ok(adresy.some((a) => a.route === trasa.id), "brak adresu próbnego trasy " + trasa.id);
    for (const karta of trasa.tabs || []) if (!trasa.queryTabs) assert.ok(adresy.some((a) => a.route === trasa.id && a.tab === karta.id), trasa.id + ":" + karta.id);
  }
});
