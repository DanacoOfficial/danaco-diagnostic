// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu strony „Projekty” bez DOM: normalizacja odpowiedzi API, wymiary filtrów dla klocka listy, podgląd (linki do wbudowanej przeglądarki), powiązania.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/projects/projects-model.js";
import { filterItems } from "../../template/common/list-state.js";
import { projectsApiClient, projectsError } from "../../template/components/projects/projects-api.js";

function projekt(id, server, nadpisania) {
  return Object.assign({
    id, server, path: "/" + server + "/danaco-projects/" + id, title: "Projekt " + id, owner: { user: "danaco-official", group: "danaco-projekty" }, layout: { kind: "standard", stages: ["production"] },
    github: { repo: "DanacoGroup/" + id, source: "origin" }, production: { version: "aaaa1111", programs: [{ program: null, version: "aaaa1111" }], since: "2026-10-14T10:00:00Z", source: "current" },
    last_release: { version: "aaaa1111", time: "2026-10-14T10:00:00Z", result: "ok" }, candidates: [], address: "https://" + id + ".example", addresses: [],
    services: [{ unit: id + ".service", stage: "production", active_state: "active" }], sessions: { count: 2, active: 0, last_activity: "2026-10-20T10:00:00Z" },
  }, nadpisania || {});
}

const DANE = {
  ok: true,
  servers: [{ server: "danaco-server", ok: true }, { server: "danaco-nexus", ok: true }],
  projects: [
    projekt("danaco-app", "danaco-server", { candidates: [{ program: null, version: "bbbb2222", status: "ready", address: "https://test.app.example", source: "current", listening: null }],
      last_release: { version: "aaaa1111", time: "2026-10-16T10:00:00Z", result: "ok" }, sessions: { count: 3, active: 1, last_activity: "2026-10-21T10:00:00Z" } }),
    projekt("danaco-lex", "danaco-server", { services: [{ unit: "danaco-lex.service", stage: "production", active_state: "failed" }, { unit: "danaco-lex-test.service", stage: "staging", active_state: "inactive" }] }),
    projekt("danaco-akta", "danaco-server", { production: { version: null, programs: [], since: null, source: null }, last_release: null, address: null, github: { repo: null, source: null, guess: "DanacoGroup/danaco-akta" }, services: [] }),
    projekt("danaco-too", "danaco-server"),
    projekt("danaco-too", "danaco-nexus", { title: "Embedding" }),
  ],
};

test("normalizacja daje wpisy z kluczem, podsumowaniem usług i kandydatem", () => {
  const n = m.projectsNormalize(DANE);
  assert.equal(n.items.length, 5);
  const app = n.items.find((i) => i.id === "danaco-app");
  assert.equal(app.key, "danaco-server:danaco-app");
  assert.equal(app.main_candidate.version, "bbbb2222");
  assert.deepEqual(app.services_summary, { total: 1, active: 1, failed: 0, stopped: 0, all: 1 });
  const lex = n.items.find((i) => i.id === "danaco-lex");
  assert.equal(lex.services_summary.stopped, 1);
  assert.equal(lex.services_summary.failed, 1);
  assert.equal(lex.services_summary.all, 2);
  assert.equal(n.items.find((i) => i.id === "danaco-akta").repo_confirmed, false);
  assert.equal(n.items.find((i) => i.id === "danaco-akta").repo_name, "danaco-akta");
  assert.deepEqual(n.serverNames, ["danaco-server", "danaco-nexus"]);
});

test("nazwa obecna na dwóch serwerach dostaje serwer w adresie, inne nie", () => {
  const n = m.projectsNormalize(DANE);
  assert.deepEqual(Array.from(n.ambiguous), ["danaco-too"]);
  const nexus = n.items.find((i) => i.id === "danaco-too" && i.server === "danaco-nexus");
  assert.equal(m.projectsAddress(nexus, n.ambiguous), "#/projekty/danaco-too?serwer=danaco-nexus");
  assert.equal(m.projectsAddress(n.items.find((i) => i.id === "danaco-app"), n.ambiguous), "#/projekty/danaco-app");
});

test("wpisy bez identyfikatora albo serwera są pomijane, a brak danych daje pustą listę", () => {
  assert.equal(m.projectsNormalize({ projects: [{ id: "a" }, null, { server: "x" }] }).items.length, 0);
  assert.equal(m.projectsNormalize(null).items.length, 0);
});

test("znacznik filtra jest bezpieczny w adresie, a opcje serwerów pochodzą z odpowiedzi", () => {
  assert.equal(m.projectsToken("danaco-nexus"), "danaco-nexus");
  assert.equal(m.projectsToken("a.b:c Ł"), "a_b_c_L");
  assert.equal(m.projectsToken(""), "brak");
  const wymiary = m.projectsFilterDimensions(["danaco-server", "danaco-nexus"]);
  assert.deepEqual(wymiary.map((d) => d.id), ["kandydat", "uslugi", "wydania", "sesje", "serwer"]);
  assert.deepEqual(wymiary.find((d) => d.id === "serwer").options, [{ value: "danaco-server", label: "danaco-server" }, { value: "danaco-nexus", label: "danaco-nexus" }]);
});

test("filtry z klocka listy: cechy i serwer, wymiary łączą się „i”, szukanie obejmuje wiele słów bez polskich znaków", () => {
  const { items, serverNames } = m.projectsNormalize(DANE);
  const config = { text: m.projectsSearchText, dimensions: m.projectsFilterDimensions(serverNames) };
  const ids = (stan) => filterItems(items, Object.assign({ q: "", filters: {} }, stan), config).map((i) => i.id + "@" + i.server.replace("danaco-", ""));
  assert.deepEqual(ids({ filters: { kandydat: ["tak"] } }), ["danaco-app@server"]);
  assert.deepEqual(ids({ filters: { uslugi: ["tak"] } }), ["danaco-lex@server"]);
  assert.deepEqual(ids({ filters: { wydania: ["tak"] } }), ["danaco-akta@server"]);
  assert.deepEqual(ids({ filters: { sesje: ["tak"] } }), ["danaco-app@server"]);
  assert.deepEqual(ids({ filters: { serwer: ["danaco-nexus"] } }), ["danaco-too@nexus"]);
  assert.deepEqual(ids({ filters: { serwer: ["danaco-server"], kandydat: ["tak"] } }), ["danaco-app@server"]);
  assert.deepEqual(ids({ q: "embedding" }), ["danaco-too@nexus"]);
  assert.deepEqual(ids({ q: "bbbb2222" }), ["danaco-app@server"]);
  assert.deepEqual(ids({ q: "danaco-lex.service" }), ["danaco-lex@server"]);
  assert.equal(ids({ q: "nic-takiego" }).length, 0);
});

test("kolejność domyślna: nazwa, potem serwer, bez zmiany wejścia", () => {
  const { items } = m.projectsNormalize(DANE);
  const ids = (lista) => lista.map((i) => i.id + "@" + i.server.replace("danaco-", ""));
  assert.deepEqual(ids(m.projectsByName(items)), ["danaco-akta@server", "danaco-app@server", "danaco-lex@server", "danaco-too@nexus", "danaco-too@server"]);
  assert.notEqual(m.projectsByName(items), items, "sortowanie nie zmienia wejścia");
});

test("statystyki sumują listę", () => {
  const n = m.projectsNormalize(DANE);
  assert.deepEqual(m.projectsStats(n.items), { projects: 5, withCandidate: 1, stoppedServices: 1, activeSessions: 1 });
});

test("podgląd: produkcja i każdy kandydat dostają link do wbudowanej przeglądarki", () => {
  const app = m.projectsNormalize(DANE).items.find((i) => i.id === "danaco-app");
  const podglad = m.projectsPreviewItems(app);
  assert.equal(podglad.length, 2);
  assert.equal(podglad[0].href, "#/przegladarka?url=" + encodeURIComponent("https://danaco-app.example"));
  assert.equal(podglad[0].reason, null);
  assert.equal(podglad[1].label, "Kandydat bbbb2222");
  assert.equal(podglad[1].href, "#/przegladarka?url=" + encodeURIComponent("https://test.app.example"));
  assert.equal(podglad[1].detail, "Gotowy");
});

test("podgląd: brak adresu i nienasłuchujący port to pozycje nieaktywne z powodem", () => {
  const akta = m.projectsNormalize(DANE).items.find((i) => i.id === "danaco-akta");
  const brak = m.projectsPreviewItems(akta);
  assert.equal(brak[0].href, null);
  assert.match(brak[0].reason, /adresu produkcji/);
  const diag = m.projectsPreviewItems({ address: "https://d.example", production: { version: "1" }, candidates: [{ version: "9d8c7b6a5", status: "failed", address: "http://127.0.0.1:9195", listening: false, ephemeral: true, source: "last-test", program: null }] });
  assert.equal(diag[1].href, "#/przegladarka?url=" + encodeURIComponent("http://127.0.0.1:9195"));
  assert.match(diag[1].reason, /nie nasłuchuje/);
  assert.equal(diag[1].ephemeral, true);
  assert.equal(m.projectsBrowserAddress("javascript:alert(1)"), null);
  assert.equal(m.projectsBrowserAddress("ftp://x"), null);
  assert.equal(m.projectsBrowserAddress(null), null);
});

test("powiązania projektu: repozytorium, Eksplorator, Edytor", () => {
  const app = m.projectsNormalize(DANE).items.find((i) => i.id === "danaco-app");
  const linki = m.projectsLinks(app);
  assert.equal(linki.repository, "#/repozytoria/danaco-app");
  assert.equal(linki.explorer, "#/serwer/danaco-server/pliki/" + encodeURIComponent("/danaco-server/danaco-projects/danaco-app"));
  assert.equal(linki.editor, "#/serwer/danaco-server/edycja/" + encodeURIComponent("/danaco-server/danaco-projects/danaco-app/README.md"));
  assert.equal(m.projectsLinks(m.projectsNormalize(DANE).items.find((i) => i.id === "danaco-akta")).repository, null);
});

test("rejestr wydań w szczegółach i etykiety", () => {
  const wiersze = m.projectsRegistryRows({ registry: [{ release: "r1", stage: "production", time: "t1", version: "v1", result: "ok", kind: "release" }, { release: "r2", stage: "staging", time: "t2", version: "v2", result: "failed", kind: "release" }] });
  assert.equal(wiersze.length, 2);
  assert.equal(m.projectsReleaseResult("failed").level, "krytyczne");
  assert.equal(m.projectsReleaseResult("dziwny").label, "dziwny");
  assert.equal(m.projectsStageLabel("staging"), "Staging");
  assert.equal(m.projectsShortCommit("0123456789abcdef"), "01234567");
  assert.equal(m.projectsDetailTab("sesje"), "sesje");
  assert.equal(m.projectsDetailTab("x"), "przeglad");
  const wymiary = m.projectsFilterDimensions(["danaco-server"]);
  for (const etykieta of [...m.PROJECT_TABS.map((x) => x.label), ...wymiary.map((d) => d.label), ...wymiary.flatMap((d) => d.options.map((o) => o.label))]) assert.ok(etykieta.split(" ").length <= 3, etykieta);
});

test("klient API: odczyty bez zmian, błędy po polsku", async () => {
  const wywolania = [];
  const transport = { request: (sciezka, o) => { wywolania.push([sciezka, o.method]); return Promise.resolve({ network: true, timeout: false, status: 200, data: { ok: true, projects: [] } }); } };
  const klient = projectsApiClient(transport);
  assert.equal((await klient.projects()).ok, true);
  await klient.project("danaco-server", "danaco-app");
  await klient.repositories(true);
  await klient.repository("danaco-app", false);
  assert.deepEqual(wywolania, [["/api/projects", "GET"], ["/api/projects/detail?server=danaco-server&id=danaco-app", "GET"], ["/api/repositories?refresh=1", "GET"], ["/api/repositories/detail?id=danaco-app", "GET"]]);
  assert.match(projectsError({ network: false, timeout: true }).text, /nie odpowiedziała na czas/);
  assert.match(projectsError({ network: false, timeout: false }).text, /Nie udało się połączyć/);
  assert.equal(projectsError({ network: true, status: 502, data: { ok: false, kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem danaco-nexus." } }).text, "Brak połączenia SSH z serwerem danaco-nexus.");
  assert.match(projectsError({ network: true, status: 404, data: null }).text, /starsza wersja/);
  const zly = await projectsApiClient({ request: () => Promise.resolve({ network: true, status: 200, data: { ok: false } }) }).projects();
  assert.equal(zly.ok, false);
});
