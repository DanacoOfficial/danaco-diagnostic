// Testy modelu strony „Repozytoria” bez DOM: normalizacja (GitHub + klony), filtry i sortowanie w adresie, linki do Git, Edytora i Eksploratora, stan klonów i CI.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/repositories/repositories-model.js";

function klon(server, sciezka, nadpisania) {
  return Object.assign({ server, path: sciezka, project: "p", state: "clean", branch: "main", default_branch: "main", ahead: 0, behind: 0, dirty_count: 0, upstream: "origin/main", origin: "git@github.com:DanacoGroup/x.git",
    entry_file: "README.md", head: { sha: "0123456789abcdef", subject: "start", time: "2026-10-20T10:00:00Z" } }, nadpisania || {});
}

function repo(id, github, klony, nadpisania) {
  return Object.assign({ id, github, github_error: null, clones: klony, projects: [], local_only: false }, nadpisania || {});
}

function gh(nazwa, nadpisania) {
  return Object.assign({ name: nazwa, description: "Opis " + nazwa, default_branch: "main", pushed_at: "2026-10-20T10:00:00Z", open_prs: 0, ci: { state: "success" }, last_commit: { sha: "a".repeat(40), subject: "Commit " + nazwa } }, nadpisania || {});
}

const DANE = {
  ok: true,
  servers: [{ server: "danaco-server", ok: true }, { server: "danaco-nexus", ok: false, error: { code: "serwer-niedostepny", message: "x" } }],
  github: { ok: true, error: null },
  repositories: [
    repo("app", gh("app", { open_prs: 2, pushed_at: "2026-10-21T10:00:00Z" }), [klon("danaco-server", "/s/app", { state: "dirty", dirty_count: 3 })]),
    repo("api", gh("api", { ci: { state: "failure" } }), [klon("danaco-server", "/s/api", { state: "diverged", ahead: 1, behind: 2 }), klon("danaco-nexus", "/n/api")]),
    repo("lib", gh("lib", { ci: { state: "none" } }), []),
    repo("lokalne", null, [klon("danaco-server", "/s/lokalne", { origin: null, upstream: null, state: "clean", entry_file: null })], { local_only: true }),
  ],
};

test("normalizacja: najgorszy stan klonów, serwery, PR i CI", () => {
  const n = m.reposNormalize(DANE);
  const api = n.items.find((i) => i.id === "api");
  assert.equal(api.worst_state, "diverged");
  assert.deepEqual(api.servers, ["danaco-server", "danaco-nexus"]);
  assert.equal(api.ci.state, "failure");
  assert.equal(n.items.find((i) => i.id === "lib").worst_state, "none");
  assert.equal(n.items.find((i) => i.id === "app").dirty_total, 3);
  assert.equal(n.items.find((i) => i.id === "lokalne").open_prs, null);
  assert.equal(n.items.find((i) => i.id === "lokalne").default_branch, "main");
  assert.deepEqual(n.serverNames, ["danaco-server", "danaco-nexus"]);
});

test("filtry stanu i serwera oraz szukanie", () => {
  const { items } = m.reposNormalize(DANE);
  const ids = (lista) => lista.map((i) => i.id);
  assert.deepEqual(ids(m.reposFilter(items, { filtr: "stan:zmiany" })), ["app"]);
  assert.deepEqual(ids(m.reposFilter(items, { filtr: "stan:rozjazd" })), ["api"]);
  assert.deepEqual(ids(m.reposFilter(items, { filtr: "stan:bez-klonu" })), ["lib"]);
  assert.deepEqual(ids(m.reposFilter(items, { filtr: "stan:ci-nie" })), ["api"]);
  assert.deepEqual(ids(m.reposFilter(items, { filtr: "stan:otwarte-pr" })), ["app"]);
  assert.deepEqual(ids(m.reposFilter(items, { filtr: "stan:tylko-lokalne" })), ["lokalne"]);
  assert.deepEqual(ids(m.reposFilter(items, { filtr: "serwer:danaco-nexus" })), ["api"]);
  assert.deepEqual(ids(m.reposFilter(items, { q: "commit lib" })), ["lib"]);
  assert.deepEqual(ids(m.reposFilter(items, { q: "/n/api" })), ["api"]);
  assert.deepEqual(ids(m.reposFilter(items, { filtr: "stan:zle,serwer:..", q: "" })).sort(), ["api", "app", "lib", "lokalne"]);
});

test("filtr w adresie: odczyt i zapis", () => {
  assert.deepEqual(m.reposParseFilter("stan:rozjazd,serwer:danaco-nexus"), { stan: "rozjazd", serwer: "danaco-nexus" });
  assert.equal(m.reposFormatFilter({ stan: "zmiany", serwer: "danaco-server" }), "stan:zmiany,serwer:danaco-server");
  assert.equal(m.reposFormatFilter({ stan: "wszystkie", serwer: "wszystkie" }), "");
  assert.equal(m.reposParseSort("pr"), "pr");
  assert.equal(m.reposParseSort("x"), "nazwa");
});

test("sortowanie: nazwa, ostatnia zmiana, stan klonów, PR", () => {
  const { items } = m.reposNormalize(DANE);
  const ids = (lista) => lista.map((i) => i.id);
  assert.deepEqual(ids(m.reposSort(items, "nazwa")), ["api", "app", "lib", "lokalne"]);
  assert.equal(ids(m.reposSort(items, "wypchniecie"))[0], "app");
  assert.deepEqual(ids(m.reposSort(items, "stan")).slice(0, 2), ["api", "app"]);
  assert.equal(ids(m.reposSort(items, "pr"))[0], "app");
});

test("opcje filtrów i statystyki", () => {
  const n = m.reposNormalize(DANE);
  const opcje = m.reposFilterOptions(n.items, n.serverNames);
  assert.equal(opcje.stan.find((o) => o.wartosc === "zmiany").liczba, 1);
  assert.deepEqual(opcje.serwer.map((o) => [o.wartosc, o.liczba]), [["wszystkie", 4], ["danaco-server", 3], ["danaco-nexus", 1]]);
  assert.deepEqual(m.reposStats(n.items), { repositories: 4, clones: 4, dirty: 1, diverged: 1, openPrs: 2, ciFailed: 1 });
});

test("linki: Git, Eksplorator i Edytor klonu", () => {
  const c = klon("danaco-server", "/danaco-server/danaco-projects/x/repository");
  assert.equal(m.reposGitAddress("x", c), "#/git/x?katalog=" + encodeURIComponent("/danaco-server/danaco-projects/x/repository"));
  assert.equal(m.reposGitAddress("x", null), "#/git/x");
  assert.equal(m.reposExplorerAddress(c), "#/serwer/danaco-server/pliki/" + encodeURIComponent("/danaco-server/danaco-projects/x/repository"));
  assert.equal(m.reposEditorAddress(c), "#/serwer/danaco-server/edycja/" + encodeURIComponent("/danaco-server/danaco-projects/x/repository/README.md"));
  assert.equal(m.reposEditorAddress(Object.assign({}, c, { entry_file: null })), null);
  assert.equal(m.reposRepositoryAddress("danaco-nexus-1.0"), "#/repozytoria/danaco-nexus-1.0");
});

test("opis rozjazdu i stanów", () => {
  assert.equal(m.reposDivergenceText(klon("s", "/p", { ahead: 2, behind: 1 })), "+2 −1");
  assert.equal(m.reposDivergenceText(klon("s", "/p")), "zgodny");
  assert.equal(m.reposDivergenceText(klon("s", "/p", { upstream: null })), "bez upstreamu");
  assert.equal(m.reposDivergenceText(klon("s", "/p", { upstream: null, origin: null })), "bez origin");
  assert.equal(m.reposStateInfo("diverged").level, "krytyczne");
  assert.equal(m.reposStateInfo("nie-ma-takiego").label, "Nieznany");
  assert.equal(m.reposCiInfo({ state: "failure" }).label, "Nie przechodzi");
  assert.equal(m.reposCiInfo(null).label, "Brak CI");
  assert.equal(m.reposShortSha("0123456789abcdef"), "01234567");
  assert.equal(m.reposDetailTab("pr"), "pr");
  assert.equal(m.reposDetailTab("zle"), "przeglad");
  assert.equal(m.reposPullState({ draft: true }).label, "Szkic");
  for (const etykieta of [...m.REPOS_TABS, ...m.REPOS_SORTS, ...Object.values(m.REPOS_CLONE_STATE)].map((x) => x.label)) assert.ok(etykieta.split(" ").length <= 3, etykieta);
  for (const f of m.REPOS_STATE_FILTERS) assert.ok(f.label.split(" ").length <= 3, f.label);
});
