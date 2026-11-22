// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy spisu obszarów serwera bez DOM: grupy zgodne z menu A′, nazwy z menu, strony scalone, kafelki dla strony serwera (etap C3c).
// Testy spisu obszarów serwera bez DOM: grupy zgodne z menu przebudowanej nawigacji, nazwy z menu, strony scalone, kafelki dla strony serwera (etap strony serwera i Pulpitu).
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/areas/areas-model.js";
import { AREA_IDS, SERVER_GROUPS, menuRoutes, routes, topicLabelOfRoute, topicLabelOfState } from "../../template/common/route-registry.js";

test("pięć grup: Sprzęt, System, Łączność, Bezpieczeństwo, Utrzymanie (jak menu)", () => {
  assert.deepEqual(m.OBSZARY_GRUPY.map((g) => g.label), SERVER_GROUPS.map((g) => g.label).concat(["Utrzymanie"]));
});

test("każdy obszar ma grupę z pięciu; grupa z rejestru ma pierwszeństwo, zakładka Utrzymanie daje Utrzymanie", () => {
  const grupy = new Set(m.OBSZARY_GRUPY.map((g) => g.id));
  for (const id of AREA_IDS) assert.ok(grupy.has(m.grupaObszaru(id)), id);
  assert.equal(m.grupaObszaru("procesor"), "hardware");
  assert.equal(m.grupaObszaru("uslugi"), "system");
  assert.equal(m.grupaObszaru("polaczenia"), "connectivity");
  assert.equal(m.grupaObszaru("zapora"), "security");
  for (const id of ["alarmy", "kopie", "dzienniki", "centrum-napraw"]) assert.equal(m.grupaObszaru(id), "maintenance", id);
  assert.equal(m.grupaObszaru("kosz"), "maintenance");
  assert.equal(m.grupaObszaru("witryny"), "connectivity");
  assert.equal(m.grupaObszaru("nie-ma-takiego"), "system");
});

test("nazwa w menu: etykieta pozycji, a bez niej tytuł obszaru", () => {
  assert.equal(m.nazwaObszaruWMenu("centrum-napraw", "Centrum napraw"), "Naprawy");
  assert.equal(m.nazwaObszaruWMenu("witryny", "Witryny"), "Witryny Caddy");
  assert.equal(m.nazwaObszaruWMenu("uslugi", "Usługi"), "Usługi");
});

test("strony scalone: Naprawy w Centrum napraw nie mają własnej pozycji, a ich stan podnosi pozycję", () => {
  assert.equal(m.obszarScalony("naprawy"), true);
  assert.equal(m.obszarScalony("centrum-napraw"), false);
  assert.deepEqual(m.obszaryScalone("centrum-napraw"), ["naprawy"]);
  const spis = m.grupySpisuObszarow(AREA_IDS);
  assert.ok(!spis.some((g) => g.obszary.includes("naprawy")));
  const obszary = AREA_IDS.map((id) => ({ id, tytul: routes["area:" + id].title }));
  const oceny = Object.fromEntries(AREA_IDS.map((id) => [id, { poziom: "ok", fakt: "ok " + id }]));
  oceny["centrum-napraw"] = { poziom: "neutralna", fakt: "nic" };
  oceny.naprawy = { poziom: "uwaga", fakt: "naprawa czeka" };
  const kafelek = m.kafelkiObszarowSerwera(obszary, oceny, (id) => "#/x/" + id).find((k) => k.id === "centrum-napraw");
  assert.deepEqual([kafelek.state, kafelek.fact, kafelek.title, kafelek.group, kafelek.href], ["uwaga", "naprawa czeka", "Naprawy", "maintenance", "#/x/centrum-napraw"]);
  assert.ok(!m.kafelkiObszarowSerwera(obszary, oceny, (id) => id).some((k) => k.id === "naprawy"));
});

test("spis w grupach według kolejności menu; pozycje spoza menu (Kosz, Sesje) na końcu swojej grupy", () => {
  const spis = m.grupySpisuObszarow(AREA_IDS);
  assert.deepEqual(spis.map((g) => g.id), ["hardware", "system", "connectivity", "security", "maintenance"]);
  const utrzymanie = spis.find((g) => g.id === "maintenance").obszary;
  assert.deepEqual(utrzymanie.slice(0, 4), ["alarmy", "centrum-napraw", "dzienniki", "kopie"]);
  assert.equal(utrzymanie.at(-1), "kosz");
  const sprzet = spis.find((g) => g.id === "hardware").obszary;
  const kolejnosc = menuRoutes("serwery", "hardware").map((e) => e.route.areaId);
  assert.deepEqual(sprzet, kolejnosc);
});

test("nadtytuł strony = nazwa zakładki przebudowanej nawigacji z rejestru tras", () => {
  assert.equal(topicLabelOfRoute("dashboard"), "Pulpit");
  assert.equal(topicLabelOfRoute("server"), "Serwery");
  assert.equal(topicLabelOfRoute("area:uslugi"), "Serwery");
  assert.equal(topicLabelOfRoute("area:alarmy"), "Utrzymanie");
  assert.equal(topicLabelOfRoute("area:kosz"), "Pliki");
  assert.equal(topicLabelOfRoute("activity-log"), "Utrzymanie");
  assert.equal(topicLabelOfRoute("backup-restore"), "Utrzymanie");
  assert.equal(topicLabelOfRoute("login-history"), "Serwery");
  assert.equal(topicLabelOfRoute("nie-ma"), "");
  assert.equal(topicLabelOfState({ widok: "pulpit" }), "Pulpit");
  assert.equal(topicLabelOfState({ widok: "serwer", serwer: "n" }), "Serwery");
  assert.equal(topicLabelOfState({ widok: "obszar", obszar: "dyski" }), "Serwery");
  assert.equal(topicLabelOfState({ widok: "obszar", obszar: "centrum-napraw" }), "Utrzymanie");
  assert.equal(topicLabelOfState({ widok: "obszar", obszar: "sesje" }), "Agenci");
  assert.equal(topicLabelOfState({ widok: "alarm", obszar: "alarmy" }), "Utrzymanie");
  assert.equal(topicLabelOfState({ widok: "usluga", obszar: "uslugi" }), "Serwery");
  assert.equal(topicLabelOfState({ widok: "sesja", obszar: "sesje" }), "Agenci");
  assert.equal(topicLabelOfState({ widok: "terminals" }), "Serwery");
});

test("gorszy stan: reakcja przed uwagą, informacją, normą i brakiem oceny", () => {
  assert.equal(m.gorszyStan("ok", "uwaga"), "uwaga");
  assert.equal(m.gorszyStan("krytyczne", "uwaga"), "krytyczne");
  assert.equal(m.gorszyStan("neutralna", "info"), "info");
  assert.equal(m.gorszyStan("ok", "ok"), "ok");
});
