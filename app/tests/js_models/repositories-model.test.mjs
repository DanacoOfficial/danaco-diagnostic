// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu strony „Repozytoria” bez DOM: normalizacja (GitHub + klony), wymiary filtrów dla klocka listy, linki do Git, Edytora i Eksploratora, stan klonów i CI.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/repositories/repositories-model.js";
import { filterItems } from "../../template/common/list-state.js";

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

test("filtry z klocka listy: cechy, serwer klonu i szukanie", () => {
  const { items, serverNames } = m.reposNormalize(DANE);
  const config = { text: m.reposSearchText, dimensions: m.reposFilterDimensions(serverNames) };
  const ids = (stan) => filterItems(items, Object.assign({ q: "", filters: {} }, stan), config).map((i) => i.id);
  assert.deepEqual(ids({ filters: { zmiany: ["tak"] } }), ["app"]);
  assert.deepEqual(ids({ filters: { rozjazd: ["tak"] } }), ["api"]);
  assert.deepEqual(ids({ filters: { klon: ["tak"] } }), ["lib"]);
  assert.deepEqual(ids({ filters: { ci: ["tak"] } }), ["api"]);
  assert.deepEqual(ids({ filters: { pr: ["tak"] } }), ["app"]);
  assert.deepEqual(ids({ filters: { zrodlo: ["tak"] } }), ["lokalne"]);
  assert.deepEqual(ids({ filters: { "serwer-danaco-nexus": ["tak"] } }), ["api"]);
  assert.deepEqual(ids({ filters: { "serwer-danaco-server": ["tak"], zmiany: ["tak"] } }), ["app"]);
  assert.deepEqual(ids({ q: "commit lib" }), ["lib"]);
  assert.deepEqual(ids({ q: "commit" }).sort(), ["api", "app", "lib"]);
  assert.deepEqual(ids({ q: "/n/api" }), ["api"]);
});

test("wymiary serwerów mają bezpieczne identyfikatory, a opis z diakrytykami jest w tekście do szukania", () => {
  const wymiary = m.reposFilterDimensions(["danaco-server", "Serwer_Test.1"]);
  assert.deepEqual(wymiary.map((d) => d.id).slice(-2), ["serwer-danaco-server", "serwer-serwer-test-1"]);
  assert.ok(wymiary.every((d) => /^[a-z0-9-]{1,30}$/.test(d.id)));
  const item = m.reposNormalizeItem(repo("x", gh("x", { description: "Zażółć gęślą" }), []));
  assert.ok(m.reposSearchText(item).includes("zażółć gęślą"));
});

test("kolejność domyślna: nazwa; ranga stanu klonu porządkuje od najgorszego", () => {
  const { items } = m.reposNormalize(DANE);
  assert.deepEqual(m.reposByName(items).map((i) => i.id), ["api", "app", "lib", "lokalne"]);
  assert.ok(m.reposStateRank("diverged") < m.reposStateRank("dirty"));
  assert.ok(m.reposStateRank("dirty") < m.reposStateRank("clean"));
  assert.equal(m.reposStateRank("nie-ma"), -1);
});

test("statystyki sumują listę", () => {
  const n = m.reposNormalize(DANE);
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
  const wymiary = m.reposFilterDimensions(["danaco-server"]);
  for (const etykieta of [...m.REPOS_TABS, ...Object.values(m.REPOS_CLONE_STATE)].map((x) => x.label).concat(wymiary.map((d) => d.label), wymiary.flatMap((d) => d.options.map((o) => o.label)))) assert.ok(etykieta.split(" ").length <= 3, etykieta);
});
