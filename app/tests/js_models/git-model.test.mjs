// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy danych strony „Git” bez DOM: klucz klonu, wiadomość z wymaganym wierszem, filtry listy, widoki różnic (obok siebie i scalony), podświetlenie, wykres gałęzi, kolejka.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/git/git-model.js";
import { filterItems } from "../../template/common/list-state.js";

const l = (t, s, n, x) => ({ t, s, n, x });

test("klucz klonu składa się z serwera i identyfikatora i wraca bez zmian", () => {
  assert.equal(m.gitRepoKey("danaco-server", "projekt-danaco-diagnostic"), "danaco-server.projekt-danaco-diagnostic");
  assert.deepEqual(m.gitParseRepoKey("danaco-nexus.robocze-git"), { server: "danaco-nexus", id: "robocze-git" });
  for (const zly of ["bez-kropki", "a.b.c", "../x.y", "serwer.", ".id", "Serwer.id", null, 5]) assert.equal(m.gitParseRepoKey(zly), null, String(zly));
});

test("wiadomość commitu kończy się dokładnie jednym wierszem Co-Authored-By", () => {
  assert.equal(m.gitWithTrailer("Dodaj stronę"), "Dodaj stronę\n\n" + m.GIT_TRAILER + "\n");
  assert.equal(m.gitWithTrailer("Temat\n\nOpis\n\n" + m.GIT_TRAILER), "Temat\n\nOpis\n\n" + m.GIT_TRAILER + "\n");
  assert.equal(m.gitWithTrailer("  \n "), "");
  assert.equal(m.gitWithTrailer(m.GIT_TRAILER), "");
  assert.equal(m.gitWithTrailer("A\r\n\r\nB\r\n"), "A\n\nB\n\n" + m.GIT_TRAILER + "\n");
});

test("podpowiedź tematu commitu zależy od liczby i rodzaju plików", () => {
  assert.equal(m.gitSuggestSubject([]), "");
  assert.equal(m.gitSuggestSubject([{ rodzaj: "nowy", sciezka: "a.py" }]), "Dodaj a.py");
  assert.equal(m.gitSuggestSubject([{ rodzaj: "usuniety", sciezka: "a.py" }]), "Usuń a.py");
  assert.equal(m.gitSuggestSubject([{ rodzaj: "zmieniony", sciezka: "a.py" }]), "Zmień a.py");
  assert.equal(m.gitSuggestSubject([{ rodzaj: "nowy", sciezka: "a" }, { rodzaj: "nowy", sciezka: "b" }]), "Dodaj 2 pliki");
  assert.equal(m.gitSuggestSubject([{ rodzaj: "nowy", sciezka: "a" }, { rodzaj: "zmieniony", sciezka: "b" }]), "Zmień 2 pliki");
});

test("opis liczby zmian po polsku", () => {
  assert.equal(m.gitCountsText(null), "—");
  assert.equal(m.gitCountsText({ zmienione: 0, nowe: 0, usuniete: 0, przeniesione: 0, konflikty: 0 }), "czysto");
  assert.equal(m.gitCountsText({ zmienione: 1, nowe: 2, usuniete: 5, przeniesione: 0, konflikty: 1 }), "1 zmieniony, 2 nowe, 5 usuniętych, 1 konflikt");
  assert.equal(m.gitCountsText({ zmienione: 22, nowe: 12 }), "22 zmienione, 12 nowych");
});

const REPOS = [
  { serwer: "danaco-server", id: "projekt-a", nazwa: "a", galaz: "main", czysto: true, zmiany: { razem: 0 }, oczekuje: 0, blad: null },
  { serwer: "danaco-server", id: "robocze-git", nazwa: "git", galaz: "feature/git", czysto: false, zmiany: { razem: 4 }, oczekuje: 2, blad: null },
  { serwer: "danaco-nexus", id: "robocze-x", nazwa: "x", galaz: null, czysto: null, zmiany: null, oczekuje: 0, blad: "Nie odczytano" },
  { serwer: "danaco-nexus", id: "projekt-b", nazwa: "b", galaz: "main", czysto: false, zmiany: { razem: 9 }, oczekuje: 0, blad: null },
];

test("filtry listy klonów z klocka listy: cechy, serwer i tekst", () => {
  const config = { text: m.gitCloneText, dimensions: m.gitCloneDimensions(REPOS) };
  const ids = (stan) => filterItems(REPOS, Object.assign({ q: "", filters: {} }, stan), config).map((r) => r.id);
  assert.deepEqual(ids({}), ["projekt-a", "robocze-git", "robocze-x", "projekt-b"]);
  assert.deepEqual(ids({ filters: { zmiany: ["tak"] } }), ["robocze-git", "projekt-b"]);
  assert.deepEqual(ids({ filters: { oczekuje: ["tak"] } }), ["robocze-git"]);
  assert.deepEqual(ids({ filters: { bledy: ["tak"] } }), ["robocze-x"]);
  assert.deepEqual(ids({ filters: { serwer: ["danaco-nexus"] } }), ["robocze-x", "projekt-b"]);
  assert.deepEqual(ids({ filters: { serwer: ["danaco-nexus"], zmiany: ["tak"] } }), ["projekt-b"]);
  assert.deepEqual(ids({ q: " FEATURE " }), ["robocze-git"]);
  assert.deepEqual(ids({ q: "nie ma" }), []);
});

test("sortowanie: najpierw oczekujące, potem z największą liczbą zmian", () => {
  assert.deepEqual(m.gitSortRepos(REPOS).map((r) => r.id), ["robocze-git", "projekt-b", "robocze-x", "projekt-a"]);
});

test("wymiary filtra mają opcje serwerów z listy i po jednej opcji dla cech", () => {
  const d = m.gitCloneDimensions(REPOS);
  assert.deepEqual(d.map((x) => x.id), ["zmiany", "oczekuje", "bledy", "serwer"]);
  assert.deepEqual(d.find((x) => x.id === "serwer").options.map((o) => o.value), ["danaco-nexus", "danaco-server"]);
  assert.ok(d.filter((x) => x.id !== "serwer").every((x) => x.options.length === 1 && x.options[0].value === "tak"));
});

const ROZNICA = [l("=", 1, 1, "a"), l("-", 2, null, "stary wiersz"), l("-", 3, null, "drugi usuniety"), l("+", null, 2, "nowy wiersz"), l("=", 4, 3, "b"), l("+", null, 4, "dodany na końcu"),
  { t: "~", ukryte: 7 }];

test("widok obok siebie zestawia usunięte i dodane wiersze parami", () => {
  const wiersze = m.gitSideBySide(ROZNICA);
  assert.deepEqual(wiersze.map((w) => w.typ), ["bez-zmian", "zmiana", "usuniecie", "bez-zmian", "dodanie", "pominiete"]);
  assert.equal(wiersze[1].lewy.x, "stary wiersz");
  assert.equal(wiersze[1].prawy.x, "nowy wiersz");
  assert.ok(wiersze[1].para.stary.some((p) => p.zm));
  assert.equal(wiersze[2].prawy, null);
  assert.equal(wiersze[4].lewy, null);
  assert.equal(wiersze[5].ukryte, 7);
});

test("widok scalony zachowuje kolejność, a równe bloki dostają podświetlenie w wierszu", () => {
  const wiersze = m.gitUnified(ROZNICA);
  assert.deepEqual(wiersze.map((w) => w.typ), ["bez-zmian", "usuniecie", "usuniecie", "dodanie", "bez-zmian", "dodanie", "pominiete"]);
  assert.equal(wiersze[1].para, null, "bloki o różnej długości bez podświetlenia wewnątrz wiersza");
  const rowne = m.gitUnified([l("-", 1, null, "x = 1"), l("+", null, 1, "x = 2")]);
  assert.deepEqual(rowne[0].para, [{ x: "x = ", zm: false }, { x: "1", zm: true }]);
  assert.deepEqual(rowne[1].para, [{ x: "x = ", zm: false }, { x: "2", zm: true }]);
});

test("podświetlenie zmian w wierszu: wspólny początek, koniec i zmienione słowa", () => {
  assert.deepEqual(m.gitIntraline("print(x)", "print(y)"), { stary: [{ x: "print(", zm: false }, { x: "x", zm: true }, { x: ")", zm: false }], nowy: [{ x: "print(", zm: false }, { x: "y", zm: true }, { x: ")", zm: false }] });
  const wynik = m.gitIntraline("alfa beta gamma", "alfa delta gamma");
  assert.deepEqual(wynik.stary.filter((p) => p.zm).map((p) => p.x), ["beta"]);
  assert.deepEqual(wynik.nowy.filter((p) => p.zm).map((p) => p.x), ["delta"]);
  assert.equal(wynik.stary.map((p) => p.x).join(""), "alfa beta gamma");
  const calkiem = m.gitIntraline("", "nowy");
  assert.deepEqual(calkiem.nowy, [{ x: "nowy", zm: true }]);
  const dlugi = m.gitIntraline("a ".repeat(500), "b ".repeat(500));
  assert.equal(dlugi.nowy.map((p) => p.x).join(""), "b ".repeat(500));
});

test("podświetlanie składni: komentarze, napisy, liczby i słowa kluczowe", () => {
  const typy = (tekst, jezyk) => m.gitHighlight(tekst, jezyk).filter((p) => p.typ).map((p) => p.typ + ":" + p.x);
  assert.deepEqual(typy("const a = 'x'; // koniec", "js"), ["slowo:const", "napis:'x'", "komentarz:// koniec"]);
  assert.deepEqual(typy("def f(x): return 42  # liczba", "py"), ["slowo:def", "slowo:return", "liczba:42", "komentarz:# liczba"]);
  assert.deepEqual(typy('{"a": true, "b": 3}', "json"), ["napis:\"a\"", "slowo:true", "napis:\"b\"", "liczba:3"]);
  assert.deepEqual(m.gitHighlight("# Tytuł", "md"), [{ x: "# Tytuł", typ: null }]);
  assert.equal(m.gitHighlight("zwykły tekst", null).length, 1);
  assert.equal(m.gitHighlight("x".repeat(1000), "js").length, 1);
  assert.equal(m.gitHighlight("klasa classic", "js").some((p) => p.typ === "slowo"), false, "słowo kluczowe tylko jako całe słowo");
  assert.equal(m.gitLanguage("app/a.py"), "py");
  assert.equal(m.gitLanguage("README"), null);
  assert.equal(m.gitLanguage("x.MJS"), "js");
});

test("wykres gałęzi: liniowa historia na jednym torze", () => {
  const g = m.gitGraph([{ rewizja: "c", rodzice: ["b"] }, { rewizja: "b", rodzice: ["a"] }, { rewizja: "a", rodzice: [] }]);
  assert.equal(g.szerokosc, 1);
  assert.deepEqual(g.wiersze.map((w) => w.kolumna), [0, 0, 0]);
  assert.deepEqual(g.wiersze.map((w) => w.po), [[true], [true], []]);
});

test("wykres gałęzi: rozgałęzienie i scalenie", () => {
  // d (scalenie b i c) → c (gałąź) i b (main) → a
  const g = m.gitGraph([{ rewizja: "d", rodzice: ["b", "c"] }, { rewizja: "c", rodzice: ["a"] }, { rewizja: "b", rodzice: ["a"] }, { rewizja: "a", rodzice: [] }]);
  assert.equal(g.szerokosc, 2);
  const [d, c, b, a] = g.wiersze;
  assert.equal(d.polaczenie, true);
  assert.deepEqual(d.rozchodza, [1]);
  assert.deepEqual([c.kolumna, b.kolumna], [1, 0]);
  assert.deepEqual(a.zbiegaja, [1]);
  assert.equal(a.kolumna, 0);
  assert.deepEqual(a.po, []);
});

test("wykres gałęzi: kilka końców gałęzi dostaje własne tory", () => {
  const g = m.gitGraph([{ rewizja: "x", rodzice: ["a"] }, { rewizja: "y", rodzice: ["a"] }, { rewizja: "a", rodzice: [] }]);
  assert.deepEqual(g.wiersze.map((w) => w.kolumna), [0, 1, 0]);
  assert.deepEqual(g.wiersze[2].zbiegaja, [1]);
});

const POZYCJE = {
  zmiany: { typ: "zmiany", pliki: 3 },
  glowna: { typ: "glowna", galaz: "main" },
  gotowa: { typ: "galaz", ref: "feature/a", lokalna: true, ff: true, wypchnieta: false, stan: "gotowa" },
  wypchnieta: { typ: "galaz", ref: "feature/a", lokalna: true, ff: true, wypchnieta: true, stan: "gotowa" },
  zdalna: { typ: "galaz", ref: "origin/b", lokalna: false, ff: true, wypchnieta: true, stan: "gotowa" },
  rebase: { typ: "galaz", ref: "feature/c", lokalna: true, ff: false, wypchnieta: false, stan: "wymaga-rebase" },
  odrzucona: { typ: "galaz", ref: "feature/d", lokalna: true, ff: true, wypchnieta: false, stan: "odrzucona" },
};

test("kroki kolejki: commit → scalenie → push, odrzucenie i jego cofnięcie", () => {
  const kroki = (p) => m.gitQueueSteps(p).map((s) => s.id);
  assert.deepEqual(kroki(POZYCJE.zmiany), ["commit"]);
  assert.deepEqual(kroki(POZYCJE.glowna), ["push"]);
  assert.deepEqual(kroki(POZYCJE.gotowa), ["push", "merge", "reject"]);
  assert.deepEqual(kroki(POZYCJE.wypchnieta), ["merge", "reject"]);
  assert.deepEqual(kroki(POZYCJE.zdalna), ["merge", "reject"]);
  assert.deepEqual(kroki(POZYCJE.rebase), ["push", "reject"]);
  assert.deepEqual(kroki(POZYCJE.odrzucona), ["push", "unreject"]);
  assert.equal(m.gitQueueTitle(POZYCJE.zmiany), "Niezatwierdzone zmiany (3)");
  assert.equal(m.gitQueueTitle(POZYCJE.zdalna), "Gałąź zdalna origin/b");
});

test("historia czynności: opis i możliwość cofnięcia", () => {
  const wpis = { akcja: "commit", galaz: "feature/a", przed: "abcdef1234567", po: "1234567890abc" };
  assert.equal(m.gitJournalText(wpis), "Commit · feature/a · abcdef12 → 12345678");
  assert.equal(m.gitCanUndo(wpis), true);
  assert.equal(m.gitCanUndo({ ...wpis, cofniete_przez: "x" }), false);
  assert.equal(m.gitCanUndo({ ...wpis, akcja: "push" }), false);
  assert.equal(m.gitCanUndo({ ...wpis, przed: null }), false);
  assert.equal(m.gitShort(null), "—");
  assert.equal(m.gitIsProtected("main"), true);
  assert.equal(m.gitIsProtected("feature/main"), false);
});
