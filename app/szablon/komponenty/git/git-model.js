/* ---------- Git: dane widoków bez DOM (czysta logika; testy w `testy/modele_js/git-model.test.mjs`) ----------
   Klucz klonu w adresie to `<serwer>.<identyfikator>` (`danaco-server.projekt-danaco-diagnostic`): serwer nie zawiera kropki, identyfikator klonu też nie. */

export const GIT_TRAILER = "Co-Authored-By: Danaco Code CLI <support@danaco-group.pl>";
export const GIT_TABS = ["kolejka", "zmiany", "historia", "galezie", "porownanie", "czynnosci"];
export const GIT_KIND_LABELS = { zmieniony: "Zmieniony", nowy: "Nowy", usuniety: "Usunięty", przeniesiony: "Przeniesiony", konflikt: "Konflikt" };
export const GIT_KIND_TONES = { zmieniony: "info", nowy: "ok", usuniety: "krytyczne", przeniesiony: "info", konflikt: "krytyczne" };
export const GIT_KIND_CODES = { zmieniony: "M", nowy: "A", usuniety: "D", przeniesiony: "R", konflikt: "U" };
export const GIT_QUEUE_STATES = { gotowa: "Gotowa", "wymaga-rebase": "Wymaga aktualizacji", odrzucona: "Odrzucona" };
export const GIT_QUEUE_TONES = { gotowa: "ok", "wymaga-rebase": "uwaga", odrzucona: "krytyczne" };
export const GIT_ACTION_LABELS = {
  commit: "Commit", merge: "Scalenie", push: "Push", revert: "Cofnięcie commitu", reset: "Cofnięcie czynności", reject: "Odrzucenie", unreject: "Cofnięcie odrzucenia", fetch: "Pobranie zmian",
};
const GIT_PROTECTED = ["main", "master"];

export function gitRepoKey(server, id) {
  return server + "." + id;
}

export function gitParseRepoKey(key) {
  if (typeof key !== "string") return null;
  const m = /^([a-z][a-z0-9-]{1,40})\.([a-z0-9][a-z0-9-]{0,99})$/.exec(key);
  return m ? { server: m[1], id: m[2] } : null;
}

export function gitIsProtected(branch) {
  return GIT_PROTECTED.includes(branch);
}

/* Wiadomość commitu z wymaganym wierszem na końcu (lustro `git_actions.with_trailer`, tylko do podglądu; zawsze zatwierdza usługa). */
export function gitWithTrailer(message) {
  const lines = String(message || "").replace(/\r\n?/g, "\n").trim().split("\n");
  if (lines.length && lines[lines.length - 1].trim() === GIT_TRAILER) lines.pop();
  const body = lines.join("\n").trimEnd();
  return body ? body + "\n\n" + GIT_TRAILER + "\n" : "";
}

export function gitSuggestSubject(files) {
  if (!files.length) return "";
  if (files.length === 1) return (files[0].rodzaj === "nowy" ? "Dodaj " : files[0].rodzaj === "usuniety" ? "Usuń " : "Zmień ") + files[0].sciezka;
  const kinds = new Set(files.map((f) => f.rodzaj));
  return (kinds.size === 1 && kinds.has("nowy") ? "Dodaj " : "Zmień ") + files.length + " pliki";
}

export function gitCountsText(counts) {
  if (!counts) return "—";
  const parts = [];
  const add = (n, one, few, many) => { if (n) parts.push(n + " " + (n === 1 ? one : (n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14) ? few : many))); };
  add(counts.zmienione, "zmieniony", "zmienione", "zmienionych");
  add(counts.nowe, "nowy", "nowe", "nowych");
  add(counts.usuniete, "usunięty", "usunięte", "usuniętych");
  add(counts.przeniesione, "przeniesiony", "przeniesione", "przeniesionych");
  add(counts.konflikty, "konflikt", "konflikty", "konfliktów");
  return parts.length ? parts.join(", ") : "czysto";
}

/* ---------- Lista klonów: filtr i sortowanie ---------- */
export function gitFilterRepos(rows, filter) {
  const text = String((filter && filter.tekst) || "").trim().toLowerCase();
  const state = (filter && filter.stan) || "wszystkie";
  const server = (filter && filter.serwer) || "wszystkie";
  return rows.filter((r) => {
    if (server !== "wszystkie" && r.serwer !== server) return false;
    if (state === "zmiany" && r.czysto !== false) return false;
    if (state === "oczekuje" && !(r.oczekuje > 0)) return false;
    if (state === "bledy" && !r.blad) return false;
    if (text && !(r.nazwa + " " + r.id + " " + (r.galaz || "") + " " + r.serwer).toLowerCase().includes(text)) return false;
    return true;
  });
}

export function gitSortRepos(rows) {
  return rows.slice().sort((a, b) => (b.oczekuje || 0) - (a.oczekuje || 0) || ((b.zmiany && b.zmiany.razem) || 0) - ((a.zmiany && a.zmiany.razem) || 0)
    || a.serwer.localeCompare(b.serwer) || a.nazwa.localeCompare(b.nazwa));
}

export function gitFilterOptions(rows) {
  const count = (fn) => rows.filter(fn).length;
  return {
    stan: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: rows.length }, { wartosc: "zmiany", tekst: "Ze zmianami", liczba: count((r) => r.czysto === false) },
      { wartosc: "oczekuje", tekst: "Oczekują na zatwierdzenie", liczba: count((r) => r.oczekuje > 0) }, { wartosc: "bledy", tekst: "Z błędem odczytu", liczba: count((r) => !!r.blad) }],
    serwer: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: rows.length }].concat(Array.from(new Set(rows.map((r) => r.serwer))).sort()
      .map((s) => ({ wartosc: s, tekst: s, liczba: count((r) => r.serwer === s) }))),
  };
}

/* ---------- Różnice plików ---------- */
/* Wiersze z API (`{t: "=" | "+" | "-" | "~", s, n, x}`) jako wiersze widoku „obok siebie”: usunięte i dodane wiersze jednego bloku są zestawiane parami. */
export function gitSideBySide(lines) {
  const rows = [];
  let removed = [];
  let added = [];
  const flush = () => {
    const n = Math.max(removed.length, added.length);
    for (let i = 0; i < n; i += 1) {
      const left = removed[i] || null;
      const right = added[i] || null;
      rows.push({ typ: left && right ? "zmiana" : left ? "usuniecie" : "dodanie", lewy: left, prawy: right, para: left && right ? gitIntraline(left.x, right.x) : null });
    }
    removed = [];
    added = [];
  };
  for (const line of lines) {
    if (line.t === "-") removed.push(line);
    else if (line.t === "+") added.push(line);
    else {
      flush();
      rows.push(line.t === "~" ? { typ: "pominiete", ukryte: line.ukryte } : { typ: "bez-zmian", lewy: line, prawy: line, para: null });
    }
  }
  flush();
  return rows;
}

/* Widok scalony: wiersze w kolejności z API; sąsiadujące usunięcie i dodanie dostają podświetlenie wewnątrz wiersza, gdy bloki mają równą długość. */
export function gitUnified(lines) {
  const rows = [];
  let i = 0;
  while (i < lines.length) {
    if (lines[i].t === "-" || lines[i].t === "+") {
      const removed = [];
      const added = [];
      while (i < lines.length && lines[i].t === "-") removed.push(lines[i++]);
      while (i < lines.length && lines[i].t === "+") added.push(lines[i++]);
      const paired = removed.length === added.length;
      removed.forEach((l, k) => rows.push({ typ: "usuniecie", linia: l, para: paired ? gitIntraline(l.x, added[k].x).stary : null }));
      added.forEach((l, k) => rows.push({ typ: "dodanie", linia: l, para: paired ? gitIntraline(removed[k].x, l.x).nowy : null }));
    } else if (lines[i].t === "~") {
      rows.push({ typ: "pominiete", ukryte: lines[i].ukryte });
      i += 1;
    } else {
      rows.push({ typ: "bez-zmian", linia: lines[i] });
      i += 1;
    }
  }
  return rows;
}

const GIT_TOKEN = /[A-Za-z0-9_ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]+|\s+|[^\sA-Za-z0-9_]/gu;
const GIT_MAX_TOKENS = 300;

function gitTokens(text) {
  return String(text).match(GIT_TOKEN) || [];
}

/* Podświetlenie zmian wewnątrz wiersza: fragmenty `{x, zm}` starego i nowego tekstu (najdłuższy wspólny podciąg tokenów; dla bardzo długich wierszy wspólny początek i koniec). */
export function gitIntraline(oldText, newText) {
  const a = gitTokens(oldText);
  const b = gitTokens(newText);
  let start = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start += 1;
  let endA = a.length;
  let endB = b.length;
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) { endA -= 1; endB -= 1; }
  const midA = a.slice(start, endA);
  const midB = b.slice(start, endB);
  const keepA = new Array(midA.length).fill(false);
  const keepB = new Array(midB.length).fill(false);
  if (midA.length && midB.length && midA.length <= GIT_MAX_TOKENS && midB.length <= GIT_MAX_TOKENS) {
    const table = Array.from({ length: midA.length + 1 }, () => new Array(midB.length + 1).fill(0));
    for (let i = midA.length - 1; i >= 0; i -= 1) {
      for (let j = midB.length - 1; j >= 0; j -= 1) table[i][j] = midA[i] === midB[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
    }
    let i = 0;
    let j = 0;
    while (i < midA.length && j < midB.length) {
      if (midA[i] === midB[j]) { keepA[i] = true; keepB[j] = true; i += 1; j += 1; } else if (table[i + 1][j] >= table[i][j + 1]) i += 1;
      else j += 1;
    }
  }
  const build = (head, mid, keep, tail) => {
    const parts = [];
    const push = (x, zm) => {
      if (!x) return;
      const last = parts[parts.length - 1];
      if (last && last.zm === zm) last.x += x;
      else parts.push({ x, zm });
    };
    push(head.join(""), false);
    mid.forEach((token, k) => push(token, !keep[k]));
    push(tail.join(""), false);
    return parts;
  };
  return { stary: build(a.slice(0, start), midA, keepA, a.slice(endA)), nowy: build(b.slice(0, start), midB, keepB, b.slice(endB)) };
}

/* ---------- Podświetlanie składni (lekkie, wierszowe) ---------- */
const GIT_LANGUAGES = {
  js: "js", mjs: "js", cjs: "js", ts: "js", json: "json", py: "py", sh: "sh", bash: "sh", css: "css", html: "html", md: "md", yml: "sh", yaml: "sh", toml: "sh", conf: "sh",
};
const GIT_KEYWORDS = {
  js: "const|let|var|function|return|if|else|for|while|import|export|from|class|new|async|await|try|catch|throw|switch|case|break|continue|default|null|true|false|undefined|typeof|of|in",
  py: "def|class|return|if|elif|else|for|while|import|from|as|with|try|except|finally|raise|lambda|None|True|False|and|or|not|in|is|pass|yield|async|await|self",
  sh: "if|then|else|fi|for|do|done|case|esac|function|exit|echo|export|local|set|true|false",
  css: "important|none|auto|inherit|solid|flex|grid|block|inline",
  json: "true|false|null",
};

export function gitLanguage(path) {
  const m = /\.([A-Za-z0-9]+)$/.exec(String(path || ""));
  return m ? GIT_LANGUAGES[m[1].toLowerCase()] || null : null;
}

/* Fragmenty wiersza `{x, typ}` (typ: komentarz, napis, liczba, slowo, null). Napisy wielowierszowe i komentarze blokowe nie są śledzone między wierszami. */
export function gitHighlight(text, language) {
  const source = String(text);
  if (!language || language === "md" || source.length > 400) return [{ x: source, typ: null }];
  const keywords = GIT_KEYWORDS[language];
  const comment = language === "py" || language === "sh" ? /#.*$/y : language === "json" ? null : language === "html" ? /<!--.*?(?:-->|$)/y : /(?:\/\/.*|\/\*.*?(?:\*\/|$))/y;
  const parts = [];
  let plain = "";
  const flush = () => { if (plain) { parts.push({ x: plain, typ: null }); plain = ""; } };
  const keyword = keywords ? new RegExp("(?:" + keywords + ")\\b", "y") : null;
  const number = /\b\d[\d_.]*\b/y;
  const string = /"(?:\\.|[^"\\])*"?|'(?:\\.|[^'\\])*'?|`(?:\\.|[^`\\])*`?/y;
  let i = 0;
  while (i < source.length) {
    let hit = null;
    for (const [re, typ] of [[comment, "komentarz"], [string, "napis"], [number, "liczba"]]) {
      if (!re) continue;
      re.lastIndex = i;
      const m = re.exec(source);
      if (m && m[0]) { hit = { x: m[0], typ }; break; }
    }
    if (!hit && keyword && (i === 0 || !/[A-Za-z0-9_]/.test(source[i - 1]))) {
      keyword.lastIndex = i;
      const m = keyword.exec(source);
      if (m) hit = { x: m[0], typ: "slowo" };
    }
    if (hit) { flush(); parts.push(hit); i += hit.x.length; } else { plain += source[i]; i += 1; }
  }
  flush();
  return parts;
}

/* ---------- Wykres gałęzi (uproszczony): tory dla historii w kolejności topologicznej ---------- */
export function gitGraph(commits) {
  const rows = [];
  let lanes = [];
  let width = 1;
  for (const commit of commits) {
    let col = lanes.indexOf(commit.rewizja);
    const tip = col === -1;
    if (col === -1) {
      col = lanes.indexOf(null);
      if (col === -1) { col = lanes.length; lanes.push(commit.rewizja); } else lanes[col] = commit.rewizja;
    }
    const before = lanes.slice();
    const converge = [];
    lanes.forEach((h, k) => { if (h === commit.rewizja && k !== col) converge.push(k); });
    const next = lanes.slice();
    for (const k of converge) next[k] = null;
    const parents = commit.rodzice || [];
    const merges = [];
    if (!parents.length) next[col] = null;
    else {
      next[col] = parents[0];
      for (const parent of parents.slice(1)) {
        let k = next.indexOf(parent);
        if (k === -1) {
          k = next.indexOf(null);
          if (k === -1 || k === col) { k = next.length; next.push(parent); } else next[k] = parent;
        }
        merges.push(k);
      }
    }
    while (next.length && next[next.length - 1] === null) next.pop();
    rows.push({
      rewizja: commit.rewizja, kolumna: col, przed: before.map((h) => h !== null), po: next.map((h) => h !== null), zbiegaja: converge, rozchodza: merges,
      polaczenie: parents.length > 1, poczatek: tip,
    });
    width = Math.max(width, before.length, next.length);
    lanes = next;
  }
  return { wiersze: rows, szerokosc: width };
}

export const GIT_LANE_COLORS = ["#1f6feb", "#2da44e", "#bf8700", "#a371f7", "#d1242f", "#0a8f9a", "#bc4c00", "#6e7781"];

/* ---------- Kolejka i historia czynności ---------- */
export function gitQueueTitle(item) {
  if (item.typ === "zmiany") return "Niezatwierdzone zmiany (" + item.pliki + ")";
  if (item.typ === "glowna") return "Gałąź " + item.galaz + " przed GitHubem";
  return (item.lokalna ? "Gałąź " : "Gałąź zdalna ") + item.ref;
}

/* Następne czynności dla pozycji kolejki: scalenie, push, odrzucenie (kolejność zatwierdzania: commit → scalenie → push). */
export function gitQueueSteps(item) {
  if (item.typ === "zmiany") return [{ id: "commit", tekst: "Zatwierdź…" }];
  if (item.typ === "glowna") return [{ id: "push", tekst: "Wypchnij…" }];
  const steps = [];
  if (item.lokalna && !item.wypchnieta) steps.push({ id: "push", tekst: "Wypchnij…" });
  if (item.ff && item.stan !== "odrzucona") steps.push({ id: "merge", tekst: "Scal do main…" });
  steps.push(item.stan === "odrzucona" ? { id: "unreject", tekst: "Cofnij odrzucenie" } : { id: "reject", tekst: "Odrzuć…" });
  return steps;
}

export function gitJournalText(entry) {
  const label = GIT_ACTION_LABELS[entry.akcja] || entry.akcja;
  const branch = entry.galaz ? " · " + entry.galaz : "";
  const revs = entry.przed || entry.po ? " · " + (entry.przed ? entry.przed.slice(0, 8) : "—") + " → " + (entry.po ? entry.po.slice(0, 8) : "—") : "";
  return label + branch + revs;
}

export function gitCanUndo(entry) {
  return ["commit", "merge", "revert"].includes(entry.akcja) && !entry.cofniete_przez && !!entry.przed && !!entry.po && !!entry.galaz;
}

export function gitShort(revision) {
  return revision ? String(revision).slice(0, 8) : "—";
}
