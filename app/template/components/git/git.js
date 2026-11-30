// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { h, s } from "../../common/dom-tree.js";
import { ilosc, liczba, pobierz, tablica } from "../../common/formatting.js";
import { cyklTeraz } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { createResource, hasData, loadResource, resourceFreshness } from "../../common/resource-model.js";
import { routeAddress, topicLabelOfRoute } from "../../common/route-registry.js";
import { zParametrami, zmienParametryAdresu } from "../../common/routes.js";
import { kolejnoscSerwerow, wylaczony } from "../../common/servers.js";
import { serviceConnected } from "../../common/service-connection.js";
import { confirmAction } from "../confirm/confirm.js";
import { potwierdzAkcje, przygotujCzynnosc, wykonajPrzygotowana } from "../confirm-adapter/confirm-adapter.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { listaStopniowa } from "../stepped-list/stepped-list.js";
import { plakietka } from "../badge/badge.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { powiadom } from "../notification/notification.js";
import { KOMUNIKATY_BLEDOW } from "../repair-window/repair-window.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { wylogujLokalnie } from "../login/login.js";
import { GIT_ACTIONS, GIT_READS, gitRead } from "./git-api.js";
import {
  GIT_ACTION_LABELS, GIT_KIND_LABELS, GIT_KIND_TONES, GIT_LANE_COLORS, GIT_QUEUE_STATES, GIT_QUEUE_TONES, GIT_TABS, GIT_TRAILER,
  gitCanUndo, gitCloneDimensions, gitCloneText, gitCountsText, gitGraph, gitHighlight, gitIsProtected, gitJournalText, gitLanguage, gitParseRepoKey, gitQueueSteps, gitQueueTitle,
  gitRepoKey, gitShort, gitSideBySide, gitSortRepos, gitSuggestSubject, gitUnified, gitWithTrailer,
} from "./git-model.js";

/* ---------- Git: strona #/git (lista klonów obu serwerów) i #/git/<serwer>.<klon> (szczegóły, kolejka zatwierdzania) ----------
   Pakiet na żądanie „git”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „git”. Odczyty idą przez `gitRead` (odczyty `git-*` zarządzania
   serwerem) do zasobów `Resource` (stany ładowania i błędu rysuje `resource-state`), zmiany wyłącznie przez okno potwierdzenia `confirm` z akcjami `git-*` (czynność z hasłem, np. push do
   main, przechodzi przez adapter do dawnego okna akcji). Listy to `filter-list` z `data-table`, sekcje to `section`, fakty to `fact-list`. */
const GIT_LIST_MAX_AGE_MS = 60000;
const GIT_TAB_LABELS = { kolejka: "Do zatwierdzenia", zmiany: "Zmiany", historia: "Historia", galezie: "Gałęzie", porownanie: "Porównanie", czynnosci: "Czynności" };
const GIT_DIFF_ROWS = 600;
const GIT_HISTORY_PAGE = 25;

function gitResource() {
  const resource = createResource({ source: "manual" });
  resource.triedAt = 0;
  return resource;
}

const gitState = {
  lists: new Map(), repos: new Map(), messages: new Map(), diffMode: null, rejects: new Map(), compareBase: new Map(), openQueue: new Map(),
};

function gitRedraw() {
  if (app.trasa && (app.trasa.widok === "git" || app.trasa.widok === "git-repo")) odswiezWidok();
}

function gitHandleError(error) {
  if (error && error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
}

/* Odczyt do zasobu: bez ponownego pobierania w trakcie pobierania i dopóki ostatnia próba jest świeża (`maxAge`; bez `maxAge` — po jednej próbie, także nieudanej, do wymuszenia). */
function gitLoad(resource, server, read, parameters, force, maxAge) {
  if (!serviceConnected()) return Promise.resolve(resource);
  const busy = resource.state === "loading" || resource.state === "refreshing";
  if (busy && !force) return resource.pending || Promise.resolve(resource);
  if (!force && resource.triedAt && (maxAge === undefined || Date.now() - resource.triedAt < maxAge)) return Promise.resolve(resource);
  resource.triedAt = Date.now();
  return loadResource(resource, async () => {
    const result = await gitRead(server, read, parameters);
    if (result.ok) return result.data;
    gitHandleError(result.error);
    const error = new Error(result.error.text);
    error.code = result.error.code;
    throw error;
  }, { onChange: () => gitRedraw(), force: true });
}

function gitKeyed(map, key) {
  if (!map.has(key)) map.set(key, gitResource());
  return map.get(key);
}

function gitRepoState(key) {
  if (!gitState.repos.has(key)) {
    gitState.repos.set(key, { status: gitResource(), queue: gitResource(), branches: gitResource(), journal: gitResource(), history: new Map(), commits: new Map(), diffs: new Map(), compares: new Map(),
      historyLimit: GIT_HISTORY_PAGE, diffFull: false, diffRows: GIT_DIFF_ROWS, diffMode: null });
  }
  return gitState.repos.get(key);
}

/* Po zmianie w klonie (albo odświeżeniu) wszystko, co o nim wiadomo, jest nieaktualne: dane zostają na ekranie do czasu nowego odczytu. */
function gitInvalidate(key) {
  const repo = gitState.repos.get(key);
  if (repo) {
    for (const name of ["status", "queue", "branches", "journal"]) repo[name].triedAt = 0;
    repo.history.clear();
    repo.commits.clear();
    repo.diffs.clear();
    repo.compares.clear();
  }
  for (const list of gitState.lists.values()) list.triedAt = 0;
  gitRedraw();
}

function gitInvalidateAll() {
  for (const key of gitState.repos.keys()) gitInvalidate(key);
  for (const list of gitState.lists.values()) list.triedAt = 0;
  gitRedraw();
}

function gitServers() {
  return kolejnoscSerwerow().filter((name) => !wylaczony(pobierz(app.stan, "serwery", name)));
}

function gitRepoAddress(server, id, tab, parameters) {
  return zParametrami(routeAddress("git-repo", { repo: gitRepoKey(server, id) }), Object.assign({ karta: tab && tab !== "kolejka" ? tab : null }, parameters || {}));
}

function gitTone(tone) {
  return tone === "neutralne" ? "neutralna" : tone;
}

/* ---------- Okna potwierdzenia ---------- */
function gitContext(server, action, target, options) {
  return Object.assign({
    serwer: server, akcja: GIT_ACTIONS[action], cel: target, kicker: "Git", ostrzezenia: [], coSieStanie: [], fakty: [], ryzyko: { poziom: "niskie", powod: "ocena usługi diagnostyki." },
    cofniecie: "Opis cofnięcia poda usługa diagnostyki.", poSukcesie: (data) => gitAfterSuccess(server, target.repo, data),
  }, options);
}

/* Po udanej czynności: odczyty klonu są nieaktualne, a wynik weryfikacji skutku (rev-parse, ls-remote…) zostaje w powiadomieniu. */
function gitAfterSuccess(server, repo, data) {
  gitInvalidate(gitRepoKey(server, repo));
  const check = data && data.szczegoly && typeof data.szczegoly.weryfikacja === "string" ? data.szczegoly.weryfikacja : null;
  if (check) powiadom("Skutek sprawdzony: " + check + ".", "info");
}

function gitUndoWindow(server, repo, entryId) {
  potwierdzAkcje(gitContext(server, "reset", { repo, czynnosc: entryId }, {
    tytul: "Cofnąć czynność?", przycisk: "Cofnij czynność", tytulSukcesu: "Czynność cofnięta", tytulBledu: "Nie cofnięto czynności", ryzyko: { poziom: "srednie", powod: "przesuwa lokalną gałąź wstecz." },
    coSieStanie: ["Lokalna gałąź wróci do rewizji sprzed tej czynności."],
  }));
}

function gitFetchWindow(server, repo) {
  potwierdzAkcje(gitContext(server, "fetch", { repo }, {
    tytul: "Pobrać zmiany z GitHuba?", przycisk: "Pobierz", tytulSukcesu: "Zmiany pobrane", tytulBledu: "Nie pobrano zmian", coSieStanie: ["Git pobierze nowe commity i gałęzie z origin."],
    cofniecie: "Pobranie dopisuje tylko odnośniki zdalne w klonie.",
  }));
}

function gitCommitWindow(server, repo, files, message) {
  potwierdzAkcje(gitContext(server, "commit", { repo, pliki: files, wiadomosc: message }, {
    tytul: "Zatwierdzić zaznaczone pliki?", przycisk: "Zatwierdź", tytulSukcesu: "Zatwierdzono. Cofniesz to w karcie „Czynności”", tytulBledu: "Nie zatwierdzono",
    coSieStanie: ["Zaznaczone pliki zostaną zatwierdzone jednym commitem z podaną wiadomością (" + GIT_TRAILER + ")."],
    fakty: [["Serwer", server], ["Pliki", String(files.length)]], cofniecie: "Przycisk „Cofnij” w historii czynności przywraca gałąź, dopóki commit nie został wypchnięty.",
  }));
}

function gitMergeWindow(server, repo, branch) {
  potwierdzAkcje(gitContext(server, "merge", { repo, galaz: branch }, {
    tytul: "Scalić " + branch + " do głównej?", przycisk: "Scal", tytulSukcesu: "Gałąź scalona. Cofniesz to w karcie „Czynności”", tytulBledu: "Nie scalono gałęzi", ryzyko: { poziom: "srednie", powod: "zmienia lokalną gałąź główną." },
    coSieStanie: ["Lokalna gałąź główna przesunie się do końca gałęzi " + branch + " (fast-forward)."], cofniecie: "Przycisk „Cofnij” w historii czynności przywraca gałąź główną.",
  }));
}

function gitPushWindow(server, repo, branch) {
  const protectedBranch = gitIsProtected(branch);
  potwierdzAkcje(gitContext(server, "push", { repo, galaz: branch }, {
    tytul: "Wypchnąć " + branch + " do GitHuba?", przycisk: "Wypchnij", tytulSukcesu: "Gałąź wypchnięta", tytulBledu: "Nie wypchnięto gałęzi",
    ryzyko: { poziom: protectedBranch ? "wysokie" : "niskie", powod: protectedBranch ? "gałąź chroniona, z której powstają wydania." : "push tylko dodaje commity." },
    coSieStanie: ["Commity gałęzi trafią na GitHub bez nadpisywania historii (bez --force)."], cofniecie: "Nie przez panel: błąd poprawia się commitem odwracającym.",
  }));
}

function gitRevertWindow(server, repo, revision) {
  potwierdzAkcje(gitContext(server, "revert", { repo, rewizja: revision }, {
    tytul: "Cofnąć commit nowym commitem?", przycisk: "Cofnij commit", tytulSukcesu: "Commit cofnięty. Cofniesz to w karcie „Czynności”", tytulBledu: "Nie cofnięto commitu",
    coSieStanie: ["Na bieżącej gałęzi powstanie commit odwracający zmiany wskazanego commitu."], cofniecie: "Przycisk „Cofnij” w historii czynności przywraca gałąź sprzed cofnięcia.",
  }));
}

function gitRejectWindow(server, repo, item, comment) {
  potwierdzAkcje(gitContext(server, "reject", { repo, galaz: item.galaz, rewizja: item.rewizja, komentarz: comment }, {
    tytul: "Odrzucić gałąź " + item.galaz + "?", przycisk: "Odrzuć", tytulSukcesu: "Gałąź odrzucona", tytulBledu: "Nie odrzucono gałęzi",
    coSieStanie: ["Gałąź dostanie oznaczenie „odrzucona” z komentarzem dla agenta."], cofniecie: "Oznaczenie można zdjąć przyciskiem „Cofnij odrzucenie”.",
  }));
}

function gitUnrejectWindow(server, repo, branch) {
  potwierdzAkcje(gitContext(server, "unreject", { repo, galaz: branch }, {
    tytul: "Cofnąć odrzucenie gałęzi?", przycisk: "Cofnij odrzucenie", tytulSukcesu: "Odrzucenie cofnięte", tytulBledu: "Nie cofnięto odrzucenia",
    coSieStanie: ["Oznaczenie i komentarz dla agenta zostaną usunięte."], cofniecie: "Gałąź można odrzucić ponownie.",
  }));
}

/* Pobranie zmian do zaznaczonych klonów jedną czynnością: jedno okno, po błędach zostaje otwarte, a ponowienie dotyczy tylko nieudanych. */
function gitFetchSeries(rows) {
  let remaining = rows.slice();
  const names = (list, limit) => list.slice(0, limit).join(", ") + (list.length > limit ? " … i " + (list.length - limit) + " kolejnych" : "");
  confirmAction({
    verb: "Pobierz", title: "Pobrać zmiany z GitHuba do klonów (" + rows.length + ")?", target: ilosc(rows.length, "klon", "klony", "klonów"), facts: [["Obejmie (" + rows.length + ")", names(rows.map((r) => r.nazwa + " · " + r.serwer), 12)]],
    risk: { level: "niskie", reason: "Git pobierze nowe commity i gałęzie z origin do każdego zaznaczonego klonu. Pobranie dopisuje tylko odnośniki zdalne; lokalne gałęzie zostają bez zmian." }, reversible: { value: "yes", note: "Pobranie dopisuje tylko odnośniki zdalne; lokalne gałęzie zostają bez zmian." },
    onConfirm: async () => {
      const failures = [];
      for (const row of remaining.slice()) {
        const context = { serwer: row.serwer, akcja: GIT_ACTIONS.fetch, cel: { repo: row.id } };
        try {
          const prepared = await przygotujCzynnosc(context);
          if (!prepared.ok) throw new Error(prepared.blad.tekst);
          await wykonajPrzygotowana(context, prepared);
        } catch (error) {
          failures.push({ row, message: String(error && error.message ? error.message : error) });
        }
      }
      remaining = failures.map((f) => f.row);
      gitInvalidateAll();
      cyklTeraz();
      if (failures.length) throw new Error(names(failures.map((f) => f.row.nazwa + ": " + f.message), 4) + ". Ponowienie obejmie tylko nieudane (" + failures.length + ")");
    },
  }).then((ok) => {
    if (!ok) return;
    powiadom("Pobrano zmiany do klonów: " + rows.length + ".", "ok");
    const clear = document.querySelector('[data-table="git-klony"] [data-akcja="table-clear-selection"]');
    if (clear) clear.click();
  });
}

/* ---------- Wspólne elementy ---------- */
function gitPlaceholder(resource, what, retry, key) {
  if (hasData(resource)) return null;
  return resourceView(resource, { key, what, height: 160, onRetry: retry });
}

function gitKindBadge(kind, key) {
  return plakietka(gitTone(GIT_KIND_TONES[kind] || "neutralna"), GIT_KIND_LABELS[kind] || kind, null, key);
}

function gitChangesCell(counts) {
  if (!counts) return null;
  if (!counts.razem) return plakietka("ok", "Czysto", "Brak niezatwierdzonych zmian.");
  return plakietka(counts.konflikty ? "krytyczne" : "uwaga", gitCountsText(counts), "Zmiany w drzewie roboczym klonu.");
}

function gitDivergence(row) {
  if (row.przed_upstream === null || row.przed_upstream === undefined) return null;
  if (!row.przed_upstream && !row.za_upstream) return h("span", { klasa: "git-rozjazd", opis: "Gałąź jest taka sama jak jej zdalny odpowiednik." }, "=");
  return h("span", { klasa: "git-rozjazd", opis: "Commity przed zdalnym odpowiednikiem (↑) i za nim (↓)." }, (row.przed_upstream ? "↑" + row.przed_upstream : "") + (row.za_upstream ? " ↓" + row.za_upstream : ""));
}

function gitCommitLine(commit) {
  return h("span", { klasa: "git-commit-wiersz" }, h("code", { klasa: "git-skrot" }, gitShort(commit.rewizja)), " ", commit.temat);
}

/* Przycisk czynności: nieaktywny (aria-disabled) z powodem w powiadomieniu po kliknięciu; `id` trafia do `data-akcja`, po którym szukają go testy. */
function gitButton(id, text, description, onClick, options) {
  const o = options || {};
  const enabled = o.enabled !== false;
  return h("button", {
    type: "button", klasa: ["button", o.small === false ? null : "button-maly", o.variant || (o.small === false ? null : "button-obrys")], klucz: "przycisk|" + id, "data-akcja": id, opis: description || null,
    "aria-disabled": enabled ? null : "true", "aria-pressed": o.pressed === undefined ? null : (o.pressed ? "true" : "false"),
    onclick: () => { if (enabled) onClick(); else powiadom(o.reason || "Ta czynność jest teraz niedostępna.", "info"); },
  }, text);
}

function gitFactItems(rows) {
  return rows.filter(Boolean).map((r) => ({ id: r[0], label: r[0], value: r[1] }));
}

/* ---------- Różnice plików ---------- */
function gitCodeCell(text, language, parts) {
  if (parts) return h("span", { klasa: "git-kod" }, parts.map((p) => (p.zm ? h("mark", { klasa: "git-zm", "data-git": "zm" }, p.x) : p.x)));
  return h("span", { klasa: "git-kod" }, gitHighlight(text, language).map((p) => (p.typ ? h("span", { klasa: "git-sk-" + p.typ }, p.x) : p.x)));
}

function gitNumber(value) {
  return h("span", { klasa: "git-nr", "aria-hidden": "true" }, value === null || value === undefined ? "" : String(value));
}

function gitDiffRowsSide(lines, language, limit) {
  const rows = gitSideBySide(lines);
  return rows.slice(0, limit).map((w, i) => {
    if (w.typ === "pominiete") return h("div", { klasa: "git-diff-wiersz git-diff-pominiete", klucz: "d|" + i, "data-wiersz": "pominiete" }, h("span", { klasa: "git-diff-pominiete-tekst" }, "… " + ilosc(w.ukryte, "niezmieniony wiersz", "niezmienione wiersze", "niezmienionych wierszy") + " …"));
    const left = w.lewy;
    const right = w.prawy;
    return h("div", { klasa: ["git-diff-wiersz", "git-diff-" + w.typ], klucz: "d|" + i, "data-wiersz": w.typ },
      h("div", { klasa: ["git-diff-polowa", left && w.typ !== "bez-zmian" && "git-diff-stara"], "data-strona": left && w.typ !== "bez-zmian" ? "stara" : null }, gitNumber(left && left.s), left ? gitCodeCell(left.x, language, w.para && w.para.stary) : null),
      h("div", { klasa: ["git-diff-polowa", right && w.typ !== "bez-zmian" && "git-diff-nowa"], "data-strona": right && w.typ !== "bez-zmian" ? "nowa" : null }, gitNumber(right && right.n), right ? gitCodeCell(right.x, language, w.para && w.para.nowy) : null));
  });
}

function gitDiffRowsUnified(lines, language, limit) {
  const rows = gitUnified(lines);
  return rows.slice(0, limit).map((w, i) => {
    if (w.typ === "pominiete") return h("div", { klasa: "git-diff-wiersz git-diff-pominiete", klucz: "u|" + i, "data-wiersz": "pominiete" }, h("span", { klasa: "git-diff-pominiete-tekst" }, "… " + ilosc(w.ukryte, "niezmieniony wiersz", "niezmienione wiersze", "niezmienionych wierszy") + " …"));
    const mark = w.typ === "dodanie" ? "+" : w.typ === "usuniecie" ? "−" : " ";
    return h("div", { klasa: ["git-diff-wiersz git-diff-scalony", "git-diff-" + w.typ], klucz: "u|" + i, "data-wiersz": w.typ },
      gitNumber(w.linia.s), gitNumber(w.linia.n), h("span", { klasa: "git-znak", "aria-hidden": "true", "data-git": "znak" }, mark), gitCodeCell(w.linia.x, language, w.para));
  });
}

function gitDiffMode(repoState) {
  if (repoState.diffMode) return repoState.diffMode;
  return window.matchMedia && window.matchMedia("(max-width: 900px)").matches ? "scalony" : "obok";
}

/* Różnica jednego pliku: nagłówek z liczbami, przełączniki „Obok siebie / Scalony” i „Cały plik”, wiersze z podświetleniem (składnia i zmiany w wierszu). */
function gitDiffBlock(key, repoState, resource, path, retry, extra) {
  const state = gitPlaceholder(resource, "różnicę pliku", retry, "git|diff|" + path);
  const mode = gitDiffMode(repoState);
  const head = (d) => h("div", { klasa: "git-diff-naglowek", klucz: "dn|" + path },
    h("code", { klasa: "git-sciezka" }, path), d ? [plakietka("ok", "+" + liczba(d.dodane, 0), "Dodane wiersze."), plakietka("krytyczne", "−" + liczba(d.usuniete, 0), "Usunięte wiersze.")] : null, extra || null,
    d && d.rodzaj !== "binarny" && d.rodzaj !== "bez-zmian" ? h("span", { klasa: "git-diff-przelaczniki", klucz: "dp|" + path },
      ["obok", "scalony"].map((m) => gitButton("diff-" + m, m === "obok" ? "Obok siebie" : "Scalony", m === "obok" ? "Stary i nowy tekst w dwóch kolumnach." : "Jeden strumień wierszy ze znakami + i −.",
        () => { repoState.diffMode = m; odswiezWidok(); }, { pressed: mode === m })),
      gitButton("diff-caly", "Cały plik", "Pokazuje cały plik zamiast samych zmian z trzema wierszami kontekstu.", () => { repoState.diffFull = !repoState.diffFull; repoState.diffs.clear(); odswiezWidok(); }, { pressed: repoState.diffFull })) : null);
  if (state) return h("div", { klasa: "git-diff-opakowanie", klucz: "do|" + path, "data-git": "roznica" }, head(null), state);
  const d = resource.data;
  if (d.rodzaj === "binarny") return h("div", { klasa: "git-diff-opakowanie", klucz: "do|" + path, "data-git": "roznica" }, head(d), komunikat("info", "Plik binarny — różnicy nie pokazuję.", null));
  if (d.rodzaj === "bez-zmian" || !d.wiersze.length) return h("div", { klasa: "git-diff-opakowanie", klucz: "do|" + path, "data-git": "roznica" }, head(d), pustyKomunikat("Brak zmian w tym pliku."));
  const language = gitLanguage(path);
  const rows = mode === "obok" ? gitDiffRowsSide(d.wiersze, language, repoState.diffRows) : gitDiffRowsUnified(d.wiersze, language, repoState.diffRows);
  const total = (mode === "obok" ? gitSideBySide(d.wiersze) : gitUnified(d.wiersze)).length;
  return h("div", { klasa: "git-diff-opakowanie", klucz: "do|" + path, "data-git": "roznica" },
    head(d),
    h("div", { klasa: ["git-diff", "git-diff-" + mode], klucz: "dr|" + path + "|" + mode, tabindex: "0", rola: "region", "aria-label": "Różnica pliku " + path, "data-git": "diff", "data-tryb": mode }, rows),
    total > rows.length ? gitButton("diff-wiecej", "Pokaż kolejne", "Pokazuje następne wiersze różnicy (" + (total - rows.length) + " ukrytych).", () => { repoState.diffRows += GIT_DIFF_ROWS; odswiezWidok(); }) : null);
}

function gitLoadDiff(server, repo, repoState, path, source, extra) {
  const key = [source, path, extra.rewizja || "", extra.baza || "", extra.glowa || "", repoState.diffFull ? "pelny" : "zmiany"].join("|");
  const resource = gitKeyed(repoState.diffs, key);
  const parameters = Object.assign({ repo, sciezka: path, zrodlo: source, kontekst: repoState.diffFull ? null : 3 }, extra);
  gitLoad(resource, server, GIT_READS.diff, parameters, false);
  return { resource, retry: () => gitLoad(resource, server, GIT_READS.diff, parameters, true) };
}

/* ---------- Lista klonów: #/git ---------- */
function gitEnsureLists(force) {
  for (const server of gitServers()) {
    if (!gitState.lists.has(server)) gitState.lists.set(server, gitResource());
    gitLoad(gitState.lists.get(server), server, GIT_READS.list, {}, !!force, GIT_LIST_MAX_AGE_MS);
  }
}

function gitListRows() {
  const rows = [];
  for (const server of gitServers()) {
    const resource = gitState.lists.get(server);
    if (resource && resource.data) for (const row of tablica(resource.data.repozytoria)) rows.push(Object.assign({}, row, { serwer: server }));
  }
  return rows;
}

function gitQueueSection(rows) {
  const pending = rows.filter((r) => r.oczekuje > 0);
  if (!pending.length) return section({ key: "git-oczekuje", title: "Oczekuje na zatwierdzenie", subtitle: "Nic nie czeka na zatwierdzenie." },
    pustyKomunikat("Wszystkie commity i gałęzie agentów są zatwierdzone albo nie ma ich w klonach."));
  return section({ key: "git-oczekuje", title: "Oczekuje na zatwierdzenie", subtitle: ilosc(pending.reduce((n, r) => n + r.oczekuje, 0), "pozycja", "pozycje", "pozycji") + " w " + ilosc(pending.length, "klonie", "klonach", "klonach") + "." },
    h("ul", { klasa: "git-oczekuje", klucz: "git|oczekuje|lista" }, pending.map((r) => h("li", { klucz: "oczekuje|" + r.serwer + "|" + r.id, "data-klon": r.serwer + "." + r.id },
      h("a", { klasa: "git-oczekuje-nazwa", href: gitRepoAddress(r.serwer, r.id, "kolejka") }, r.nazwa), h("span", { klasa: "przyciszone" }, r.serwer + " · " + (r.galaz || "—")),
      plakietka("uwaga", ilosc(r.oczekuje, "pozycja", "pozycje", "pozycji"), null),
      h("a", { klasa: "button button-maly button-obrys", href: gitRepoAddress(r.serwer, r.id, "kolejka"), opis: "Otwiera kolejkę zatwierdzania tego klonu." }, "Otwórz")))));
}

/* Wiersze tabeli klonów to { id: „<serwer>.<klon>”, r: wiersz listy }: pole `id` wiersza tabeli nie może zasłonić identyfikatora klonu. */
function gitCloneColumns() {
  return [
    { id: "klon", label: "Klon", priority: 1, main: true, sortable: true, value: (w) => w.r.nazwa,
      render: ({ r }) => h("span", { klasa: "git-komorka" }, h("a", { klasa: "git-link", href: gitRepoAddress(r.serwer, r.id, r.oczekuje ? "kolejka" : "zmiany"), "data-akcja": "clone-open" }, r.nazwa),
        h("span", { klasa: "git-podpis", opis: r.sciezka }, r.rodzaj_opis + (r.konto ? " · " + r.konto : ""))) },
    { id: "serwer", label: "Serwer", priority: 2, sortable: true, value: (w) => w.r.serwer, render: ({ r }) => r.serwer },
    { id: "galaz", label: "Gałąź", priority: 2, value: (w) => w.r.galaz, render: ({ r }) => (r.blad ? plakietka("krytyczne", "Błąd odczytu", r.blad) : (r.galaz ? h("code", null, r.galaz) : plakietka("uwaga", "Głowa odłączona", "Klon nie jest na żadnej gałęzi."))) },
    { id: "zmiany", label: "Zmiany", priority: 1, sortable: true, numeric: true, value: (w) => (w.r.zmiany ? w.r.zmiany.razem : null), render: ({ r }) => (r.blad ? null : gitChangesCell(r.zmiany)) },
    { id: "rozjazd", label: "Rozjazd", priority: 3, numeric: true, render: ({ r }) => gitDivergence(r) },
    { id: "oczekuje", label: "Oczekuje", priority: 1, sortable: true, numeric: true, value: (w) => w.r.oczekuje, render: ({ r }) => (r.oczekuje ? plakietka("uwaga", String(r.oczekuje), "Pozycje czekające na zatwierdzenie.") : "0") },
    { id: "commit", label: "Ostatni commit", priority: 3, render: ({ r }) => (r.glowa ? h("span", { klasa: "git-komorka" }, r.glowa.temat, h("span", { klasa: "git-podpis" }, r.glowa.autor + " · " + (czasZWiekiem(r.glowa.czas) || ""))) : null) },
  ];
}

function gitClonesSection(rows) {
  const items = gitSortRepos(rows);
  return section({ key: "git-klony", title: "Klony", subtitle: ilosc(rows.length, "klon", "klony", "klonów") + " na obu serwerach." },
    filterList({
      key: "git-lista", items, label: "Filtry klonów", step: 25, text: gitCloneText, dimensions: gitCloneDimensions(rows), emptyText: "Nie znaleziono klonów git na tych serwerach.",
      render: (visible) => dataTable({
        key: "git-klony", label: "Klony git", rows: visible.map((r) => ({ id: r.serwer + "." + r.id, r })), columns: gitCloneColumns(), rowLabel: (w) => w.r.nazwa, select: true, emptyText: "Żaden klon nie pasuje do filtrów.",
        bulk: (chosen) => gitButton("bulk-fetch", "Pobierz zmiany", "Pobiera zmiany z GitHuba do zaznaczonych klonów (jedno okno potwierdzenia dla wszystkich).", () => gitFetchSeries(chosen.map((w) => w.r))),
        actions: ({ r }) => ({ main: { label: "Otwórz", icon: "szewron", rowClick: true, href: gitRepoAddress(r.serwer, r.id, r.oczekuje ? "kolejka" : "zmiany"), opis: "Otwiera stronę klonu." },
          more: [{ id: "clone-fetch", label: "Pobierz zmiany", opis: "Pobiera zmiany z GitHuba do tego klonu, po potwierdzeniu.", onclick: () => gitFetchWindow(r.serwer, r.id) }] }),
      }),
    }));
}

function gitWaiting(key) {
  const resource = gitResource();
  resource.state = "loading";
  return resourceView(resource, { key, what: "klony", height: 160 });
}

export function gitListView() {
  const connected = serviceConnected();
  const servers = gitServers();
  const loaded = servers.map((name) => gitState.lists.get(name)).filter(Boolean);
  const base = {
    tytul: "Git", kicker: topicLabelOfRoute("git"), h1: "Git", lead: "Klony projektów i agentów na obu serwerach: zmiany, historia i zatwierdzanie commitów.",
    refresh: () => gitEnsureLists(true), freshness: { at: loaded.length ? Math.min(...loaded.map((r) => r.fetchedAt || Date.now())) : null, source: "manual", connected },
  };
  if (!connected) return Object.assign(base, { tresc: [komunikat("info", "Git jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  gitEnsureLists(false);
  const rows = gitListRows();
  const failed = servers.filter((name) => gitState.lists.get(name) && gitState.lists.get(name).state === "error");
  const waiting = servers.some((name) => !gitState.lists.get(name) || !hasData(gitState.lists.get(name)) && gitState.lists.get(name).state !== "error");
  const notices = failed.map((name) => komunikat("uwaga", "Serwer " + name + ": " + gitState.lists.get(name).error.message, null));
  const pendingTotal = rows.reduce((n, r) => n + (r.oczekuje || 0), 0);
  const dirty = rows.filter((r) => r.czysto === false).length;
  return Object.assign(base, {
    skrot: kartaSkrotu([["Klony", String(rows.length)], ["Ze zmianami", String(dirty)], ["Oczekuje", String(pendingTotal)], ["Serwery", servers.join(", ")]], "W skrócie"),
    tresc: [
      notices,
      waiting && !rows.length ? gitWaiting("git|lista|ladowanie") : null,
      rows.length || !waiting ? [gitQueueSection(rows), gitClonesSection(rows)] : null,
    ],
  });
}

/* ---------- Klon: #/git/<serwer>.<klon> ---------- */
function gitQueueItemSection(server, repo, item, queue) {
  const view = gitState.openQueue;
  const keyOpen = server + "." + repo + "|" + item.id;
  const open = view.get(keyOpen) === true;
  const state = gitState.repos.get(gitRepoKey(server, repo));
  const steps = gitQueueSteps(item).map((step) => {
    const run = () => {
      if (step.id === "commit") { location.hash = gitRepoAddress(server, repo, "zmiany"); return; }
      if (step.id === "merge") gitMergeWindow(server, repo, item.galaz);
      else if (step.id === "push") gitPushWindow(server, repo, item.galaz);
      else if (step.id === "unreject") gitUnrejectWindow(server, repo, item.galaz);
      else if (step.id === "reject") gitRejectPrompt(server, repo, item);
    };
    const descriptions = { commit: "Przechodzi do listy zmian, gdzie wybierasz pliki i wiadomość commitu.", merge: "Przesuwa lokalną gałąź główną do końca tej gałęzi (fast-forward) po potwierdzeniu.",
      push: "Wysyła gałąź na GitHub po potwierdzeniu; push do gałęzi chronionej wymaga hasła.", reject: "Oznacza gałąź jako odrzuconą z komentarzem dla agenta.", unreject: "Zdejmuje oznaczenie „odrzucona”." };
    return gitButton("queue-" + step.id, step.tekst, descriptions[step.id], run, { variant: step.id === "merge" || step.id === "commit" ? "button" : "button-obrys" });
  });
  const facts = item.typ === "zmiany" ? [] : [
    ["Koniec gałęzi", gitShort(item.rewizja)], ["Commity", ilosc(item.commity, "commit", "commity", "commitów") + " przed " + queue.baza], item.za_baza ? ["Za gałęzią główną", ilosc(item.za_baza, "commit", "commity", "commitów")] : null,
    ["GitHub", item.typ === "glowna" ? "niewypchnięta" : (item.wypchnieta ? "wypchnięta" : (item.lokalna ? "tylko lokalnie (" + ilosc(item.przed_zdalna, "commit", "commity", "commitów") + " do wysłania)" : "tylko zdalnie"))],
    item.autor ? ["Ostatni autor", item.autor + " · " + (czasZWiekiem(item.czas) || "")] : null,
  ].filter(Boolean);
  return section({ key: "git-q-" + item.id, title: gitQueueTitle(item), subtitle: item.temat || null },
    h("div", { klasa: "git-pozycja-pasek", klucz: "git|q|pasek|" + item.id },
      plakietka(gitTone(GIT_QUEUE_TONES[item.stan] || "neutralna"), GIT_QUEUE_STATES[item.stan] || item.stan, item.stan === "wymaga-rebase" ? "Gałąź nie zawiera najnowszej gałęzi głównej; agent musi ją zaktualizować (rebase)." : null),
      item.typ === "zmiany" ? gitChangesCell(item.liczby) : null, steps),
    item.komentarz ? komunikat("uwaga", "Komentarz dla agenta: " + item.komentarz, null) : null,
    facts.length ? factList({ key: "git-q-" + item.id, label: "Fakty: " + gitQueueTitle(item), items: gitFactItems(facts) }) : null,
    item.typ === "zmiany" ? null : h("div", { klasa: "git-podglad-przelacznik", klucz: "git|q|podglad|" + item.id },
      gitButton("queue-podglad", open ? "Ukryj zmiany" : "Podgląd zmian", "Pokazuje commity i pliki tej gałęzi względem gałęzi głównej.", () => { view.set(keyOpen, !open); odswiezWidok(); }, { pressed: open })),
    open && state ? gitComparePanel(server, repo, state, queue.baza, item.ref, "q|" + item.id) : null);
}

function gitRejectPrompt(server, repo, item) {
  const key = server + "." + repo + "|" + item.id;
  if (gitState.rejects.get(key) === undefined) gitState.rejects.set(key, "");
  else gitState.rejects.delete(key);
  odswiezWidok();
}

function gitRejectForms(server, repo, queue) {
  const forms = [];
  for (const item of queue.pozycje) {
    const key = server + "." + repo + "|" + item.id;
    if (!gitState.rejects.has(key)) continue;
    const text = gitState.rejects.get(key);
    forms.push(section({ key: "git-odrzuc-" + item.id, title: "Odrzucić gałąź " + item.galaz + "?", subtitle: "Komentarz zobaczy agent, który pracuje na tej gałęzi." },
      h("div", { klasa: "field", klucz: "git|odrzuc|pole|" + item.id },
        h("label", { for: "git-odrzuc-" + item.id }, "Komentarz dla agenta"),
        h("textarea", { id: "git-odrzuc-" + item.id, klasa: "git-pole-tekst", rows: "3", wartosc: text, maxlength: "2000", oninput: (e) => { gitState.rejects.set(key, e.target.value); } })),
      h("div", { klasa: "git-pozycja-pasek", klucz: "git|odrzuc|pasek|" + item.id },
        gitButton("reject-next", "Dalej…", "Otwiera okno potwierdzenia odrzucenia.", () => {
          const comment = String(gitState.rejects.get(key) || "").trim();
          if (!comment) return;
          gitRejectWindow(server, repo, item, comment);
        }, { variant: "przycisk" }),
        gitButton("reject-cancel", "Anuluj", "Zamyka formularz bez odrzucania.", () => { gitState.rejects.delete(key); odswiezWidok(); }))));
  }
  return forms;
}

function gitQueueTab(server, repo, state) {
  const note = gitPlaceholder(state.queue, "kolejkę", () => gitLoad(state.queue, server, GIT_READS.queue, { repo }, true), "git|kolejka");
  if (note) return [note];
  const queue = state.queue.data;
  const parts = [];
  if (queue.operacja) parts.push(komunikat("uwaga", "W klonie trwa operacja git (" + queue.operacja + "), więc zatwierdzanie jest wstrzymane do jej zakończenia.", null));
  if (!queue.baza) parts.push(komunikat("info", "Klon nie ma gałęzi głównej ani origin/main — liczby commitów nie da się policzyć.", null));
  if (!queue.pozycje.length) parts.push(section({ key: "git-kolejka-pusta", title: "Oczekuje na zatwierdzenie" },
    pustyKomunikat("Nic nie czeka na zatwierdzenie w tym klonie" + (queue.baza ? " (względem " + queue.baza + ")" : "") + ".")));
  // Pierwsze 5 pozycji kolejki, reszta przez wspólne „Pokaż kolejne” (strona klonu nie przekracza 3500 px).
  const items = listaStopniowa({ klucz: "git-kolejka-" + server + "." + repo, elementy: queue.pozycje, start: 5, krok: 5, buduj: (widoczne) => widoczne.map((item) => gitQueueItemSection(server, repo, item, queue)) });
  return parts.concat(gitRejectForms(server, repo, queue), items);
}

/* Formularz commitu w pasku działań zbiorczych tabeli zmian: wiadomość, podpowiedź stopki i przycisk „Zatwierdź zaznaczone…”. */
function gitCommitForm(server, repo, status, message, selected) {
  // Uzgadnianie widoku nie zmienia wartości istniejącego pola, więc zmiana podpowiedzi tworzy pole od nowa (inny klucz); wpisany przez użytkownika tekst nigdy nie jest nadpisywany.
  if (!message.touched) {
    const suggestion = gitSuggestSubject(selected);
    if (suggestion !== message.text) { message.text = suggestion; message.version += 1; }
  }
  const conflict = selected.find((c) => c.rodzaj === "konflikt");
  const blocked = status.operacja ? "W klonie trwa operacja git (" + status.operacja + ")." : (!status.galaz ? "Klon nie jest na żadnej gałęzi."
    : (conflict ? "Plik " + conflict.sciezka + " ma nierozwiązany konflikt." : (!message.text.trim() ? "Wpisz wiadomość commitu." : null)));
  return h("div", { klasa: "git-formularz", klucz: "git|commit|formularz" },
    h("div", { klasa: "field", klucz: "git|commit|pole" },
      h("label", { for: "git-wiadomosc" }, "Wiadomość commitu"),
      h("textarea", { id: "git-wiadomosc", klucz: "git|msg|" + message.version, klasa: "git-pole-tekst", rows: "4", wartosc: message.text, maxlength: "3000", oninput: (e) => { message.text = e.target.value; message.touched = true; } }),
      h("p", { klasa: "field-podpowiedz" }, "Usługa dopisze na końcu wiersz: " + GIT_TRAILER)),
    gitButton("commit", "Zatwierdź zaznaczone…", "Otwiera okno potwierdzenia z listą plików, wiadomością i gałęzią. Commit powstaje dopiero po potwierdzeniu.",
      () => gitCommitWindow(server, repo, selected.map((c) => c.sciezka), gitWithTrailer(message.text)), { variant: "button", small: false, enabled: !blocked, reason: blocked || "" }));
}

/* Zmiany: lista plików z zaznaczaniem (formularz commitu w pasku zbiorczym) i różnica wybranego pliku. */
function gitChangesTab(server, repo, state, t) {
  const note = gitPlaceholder(state.status, "zmiany", () => gitLoad(state.status, server, GIT_READS.status, { repo }, true), "git|zmiany");
  if (note) return [note];
  const status = state.status.data;
  const key = gitRepoKey(server, repo);
  if (!gitState.messages.has(key)) gitState.messages.set(key, { text: "", touched: false, version: 0 });
  const message = gitState.messages.get(key);
  const wanted = t.parametry && t.parametry.panel ? t.parametry.panel : null;
  const rows = status.zmiany.map((c) => ({ id: c.sciezka, c }));
  const list = section({ key: "git-zmiany", title: "Zmiany w klonie", subtitle: status.galaz ? "Gałąź " + status.galaz + " · " + gitCountsText(status.liczby) : "Głowa odłączona" },
    status.obcieto ? komunikat("uwaga", "Lista jest obcięta: klon ma bardzo dużo zmian.", null) : null,
    status.zmiany.length ? [dataTable({
      key: "git-zmiany", label: "Zmienione pliki", rows, rowLabel: (r) => r.c.sciezka, select: true, emptyText: "Brak zmian.",
      columns: [
        { id: "plik", label: "Plik", priority: 1, main: true, render: (r) => h("span", { klasa: "git-komorka" }, h("a", { klasa: "git-link", href: gitRepoAddress(server, repo, "zmiany", { panel: r.c.sciezka }), "data-akcja": "plik-roznicy", opis: "Pokazuje różnicę tego pliku pod listą." }, r.c.sciezka),
          r.c.poprzednia ? h("span", { klasa: "git-podpis" }, "z " + r.c.poprzednia) : null) },
        { id: "rodzaj", label: "Rodzaj", priority: 1, render: (r) => gitKindBadge(r.c.rodzaj) },
        { id: "indeks", label: "Indeks", priority: 3, render: (r) => (r.c.w_indeksie ? plakietka("info", "W indeksie", "Zmiana jest już dodana do indeksu git.") : "—") },
        { id: "zmiany", label: "Wiersze", priority: 2, numeric: true, render: (r) => (r.c.dodane === null || r.c.dodane === undefined ? "—" : h("span", null, h("span", { klasa: "git-dodane" }, "+" + r.c.dodane), " ", h("span", { klasa: "git-usuniete" }, "−" + r.c.usuniete))) },
      ],
      bulk: (chosen) => gitCommitForm(server, repo, status, message, chosen.map((r) => r.c)),
    }), h("p", { klasa: "przyciszone k-maly", klucz: "git|zmiany|podpowiedz" }, "Zaznacz pliki, aby wpisać wiadomość i zatwierdzić je jednym commitem.")] : pustyKomunikat("Klon nie ma niezatwierdzonych zmian."));
  const parts = [list];
  if (wanted && status.zmiany.some((c) => c.sciezka === wanted)) {
    const diff = gitLoadDiff(server, repo, state, wanted, "robocze", {});
    parts.push(section({ key: "git-roznica", title: "Różnica pliku" }, gitDiffBlock(key, state, diff.resource, wanted, diff.retry)));
  } else if (wanted) parts.push(komunikat("info", "Plik " + wanted + " nie ma już niezatwierdzonych zmian.", null));
  return parts;
}

/* Wykres gałęzi: jeden rząd SVG na commit (tory, punkt, połączenia scaleń). */
function gitGraphCell(row, width) {
  const lane = 14;
  const height = 56;
  const mid = height / 2;
  const x = (i) => i * lane + lane / 2;
  const color = (i) => GIT_LANE_COLORS[i % GIT_LANE_COLORS.length];
  const svg = s("svg", { class: "git-wykres", "data-git": "wykres", width: String(width * lane), height: String(height), viewBox: "0 0 " + width * lane + " " + height, "aria-hidden": "true", focusable: "false" });
  const line = (x1, y1, x2, y2, c) => svg.appendChild(s("line", { x1: String(x1), y1: String(y1), x2: String(x2), y2: String(y2), stroke: c, "stroke-width": "2", "stroke-linecap": "round" }));
  row.przed.forEach((on, i) => {
    if (!on || i === row.kolumna || row.zbiegaja.includes(i)) return;
    line(x(i), 0, x(i), height, color(i));
  });
  row.zbiegaja.forEach((i) => line(x(i), 0, x(row.kolumna), mid, color(i)));
  if (!row.poczatek) line(x(row.kolumna), 0, x(row.kolumna), mid, color(row.kolumna));
  if (row.po[row.kolumna]) line(x(row.kolumna), mid, x(row.kolumna), height, color(row.kolumna));
  row.rozchodza.forEach((i) => line(x(row.kolumna), mid, x(i), height, color(i)));
  svg.appendChild(s("circle", { cx: String(x(row.kolumna)), cy: String(mid), r: "4.5", fill: row.polaczenie ? "var(--powierzchnia, #fff)" : color(row.kolumna), stroke: color(row.kolumna), "stroke-width": "2" }));
  return svg;
}

function gitRefBadges(commit) {
  return tablica(commit.odnosniki).filter((o) => o.rodzaj !== "head").map((o) => h("span", { klasa: ["git-odnosnik", "git-odnosnik-" + o.rodzaj], klucz: "o|" + o.nazwa, "data-git": "odnosnik" },
    o.rodzaj === "tag" ? "tag " + o.nazwa : o.nazwa));
}

function gitCommitDetails(server, repo, state, revision) {
  const resource = gitKeyed(state.commits, revision);
  gitLoad(resource, server, GIT_READS.commit, { repo, rewizja: revision }, false);
  const note = gitPlaceholder(resource, "commit", () => gitLoad(resource, server, GIT_READS.commit, { repo, rewizja: revision }, true), "git|commit|" + revision);
  if (note) return section({ key: "git-commit", title: "Commit " + gitShort(revision) }, note);
  const c = resource.data;
  const key = gitRepoKey(server, repo);
  const fileList = h("ul", { klasa: "git-pliki", klucz: "git|commit|pliki" }, tablica(c.pliki).map((f) => h("li", { klucz: "pc|" + f.sciezka },
    gitKindBadge(f.zmiana === "dodany" ? "nowy" : f.zmiana === "usuniety" ? "usuniety" : f.zmiana === "przeniesiony" ? "przeniesiony" : "zmieniony"),
    h("a", { href: gitRepoAddress(server, repo, "historia", { rewizja: c.rewizja, panel: f.sciezka }), opis: "Pokazuje różnicę tego pliku w commicie.", "data-akcja": "commit-plik" }, f.sciezka),
    f.dodane === null ? null : h("span", { klasa: "git-dodane" }, "+" + f.dodane), f.dodane === null ? null : h("span", { klasa: "git-usuniete" }, "−" + f.usuniete))));
  const panel = app.trasa && app.trasa.parametry ? app.trasa.parametry.panel : null;
  const diff = panel && tablica(c.pliki).some((f) => f.sciezka === panel) ? gitLoadDiff(server, repo, state, panel, "commit", { rewizja: c.rewizja }) : null;
  return section({ key: "git-commit", title: "Commit " + gitShort(c.rewizja), subtitle: c.autor + " · " + (czasZWiekiem(c.czas) || "") },
    h("pre", { klasa: "git-komunikat-commitu", klucz: "git|commit|tresc", "data-git": "komunikat" }, c.komunikat),
    h("p", { klasa: "k-maly" }, "Zmienione pliki: " + tablica(c.pliki).length + "."), fileList,
    h("div", { klasa: "git-pozycja-pasek", klucz: "git|commit|akcje" },
      gitButton("commit-revert", "Cofnij commit…", "Dodaje na bieżącej gałęzi commit odwracający zmiany tego commitu, po potwierdzeniu.", () => gitRevertWindow(server, repo, c.rewizja),
        { enabled: c.rodzice.length === 1, reason: c.rodzice.length > 1 ? "Scalenia nie da się cofnąć jednym krokiem." : "To pierwszy commit repozytorium." })),
    diff ? gitDiffBlock(key, state, diff.resource, panel, diff.retry) : null);
}

function gitHistoryTab(server, repo, state, t) {
  const scope = t.parametry && t.parametry.strona ? t.parametry.strona : "wszystkie";
  const key = scope + "|" + state.historyLimit;
  const resource = gitKeyed(state.history, key);
  const parameters = { repo, zakres: scope, limit: state.historyLimit };
  gitLoad(resource, server, GIT_READS.history, parameters, false);
  gitLoad(state.branches, server, GIT_READS.branches, { repo }, false, GIT_LIST_MAX_AGE_MS);
  const note = gitPlaceholder(resource, "historię", () => gitLoad(resource, server, GIT_READS.history, parameters, true), "git|historia");
  const branches = state.branches.data ? state.branches.data.galezie.filter((b) => b.lokalna).map((b) => b.galaz) : [];
  const select = h("label", { klasa: "filters-pole", klucz: "git|hist|zakres" }, h("span", { klasa: "filters-etykieta" }, "Zakres"),
    h("select", { klasa: "filters-lista", "aria-label": "Zakres historii", "data-akcja": "zakres-historii", onchange: (e) => { location.hash = gitRepoAddress(server, repo, "historia", { strona: e.target.value === "wszystkie" ? null : e.target.value }); } },
      [h("option", { value: "wszystkie", selected: scope === "wszystkie" ? true : null }, "Wszystkie gałęzie")].concat(branches.map((b) => h("option", { value: b, selected: scope === b ? true : null }, b)))));
  const parts = [];
  const revision = t.parametry && t.parametry.rewizja ? t.parametry.rewizja : null;
  if (revision) parts.push(gitCommitDetails(server, repo, state, revision));
  if (note) return parts.concat(section({ key: "git-historia", title: "Historia", actions: select }, note));
  const history = resource.data;
  const graph = gitGraph(history.wpisy);
  const list = h("ol", { klasa: "git-historia", klucz: "git|historia|lista", "data-git": "historia" }, history.wpisy.map((c, i) => h("li", { klasa: ["git-historia-wiersz", revision && c.rewizja.startsWith(revision) && "git-historia-wybrany"], klucz: "h|" + c.rewizja, "data-git": "commit", "data-rewizja": c.rewizja },
    gitGraphCell(graph.wiersze[i], graph.szerokosc),
    h("div", { klasa: "git-historia-tresc" }, h("div", { klasa: "git-historia-temat" }, h("a", { href: gitRepoAddress(server, repo, "historia", { rewizja: c.rewizja, strona: scope === "wszystkie" ? null : scope }), opis: "Pokazuje szczegóły commitu.", "data-akcja": "commit-open" }, c.temat), gitRefBadges(c)),
      h("div", { klasa: "git-historia-meta" }, h("code", { klasa: "git-skrot" }, gitShort(c.rewizja)), " · " + c.autor + " · " + (czasZWiekiem(c.czas) || ""))))));
  parts.push(section({ key: "git-historia", title: "Historia i wykres gałęzi", subtitle: scope === "wszystkie" ? "Wszystkie gałęzie, od najnowszego commitu." : "Gałąź " + scope + ".", actions: select },
    list, history.wiecej ? gitButton("historia-wiecej", "Pokaż kolejne", "Wczytuje starsze commity.", () => { state.historyLimit += GIT_HISTORY_PAGE; odswiezWidok(); }) : null));
  return parts;
}

function gitBranchesTab(server, repo, state) {
  gitLoad(state.branches, server, GIT_READS.branches, { repo }, false, GIT_LIST_MAX_AGE_MS);
  const note = gitPlaceholder(state.branches, "gałęzie", () => gitLoad(state.branches, server, GIT_READS.branches, { repo }, true), "git|galezie");
  if (note) return [note];
  const data = state.branches.data;
  const rows = data.galezie.map((b) => ({ id: b.galaz, b }));
  return [section({ key: "git-galezie", title: "Gałęzie", subtitle: (data.baza ? "Liczby względem " + data.baza + ". " : "") + ilosc(rows.length, "gałąź", "gałęzie", "gałęzi") + "." },
    dataTable({
      key: "git-galezie", label: "Gałęzie klonu", rows, rowLabel: (r) => r.b.galaz, emptyText: "Klon nie ma gałęzi.",
      columns: [
        { id: "galaz", label: "Gałąź", priority: 1, main: true, render: (r) => h("span", { klasa: "git-komorka" }, h("a", { klasa: "git-link", href: gitRepoAddress(server, repo, "historia", { strona: r.b.lokalna ? r.b.galaz : null }), opis: "Pokazuje historię tej gałęzi.", "data-akcja": "historia-galezi" }, r.b.galaz),
          h("span", { klasa: "git-podpis" }, (r.b.lokalna ? "lokalna" : "zdalna") + (r.b.biezaca ? " · bieżąca" : "") + (r.b.upstream ? " · śledzi " + r.b.upstream : ""))) },
        { id: "commit", label: "Ostatni commit", priority: 2, render: (r) => h("span", { klasa: "git-komorka" }, r.b.temat, h("span", { klasa: "git-podpis" }, r.b.autor + " · " + (czasZWiekiem(r.b.czas) || ""))) },
        { id: "rozjazd", label: "Rozjazd", priority: 2, numeric: true, render: (r) => (r.b.przed === null || r.b.glowna ? "—" : h("span", { klasa: "git-rozjazd", opis: "Commity przed gałęzią główną (↑) i za nią (↓)." }, "↑" + r.b.przed + " ↓" + r.b.za)) },
        { id: "stan", label: "Stan", priority: 1, render: (r) => (r.b.glowna ? plakietka("neutralna", "Główna", null) : (r.b.przed === 0 ? plakietka("ok", "Zawarta w głównej", null) : (r.b.za > 0 ? plakietka("uwaga", "Wymaga aktualizacji", null) : plakietka("info", "Oczekuje", null)))) },
      ],
      actions: (r) => ({ main: r.b.glowna ? null : { label: "Porównaj", icon: "strzalka", href: gitRepoAddress(server, repo, "porownanie", { strona: r.b.galaz }), opis: "Porównuje tę gałąź z gałęzią główną.", attrs: { "data-akcja": "table-action", "data-porownaj": r.b.galaz } } }),
    }))];
}

/* Porównanie dwóch gałęzi: commity, pliki i różnica wybranego pliku (źródło „zakres”: od wspólnego przodka). */
function gitComparePanel(server, repo, state, base, head, scopeKey) {
  const key = base + "..." + head;
  const resource = gitKeyed(state.compares, key);
  const parameters = { repo, baza: base, glowa: head };
  gitLoad(resource, server, GIT_READS.compare, parameters, false);
  const note = gitPlaceholder(resource, "porównanie", () => gitLoad(resource, server, GIT_READS.compare, parameters, true), "git|porownanie|" + scopeKey);
  if (note) return h("div", { klasa: "git-porownanie", klucz: "git|porownanie|" + scopeKey, "data-git": "porownanie" }, note);
  const c = resource.data;
  const selectedKey = "git|plik|" + scopeKey;
  const selectedPath = gitState.openQueue.get(selectedKey) || null;
  const files = h("ul", { klasa: "git-pliki", klucz: "git|pliki|" + scopeKey }, c.pliki.map((f) => h("li", { klucz: "pp|" + f.sciezka },
    gitKindBadge(f.zmiana === "dodany" ? "nowy" : f.zmiana === "usuniety" ? "usuniety" : f.zmiana === "przeniesiony" ? "przeniesiony" : "zmieniony"),
    h("button", { type: "button", klasa: "git-link-plik", "data-akcja": "plik-porownania", "aria-pressed": selectedPath === f.sciezka ? "true" : "false", onclick: () => { gitState.openQueue.set(selectedKey, selectedPath === f.sciezka ? null : f.sciezka); odswiezWidok(); } }, f.sciezka),
    f.dodane === null ? null : h("span", { klasa: "git-dodane" }, "+" + f.dodane), f.dodane === null ? null : h("span", { klasa: "git-usuniete" }, "−" + f.usuniete))));
  const diff = selectedPath ? gitLoadDiff(server, repo, state, selectedPath, "zakres", { baza: base, glowa: head }) : null;
  return h("div", { klasa: "git-porownanie", klucz: "git|porownanie|" + scopeKey, "data-git": "porownanie" },
    h("div", { klasa: "git-pozycja-pasek", klucz: "git|por|podsumowanie|" + scopeKey },
      plakietka("info", ilosc(c.przed, "commit", "commity", "commitów") + " przed", head + " ma commity, których nie ma w " + base + "."), plakietka(c.za ? "uwaga" : "neutralna", ilosc(c.za, "commit", "commity", "commitów") + " za", base + " ma commity, których nie ma w " + head + "."),
      plakietka("neutralna", ilosc(c.pliki.length, "plik", "pliki", "plików"), null), h("span", { klasa: "git-dodane" }, "+" + c.dodane), h("span", { klasa: "git-usuniete" }, "−" + c.usuniete),
      plakietka(c.ff_mozliwe ? "ok" : "uwaga", c.ff_mozliwe ? "Fast-forward możliwy" : "Wymaga aktualizacji gałęzi", c.ff_mozliwe ? "Gałąź główna jest przodkiem tej gałęzi, więc scalenie przesunie ją bez commitu scalającego." : "Gałąź nie zawiera najnowszej gałęzi głównej.")),
    c.commity.length ? h("ul", { klasa: "git-commity", klucz: "git|por|commity|" + scopeKey }, c.commity.map((x) => h("li", { klucz: "pc|" + x.rewizja }, gitCommitLine(x), h("span", { klasa: "przyciszone" }, " · " + x.autor + " · " + (czasZWiekiem(x.czas) || ""))))) : pustyKomunikat("Brak commitów do pokazania."),
    c.commity_obcieto ? h("p", { klasa: "przyciszone" }, "Pokazano pierwsze " + c.commity.length + " commitów.") : null,
    c.pliki.length ? [h("h3", { klasa: "k-etykieta" }, "Zmienione pliki"), files] : null,
    diff ? gitDiffBlock(gitRepoKey(server, repo), state, diff.resource, selectedPath, diff.retry) : null);
}

function gitCompareTab(server, repo, state, t) {
  gitLoad(state.branches, server, GIT_READS.branches, { repo }, false, GIT_LIST_MAX_AGE_MS);
  const note = gitPlaceholder(state.branches, "gałęzie", () => gitLoad(state.branches, server, GIT_READS.branches, { repo }, true), "git|porownanie");
  if (note) return [note];
  const data = state.branches.data;
  const names = data.galezie.map((b) => b.galaz);
  const key = gitRepoKey(server, repo);
  const base = gitState.compareBase.get(key) || data.baza || names[0];
  const head = t.parametry && t.parametry.strona && names.includes(t.parametry.strona) ? t.parametry.strona : (data.galezie.find((b) => b.lokalna && b.biezaca && !b.glowna) || data.galezie.find((b) => b.lokalna && !b.glowna) || data.galezie[0] || {}).galaz;
  const select = (label, value, onChange, keyName) => h("label", { klasa: "filters-pole", klucz: "git|por|" + keyName }, h("span", { klasa: "filters-etykieta" }, label),
    h("select", { klasa: "filters-lista", "aria-label": label, "data-akcja": "wybor-" + keyName, onchange: (e) => onChange(e.target.value) }, names.map((n) => h("option", { value: n, selected: n === value ? true : null }, n))));
  const controls = h("div", { klasa: "git-porownanie-wybor", klucz: "git|por|wybor" },
    select("Baza", base, (v) => { gitState.compareBase.set(key, v); odswiezWidok(); }, "baza"),
    select("Gałąź", head, (v) => { zmienParametryAdresu({ strona: v }); odswiezWidok(); }, "glowa"));
  if (!head || !base) return [section({ key: "git-porownanie", title: "Porównanie gałęzi" }, pustyKomunikat("Klon nie ma gałęzi do porównania."))];
  return [section({ key: "git-porownanie", title: "Porównanie gałęzi", subtitle: head + " względem " + base + "." }, controls,
    base === head ? komunikat("info", "Wybrano tę samą gałąź jako bazę i do porównania.", null) : gitComparePanel(server, repo, state, base, head, "tab"))];
}

function gitJournalTab(server, repo, state) {
  gitLoad(state.journal, server, GIT_READS.journal, { repo }, false, GIT_LIST_MAX_AGE_MS);
  const note = gitPlaceholder(state.journal, "czynności", () => gitLoad(state.journal, server, GIT_READS.journal, { repo }, true), "git|czynnosci");
  if (note) return [note];
  const entries = state.journal.data.wpisy;
  return [section({ key: "git-czynnosci", title: "Historia czynności", subtitle: "Commity, scalenia, pushe i cofnięcia wykonane z tej strony." },
    dataTable({
      key: "git-czynnosci", label: "Historia czynności Git", rows: entries.map((e) => Object.assign({ id: e.id }, e)), rowLabel: (e) => GIT_ACTION_LABELS[e.akcja] || e.akcja, emptyText: "Ze strony nie wykonano jeszcze żadnej czynności w tym klonie.",
      columns: [
        { id: "czas", label: "Kiedy", priority: 1, render: (e) => czasZWiekiem(e.czas) },
        { id: "czynnosc", label: "Czynność", priority: 1, main: true, render: (e) => h("span", { klasa: "git-komorka" }, GIT_ACTION_LABELS[e.akcja] || e.akcja, h("span", { klasa: "git-podpis" }, gitJournalText(e))) },
        { id: "kto", label: "Wykonał", priority: 3, render: (e) => e.kto || "—" },
        { id: "opis", label: "Opis", priority: 2, render: (e) => e.komunikat || (e.pliki ? ilosc(e.pliki.length, "plik", "pliki", "plików") : "—") },
        { id: "stan", label: "Stan", priority: 1, render: (e) => (e.cofniete_przez ? plakietka("neutralna", "Cofnięta", null) : null) },
      ],
      actions: (e) => ({ main: !e.cofniete_przez && gitCanUndo(e) ? { label: "Cofnij…", opis: "Przywraca lokalną gałąź do rewizji sprzed tej czynności (dopóki nie została wypchnięta), po potwierdzeniu.", onclick: () => gitUndoWindow(server, repo, e.id), attrs: { "data-akcja": "table-action", "data-cofnij": e.id } } : null }),
    }))];
}

function gitTabsFor(server, repo, tab, state) {
  const counts = { kolejka: state.queue.data ? state.queue.data.pozycje.length : null, zmiany: state.status.data ? state.status.data.zmiany.length : null };
  return {
    label: "Karty klonu Git", active: tab,
    items: GIT_TABS.map((id) => ({ id, label: GIT_TAB_LABELS[id], address: gitRepoAddress(server, repo, id), count: counts[id] === undefined ? null : counts[id] })),
  };
}

function gitInvalidRepo(t, waiting, path) {
  const base = { tytul: "Git", kicker: topicLabelOfRoute("git"), h1: waiting ? "Git" : "Nie ma takiego klonu", lead: "Klon git na obu serwerach." };
  if (waiting) return Object.assign(base, { tresc: [gitWaiting("git|szukaj-klonu")] });
  return Object.assign(base, {
    tresc: [komunikat("krytyczne", path ? "Nie znaleziono klonu git w katalogu " + path + "." : "Adres „" + (t && t.repo) + "” nie wskazuje klonu git. Poprawny ma postać <serwer>.<klon>.",
      linkStrzalka("Wróć do listy klonów", routeAddress("git", {}), "lista-klonow"))],
  });
}

/* Adres z innych stron (Projekty): `#/git/<nazwa>?katalog=<ścieżka klonu>` — klon jest szukany na obu serwerach po ścieżce (albo po nazwie) i adres zastępowany kanonicznym. */
function gitResolveRepo(t) {
  const parsed = gitParseRepoKey(t && t.repo);
  if (parsed) return { parsed };
  const path = t && t.parametry && t.parametry.katalog ? t.parametry.katalog.replace(/\/+$/, "") : null;
  if (!serviceConnected()) return { waiting: true, path };
  gitEnsureLists(false);
  const rows = gitListRows();
  const candidates = path ? rows.filter((r) => String(r.sciezka).replace(/\/+$/, "") === path) : rows.filter((r) => r.nazwa === t.repo || r.id === t.repo);
  if (candidates.length === 1) {
    location.replace(gitRepoAddress(candidates[0].serwer, candidates[0].id, t.parametry && t.parametry.karta));
    return { waiting: true, path };
  }
  const loading = gitServers().some((name) => !gitState.lists.get(name) || (!hasData(gitState.lists.get(name)) && gitState.lists.get(name).state !== "error"));
  return { waiting: loading, path };
}

export function gitRepoView(t) {
  const resolved = gitResolveRepo(t);
  if (!resolved.parsed) return gitInvalidRepo(t, resolved.waiting, resolved.path);
  const parsed = resolved.parsed;
  const { server, id: repo } = parsed;
  const key = gitRepoKey(server, repo);
  const state = gitRepoState(key);
  const requested = t.parametry ? t.parametry.karta : null;
  const tab = GIT_TABS.includes(requested) ? requested : "kolejka";
  const connected = serviceConnected();
  const resources = { kolejka: state.queue, zmiany: state.status, historia: state.history.values().next().value || state.branches, galezie: state.branches, porownanie: state.branches, czynnosci: state.journal };
  const info = (state.queue.data && state.queue.data.klon) || (state.status.data && state.status.data.klon) || null;
  const base = {
    tytul: "Git · " + (info ? info.nazwa : repo) + " · " + GIT_TAB_LABELS[tab], kicker: topicLabelOfRoute("git-repo"), h1: info ? info.nazwa : repo, okruszek: info ? info.nazwa : repo,
    lead: info ? info.rodzaj_opis + " na serwerze " + server + ": " + info.sciezka : "Klon git na serwerze " + server + ".",
    refresh: () => gitInvalidate(key),
    freshness: Object.assign(resourceFreshness(resources[tab]), { connected }), tabs: false,
  };
  if (!connected) return Object.assign(base, { tresc: [komunikat("info", "Git jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  gitLoad(state.queue, server, GIT_READS.queue, { repo }, false, GIT_LIST_MAX_AGE_MS);
  gitLoad(state.status, server, GIT_READS.status, { repo }, false, GIT_LIST_MAX_AGE_MS);
  const status = state.status.data;
  const queue = state.queue.data;
  const content = tab === "kolejka" ? gitQueueTab(server, repo, state) : tab === "zmiany" ? gitChangesTab(server, repo, state, t)
    : tab === "historia" ? gitHistoryTab(server, repo, state, t) : tab === "galezie" ? gitBranchesTab(server, repo, state)
      : tab === "porownanie" ? gitCompareTab(server, repo, state, t) : gitJournalTab(server, repo, state);
  return Object.assign(base, {
    tabs: gitTabsFor(server, repo, tab, state),
    actions: { main: { id: "git-fetch", label: "Pobierz zmiany", opis: "Pobiera nowe commity i gałęzie z GitHuba do tego klonu, po potwierdzeniu.", onclick: () => gitFetchWindow(server, repo) } },
    skrot: status ? kartaSkrotu([["Gałąź", status.galaz || "odłączona"], ["Ostatni commit", status.glowa ? gitShort(status.glowa.rewizja) + " " + status.glowa.temat : null], ["Zmiany", gitCountsText(status.liczby)],
      ["Rozjazd", status.upstream ? "↑" + (status.przed_upstream || 0) + " ↓" + (status.za_upstream || 0) + " względem " + status.upstream : null], ["Oczekuje", queue ? String(queue.pozycje.length) : null]], "W skrócie") : null,
    tresc: [h("div", { klasa: "git-tresc", klucz: "git|tresc|" + tab }, content)],
  });
}
