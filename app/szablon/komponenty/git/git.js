import { app } from "../../wspolne/stale.js";
import { h, s } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, pobierz, tablica } from "../../wspolne/formatowanie.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { routeAddress } from "../../wspolne/route-registry.js";
import { zParametrami, zmienParametryAdresu } from "../../wspolne/trasy.js";
import { kolejnoscSerwerow, wylaczony } from "../../wspolne/serwery.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { filtry, filtrListy } from "../filtry/filtry.js";
import { tabela } from "../tabela/tabela.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { KOMUNIKATY_BLEDOW, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { wykonajNaprawe, zaznaczanie } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";
import { GIT_ACTIONS, GIT_READS, gitRead } from "./git-api.js";
import {
  GIT_ACTION_LABELS, GIT_KIND_LABELS, GIT_KIND_TONES, GIT_LANE_COLORS, GIT_QUEUE_STATES, GIT_QUEUE_TONES, GIT_TABS, GIT_TRAILER,
  gitCanUndo, gitCountsText, gitFilterOptions, gitFilterRepos, gitGraph, gitHighlight, gitIsProtected, gitJournalText, gitLanguage, gitParseRepoKey, gitQueueSteps, gitQueueTitle,
  gitRepoKey, gitShort, gitSideBySide, gitSortRepos, gitSuggestSubject, gitUnified, gitWithTrailer,
} from "./git-model.js";

/* ---------- Git: strona #/git (lista klonów obu serwerów) i #/git/<serwer>.<klon> (szczegóły, kolejka zatwierdzania) ----------
   Pakiet na żądanie „git”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „git”. Odczyty idą przez
   `gitRead` (odczyty `git-*` zarządzania serwerem), zmiany wyłącznie przez okno potwierdzenia (`otworzOknoAkcji`) z akcjami `git-*`. */
const GIT_LIST_MAX_AGE_MS = 60000;
const GIT_TAB_LABELS = { kolejka: "Do zatwierdzenia", zmiany: "Zmiany", historia: "Historia", galezie: "Gałęzie", porownanie: "Porównanie", czynnosci: "Czynności" };
const GIT_DIFF_ROWS = 600;
const GIT_HISTORY_PAGE = 60;
const GIT_LIST_FILTER = "git|lista";

function gitResource() {
  return { data: null, error: null, loading: false, fetchedAt: 0 };
}

const gitState = {
  lists: new Map(), repos: new Map(), messages: new Map(), diffMode: null, rejects: new Map(), compareBase: new Map(), openQueue: new Map(),
};

function gitConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function gitRedraw() {
  if (app.trasa && (app.trasa.widok === "git" || app.trasa.widok === "git-repo")) odswiezWidok();
}

function gitHandleError(error) {
  if (error && error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
}

async function gitLoad(resource, server, read, parameters, force, maxAge) {
  if (resource.loading || !gitConnected()) return;
  if (!force && resource.fetchedAt && (maxAge === undefined || Date.now() - resource.fetchedAt < maxAge)) return;
  resource.loading = true;
  const result = await gitRead(server, read, parameters);
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) Object.assign(resource, { data: result.data, error: null });
  else {
    resource.error = result.error;
    gitHandleError(result.error);
  }
  gitRedraw();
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
    for (const name of ["status", "queue", "branches", "journal"]) repo[name].fetchedAt = 0;
    repo.history.clear();
    repo.commits.clear();
    repo.diffs.clear();
    repo.compares.clear();
  }
  for (const list of gitState.lists.values()) list.fetchedAt = 0;
  gitRedraw();
}

function gitInvalidateAll() {
  for (const key of gitState.repos.keys()) gitInvalidate(key);
  for (const list of gitState.lists.values()) list.fetchedAt = 0;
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
    cofniecie: "Opis cofnięcia poda usługa diagnostyki.", poSukcesie: () => gitInvalidate(gitRepoKey(server, target.repo)),
    nastepne: (data) => gitNextSteps(server, target.repo, action, data),
  }, options);
}

/* Po udanym commicie, scaleniu albo cofnięciu okno proponuje cofnięcie tej czynności (przycisk w historii czynności robi to samo później). */
function gitNextSteps(server, repo, action, data) {
  const entry = data && data.szczegoly && data.szczegoly.czynnosc;
  if (!entry || !["commit", "merge", "revert"].includes(action)) return [];
  return [{ tekst: "Cofnij tę czynność", opis: "Otwiera okno potwierdzenia cofnięcia: lokalna gałąź wraca do rewizji sprzed tej czynności.", dziala: () => gitUndoWindow(server, repo, entry) }];
}

function gitUndoWindow(server, repo, entryId) {
  otworzOknoAkcji(gitContext(server, "reset", { repo, czynnosc: entryId }, {
    tytul: "Cofnąć czynność?", przycisk: "Cofnij czynność", tytulSukcesu: "Czynność cofnięta", tytulBledu: "Nie cofnięto czynności", ryzyko: { poziom: "srednie", powod: "przesuwa lokalną gałąź wstecz." },
    coSieStanie: ["Lokalna gałąź wróci do rewizji sprzed tej czynności."], nastepne: () => [],
  }));
}

function gitFetchWindow(server, repo) {
  otworzOknoAkcji(gitContext(server, "fetch", { repo }, {
    tytul: "Pobrać zmiany z GitHuba?", przycisk: "Pobierz", tytulSukcesu: "Zmiany pobrane", tytulBledu: "Nie pobrano zmian", coSieStanie: ["Git pobierze nowe commity i gałęzie z origin."],
    cofniecie: "Pobranie dopisuje tylko odnośniki zdalne w klonie.", nastepne: () => [],
  }));
}

function gitCommitWindow(server, repo, files, message) {
  otworzOknoAkcji(gitContext(server, "commit", { repo, pliki: files, wiadomosc: message }, {
    tytul: "Zatwierdzić zaznaczone pliki?", przycisk: "Zatwierdź", tytulSukcesu: "Zatwierdzono", tytulBledu: "Nie zatwierdzono",
    coSieStanie: ["Zaznaczone pliki zostaną zatwierdzone jednym commitem z podaną wiadomością (" + GIT_TRAILER + ")."],
    fakty: [["Serwer", server], ["Pliki", String(files.length)]], cofniecie: "Przycisk „Cofnij” w historii czynności przywraca gałąź, dopóki commit nie został wypchnięty.",
  }));
}

function gitMergeWindow(server, repo, branch) {
  otworzOknoAkcji(gitContext(server, "merge", { repo, galaz: branch }, {
    tytul: "Scalić " + branch + " do głównej?", przycisk: "Scal", tytulSukcesu: "Gałąź scalona", tytulBledu: "Nie scalono gałęzi", ryzyko: { poziom: "srednie", powod: "zmienia lokalną gałąź główną." },
    coSieStanie: ["Lokalna gałąź główna przesunie się do końca gałęzi " + branch + " (fast-forward)."], cofniecie: "Przycisk „Cofnij” w historii czynności przywraca gałąź główną.",
  }));
}

function gitPushWindow(server, repo, branch) {
  const protectedBranch = gitIsProtected(branch);
  otworzOknoAkcji(gitContext(server, "push", { repo, galaz: branch }, {
    tytul: "Wypchnąć " + branch + " do GitHuba?", przycisk: "Wypchnij", tytulSukcesu: "Gałąź wypchnięta", tytulBledu: "Nie wypchnięto gałęzi",
    ryzyko: { poziom: protectedBranch ? "wysokie" : "niskie", powod: protectedBranch ? "gałąź chroniona, z której powstają wydania." : "push tylko dodaje commity." },
    coSieStanie: ["Commity gałęzi trafią na GitHub bez nadpisywania historii (bez --force)."], cofniecie: "Nie przez panel: błąd poprawia się commitem odwracającym.", nastepne: () => [],
  }));
}

function gitRevertWindow(server, repo, revision) {
  otworzOknoAkcji(gitContext(server, "revert", { repo, rewizja: revision }, {
    tytul: "Cofnąć commit nowym commitem?", przycisk: "Cofnij commit", tytulSukcesu: "Commit cofnięty", tytulBledu: "Nie cofnięto commitu",
    coSieStanie: ["Na bieżącej gałęzi powstanie commit odwracający zmiany wskazanego commitu."], cofniecie: "Przycisk „Cofnij” w historii czynności przywraca gałąź sprzed cofnięcia.",
  }));
}

function gitRejectWindow(server, repo, item, comment) {
  otworzOknoAkcji(gitContext(server, "reject", { repo, galaz: item.galaz, rewizja: item.rewizja, komentarz: comment }, {
    tytul: "Odrzucić gałąź " + item.galaz + "?", przycisk: "Odrzuć", tytulSukcesu: "Gałąź odrzucona", tytulBledu: "Nie odrzucono gałęzi",
    coSieStanie: ["Gałąź dostanie oznaczenie „odrzucona” z komentarzem dla agenta."], cofniecie: "Oznaczenie można zdjąć przyciskiem „Cofnij odrzucenie”.", nastepne: () => [],
  }));
}

function gitUnrejectWindow(server, repo, branch) {
  otworzOknoAkcji(gitContext(server, "unreject", { repo, galaz: branch }, {
    tytul: "Cofnąć odrzucenie gałęzi?", przycisk: "Cofnij odrzucenie", tytulSukcesu: "Odrzucenie cofnięte", tytulBledu: "Nie cofnięto odrzucenia",
    coSieStanie: ["Oznaczenie i komentarz dla agenta zostaną usunięte."], cofniecie: "Gałąź można odrzucić ponownie.", nastepne: () => [],
  }));
}

/* ---------- Wspólne elementy ---------- */
function gitPlaceholder(resource, label, retry, key) {
  if (resource.data !== null) return null;
  if (resource.error) return bladPobierania(resource.error.text, retry, key + "|blad");
  return ladowanie("Wczytuję " + label + "…", key + "|ladowanie");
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

function gitButton(key, text, description, onClick, variant) {
  return h("button", { type: "button", klasa: ["przycisk przycisk-maly", variant || "przycisk-obrys"], klucz: key, opis: description, onclick: onClick }, text);
}

/* ---------- Różnice plików ---------- */
function gitCodeCell(text, language, parts) {
  if (parts) return h("span", { klasa: "git-kod" }, parts.map((p) => (p.zm ? h("mark", { klasa: "git-zm" }, p.x) : p.x)));
  return h("span", { klasa: "git-kod" }, gitHighlight(text, language).map((p) => (p.typ ? h("span", { klasa: "git-sk-" + p.typ }, p.x) : p.x)));
}

function gitNumber(value) {
  return h("span", { klasa: "git-nr", "aria-hidden": "true" }, value === null || value === undefined ? "" : String(value));
}

function gitDiffRowsSide(lines, language, limit) {
  const rows = gitSideBySide(lines);
  return rows.slice(0, limit).map((w, i) => {
    if (w.typ === "pominiete") return h("div", { klasa: "git-diff-wiersz git-diff-pominiete", klucz: "d|" + i }, h("span", { klasa: "git-diff-pominiete-tekst" }, "… " + ilosc(w.ukryte, "niezmieniony wiersz", "niezmienione wiersze", "niezmienionych wierszy") + " …"));
    const left = w.lewy;
    const right = w.prawy;
    return h("div", { klasa: ["git-diff-wiersz", "git-diff-" + w.typ], klucz: "d|" + i },
      h("div", { klasa: ["git-diff-polowa", left && w.typ !== "bez-zmian" && "git-diff-stara"] }, gitNumber(left && left.s), left ? gitCodeCell(left.x, language, w.para && w.para.stary) : null),
      h("div", { klasa: ["git-diff-polowa", right && w.typ !== "bez-zmian" && "git-diff-nowa"] }, gitNumber(right && right.n), right ? gitCodeCell(right.x, language, w.para && w.para.nowy) : null));
  });
}

function gitDiffRowsUnified(lines, language, limit) {
  const rows = gitUnified(lines);
  return rows.slice(0, limit).map((w, i) => {
    if (w.typ === "pominiete") return h("div", { klasa: "git-diff-wiersz git-diff-pominiete", klucz: "u|" + i }, h("span", { klasa: "git-diff-pominiete-tekst" }, "… " + ilosc(w.ukryte, "niezmieniony wiersz", "niezmienione wiersze", "niezmienionych wierszy") + " …"));
    const mark = w.typ === "dodanie" ? "+" : w.typ === "usuniecie" ? "−" : " ";
    return h("div", { klasa: ["git-diff-wiersz git-diff-scalony", "git-diff-" + w.typ], klucz: "u|" + i },
      gitNumber(w.linia.s), gitNumber(w.linia.n), h("span", { klasa: "git-znak", "aria-hidden": "true" }, mark), gitCodeCell(w.linia.x, language, w.para));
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
      ["obok", "scalony"].map((m) => h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", klucz: "dt|" + m, "aria-pressed": mode === m ? "true" : "false",
        opis: m === "obok" ? "Stary i nowy tekst w dwóch kolumnach." : "Jeden strumień wierszy ze znakami + i −.", onclick: () => { repoState.diffMode = m; odswiezWidok(); } }, m === "obok" ? "Obok siebie" : "Scalony")),
      h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", klucz: "dc", "aria-pressed": repoState.diffFull ? "true" : "false",
        opis: "Pokazuje cały plik zamiast samych zmian z trzema wierszami kontekstu.", onclick: () => { repoState.diffFull = !repoState.diffFull; repoState.diffs.clear(); odswiezWidok(); } }, "Cały plik")) : null);
  if (state) return h("div", { klasa: "git-diff-opakowanie", klucz: "do|" + path }, head(null), state);
  const d = resource.data;
  if (d.rodzaj === "binarny") return h("div", { klasa: "git-diff-opakowanie", klucz: "do|" + path }, head(d), komunikat("info", "Plik binarny — różnicy nie pokazuję.", null));
  if (d.rodzaj === "bez-zmian" || !d.wiersze.length) return h("div", { klasa: "git-diff-opakowanie", klucz: "do|" + path }, head(d), pustyKomunikat("Brak zmian w tym pliku."));
  const language = gitLanguage(path);
  const rows = mode === "obok" ? gitDiffRowsSide(d.wiersze, language, repoState.diffRows) : gitDiffRowsUnified(d.wiersze, language, repoState.diffRows);
  const total = (mode === "obok" ? gitSideBySide(d.wiersze) : gitUnified(d.wiersze)).length;
  return h("div", { klasa: "git-diff-opakowanie", klucz: "do|" + path },
    head(d),
    h("div", { klasa: ["git-diff", "git-diff-" + mode], klucz: "dr|" + path + "|" + mode, tabindex: "0", rola: "region", "aria-label": "Różnica pliku " + path }, rows),
    total > rows.length ? gitButton("dw|" + path, "Pokaż kolejne", "Pokazuje następne wiersze różnicy (" + (total - rows.length) + " ukrytych).", () => { repoState.diffRows += GIT_DIFF_ROWS; odswiezWidok(); }) : null);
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

function gitQueueBlock(rows) {
  const pending = rows.filter((r) => r.oczekuje > 0);
  if (!pending.length) return blok({ klucz: "git|oczekuje", tytul: "Oczekuje na zatwierdzenie", klasaTytulu: "k-tytul-karty", podtytul: "Nic nie czeka na zatwierdzenie." },
    pustyKomunikat("Wszystkie commity i gałęzie agentów są zatwierdzone albo nie ma ich w klonach."));
  return blok({ klucz: "git|oczekuje", tytul: "Oczekuje na zatwierdzenie", klasaTytulu: "k-tytul-karty", podtytul: ilosc(pending.reduce((n, r) => n + r.oczekuje, 0), "pozycja", "pozycje", "pozycji") + " w " + ilosc(pending.length, "klonie", "klonach", "klonach") + "." },
    h("ul", { klasa: "git-oczekuje", klucz: "git|oczekuje|lista" }, pending.map((r) => h("li", { klucz: "oczekuje|" + r.serwer + "|" + r.id },
      h("a", { klasa: "git-oczekuje-nazwa", href: gitRepoAddress(r.serwer, r.id, "kolejka") }, r.nazwa), h("span", { klasa: "przyciszone" }, r.serwer + " · " + (r.galaz || "—")),
      plakietka("uwaga", ilosc(r.oczekuje, "pozycja", "pozycje", "pozycji"), null),
      h("a", { klasa: "przycisk przycisk-maly przycisk-obrys", href: gitRepoAddress(r.serwer, r.id, "kolejka"), opis: "Otwiera kolejkę zatwierdzania tego klonu." }, "Otwórz")))));
}

function gitReposTable(rows) {
  const filter = filtrListy(GIT_LIST_FILTER);
  const options = gitFilterOptions(rows);
  const visible = gitSortRepos(gitFilterRepos(rows, { tekst: filter.tekst, stan: filter.grupa, serwer: filter.serwer || "wszystkie" }));
  const elements = visible.map((r) => ({ id: r.serwer + "." + r.id, etykieta: r.nazwa + " (" + r.serwer + ")", dane: { serwer: r.serwer, id: r.id, nazwa: r.nazwa } }));
  const byId = new Map(elements.map((e) => [e.id, e]));
  const z = zaznaczanie(GIT_LIST_FILTER, {
    etykieta: "klony", elementy: elements, nazwaPliku: "klony-git", kolumnyCsv: ["Klon", "Serwer", "Gałąź", "Zmiany", "Oczekuje"],
    akcje: [{
      id: "fetch", tekst: "Pobierz zmiany", opis: "Pobiera zmiany z GitHuba do zaznaczonych klonów (po jednym oknie potwierdzenia dla wszystkich).", tytul: "Pobrać zmiany z GitHuba?", pytanie: "Pobrać zmiany z GitHuba do klonów",
      przycisk: "Pobierz", ryzyko: "niskie", coSieStanie: ["Git pobierze nowe commity i gałęzie z origin do każdego zaznaczonego klonu."], cofniecie: "Pobranie dopisuje tylko odnośniki zdalne; lokalne gałęzie zostają bez zmian.",
      wykonaj: (el) => wykonajNaprawe(el.dane.serwer, GIT_ACTIONS.fetch, { repo: el.dane.id }), poZakonczeniu: () => gitInvalidateAll(),
    }],
  });
  const filterBar = filtry({
    klucz: GIT_LIST_FILTER, etykieta: "Filtr klonów", szukaj: "Szukaj klonu lub gałęzi", listy: [], etykietaKrotka: "Pokaż",
    grupy: options.stan, wymiary: [{ pole: "serwer", etykieta: "Serwer", krotka: "Serwer", opcje: options.serwer }],
  });
  const columns = [
    { id: "klon", naglowek: "Klon", glowna: true, priorytet: 1 }, { id: "serwer", naglowek: "Serwer", priorytet: 2 }, { id: "galaz", naglowek: "Gałąź", priorytet: 2 },
    { id: "zmiany", naglowek: "Zmiany", priorytet: 1 }, { id: "rozjazd", naglowek: "Rozjazd", priorytet: 3, liczba: true }, { id: "oczekuje", naglowek: "Oczekuje", priorytet: 1, liczba: true },
    { id: "commit", naglowek: "Ostatni commit", priorytet: 3, szeroka: true },
  ];
  const tableRows = visible.map((r) => ({
    klucz: r.serwer + "." + r.id, dane: { serwer: r.serwer, id: r.id, nazwa: r.nazwa },
    komorki: {
      klon: h("span", null, h("a", { klasa: "tabela-nazwa-wiersza", href: gitRepoAddress(r.serwer, r.id, r.oczekuje ? "kolejka" : "zmiany"), tabindex: "-1" }, r.nazwa),
        h("span", { klasa: "tabela-druga-linia", opis: r.sciezka }, r.rodzaj_opis + (r.konto ? " · " + r.konto : ""))),
      serwer: r.serwer, galaz: r.blad ? plakietka("krytyczne", "Błąd odczytu", r.blad) : (r.galaz ? h("code", null, r.galaz) : plakietka("uwaga", "Głowa odłączona", "Klon nie jest na żadnej gałęzi.")),
      zmiany: r.blad ? null : gitChangesCell(r.zmiany), rozjazd: gitDivergence(r), oczekuje: r.oczekuje ? plakietka("uwaga", String(r.oczekuje), "Pozycje czekające na zatwierdzenie.") : "0",
      commit: r.glowa ? h("span", null, r.glowa.temat, h("span", { klasa: "tabela-druga-linia" }, r.glowa.autor + " · " + (czasZWiekiem(r.glowa.czas) || ""))) : null,
    },
  }));
  return blok({ klucz: "git|klony", tytul: "Klony", klasaTytulu: "k-tytul-karty", podtytul: ilosc(visible.length, "klon", "klony", "klonów") + " z " + rows.length + "." },
    filterBar, z.pasek(),
    tabela({ id: "git-klony", etykieta: "Klony git", rejestr: "git", kolumny: [z.kolumna].concat(columns), wiersze: tableRows.map((w) => Object.assign({}, w, { komorki: Object.assign({}, w.komorki, { wybor: z.komorka(byId.get(w.klucz)) }) })),
      pusty: rows.length ? "Żaden klon nie pasuje do filtrów." : "Nie znaleziono klonów git na tych serwerach.", zaznaczanie: false }));
}

export function gitListView() {
  const connected = gitConnected();
  const servers = gitServers();
  const loaded = servers.map((name) => gitState.lists.get(name)).filter(Boolean);
  const base = {
    tytul: "Git", kicker: "Agenci i Config", h1: "Git", lead: "Klony projektów i agentów na obu serwerach: zmiany, historia i zatwierdzanie commitów.",
    refresh: () => gitEnsureLists(true), freshness: { at: loaded.length ? Math.min(...loaded.map((r) => r.fetchedAt || Date.now())) : null, source: "manual", connected },
  };
  if (!connected) return Object.assign(base, { tresc: [komunikat("info", "Git jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  gitEnsureLists(false);
  const rows = gitListRows();
  const failed = servers.filter((name) => gitState.lists.get(name) && gitState.lists.get(name).error);
  const waiting = servers.some((name) => !gitState.lists.get(name) || (gitState.lists.get(name).data === null && !gitState.lists.get(name).error));
  const notices = failed.map((name) => komunikat("uwaga", "Serwer " + name + ": " + gitState.lists.get(name).error.text, null));
  const pendingTotal = rows.reduce((n, r) => n + (r.oczekuje || 0), 0);
  const dirty = rows.filter((r) => r.czysto === false).length;
  return Object.assign(base, {
    skrot: kartaSkrotu([["Klony", String(rows.length)], ["Ze zmianami", String(dirty)], ["Oczekuje", String(pendingTotal)], ["Serwery", servers.join(", ")]], "W skrócie"),
    tresc: [
      notices,
      waiting && !rows.length ? ladowanie("Wczytuję klony…", "git|lista|ladowanie") : null,
      rows.length || !waiting ? [gitQueueBlock(rows), gitReposTable(rows)] : null,
    ],
  });
}

/* ---------- Klon: #/git/<serwer>.<klon> ---------- */
function gitQueueItemBlock(server, repo, item, queue) {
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
    return przyciskAkcji({ klucz: "git|q|" + item.id + "|" + step.id, tekst: step.tekst, dostepna: true, maly: true, wariant: step.id === "merge" || step.id === "commit" ? "przycisk" : "przycisk-obrys", opis: descriptions[step.id], dziala: run });
  });
  const facts = item.typ === "zmiany" ? [] : [
    ["Koniec gałęzi", gitShort(item.rewizja)], ["Commity", ilosc(item.commity, "commit", "commity", "commitów") + " przed " + queue.baza], item.za_baza ? ["Za gałęzią główną", ilosc(item.za_baza, "commit", "commity", "commitów")] : null,
    ["GitHub", item.typ === "glowna" ? "niewypchnięta" : (item.wypchnieta ? "wypchnięta" : (item.lokalna ? "tylko lokalnie (" + ilosc(item.przed_zdalna, "commit", "commity", "commitów") + " do wysłania)" : "tylko zdalnie"))],
    item.autor ? ["Ostatni autor", item.autor + " · " + (czasZWiekiem(item.czas) || "")] : null,
  ].filter(Boolean);
  return blok({ klucz: "git|q|" + item.id, tytul: gitQueueTitle(item), klasaTytulu: "k-tytul-karty", podtytul: item.temat || null },
    h("div", { klasa: "git-pozycja-pasek", klucz: "git|q|pasek|" + item.id },
      plakietka(gitTone(GIT_QUEUE_TONES[item.stan] || "neutralna"), GIT_QUEUE_STATES[item.stan] || item.stan, item.stan === "wymaga-rebase" ? "Gałąź nie zawiera najnowszej gałęzi głównej; agent musi ją zaktualizować (rebase)." : null),
      item.typ === "zmiany" ? gitChangesCell(item.liczby) : null, steps),
    item.komentarz ? komunikat("uwaga", "Komentarz dla agenta: " + item.komentarz, null) : null,
    facts.length ? h("dl", { klasa: "git-fakty", klucz: "git|q|fakty|" + item.id }, facts.map((f) => h("div", { klucz: "f|" + f[0] }, h("dt", null, f[0]), h("dd", null, f[1])))) : null,
    item.typ === "zmiany" ? null : h("div", { klasa: "git-podglad-przelacznik", klucz: "git|q|podglad|" + item.id },
      gitButton("git|q|pokaz|" + item.id, open ? "Ukryj zmiany" : "Podgląd zmian", "Pokazuje commity i pliki tej gałęzi względem gałęzi głównej.", () => { view.set(keyOpen, !open); odswiezWidok(); })),
    open && state ? gitComparePanel(server, repo, state, queue.baza, item.ref, "q|" + item.id) : null);
}

function gitRejectPrompt(server, repo, item) {
  const key = server + "." + repo + "|" + item.id;
  const current = gitState.rejects.get(key);
  if (current === undefined) {
    gitState.rejects.set(key, "");
    odswiezWidok();
    return;
  }
  gitState.rejects.delete(key);
  odswiezWidok();
}

function gitRejectForms(server, repo, queue) {
  const forms = [];
  for (const item of queue.pozycje) {
    const key = server + "." + repo + "|" + item.id;
    if (!gitState.rejects.has(key)) continue;
    const text = gitState.rejects.get(key);
    forms.push(blok({ klucz: "git|odrzuc|" + item.id, tytul: "Odrzucić gałąź " + item.galaz + "?", klasaTytulu: "k-tytul-karty", podtytul: "Komentarz zobaczy agent, który pracuje na tej gałęzi." },
      h("div", { klasa: "pole", klucz: "git|odrzuc|pole|" + item.id },
        h("label", { for: "git-odrzuc-" + item.id }, "Komentarz dla agenta"),
        h("textarea", { id: "git-odrzuc-" + item.id, klasa: "git-pole-tekst", rows: "3", wartosc: text, maxlength: "2000", oninput: (e) => { gitState.rejects.set(key, e.target.value); } })),
      h("div", { klasa: "git-pozycja-pasek", klucz: "git|odrzuc|pasek|" + item.id },
        gitButton("git|odrzuc|dalej|" + item.id, "Dalej…", "Otwiera okno potwierdzenia odrzucenia.", () => {
          const comment = String(gitState.rejects.get(key) || "").trim();
          if (!comment) return;
          gitRejectWindow(server, repo, item, comment);
        }, "przycisk"),
        gitButton("git|odrzuc|anuluj|" + item.id, "Anuluj", "Zamyka formularz bez odrzucania.", () => { gitState.rejects.delete(key); odswiezWidok(); }))));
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
  if (!queue.pozycje.length) parts.push(blok({ klucz: "git|kolejka|pusta", tytul: "Oczekuje na zatwierdzenie", klasaTytulu: "k-tytul-karty" },
    pustyKomunikat("Nic nie czeka na zatwierdzenie w tym klonie" + (queue.baza ? " (względem " + queue.baza + ")" : "") + ".")));
  return parts.concat(gitRejectForms(server, repo, queue), queue.pozycje.map((item) => gitQueueItemBlock(server, repo, item, queue)));
}

/* Zmiany: lista plików z zaznaczaniem, wiadomość commitu i różnica wybranego pliku. */
function gitChangesTab(server, repo, state, t) {
  const note = gitPlaceholder(state.status, "zmiany", () => gitLoad(state.status, server, GIT_READS.status, { repo }, true), "git|zmiany");
  if (note) return [note];
  const status = state.status.data;
  const key = gitRepoKey(server, repo);
  if (!gitState.messages.has(key)) gitState.messages.set(key, { text: "", touched: false, version: 0 });
  const message = gitState.messages.get(key);
  const elements = status.zmiany.map((c) => ({ id: c.sciezka, etykieta: c.sciezka, dostepny: c.rodzaj !== "konflikt" ? true : false, powod: c.rodzaj === "konflikt" ? "Plik ma nierozwiązany konflikt." : null, dane: c }));
  const byId = new Map(elements.map((e) => [e.id, e]));
  const z = zaznaczanie("git-zmiany|" + key, { etykieta: "pliki", elementy: elements, nazwaPliku: "zmiany-" + repo, kolumnyCsv: ["Plik", "Rodzaj", "Dodane", "Usunięte"] });
  const selected = z.wybrane().map((e) => e.dane);
  // Uzgadnianie widoku nie zmienia wartości istniejącego pola, więc zmiana podpowiedzi tworzy pole od nowa (inny klucz); wpisany przez użytkownika tekst nigdy nie jest nadpisywany.
  if (!message.touched) {
    const suggestion = gitSuggestSubject(selected);
    if (suggestion !== message.text) { message.text = suggestion; message.version += 1; }
  }
  const wanted = t.parametry && t.parametry.panel ? t.parametry.panel : null;
  const rows = status.zmiany.map((c) => ({
    klucz: c.sciezka,
    komorki: {
      plik: h("span", null, h("a", { klasa: "tabela-nazwa-wiersza", href: gitRepoAddress(server, repo, "zmiany", { panel: c.sciezka }), tabindex: "-1", opis: "Pokazuje różnicę tego pliku pod listą." }, c.sciezka),
        c.poprzednia ? h("span", { klasa: "tabela-druga-linia" }, "z " + c.poprzednia) : null),
      rodzaj: gitKindBadge(c.rodzaj), indeks: c.w_indeksie ? plakietka("info", "W indeksie", "Zmiana jest już dodana do indeksu git.") : "—",
      zmiany: c.dodane === null || c.dodane === undefined ? "—" : h("span", null, h("span", { klasa: "git-dodane" }, "+" + c.dodane), " ", h("span", { klasa: "git-usuniete" }, "−" + c.usuniete)),
    },
  }));
  const blocked = status.operacja ? "W klonie trwa operacja git (" + status.operacja + ")." : (!status.galaz ? "Klon nie jest na żadnej gałęzi." : (!selected.length ? "Zaznacz pliki do zatwierdzenia." : (!message.text.trim() ? "Wpisz wiadomość commitu." : null)));
  const form = h("div", { klasa: "git-formularz", klucz: "git|commit|formularz" },
    h("div", { klasa: "pole", klucz: "git|commit|pole" },
      h("label", { for: "git-wiadomosc" }, "Wiadomość commitu"),
      h("textarea", { id: "git-wiadomosc", klucz: "git|msg|" + message.version, klasa: "git-pole-tekst", rows: "4", wartosc: message.text, maxlength: "3000", oninput: (e) => { message.text = e.target.value; message.touched = true; } }),
      h("p", { klasa: "pole-podpowiedz" }, "Usługa dopisze na końcu wiersz: " + GIT_TRAILER)),
    przyciskAkcji({ klucz: "git|commit|zatwierdz", tekst: "Zatwierdź zaznaczone…", dostepna: !blocked, powodBlokady: blocked || "", wariant: "przycisk", maly: false,
      opis: "Otwiera okno potwierdzenia z listą plików, wiadomością i gałęzią. Commit powstaje dopiero po potwierdzeniu.",
      dziala: () => gitCommitWindow(server, repo, selected.map((c) => c.sciezka), gitWithTrailer(message.text)) }));
  const list = blok({ klucz: "git|zmiany", tytul: "Zmiany w klonie", klasaTytulu: "k-tytul-karty", podtytul: status.galaz ? "Gałąź " + status.galaz + " · " + gitCountsText(status.liczby) : "Głowa odłączona" },
    status.obcieto ? komunikat("uwaga", "Lista jest obcięta: klon ma bardzo dużo zmian.", null) : null,
    status.zmiany.length ? [z.pasek(), tabela({
      id: "git-zmiany", etykieta: "Zmienione pliki", rejestr: "git", zaznaczanie: false, pusty: "Brak zmian.",
      kolumny: [z.kolumna, { id: "plik", naglowek: "Plik", glowna: true, priorytet: 1 }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 1 }, { id: "indeks", naglowek: "Indeks", priorytet: 3 }, { id: "zmiany", naglowek: "Wiersze", priorytet: 2, liczba: true }],
      wiersze: rows.map((w) => Object.assign({}, w, { komorki: Object.assign({}, w.komorki, { wybor: z.komorka(byId.get(w.klucz)) }) })),
    }), form] : pustyKomunikat("Klon nie ma niezatwierdzonych zmian."));
  const parts = [list];
  if (wanted && status.zmiany.some((c) => c.sciezka === wanted)) {
    const diff = gitLoadDiff(server, repo, state, wanted, "robocze", {});
    parts.push(blok({ klucz: "git|roznica", tytul: "Różnica pliku", klasaTytulu: "k-tytul-karty" }, gitDiffBlock(key, state, diff.resource, wanted, diff.retry)));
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
  const svg = s("svg", { class: "git-wykres", width: String(width * lane), height: String(height), viewBox: "0 0 " + width * lane + " " + height, "aria-hidden": "true", focusable: "false" });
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
  return tablica(commit.odnosniki).filter((o) => o.rodzaj !== "head").map((o) => h("span", { klasa: ["git-odnosnik", "git-odnosnik-" + o.rodzaj], klucz: "o|" + o.nazwa },
    o.rodzaj === "tag" ? "tag " + o.nazwa : o.nazwa));
}

function gitCommitDetails(server, repo, state, revision) {
  const resource = gitKeyed(state.commits, revision);
  gitLoad(resource, server, GIT_READS.commit, { repo, rewizja: revision }, false);
  const note = gitPlaceholder(resource, "commit", () => gitLoad(resource, server, GIT_READS.commit, { repo, rewizja: revision }, true), "git|commit|" + revision);
  if (note) return blok({ klucz: "git|commit", tytul: "Commit " + gitShort(revision), klasaTytulu: "k-tytul-karty" }, note);
  const c = resource.data;
  const key = gitRepoKey(server, repo);
  const fileList = h("ul", { klasa: "git-pliki", klucz: "git|commit|pliki" }, tablica(c.pliki).map((f) => h("li", { klucz: "pc|" + f.sciezka },
    gitKindBadge(f.zmiana === "dodany" ? "nowy" : f.zmiana === "usuniety" ? "usuniety" : f.zmiana === "przeniesiony" ? "przeniesiony" : "zmieniony"),
    h("a", { href: gitRepoAddress(server, repo, "historia", { rewizja: c.rewizja, panel: f.sciezka }), opis: "Pokazuje różnicę tego pliku w commicie." }, f.sciezka),
    f.dodane === null ? null : h("span", { klasa: "git-dodane" }, "+" + f.dodane), f.dodane === null ? null : h("span", { klasa: "git-usuniete" }, "−" + f.usuniete))));
  const panel = app.trasa && app.trasa.parametry ? app.trasa.parametry.panel : null;
  const diff = panel && tablica(c.pliki).some((f) => f.sciezka === panel) ? gitLoadDiff(server, repo, state, panel, "commit", { rewizja: c.rewizja }) : null;
  return blok({ klucz: "git|commit", tytul: "Commit " + gitShort(c.rewizja), klasaTytulu: "k-tytul-karty", podtytul: c.autor + " · " + (czasZWiekiem(c.czas) || "") },
    h("pre", { klasa: "git-komunikat-commitu", klucz: "git|commit|tresc" }, c.komunikat),
    h("p", { klasa: "k-maly" }, "Zmienione pliki: " + tablica(c.pliki).length + "."), fileList,
    h("div", { klasa: "git-pozycja-pasek", klucz: "git|commit|akcje" },
      przyciskAkcji({ klucz: "git|commit|cofnij", tekst: "Cofnij commit…", dostepna: c.rodzice.length === 1, powodBlokady: c.rodzice.length > 1 ? "Scalenia nie da się cofnąć jednym krokiem." : "To pierwszy commit repozytorium.", maly: true, wariant: "przycisk-obrys",
        opis: "Dodaje na bieżącej gałęzi commit odwracający zmiany tego commitu, po potwierdzeniu.", dziala: () => gitRevertWindow(server, repo, c.rewizja) })),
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
  const select = h("label", { klasa: "filtry-pole", klucz: "git|hist|zakres" }, h("span", { klasa: "filtry-etykieta" }, "Zakres"),
    h("select", { klasa: "filtry-lista", "aria-label": "Zakres historii", onchange: (e) => { location.hash = gitRepoAddress(server, repo, "historia", { strona: e.target.value === "wszystkie" ? null : e.target.value }); } },
      [h("option", { value: "wszystkie", selected: scope === "wszystkie" ? true : null }, "Wszystkie gałęzie")].concat(branches.map((b) => h("option", { value: b, selected: scope === b ? true : null }, b)))));
  const parts = [];
  const revision = t.parametry && t.parametry.rewizja ? t.parametry.rewizja : null;
  if (revision) parts.push(gitCommitDetails(server, repo, state, revision));
  if (note) return parts.concat(blok({ klucz: "git|historia", tytul: "Historia", klasaTytulu: "k-tytul-karty", akcja: select }, note));
  const history = resource.data;
  const graph = gitGraph(history.wpisy);
  const list = h("ol", { klasa: "git-historia", klucz: "git|historia|lista" }, history.wpisy.map((c, i) => h("li", { klasa: ["git-historia-wiersz", revision && c.rewizja.startsWith(revision) && "git-historia-wybrany"], klucz: "h|" + c.rewizja },
    gitGraphCell(graph.wiersze[i], graph.szerokosc),
    h("div", { klasa: "git-historia-tresc" }, h("div", { klasa: "git-historia-temat" }, h("a", { href: gitRepoAddress(server, repo, "historia", { rewizja: c.rewizja, strona: scope === "wszystkie" ? null : scope }), opis: "Pokazuje szczegóły commitu." }, c.temat), gitRefBadges(c)),
      h("div", { klasa: "git-historia-meta" }, h("code", { klasa: "git-skrot" }, gitShort(c.rewizja)), " · " + c.autor + " · " + (czasZWiekiem(c.czas) || ""))))));
  parts.push(blok({ klucz: "git|historia", tytul: "Historia i wykres gałęzi", klasaTytulu: "k-tytul-karty", podtytul: scope === "wszystkie" ? "Wszystkie gałęzie, od najnowszego commitu." : "Gałąź " + scope + ".", akcja: select },
    list, history.wiecej ? gitButton("git|hist|wiecej", "Pokaż kolejne", "Wczytuje starsze commity.", () => { state.historyLimit += GIT_HISTORY_PAGE; odswiezWidok(); }) : null));
  return parts;
}

function gitBranchesTab(server, repo, state) {
  gitLoad(state.branches, server, GIT_READS.branches, { repo }, false, GIT_LIST_MAX_AGE_MS);
  const note = gitPlaceholder(state.branches, "gałęzie", () => gitLoad(state.branches, server, GIT_READS.branches, { repo }, true), "git|galezie");
  if (note) return [note];
  const data = state.branches.data;
  const rows = data.galezie.map((b) => ({
    klucz: b.galaz,
    komorki: {
      galaz: h("span", null, h("a", { klasa: "tabela-nazwa-wiersza", href: gitRepoAddress(server, repo, "historia", { strona: b.lokalna ? b.galaz : null }), tabindex: "-1", opis: "Pokazuje historię tej gałęzi." }, b.galaz),
        h("span", { klasa: "tabela-druga-linia" }, (b.lokalna ? "lokalna" : "zdalna") + (b.biezaca ? " · bieżąca" : "") + (b.upstream ? " · śledzi " + b.upstream : ""))),
      commit: h("span", null, b.temat, h("span", { klasa: "tabela-druga-linia" }, b.autor + " · " + (czasZWiekiem(b.czas) || ""))),
      rozjazd: b.przed === null || b.glowna ? "—" : h("span", { klasa: "git-rozjazd", opis: "Commity przed gałęzią główną (↑) i za nią (↓)." }, "↑" + b.przed + " ↓" + b.za),
      stan: b.glowna ? plakietka("neutralna", "Główna", null) : (b.przed === 0 ? plakietka("ok", "Zawarta w głównej", null) : (b.za > 0 ? plakietka("uwaga", "Wymaga aktualizacji", null) : plakietka("info", "Oczekuje", null))),
      porownaj: b.glowna ? null : h("a", { klasa: "przycisk przycisk-maly przycisk-obrys", href: gitRepoAddress(server, repo, "porownanie", { strona: b.galaz }), opis: "Porównuje tę gałąź z gałęzią główną." }, "Porównaj"),
    },
  }));
  return [blok({ klucz: "git|galezie", tytul: "Gałęzie", klasaTytulu: "k-tytul-karty", podtytul: (data.baza ? "Liczby względem " + data.baza + ". " : "") + ilosc(rows.length, "gałąź", "gałęzie", "gałęzi") + "." },
    tabela({ id: "git-galezie", etykieta: "Gałęzie klonu", rejestr: "git", zaznaczanie: false, pusty: "Klon nie ma gałęzi.",
      kolumny: [{ id: "galaz", naglowek: "Gałąź", glowna: true, priorytet: 1 }, { id: "commit", naglowek: "Ostatni commit", priorytet: 2, szeroka: true }, { id: "rozjazd", naglowek: "Rozjazd", priorytet: 2, liczba: true },
        { id: "stan", naglowek: "Stan", priorytet: 1 }, { id: "porownaj", naglowek: "", priorytet: 1, akcja: true }], wiersze: rows }))];
}

/* Porównanie dwóch gałęzi: commity, pliki i różnica wybranego pliku (źródło „zakres”: od wspólnego przodka). */
function gitComparePanel(server, repo, state, base, head, scopeKey) {
  const key = base + "..." + head;
  const resource = gitKeyed(state.compares, key);
  const parameters = { repo, baza: base, glowa: head };
  gitLoad(resource, server, GIT_READS.compare, parameters, false);
  const note = gitPlaceholder(resource, "porównanie", () => gitLoad(resource, server, GIT_READS.compare, parameters, true), "git|porownanie|" + scopeKey);
  if (note) return h("div", { klasa: "git-porownanie", klucz: "git|porownanie|" + scopeKey }, note);
  const c = resource.data;
  const selectedKey = "git|plik|" + scopeKey;
  const selectedPath = gitState.openQueue.get(selectedKey) || null;
  const files = h("ul", { klasa: "git-pliki", klucz: "git|pliki|" + scopeKey }, c.pliki.map((f) => h("li", { klucz: "pp|" + f.sciezka },
    gitKindBadge(f.zmiana === "dodany" ? "nowy" : f.zmiana === "usuniety" ? "usuniety" : f.zmiana === "przeniesiony" ? "przeniesiony" : "zmieniony"),
    h("button", { type: "button", klasa: "git-link-plik", "aria-pressed": selectedPath === f.sciezka ? "true" : "false", onclick: () => { gitState.openQueue.set(selectedKey, selectedPath === f.sciezka ? null : f.sciezka); odswiezWidok(); } }, f.sciezka),
    f.dodane === null ? null : h("span", { klasa: "git-dodane" }, "+" + f.dodane), f.dodane === null ? null : h("span", { klasa: "git-usuniete" }, "−" + f.usuniete))));
  const diff = selectedPath ? gitLoadDiff(server, repo, state, selectedPath, "zakres", { baza: base, glowa: head }) : null;
  return h("div", { klasa: "git-porownanie", klucz: "git|porownanie|" + scopeKey },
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
  const select = (label, value, onChange, keyName) => h("label", { klasa: "filtry-pole", klucz: "git|por|" + keyName }, h("span", { klasa: "filtry-etykieta" }, label),
    h("select", { klasa: "filtry-lista", "aria-label": label, onchange: (e) => onChange(e.target.value) }, names.map((n) => h("option", { value: n, selected: n === value ? true : null }, n))));
  const controls = h("div", { klasa: "git-porownanie-wybor", klucz: "git|por|wybor" },
    select("Baza", base, (v) => { gitState.compareBase.set(key, v); odswiezWidok(); }, "baza"),
    select("Gałąź", head, (v) => { zmienParametryAdresu({ strona: v }); odswiezWidok(); }, "glowa"));
  if (!head || !base) return [blok({ klucz: "git|porownanie", tytul: "Porównanie gałęzi", klasaTytulu: "k-tytul-karty" }, pustyKomunikat("Klon nie ma gałęzi do porównania."))];
  return [blok({ klucz: "git|porownanie", tytul: "Porównanie gałęzi", klasaTytulu: "k-tytul-karty", podtytul: head + " względem " + base + "." }, controls, base === head ? komunikat("info", "Wybrano tę samą gałąź jako bazę i do porównania.", null) : gitComparePanel(server, repo, state, base, head, "tab"))];
}

function gitJournalTab(server, repo, state) {
  gitLoad(state.journal, server, GIT_READS.journal, { repo }, false, GIT_LIST_MAX_AGE_MS);
  const note = gitPlaceholder(state.journal, "czynności", () => gitLoad(state.journal, server, GIT_READS.journal, { repo }, true), "git|czynnosci");
  if (note) return [note];
  const entries = state.journal.data.wpisy;
  const rows = entries.map((e) => ({
    klucz: e.id,
    komorki: {
      czas: czasZWiekiem(e.czas), czynnosc: h("span", null, GIT_ACTION_LABELS[e.akcja] || e.akcja, h("span", { klasa: "tabela-druga-linia" }, gitJournalText(e))), kto: e.kto || "—",
      opis: e.komunikat || (e.pliki ? ilosc(e.pliki.length, "plik", "pliki", "plików") : "—"),
      cofniecie: e.cofniete_przez ? plakietka("neutralna", "Cofnięta", null) : (gitCanUndo(e) ? przyciskAkcji({ klucz: "git|cofnij|" + e.id, tekst: "Cofnij…", dostepna: true, maly: true, wariant: "przycisk-obrys",
        opis: "Przywraca lokalną gałąź do rewizji sprzed tej czynności (dopóki nie została wypchnięta), po potwierdzeniu.", dziala: () => gitUndoWindow(server, repo, e.id) }) : null),
    },
  }));
  return [blok({ klucz: "git|czynnosci", tytul: "Historia czynności", klasaTytulu: "k-tytul-karty", podtytul: "Commity, scalenia, pushe i cofnięcia wykonane z tej strony." },
    tabela({ id: "git-czynnosci", etykieta: "Historia czynności Git", rejestr: "git", zaznaczanie: false, pusty: "Ze strony nie wykonano jeszcze żadnej czynności w tym klonie.",
      kolumny: [{ id: "czas", naglowek: "Kiedy", priorytet: 1 }, { id: "czynnosc", naglowek: "Czynność", glowna: true, priorytet: 1 }, { id: "kto", naglowek: "Wykonał", priorytet: 3 },
        { id: "opis", naglowek: "Opis", priorytet: 2, szeroka: true }, { id: "cofniecie", naglowek: "", priorytet: 1, akcja: true }], wiersze: rows }))];
}

function gitTabsFor(server, repo, tab, state) {
  const counts = { kolejka: state.queue.data ? state.queue.data.pozycje.length : null, zmiany: state.status.data ? state.status.data.zmiany.length : null };
  return {
    label: "Karty klonu Git", active: tab,
    items: GIT_TABS.map((id) => ({ id, label: GIT_TAB_LABELS[id], address: gitRepoAddress(server, repo, id), count: counts[id] === undefined ? null : counts[id] })),
  };
}

function gitInvalidRepo(t, waiting, path) {
  const base = { tytul: "Git", kicker: "Agenci i Config", h1: waiting ? "Git" : "Nie ma takiego klonu", lead: "Klon git na obu serwerach." };
  if (waiting) return Object.assign(base, { tresc: [ladowanie("Szukam klonu…", "git|szukaj-klonu")] });
  return Object.assign(base, {
    tresc: [komunikat("krytyczne", path ? "Nie znaleziono klonu git w katalogu " + path + "." : "Adres „" + (t && t.repo) + "” nie wskazuje klonu git. Poprawny ma postać <serwer>.<klon>.",
      h("a", { klasa: "link-strzalka", href: routeAddress("git", {}) }, "Wróć do listy klonów"))],
  });
}

/* Adres z innych stron (Projekty): `#/git/<nazwa>?katalog=<ścieżka klonu>` — klon jest szukany na obu serwerach po ścieżce (albo po nazwie) i adres zastępowany kanonicznym. */
function gitResolveRepo(t) {
  const parsed = gitParseRepoKey(t && t.repo);
  if (parsed) return { parsed };
  const path = t && t.parametry && t.parametry.katalog ? t.parametry.katalog.replace(/\/+$/, "") : null;
  if (!gitConnected()) return { waiting: true, path };
  gitEnsureLists(false);
  const rows = gitListRows();
  const candidates = path ? rows.filter((r) => String(r.sciezka).replace(/\/+$/, "") === path) : rows.filter((r) => r.nazwa === t.repo || r.id === t.repo);
  if (candidates.length === 1) {
    location.replace(gitRepoAddress(candidates[0].serwer, candidates[0].id, t.parametry && t.parametry.karta));
    return { waiting: true, path };
  }
  const loading = gitServers().some((name) => !gitState.lists.get(name) || (gitState.lists.get(name).data === null && !gitState.lists.get(name).error));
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
  const connected = gitConnected();
  const resources = { kolejka: state.queue, zmiany: state.status, historia: state.history.values().next().value || state.branches, galezie: state.branches, porownanie: state.branches, czynnosci: state.journal };
  const info = (state.queue.data && state.queue.data.klon) || (state.status.data && state.status.data.klon) || null;
  const base = {
    tytul: "Git · " + (info ? info.nazwa : repo) + " · " + GIT_TAB_LABELS[tab], kicker: "Git · " + server, h1: info ? info.nazwa : repo, okruszek: info ? info.nazwa : repo,
    lead: info ? info.rodzaj_opis + " na serwerze " + server + ": " + info.sciezka : "Klon git na serwerze " + server + ".",
    refresh: () => gitInvalidate(key),
    freshness: { at: resources[tab].fetchedAt || null, source: "manual", connected }, tabs: false,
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
