// Testy logiki widoków Platformy bez DOM: filtry w adresie, sortowanie, adresy powiązanych widoków, ocena składników, trasy w rejestrze.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../szablon/komponenty/platforms/platforms-model.js";
import * as r from "../../szablon/wspolne/route-registry.js";

function platforma(id, stan, extra) {
  return Object.assign({
    id, nazwa: id.toUpperCase(), opis: "Opis " + id, stan, serwery: ["danaco-server"], powody: [], alarmy: { krytyczny: 0, ostrzezenie: 0, informacja: 0 }, certyfikat: null, wersja: null,
    strony: { razem: 2, ok: 2, uwaga: 0, blad: 0, nieznany: 0, testowe: 0 }, uslugi: { razem: 3, dziala: 3, problem: 0, zatrzymane: 0 }, kontenery: { razem: 0, dziala: 0, problem: 0, zatrzymane: 0 },
    bazy: { razem: 0, ok: 0, problem: 0, rozmiar_b: null, rozmiar_niepelny: false }, projekt: id, odwiedziny_host: null,
  }, extra || {});
}

const LISTA = [
  platforma("lex", "ok", { certyfikat: { min_dni: 60, host: "danaco-lex.pl", ocena: "ok" } }),
  platforma("e-kancelaria", "critical", { serwery: ["danaco-server", "danaco-nexus"], alarmy: { krytyczny: 2, ostrzezenie: 1, informacja: 0 }, certyfikat: { min_dni: 5, host: "e-kancelaria.app", ocena: "warning" },
    powody: [{ skladnik: "uslugi", poziom: "critical", tekst: "Nie działa: e-kancelaria.service." }] }),
  platforma("mail", "warning", { alarmy: { krytyczny: 0, ostrzezenie: 3, informacja: 1 }, certyfikat: { min_dni: 20, host: "mail.danaco-group.pl", ocena: "ok" } }),
  platforma("lynx", "unknown", { serwery: ["danaco-nexus"], strony: { razem: 0, ok: 0, uwaga: 0, blad: 0, nieznany: 0, testowe: 0 } }),
  platforma("aio", "ok", { alarmy: { krytyczny: 0, ostrzezenie: 1, informacja: 0 } }),
];

test("stany platform: znane stany mają poziom plakietki, nieznany spada do braku danych", () => {
  assert.equal(m.platformState("critical").poziom, "krytyczne");
  assert.equal(m.platformState("warning").poziom, "uwaga");
  assert.equal(m.platformState("ok").tekst, "Działa");
  assert.equal(m.platformState("cokolwiek").tekst, "Brak danych");
});

test("filtr z adresu: wartości spoza listy wracają do domyślnych, tekst jest przycinany", () => {
  const serwery = ["danaco-nexus", "danaco-server"];
  assert.deepEqual(m.platformFilter({}, serwery), { stan: "wszystkie", serwer: "wszystkie", sortuj: "stan", tekst: "" });
  assert.deepEqual(m.platformFilter({ stan: "critical", serwer: "danaco-nexus", sortuj: "alarmy", q: "  lex " }, serwery), { stan: "critical", serwer: "danaco-nexus", sortuj: "alarmy", tekst: "lex" });
  assert.deepEqual(m.platformFilter({ stan: "zly", serwer: "obcy", sortuj: "zly", q: "x".repeat(300) }, serwery).stan, "wszystkie");
  assert.equal(m.platformFilter({ q: "x".repeat(300) }, serwery).tekst.length, 100);
  assert.equal(m.platformFilter({ serwer: "obcy" }, serwery).serwer, "wszystkie");
  assert.equal(m.platformFilter({ sortuj: "zly" }, serwery).sortuj, "stan");
});

test("filtrowanie po stanie, serwerze i tekście (nazwa, opis, powód, wersja)", () => {
  assert.equal(m.filterPlatforms(LISTA, { stan: "ok" }).length, 2);
  assert.equal(m.filterPlatforms(LISTA, { stan: "critical" })[0].id, "e-kancelaria");
  assert.equal(m.filterPlatforms(LISTA, { serwer: "danaco-nexus" }).length, 2);
  assert.equal(m.filterPlatforms(LISTA, { tekst: "E-KANCELARIA.SERVICE" })[0].id, "e-kancelaria", "szukanie obejmuje powody");
  assert.equal(m.filterPlatforms(LISTA, { tekst: "opis mail" })[0].id, "mail");
  assert.equal(m.filterPlatforms(LISTA, { stan: "ok", serwer: "danaco-nexus" }).length, 0);
  assert.equal(m.filterPlatforms(LISTA, { stan: "wszystkie", serwer: "wszystkie", tekst: "" }).length, 5);
  assert.equal(m.filterPlatforms(null, {}).length, 0);
});

test("sortowanie: stan (najgorszy pierwszy), nazwa, alarmy, najbliższy certyfikat; lista wejściowa bez zmian", () => {
  assert.deepEqual(m.sortPlatforms(LISTA, "stan").map((p) => p.id), ["e-kancelaria", "mail", "lynx", "aio", "lex"]);
  assert.deepEqual(m.sortPlatforms(LISTA, "nazwa").map((p) => p.id), ["aio", "e-kancelaria", "lex", "lynx", "mail"]);
  assert.deepEqual(m.sortPlatforms(LISTA, "alarmy").map((p) => p.id), ["e-kancelaria", "mail", "aio", "lex", "lynx"]);
  assert.deepEqual(m.sortPlatforms(LISTA, "certyfikat").map((p) => p.id), ["e-kancelaria", "mail", "lex", "aio", "lynx"]);
  assert.equal(LISTA[0].id, "lex");
});

test("liczby stanów i lista serwerów", () => {
  assert.deepEqual(m.stateCounts(LISTA), { wszystkie: 5, critical: 1, warning: 1, unknown: 1, ok: 2 });
  assert.deepEqual(m.platformServers(LISTA), ["danaco-nexus", "danaco-server"]);
  assert.deepEqual(m.stateCounts(null), { wszystkie: 0, critical: 0, warning: 0, unknown: 0, ok: 0 });
});

test("adresy powiązanych widoków: Projekt, Przeglądarka i Odwiedziny platformy tylko gdy są dane", () => {
  assert.deepEqual(m.platformLinks({ projekt: "danaco-lex", odwiedziny_host: "danaco-lex.pl" }), {
    project: "#/projekty/danaco-lex", browser: "#/przegladarka?projekt=danaco-lex", visits: "#/odwiedziny?witryna=danaco-lex.pl",
  });
  assert.deepEqual(m.platformLinks({ projekt: "danaco-nexus-1.0", odwiedziny_host: null }), { project: "#/projekty/danaco-nexus-1.0", browser: "#/przegladarka?projekt=danaco-nexus-1.0", visits: null });
  assert.deepEqual(m.platformLinks({ projekt: null }), { project: null, browser: null, visits: null });
  assert.equal(m.platformLinks({ projekt: "../zly" }).project, null, "identyfikator projektu z ukośnikiem jest odrzucony");
  assert.equal(m.platformLinks(null).project, null);
});

test("adresy widoków: lista, platforma z kartą w zapytaniu, usługi firmy, elementy serwera", () => {
  assert.equal(m.listAddress(), "#/platformy");
  assert.equal(m.platformAddress("e-kancelaria"), "#/platformy/e-kancelaria");
  assert.equal(m.platformAddress("e-kancelaria", "przeglad"), "#/platformy/e-kancelaria");
  assert.equal(m.platformAddress("e-kancelaria", "bazy"), "#/platformy/e-kancelaria?karta=bazy");
  assert.equal(m.companyServicesAddress(), "#/uslugi-firmy");
  assert.equal(m.serverItemAddress("danaco-nexus", "uslugi", "a.service"), "#/serwer/danaco-nexus/uslugi/a.service");
  assert.equal(m.serverItemAddress("danaco-server", "alarmy", "usluga:x.service:krytyczny"), "#/serwer/danaco-server/alarmy/usluga%3Ax.service%3Akrytyczny");
});

test("ocena składnika z powodów: najgorszy poziom, brak składnika to „nie dotyczy”", () => {
  const p = LISTA[1];
  assert.equal(m.componentRating(p, "uslugi").poziom, "critical");
  assert.equal(m.componentRating(p, "strony").poziom, "ok");
  assert.equal(m.componentRating(p, "kontenery").poziom, "neutral");
  assert.equal(m.componentRating(p, "bazy").poziom, "neutral");
  assert.equal(m.componentRating(platforma("x", "ok"), "certyfikaty").poziom, "neutral");
  assert.equal(m.componentRating(platforma("x", "ok"), "serwery").tekst, "Wszystkie serwery platformy odpowiadają.");
  const mieszane = platforma("y", "critical", { powody: [{ skladnik: "strony", poziom: "warning", tekst: "a" }, { skladnik: "strony", poziom: "critical", tekst: "b" }, { skladnik: "strony", poziom: "unknown", tekst: "c" }] });
  assert.equal(m.componentRating(mieszane, "strony").poziom, "critical");
  assert.equal(m.ratingComponents(p).length, m.RATING_COMPONENTS.length);
});

test("podsumowanie liczb i skrót commita", () => {
  assert.deepEqual(m.countsSummary(LISTA[0]), { strony: "2 z 2", uslugi: "3 z 3", kontenery: null, bazy: null });
  assert.equal(m.shortCommit("990814b41732f54c"), "990814b4");
  assert.equal(m.shortCommit(null), null);
});

test("filtry usług firmy: rodzaj, stan, tekst; sortowanie od najgorszego stanu", () => {
  const uslugi = [
    { id: "a", nazwa: "Alfa", rodzaj: "mcp", stan: "ok", adres: "a.pl", opis: "", platforma_nazwa: "Core", protokol: "HTTPS" },
    { id: "b", nazwa: "Beta", rodzaj: "mail", stan: "critical", adres: "mail.b.pl", opis: "poczta", platforma_nazwa: "Mail", protokol: "SMTP" },
    { id: "c", nazwa: "Gamma", rodzaj: "mail", stan: "warning", adres: "mail.c.pl", opis: "", platforma_nazwa: "Mail", protokol: "SMTP" },
  ];
  assert.deepEqual(m.serviceFilter({}), { rodzaj: "wszystkie", stan: "wszystkie", tekst: "" });
  assert.deepEqual(m.serviceFilter({ rodzaj: "zly", stan: "zly", q: " x " }), { rodzaj: "wszystkie", stan: "wszystkie", tekst: "x" });
  assert.deepEqual(m.filterServices(uslugi, m.serviceFilter({})).map((u) => u.id), ["b", "c", "a"]);
  assert.deepEqual(m.filterServices(uslugi, m.serviceFilter({ rodzaj: "mail" })).map((u) => u.id), ["b", "c"]);
  assert.deepEqual(m.filterServices(uslugi, m.serviceFilter({ stan: "warning" })).map((u) => u.id), ["c"]);
  assert.deepEqual(m.filterServices(uslugi, m.serviceFilter({ q: "core" })).map((u) => u.id), ["a"]);
});

test("trasy w rejestrze: lista, platforma z kartą w zapytaniu i usługi firmy mają temat, rodzica i adres próbny", () => {
  const rozbierz = (adres) => {
    const cz = adres.replace(/^#\//, "").split("?")[0].split("/").map(decodeURIComponent);
    const dop = r.matchSegments(cz);
    return dop ? r.routeStateFromMatch(dop) : null;
  };
  assert.deepEqual(rozbierz("#/platformy"), { widok: "platforms", klucz: "platforms" });
  assert.deepEqual(rozbierz("#/platformy/e-kancelaria"), { widok: "platform", id: "e-kancelaria", klucz: "platform|e-kancelaria" });
  assert.deepEqual(rozbierz("#/uslugi-firmy"), { widok: "company-services", klucz: "company-services" });
  for (const zly of ["#/platformy/Zly", "#/platformy/a/b", "#/platformy/a_b", "#/uslugi-firmy/x"]) assert.equal(rozbierz(zly), null, zly);
  assert.deepEqual(r.breadcrumbs(rozbierz("#/platformy")).map((o) => o.label), ["Pulpit", "Witryny i ruch", "Platformy"]);
  assert.deepEqual(r.breadcrumbs(rozbierz("#/platformy/lex"), "Danaco Lex").map((o) => o.label), ["Pulpit", "Witryny i ruch", "Platformy", "Danaco Lex"]);
  assert.deepEqual(r.breadcrumbs(rozbierz("#/uslugi-firmy")).map((o) => o.label), ["Pulpit", "Witryny i ruch", "Usługi firmy"]);
  assert.equal(r.parentAddress(rozbierz("#/platformy/lex")), "#/platformy");
  assert.equal(r.parentAddress(rozbierz("#/platformy")), "#/");
  assert.equal(r.routes.platform.lazyPackage, "platforms");
  assert.equal(r.routes.platform.loader, "platformView");
  assert.equal(r.routes.platforms.loader, "platformsView");
  assert.equal(r.routes["company-services"].loader, "companyServicesView");
  const menu = r.menuRoutes("witryny").map((x) => x.route.id);
  assert.ok(menu.includes("platforms") && menu.includes("company-services"));
  assert.deepEqual(r.TOPICS.find((t) => t.id === "witryny").label, "Witryny i ruch");
});
