// Testy logiki widoków Platformy bez DOM: filtry w adresie, sortowanie, adresy powiązanych widoków, ocena składników, trasy w rejestrze.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../szablon/komponenty/platformy/platformy-model.js";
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
  assert.equal(m.stanPlatformy("critical").poziom, "krytyczne");
  assert.equal(m.stanPlatformy("warning").poziom, "uwaga");
  assert.equal(m.stanPlatformy("ok").tekst, "Działa");
  assert.equal(m.stanPlatformy("cokolwiek").tekst, "Brak danych");
});

test("filtr z adresu: wartości spoza listy wracają do domyślnych, tekst jest przycinany", () => {
  const serwery = ["danaco-nexus", "danaco-server"];
  assert.deepEqual(m.filtrPlatform({}, serwery), { stan: "wszystkie", serwer: "wszystkie", sortuj: "stan", tekst: "" });
  assert.deepEqual(m.filtrPlatform({ stan: "critical", serwer: "danaco-nexus", sortuj: "alarmy", q: "  lex " }, serwery), { stan: "critical", serwer: "danaco-nexus", sortuj: "alarmy", tekst: "lex" });
  assert.deepEqual(m.filtrPlatform({ stan: "zly", serwer: "obcy", sortuj: "zly", q: "x".repeat(300) }, serwery).stan, "wszystkie");
  assert.equal(m.filtrPlatform({ q: "x".repeat(300) }, serwery).tekst.length, 100);
  assert.equal(m.filtrPlatform({ serwer: "obcy" }, serwery).serwer, "wszystkie");
  assert.equal(m.filtrPlatform({ sortuj: "zly" }, serwery).sortuj, "stan");
});

test("filtrowanie po stanie, serwerze i tekście (nazwa, opis, powód, wersja)", () => {
  assert.equal(m.filtrujPlatformy(LISTA, { stan: "ok" }).length, 2);
  assert.equal(m.filtrujPlatformy(LISTA, { stan: "critical" })[0].id, "e-kancelaria");
  assert.equal(m.filtrujPlatformy(LISTA, { serwer: "danaco-nexus" }).length, 2);
  assert.equal(m.filtrujPlatformy(LISTA, { tekst: "E-KANCELARIA.SERVICE" })[0].id, "e-kancelaria", "szukanie obejmuje powody");
  assert.equal(m.filtrujPlatformy(LISTA, { tekst: "opis mail" })[0].id, "mail");
  assert.equal(m.filtrujPlatformy(LISTA, { stan: "ok", serwer: "danaco-nexus" }).length, 0);
  assert.equal(m.filtrujPlatformy(LISTA, { stan: "wszystkie", serwer: "wszystkie", tekst: "" }).length, 5);
  assert.equal(m.filtrujPlatformy(null, {}).length, 0);
});

test("sortowanie: stan (najgorszy pierwszy), nazwa, alarmy, najbliższy certyfikat; lista wejściowa bez zmian", () => {
  assert.deepEqual(m.sortujPlatformy(LISTA, "stan").map((p) => p.id), ["e-kancelaria", "mail", "lynx", "aio", "lex"]);
  assert.deepEqual(m.sortujPlatformy(LISTA, "nazwa").map((p) => p.id), ["aio", "e-kancelaria", "lex", "lynx", "mail"]);
  assert.deepEqual(m.sortujPlatformy(LISTA, "alarmy").map((p) => p.id), ["e-kancelaria", "mail", "aio", "lex", "lynx"]);
  assert.deepEqual(m.sortujPlatformy(LISTA, "certyfikat").map((p) => p.id), ["e-kancelaria", "mail", "lex", "aio", "lynx"]);
  assert.equal(LISTA[0].id, "lex");
});

test("liczby stanów i lista serwerów", () => {
  assert.deepEqual(m.liczbyStanow(LISTA), { wszystkie: 5, critical: 1, warning: 1, unknown: 1, ok: 2 });
  assert.deepEqual(m.serweryPlatform(LISTA), ["danaco-nexus", "danaco-server"]);
  assert.deepEqual(m.liczbyStanow(null), { wszystkie: 0, critical: 0, warning: 0, unknown: 0, ok: 0 });
});

test("adresy powiązanych widoków: Projekt, Przeglądarka i Odwiedziny platformy tylko gdy są dane", () => {
  assert.deepEqual(m.adresyPlatformy({ projekt: "danaco-lex", odwiedziny_host: "danaco-lex.pl" }), {
    projekt: "#/projekty/danaco-lex", przegladarka: "#/przegladarka?projekt=danaco-lex", odwiedziny: "#/odwiedziny?witryna=danaco-lex.pl",
  });
  assert.deepEqual(m.adresyPlatformy({ projekt: "danaco-nexus-1.0", odwiedziny_host: null }), { projekt: "#/projekty/danaco-nexus-1.0", przegladarka: "#/przegladarka?projekt=danaco-nexus-1.0", odwiedziny: null });
  assert.deepEqual(m.adresyPlatformy({ projekt: null }), { projekt: null, przegladarka: null, odwiedziny: null });
  assert.equal(m.adresyPlatformy({ projekt: "../zly" }).projekt, null, "identyfikator projektu z ukośnikiem jest odrzucony");
  assert.equal(m.adresyPlatformy(null).projekt, null);
});

test("adresy widoków: lista, platforma z kartą w zapytaniu, usługi firmy, elementy serwera", () => {
  assert.equal(m.adresListy(), "#/platformy");
  assert.equal(m.adresPlatformy("e-kancelaria"), "#/platformy/e-kancelaria");
  assert.equal(m.adresPlatformy("e-kancelaria", "przeglad"), "#/platformy/e-kancelaria");
  assert.equal(m.adresPlatformy("e-kancelaria", "bazy"), "#/platformy/e-kancelaria?karta=bazy");
  assert.equal(m.adresUslugFirmy(), "#/uslugi-firmy");
  assert.equal(m.adresElementuSerwera("danaco-nexus", "uslugi", "a.service"), "#/serwer/danaco-nexus/uslugi/a.service");
  assert.equal(m.adresElementuSerwera("danaco-server", "alarmy", "usluga:x.service:krytyczny"), "#/serwer/danaco-server/alarmy/usluga%3Ax.service%3Akrytyczny");
});

test("ocena składnika z powodów: najgorszy poziom, brak składnika to „nie dotyczy”", () => {
  const p = LISTA[1];
  assert.equal(m.ocenaSkladnika(p, "uslugi").poziom, "critical");
  assert.equal(m.ocenaSkladnika(p, "strony").poziom, "ok");
  assert.equal(m.ocenaSkladnika(p, "kontenery").poziom, "neutral");
  assert.equal(m.ocenaSkladnika(p, "bazy").poziom, "neutral");
  assert.equal(m.ocenaSkladnika(platforma("x", "ok"), "certyfikaty").poziom, "neutral");
  assert.equal(m.ocenaSkladnika(platforma("x", "ok"), "serwery").tekst, "Wszystkie serwery platformy odpowiadają.");
  const mieszane = platforma("y", "critical", { powody: [{ skladnik: "strony", poziom: "warning", tekst: "a" }, { skladnik: "strony", poziom: "critical", tekst: "b" }, { skladnik: "strony", poziom: "unknown", tekst: "c" }] });
  assert.equal(m.ocenaSkladnika(mieszane, "strony").poziom, "critical");
  assert.equal(m.skladnikiOceny(p).length, m.SKLADNIKI_OCENY.length);
});

test("podsumowanie liczb i skrót commita", () => {
  assert.deepEqual(m.podsumowanieLiczb(LISTA[0]), { strony: "2 z 2", uslugi: "3 z 3", kontenery: null, bazy: null });
  assert.equal(m.skrotCommitu("990814b41732f54c"), "990814b4");
  assert.equal(m.skrotCommitu(null), null);
});

test("filtry usług firmy: rodzaj, stan, tekst; sortowanie od najgorszego stanu", () => {
  const uslugi = [
    { id: "a", nazwa: "Alfa", rodzaj: "mcp", stan: "ok", adres: "a.pl", opis: "", platforma_nazwa: "Core", protokol: "HTTPS" },
    { id: "b", nazwa: "Beta", rodzaj: "mail", stan: "critical", adres: "mail.b.pl", opis: "poczta", platforma_nazwa: "Mail", protokol: "SMTP" },
    { id: "c", nazwa: "Gamma", rodzaj: "mail", stan: "warning", adres: "mail.c.pl", opis: "", platforma_nazwa: "Mail", protokol: "SMTP" },
  ];
  assert.deepEqual(m.filtrUslug({}), { rodzaj: "wszystkie", stan: "wszystkie", tekst: "" });
  assert.deepEqual(m.filtrUslug({ rodzaj: "zly", stan: "zly", q: " x " }), { rodzaj: "wszystkie", stan: "wszystkie", tekst: "x" });
  assert.deepEqual(m.filtrujUslugi(uslugi, m.filtrUslug({})).map((u) => u.id), ["b", "c", "a"]);
  assert.deepEqual(m.filtrujUslugi(uslugi, m.filtrUslug({ rodzaj: "mail" })).map((u) => u.id), ["b", "c"]);
  assert.deepEqual(m.filtrujUslugi(uslugi, m.filtrUslug({ stan: "warning" })).map((u) => u.id), ["c"]);
  assert.deepEqual(m.filtrujUslugi(uslugi, m.filtrUslug({ q: "core" })).map((u) => u.id), ["a"]);
});

test("trasy w rejestrze: lista, platforma z kartą w zapytaniu i usługi firmy mają temat, rodzica i adres próbny", () => {
  const rozbierz = (adres) => {
    const cz = adres.replace(/^#\//, "").split("?")[0].split("/").map(decodeURIComponent);
    const dop = r.matchSegments(cz);
    return dop ? r.routeStateFromMatch(dop) : null;
  };
  assert.deepEqual(rozbierz("#/platformy"), { widok: "platformy", klucz: "platformy" });
  assert.deepEqual(rozbierz("#/platformy/e-kancelaria"), { widok: "platforma", id: "e-kancelaria", karta: "przeglad", klucz: "platforma|e-kancelaria" });
  assert.deepEqual(rozbierz("#/uslugi-firmy"), { widok: "uslugi-firmy", klucz: "uslugi-firmy" });
  for (const zly of ["#/platformy/Zly", "#/platformy/a/b", "#/platformy/a_b", "#/uslugi-firmy/x"]) assert.equal(rozbierz(zly), null, zly);
  assert.deepEqual(r.breadcrumbs(rozbierz("#/platformy")).map((o) => o.label), ["Pulpit", "Witryny i ruch", "Platformy"]);
  assert.deepEqual(r.breadcrumbs(rozbierz("#/platformy/lex"), "Danaco Lex").map((o) => o.label), ["Pulpit", "Witryny i ruch", "Platformy", "Danaco Lex"]);
  assert.deepEqual(r.breadcrumbs(rozbierz("#/uslugi-firmy")).map((o) => o.label), ["Pulpit", "Witryny i ruch", "Usługi firmy"]);
  assert.equal(r.parentAddress(rozbierz("#/platformy/lex")), "#/platformy");
  assert.equal(r.parentAddress(rozbierz("#/platformy")), "#/");
  assert.equal(r.routes.platform.lazyPackage, "platformy");
  assert.equal(r.routes.platform.loader, "widokPlatformy");
  assert.equal(r.routes.platforms.loader, "widokPlatform");
  assert.equal(r.routes["company-services"].loader, "widokUslugFirmy");
  const menu = r.menuRoutes("witryny").map((x) => x.route.id);
  assert.ok(menu.includes("platforms") && menu.includes("company-services"));
  assert.deepEqual(r.TOPICS.find((t) => t.id === "witryny").label, "Witryny i ruch");
});
