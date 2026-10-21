// Testy modelu strony „Projekty” bez DOM: normalizacja odpowiedzi API, filtry i sortowanie w adresie, podgląd (linki do wbudowanej przeglądarki), powiązania.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../szablon/komponenty/projects/projects-model.js";
import { projectsApiClient, projectsError } from "../../szablon/komponenty/projects/projects-api.js";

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

test("filtr w adresie: odczyt, zapis i odrzucanie nieznanych wartości", () => {
  assert.deepEqual(m.projectsParseFilter("stan:z-kandydatem,serwer:danaco-nexus"), { stan: "z-kandydatem", serwer: "danaco-nexus" });
  assert.deepEqual(m.projectsParseFilter("stan:nie-ma,serwer:../x"), { stan: "wszystkie", serwer: "wszystkie" });
  assert.deepEqual(m.projectsParseFilter(null), { stan: "wszystkie", serwer: "wszystkie" });
  assert.equal(m.projectsFormatFilter({ stan: "usluga-stoi", serwer: "wszystkie" }), "stan:usluga-stoi");
  assert.equal(m.projectsFormatFilter({ stan: "wszystkie", serwer: "wszystkie" }), "");
  assert.equal(m.projectsParseSort("wydanie"), "wydanie");
  assert.equal(m.projectsParseSort("zle"), "nazwa");
});

test("filtry stanu i serwera oraz szukanie po wielu słowach bez polskich znaków", () => {
  const { items } = m.projectsNormalize(DANE);
  const ids = (lista) => lista.map((i) => i.id + "@" + i.server.replace("danaco-", ""));
  assert.deepEqual(ids(m.projectsFilter(items, { filtr: "stan:z-kandydatem" })), ["danaco-app@server"]);
  assert.deepEqual(ids(m.projectsFilter(items, { filtr: "stan:usluga-stoi" })), ["danaco-lex@server"]);
  assert.deepEqual(ids(m.projectsFilter(items, { filtr: "stan:bez-wydan" })), ["danaco-akta@server"]);
  assert.deepEqual(ids(m.projectsFilter(items, { filtr: "stan:aktywne-sesje" })), ["danaco-app@server"]);
  assert.deepEqual(ids(m.projectsFilter(items, { filtr: "serwer:danaco-nexus" })), ["danaco-too@nexus"]);
  assert.deepEqual(ids(m.projectsFilter(items, { q: "embedding" })), ["danaco-too@nexus"]);
  assert.deepEqual(ids(m.projectsFilter(items, { q: "bbbb2222 PROJEKT" })), ["danaco-app@server"]);
  assert.deepEqual(ids(m.projectsFilter(items, { q: "danaco-lex.service" })), ["danaco-lex@server"]);
  assert.equal(m.projectsFilter(items, { q: "nic-takiego" }).length, 0);
});

test("sortowanie: nazwa, ostatnie wydanie, sesje i serwer", () => {
  const { items } = m.projectsNormalize(DANE);
  const ids = (lista) => lista.map((i) => i.id + "@" + i.server.replace("danaco-", ""));
  assert.deepEqual(ids(m.projectsSort(items, "nazwa")), ["danaco-akta@server", "danaco-app@server", "danaco-lex@server", "danaco-too@nexus", "danaco-too@server"]);
  assert.equal(ids(m.projectsSort(items, "wydanie"))[0], "danaco-app@server");
  assert.equal(ids(m.projectsSort(items, "wydanie")).at(-1), "danaco-akta@server");
  assert.equal(ids(m.projectsSort(items, "sesje"))[0], "danaco-app@server");
  assert.equal(ids(m.projectsSort(items, "serwer"))[0], "danaco-too@nexus");
  assert.notEqual(m.projectsSort(items, "nazwa"), items, "sortowanie nie zmienia wejścia");
});

test("opcje filtrów mają liczniki, a statystyki sumują listę", () => {
  const n = m.projectsNormalize(DANE);
  const opcje = m.projectsFilterOptions(n.items, n.serverNames);
  assert.equal(opcje.stan.find((o) => o.wartosc === "z-kandydatem").liczba, 1);
  assert.equal(opcje.stan.find((o) => o.wartosc === "wszystkie").liczba, 5);
  assert.deepEqual(opcje.serwer.map((o) => [o.wartosc, o.liczba]), [["wszystkie", 5], ["danaco-server", 4], ["danaco-nexus", 1]]);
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
  assert.equal(m.projectsStageLabel("staging"), "Przedsionek");
  assert.equal(m.projectsShortCommit("0123456789abcdef"), "01234567");
  assert.equal(m.projectsDetailTab("sesje"), "sesje");
  assert.equal(m.projectsDetailTab("x"), "przeglad");
  for (const etykieta of [...m.PROJECT_TABS, ...m.PROJECTS_STATE_FILTERS, ...m.PROJECTS_SORTS].map((x) => x.label)) assert.ok(etykieta.split(" ").length <= 3, etykieta);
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
