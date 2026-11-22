// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { Compartment, EditorState } from "@codemirror/state";
import {
  EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection,
  highlightSpecialChars, rectangularSelection, crosshairCursor, dropCursor,
} from "@codemirror/view";
import {
  defaultKeymap, history, historyKeymap, indentWithTab, undo, redo, undoDepth, redoDepth,
} from "@codemirror/commands";
import {
  StreamLanguage, syntaxHighlighting, HighlightStyle, indentOnInput, bracketMatching, foldGutter, foldKeymap, indentUnit,
} from "@codemirror/language";
import {
  search, searchKeymap, highlightSelectionMatches, openSearchPanel, closeSearchPanel, searchPanelOpen, gotoLine,
} from "@codemirror/search";
import { closeBrackets, closeBracketsKeymap } from "@codemirror/autocomplete";
import { tags } from "@lezer/highlight";
import { python } from "@codemirror/lang-python";
import { javascript } from "@codemirror/lang-javascript";
import { json } from "@codemirror/lang-json";
import { yaml } from "@codemirror/lang-yaml";
import { markdown } from "@codemirror/lang-markdown";
import { html } from "@codemirror/lang-html";
import { css } from "@codemirror/lang-css";
import { sql } from "@codemirror/lang-sql";
import { xml } from "@codemirror/lang-xml";
import { shell } from "@codemirror/legacy-modes/mode/shell";
import { toml } from "@codemirror/legacy-modes/mode/toml";
import { properties } from "@codemirror/legacy-modes/mode/properties";
import { nginx } from "@codemirror/legacy-modes/mode/nginx";
import { dockerFile } from "@codemirror/legacy-modes/mode/dockerfile";

/* ---------- Języki bez gotowego trybu: Caddyfile i jednostki systemd ---------- */

const trybCaddyfile = {
  name: "caddyfile",
  startState: () => ({ poczatek: true }),
  token(strumien, stan) {
    if (strumien.sol()) stan.poczatek = true;
    if (strumien.eatSpace()) return null;
    const znak = strumien.peek();
    const pierwsze = stan.poczatek;
    stan.poczatek = false;
    if (znak === "#") { strumien.skipToEnd(); return "comment"; }
    if (znak === '"') {
      strumien.next();
      let poprzedni = "";
      while (!strumien.eol()) {
        const c = strumien.next();
        if (c === '"' && poprzedni !== "\\") break;
        poprzedni = c === "\\" && poprzedni === "\\" ? "" : c;
      }
      return "string";
    }
    if (znak === "`") {
      strumien.next();
      while (!strumien.eol() && strumien.next() !== "`") { /* do końca ciągu */ }
      return "string";
    }
    if (znak === "{") {
      if (strumien.match(/^\{[$\w.\-[\]:]+\}/)) return "variableName";
      strumien.next();
      return "bracket";
    }
    if (znak === "}") { strumien.next(); return "bracket"; }
    if (znak === "@") { strumien.match(/^@[\w-]*/); return "atom"; }
    const slowo = strumien.match(/^[^\s{}"#`]+/);
    if (!slowo) { strumien.next(); return null; }
    if (/^\d+(\.\d+)?(ms|s|m|h|d|[kmg]b?)?$/i.test(slowo[0])) return "number";
    if (pierwsze && /^[a-z_][a-z0-9_]*$/.test(slowo[0])) return "keyword";
    if (pierwsze) return "typeName";
    return null;
  },
  languageData: { commentTokens: { line: "#" } },
};

const trybSystemd = {
  name: "systemd",
  startState: () => ({}),
  token(strumien) {
    if (strumien.sol()) {
      strumien.eatSpace();
      const znak = strumien.peek();
      if (znak === "#" || znak === ";") { strumien.skipToEnd(); return "comment"; }
      if (strumien.match(/^\[[^\]]*\]/)) return "heading";
      if (strumien.match(/^[A-Za-z][\w-]*(?=\s*=)/)) return "propertyName";
    }
    if (strumien.eatSpace()) return null;
    if (strumien.eat("=")) return "operator";
    if (strumien.match(/^%[A-Za-z%]/)) return "atom";
    if (strumien.match(/^\$\{?[A-Za-z_]\w*\}?/)) return "variableName";
    if (strumien.match(/^"([^"\\]|\\.)*"?/)) return "string";
    if (strumien.match(/^\d+(?=\s|$)/)) return "number";
    if (!strumien.match(/^[^\s=%$"]+/)) strumien.next();
    return null;
  },
  languageData: { commentTokens: { line: "#" } },
};

/* ---------- Rozpoznawanie języka po nazwie pliku i pierwszym wierszu ---------- */

const JEZYKI = {
  python: { nazwa: "Python", wsparcie: () => python() },
  javascript: { nazwa: "JavaScript", wsparcie: () => javascript({ jsx: true }) },
  typescript: { nazwa: "TypeScript", wsparcie: () => javascript({ jsx: true, typescript: true }) },
  json: { nazwa: "JSON", wsparcie: () => json() },
  yaml: { nazwa: "YAML", wsparcie: () => yaml() },
  toml: { nazwa: "TOML", wsparcie: () => StreamLanguage.define(toml) },
  ini: { nazwa: "INI / conf", wsparcie: () => StreamLanguage.define(properties) },
  bash: { nazwa: "Bash", wsparcie: () => StreamLanguage.define(shell) },
  caddyfile: { nazwa: "Caddyfile", wsparcie: () => StreamLanguage.define(trybCaddyfile) },
  markdown: { nazwa: "Markdown", wsparcie: () => markdown() },
  html: { nazwa: "HTML", wsparcie: () => html() },
  css: { nazwa: "CSS", wsparcie: () => css() },
  sql: { nazwa: "SQL", wsparcie: () => sql() },
  systemd: { nazwa: "Jednostka systemd", wsparcie: () => StreamLanguage.define(trybSystemd) },
  xml: { nazwa: "XML", wsparcie: () => xml() },
  nginx: { nazwa: "nginx", wsparcie: () => StreamLanguage.define(nginx) },
  dockerfile: { nazwa: "Dockerfile", wsparcie: () => StreamLanguage.define(dockerFile) },
};

const PO_ROZSZERZENIU = {
  py: "python", pyw: "python", pyi: "python",
  js: "javascript", mjs: "javascript", cjs: "javascript", jsx: "javascript",
  ts: "typescript", tsx: "typescript", mts: "typescript",
  json: "json", jsonc: "json", webmanifest: "json", geojson: "json",
  yml: "yaml", yaml: "yaml",
  toml: "toml",
  ini: "ini", conf: "ini", cfg: "ini", cnf: "ini", properties: "ini", env: "ini", editorconfig: "ini", desktop: "ini",
  sh: "bash", bash: "bash", zsh: "bash", ksh: "bash",
  md: "markdown", markdown: "markdown",
  html: "html", htm: "html", svg: "xml", xml: "xml", xsd: "xml", xsl: "xml", xslt: "xml", plist: "xml",
  css: "css", scss: "css",
  sql: "sql",
  service: "systemd", timer: "systemd", socket: "systemd", mount: "systemd", automount: "systemd", target: "systemd",
  path: "systemd", slice: "systemd", swap: "systemd", scope: "systemd", link: "systemd", netdev: "systemd", network: "systemd",
};

const PO_NAZWIE = {
  caddyfile: "caddyfile", dockerfile: "dockerfile", containerfile: "dockerfile",
  ".bashrc": "bash", ".bash_profile": "bash", ".bash_aliases": "bash", ".profile": "bash", ".zshrc": "bash", ".zprofile": "bash",
  ".env": "ini", ".gitconfig": "ini", ".gitignore": "ini", crontab: "bash",
  makefile: "bash", "nginx.conf": "nginx",
};

const PO_SKRYPCIE = [
  [/^#!.*\b(ba|z|k|da)?sh\b/, "bash"],
  [/^#!.*\bpython/, "python"],
  [/^#!.*\b(node|deno|bun)\b/, "javascript"],
];

// Tylko własne klucze map: plik `constructor` albo `a.constructor` nie może dać funkcji z prototypu zamiast nazwy języka.
const wlasna = (mapa, klucz) => (Object.prototype.hasOwnProperty.call(mapa, klucz) ? mapa[klucz] : undefined);

export function rozpoznajJezyk(nazwa, tresc) {
  const sciezka = String(nazwa || "").toLowerCase();
  const plik = sciezka.split("/").pop();
  const poNazwie = wlasna(PO_NAZWIE, plik);
  if (poNazwie) return poNazwie;
  const kropka = plik.lastIndexOf(".");
  const jezykRozszerzenia = kropka >= 0 ? wlasna(PO_ROZSZERZENIU, plik.slice(kropka + 1)) : undefined;
  // Pliki w katalogach nginx (`/etc/nginx/conf.d/api.conf`, `sites-available/strona`) to konfiguracja nginx, o ile rozszerzenie nie wskazuje innego języka.
  if (/(^|\/)(nginx|sites-available|sites-enabled)\//.test(sciezka) && (!jezykRozszerzenia || jezykRozszerzenia === "ini")) return "nginx";
  if (jezykRozszerzenia) return jezykRozszerzenia;
  const pierwszy = String(tresc || "").split("\n", 1)[0];
  for (const [wzor, jezyk] of PO_SKRYPCIE) if (wzor.test(pierwszy)) return jezyk;
  return null;
}

/* ---------- Wygląd: jasny motyw zgodny z kolorami strony ---------- */

const kolorowanie = HighlightStyle.define([
  { tag: [tags.keyword, tags.modifier, tags.operatorKeyword, tags.controlKeyword, tags.definitionKeyword, tags.moduleKeyword], color: "#0A5C86" },
  { tag: [tags.string, tags.special(tags.string), tags.inserted], color: "#1D6B3C" },
  { tag: [tags.regexp, tags.escape], color: "#8A3B00" },
  { tag: [tags.number, tags.bool, tags.null, tags.atom, tags.unit], color: "#9A4500" },
  { tag: [tags.comment, tags.lineComment, tags.blockComment, tags.docComment], color: "#5B6676", fontStyle: "italic" },
  { tag: [tags.function(tags.variableName), tags.function(tags.propertyName), tags.definition(tags.variableName), tags.definition(tags.propertyName)], color: "#22325C", fontWeight: "600" },
  { tag: [tags.typeName, tags.className, tags.namespace, tags.tagName], color: "#6B2F8A" },
  { tag: [tags.propertyName, tags.attributeName, tags.labelName], color: "#0B5A74" },
  { tag: [tags.variableName, tags.self], color: "#18233B" },
  { tag: [tags.operator, tags.punctuation, tags.separator, tags.bracket, tags.angleBracket], color: "#3B4658" },
  { tag: [tags.heading, tags.strong], color: "#22325C", fontWeight: "700" },
  { tag: tags.emphasis, fontStyle: "italic" },
  { tag: [tags.link, tags.url], color: "#0A6486", textDecoration: "underline" },
  { tag: [tags.meta, tags.processingInstruction, tags.documentMeta], color: "#6A5200" },
  { tag: tags.deleted, color: "#A3201A" },
  { tag: tags.invalid, color: "#A3201A", textDecoration: "underline wavy" },
]);

const motyw = EditorView.theme({
  "&": {
    height: "clamp(20rem, 68vh, 60rem)", color: "var(--tekst-silny, #18233B)", backgroundColor: "var(--powierzchnia, #FFFFFF)",
    fontSize: "0.8125rem",
  },
  "&.cm-focused": { outline: "2px solid var(--fokus, #8A6E00)", outlineOffset: "-1px" },
  ".cm-scroller": { fontFamily: "var(--kroj-mono, ui-monospace, monospace)", lineHeight: "1.55", overflow: "auto" },
  ".cm-content": { caretColor: "#18233B", padding: "10px 0" },
  ".cm-line": { padding: "0 14px 0 8px" },
  ".cm-cursor, .cm-dropCursor": { borderLeftColor: "#18233B", borderLeftWidth: "2px" },
  ".cm-gutters": { backgroundColor: "var(--powierzchnia-chlodna, #F5F8FB)", color: "#5A6573", borderRight: "1px solid var(--linia, #E7E2D6)" },
  ".cm-lineNumbers .cm-gutterElement": { padding: "0 10px 0 12px", minWidth: "2.6em" },
  ".cm-activeLine": { backgroundColor: "rgba(26, 180, 234, 0.07)" },
  ".cm-activeLineGutter": { backgroundColor: "rgba(26, 180, 234, 0.14)", color: "#18233B" },
  "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": { backgroundColor: "#CFE9F7" },
  ".cm-selectionMatch": { backgroundColor: "#FFF1A8" },
  ".cm-searchMatch": { backgroundColor: "#FFF1A8", outline: "1px solid #C9A227" },
  ".cm-searchMatch.cm-searchMatch-selected": { backgroundColor: "#FDD000" },
  "&.cm-focused .cm-matchingBracket": { backgroundColor: "#D8EEF9", outline: "1px solid #0A6486" },
  ".cm-foldPlaceholder": { backgroundColor: "#ECEFF3", border: "1px solid #C3CCD6", color: "#3B4658" },
  ".cm-panels": { backgroundColor: "var(--powierzchnia-chlodna, #F5F8FB)", color: "var(--tekst-silny, #18233B)", fontFamily: "var(--kroj-tresci, system-ui, sans-serif)" },
  ".cm-panels-top": { borderBottom: "1px solid var(--linia-mocna, #C3CCD6)" },
  ".cm-panel.cm-search": { padding: "8px 36px 8px 10px", display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 8px", fontSize: "0.8125rem" },
  ".cm-panel.cm-search br": { display: "none" },
  ".cm-panel.cm-search label": { display: "inline-flex", alignItems: "center", gap: "4px", color: "var(--tekst-2, #5A6573)", fontSize: "0.75rem" },
  ".cm-panel.cm-search [name=close]": { position: "absolute", top: "6px", right: "8px", border: "0", background: "none", fontSize: "1.25rem", lineHeight: "1", cursor: "pointer", color: "var(--tekst-silny, #18233B)", padding: "4px 8px" },
  "@media (max-width: 520px)": {
    ".cm-panel.cm-search": { padding: "6px 30px 6px 6px", gap: "4px 6px" },
    ".cm-panel.cm-search input[name=search], .cm-panel.cm-search input[name=replace]": { flex: "1 1 100%", minWidth: "0", boxSizing: "border-box" },
    ".cm-panel.cm-search .cm-button": { minHeight: "32px", padding: "0 8px", flex: "1 1 auto" },
    ".cm-panel.cm-search label": { fontSize: "0.6875rem", flex: "1 1 auto" },
    ".cm-dialog": { padding: "6px 30px 6px 6px" },
  },
  ".cm-textfield": { minHeight: "34px", padding: "0 10px", border: "1px solid var(--linia-mocna, #C3CCD6)", background: "var(--powierzchnia, #FFFFFF)", color: "var(--tekst-silny, #18233B)", font: "inherit", borderRadius: "0" },
  ".cm-textfield:focus-visible": { outline: "2px solid var(--fokus, #8A6E00)", outlineOffset: "1px" },
  ".cm-button": { minHeight: "34px", padding: "0 12px", border: "1px solid var(--linia-mocna, #C3CCD6)", backgroundImage: "none", backgroundColor: "var(--powierzchnia, #FFFFFF)", color: "var(--tekst-silny, #18233B)", font: "600 0.75rem/1 var(--kroj-tresci, system-ui, sans-serif)", cursor: "pointer", borderRadius: "0" },
  ".cm-button:hover": { backgroundColor: "#ECEFF3" },
  ".cm-button:focus-visible": { outline: "2px solid var(--fokus, #8A6E00)", outlineOffset: "1px" },
  ".cm-dialog": { position: "relative", padding: "8px 36px 8px 10px", fontSize: "0.8125rem" },
  ".cm-dialog form": { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 8px" },
  ".cm-dialog label": { display: "inline-flex", alignItems: "center", gap: "8px", color: "var(--tekst-2, #5A6573)" },
  ".cm-dialog-close": { position: "absolute", top: "6px", right: "8px", border: "0", background: "none", fontSize: "1.25rem", lineHeight: "1", cursor: "pointer", color: "var(--tekst-silny, #18233B)", padding: "4px 8px" },
  ".cm-tooltip": { border: "1px solid var(--linia-mocna, #C3CCD6)", backgroundColor: "var(--powierzchnia, #FFFFFF)" },
}, { dark: false });

/* ---------- Polskie napisy wbudowanych paneli ---------- */

const NAPISY = {
  "Go to line": "Przejdź do wiersza",
  go: "Przejdź",
  Find: "Szukaj",
  Replace: "Zamień na",
  next: "Dalej",
  previous: "Wstecz",
  all: "Wszystkie",
  "match case": "Wielkość liter",
  "by word": "Całe słowa",
  regexp: "Wyrażenie regularne",
  replace: "Zamień",
  "replace all": "Zamień wszystkie",
  close: "Zamknij",
  "current match": "bieżące trafienie",
  "on line": "w wierszu",
  "replaced $ matches": "Zamieniono trafień: $",
  "replaced match on line $": "Zamieniono trafienie w wierszu $",
  "Fold line": "Zwiń wiersz",
  "Unfold line": "Rozwiń wiersz",
  "Folded lines": "Zwinięte wiersze",
  "Unfolded lines": "Rozwinięte wiersze",
  to: "do",
  "folded code": "zwinięty kod",
  unfold: "rozwiń",
  "Control character": "Znak sterujący",
  "Selection deleted": "Usunięto zaznaczenie",
};

/* ---------- Edytor ---------- */

const KLUCZ_ZAWIJANIA = "danaco-edytor-zawijanie";

function odczytajZawijanie() {
  try { return window.localStorage.getItem(KLUCZ_ZAWIJANIA) === "1"; } catch (_) { return false; }
}
function zapiszZawijanie(wlaczone) {
  try { window.localStorage.setItem(KLUCZ_ZAWIJANIA, wlaczone ? "1" : "0"); } catch (_) { /* preferencja jest tylko wygodą, brak pamięci przeglądarki jej nie psuje */ }
}

function przycisk(tekst, opis, dzialanie) {
  const el = document.createElement("button");
  el.type = "button";
  el.className = "button editor-przycisk button-obrys button-maly";
  el.textContent = tekst;
  if (opis) el.setAttribute("aria-label", opis);
  el.addEventListener("click", dzialanie);
  return el;
}

/** Zakończenia wierszy tekstu: "\n", "\r\n", "\r" albo "mieszane" (kilka rodzajów naraz). */
export function rozpoznajSeparator(tekst) {
  const crlf = (tekst.match(/\r\n/g) || []).length;
  const cr = (tekst.match(/\r(?!\n)/g) || []).length;
  const lf = (tekst.match(/(?<!\r)\n/g) || []).length;
  const rodzaje = [crlf, cr, lf].filter((n) => n > 0).length;
  if (rodzaje > 1) return "mieszane";
  if (crlf > 0) return "\r\n";
  if (cr > 0) return "\r";
  return "\n";
}

const ETYKIETY_SEPARATOROW = { "\n": "LF", "\r\n": "CRLF", "\r": "CR", mieszane: "LF (ujednolicone)" };

/**
 * Tworzy edytor w elemencie `rodzic`.
 * opcje: tresc, nazwa (do rozpoznania języka), tylkoOdczyt, przyZapisie(), przyZmianie(zmieniony).
 * Treść z samymi CRLF albo samymi CR zachowuje swoje zakończenia wierszy (`tresc()` oddaje je bajt w bajt); treść
 * mieszana jest ujednolicana do LF.
 */
export function utworz(opcje) {
  const { rodzic, nazwa, tylkoOdczyt = false } = opcje;
  const surowa = String(opcje.tresc || "");
  const separator = rozpoznajSeparator(surowa);
  const ustalony = separator === "\r\n" || separator === "\r" ? separator : null;
  const normalizuj = (tekst) => (ustalony ? String(tekst) : String(tekst).replace(/\r\n?/g, "\n"));
  const poczatkowa = normalizuj(surowa);
  let zapisana = poczatkowa;
  let ostatnioZmieniony = false;
  let jezyk = rozpoznajJezyk(nazwa, poczatkowa);

  const przedzialJezyka = new Compartment();
  const przedzialZawijania = new Compartment();
  let zawijanie = odczytajZawijanie();

  const korzen = document.createElement("div");
  korzen.className = "editor-kodu";
  const narzedzia = document.createElement("div");
  narzedzia.className = "editor-narzedzia";
  narzedzia.setAttribute("role", "toolbar");
  narzedzia.setAttribute("aria-label", "Narzędzia edytora");
  const miejsce = document.createElement("div");
  miejsce.className = "editor-miejsce";
  const pasekStanu = document.createElement("div");
  pasekStanu.className = "editor-stan";
  pasekStanu.setAttribute("role", "status");
  korzen.append(narzedzia, miejsce, pasekStanu);
  rodzic.appendChild(korzen);

  const otworzZamiane = () => {
    openSearchPanel(widok);
    const pole = widok.dom.querySelector(".cm-search input[name=replace]");
    if (pole) { pole.focus(); pole.select(); }
    return true;
  };
  const otworzSzukanie = () => {
    openSearchPanel(widok);
    const pole = widok.dom.querySelector(".cm-search input[name=search]");
    if (pole) { pole.focus(); pole.select(); }
    return true;
  };

  const przyciskCofnij = przycisk("Cofnij", "Cofnij zmianę (Ctrl+Z)", () => { undo(widok); widok.focus(); });
  const przyciskPonow = przycisk("Ponów", "Ponów zmianę (Ctrl+Y)", () => { redo(widok); widok.focus(); });
  const przyciskSzukaj = przycisk("Szukaj", "Szukaj w pliku (Ctrl+F)", () => { searchPanelOpen(widok.state) ? closeSearchPanel(widok) : otworzSzukanie(); });
  const przyciskZamien = przycisk("Zamień", "Szukaj i zamień (Ctrl+H)", otworzZamiane);
  const przyciskWiersz = przycisk("Przejdź do wiersza", "Przejdź do wiersza (Ctrl+G)", () => { gotoLine(widok); });
  const przyciskZawijania = przycisk("Zawijanie wierszy", null, () => ustawZawijanie(!zawijanie));
  przyciskZawijania.setAttribute("aria-pressed", "false");
  narzedzia.append(przyciskCofnij, przyciskPonow, przyciskSzukaj);
  if (!tylkoOdczyt) narzedzia.append(przyciskZamien);
  narzedzia.append(przyciskWiersz, przyciskZawijania);

  const zapisz = () => { if (!tylkoOdczyt && opcje.przyZapisie) opcje.przyZapisie(); return true; };

  function odswiezStan() {
    const stan = widok.state;
    const glowa = stan.selection.main.head;
    const wiersz = stan.doc.lineAt(glowa);
    const zaznaczone = Math.abs(stan.selection.main.to - stan.selection.main.from);
    const czesci = [
      "Wiersz " + wiersz.number + ", kolumna " + (glowa - wiersz.from + 1),
      zaznaczone ? "zaznaczono znaków: " + zaznaczone : null,
      "wierszy: " + stan.doc.lines,
      jezyk && JEZYKI[jezyk] ? JEZYKI[jezyk].nazwa : "Zwykły tekst",
      "UTF-8, " + ETYKIETY_SEPARATOROW[separator],
    ].filter(Boolean);
    const tekst = czesci.join(" · ");
    if (pasekStanu.textContent !== tekst) pasekStanu.textContent = tekst;
    przyciskCofnij.disabled = tylkoOdczyt || undoDepth(stan) === 0;
    przyciskPonow.disabled = tylkoOdczyt || redoDepth(stan) === 0;
  }

  function sprawdzZmiane() {
    const zmieniony = widok.state.sliceDoc() !== zapisana;
    if (zmieniony !== ostatnioZmieniony) {
      ostatnioZmieniony = zmieniony;
      if (opcje.przyZmianie) opcje.przyZmianie(zmieniony);
    }
  }

  const rozszerzenia = [
    lineNumbers(),
    highlightActiveLineGutter(),
    highlightSpecialChars(),
    history(),
    foldGutter({ openText: "▾", closedText: "▸" }),
    drawSelection(),
    dropCursor(),
    EditorState.allowMultipleSelections.of(true),
    indentOnInput(),
    syntaxHighlighting(kolorowanie),
    bracketMatching(),
    closeBrackets(),
    rectangularSelection(),
    crosshairCursor(),
    highlightActiveLine(),
    highlightSelectionMatches(),
    indentUnit.of("    "),
    EditorState.tabSize.of(4),
    EditorState.phrases.of(NAPISY),
    ...(ustalony ? [EditorState.lineSeparator.of(ustalony)] : []),
    search({ top: true }),
    keymap.of([
      { key: "Mod-s", run: zapisz, preventDefault: true },
      { key: "Mod-h", run: otworzZamiane, preventDefault: true },
      { key: "Mod-g", run: gotoLine, preventDefault: true },
      { key: "Mod-f", run: otworzSzukanie, preventDefault: true },
      ...closeBracketsKeymap,
      ...searchKeymap.filter((k) => k.key !== "Mod-g" && k.key !== "Mod-f"),
      ...foldKeymap,
      ...historyKeymap,
      ...defaultKeymap,
      indentWithTab,
    ]),
    EditorView.contentAttributes.of({ "aria-label": "Treść pliku " + String(nazwa || ""), spellcheck: "false", autocapitalize: "off", autocorrect: "off" }),
    EditorState.readOnly.of(tylkoOdczyt),
    EditorView.editable.of(!tylkoOdczyt),
    // Wpisanie znaku na zaznaczeniu przeglądarka wykonałaby sama i dopisała do wiersza atrybut style, którego polityka treści strony nie przepuszcza.
    EditorView.domEventHandlers({
      beforeinput(zdarzenie, widokEdytora) {
        if (zdarzenie.isComposing || zdarzenie.inputType !== "insertText" || typeof zdarzenie.data !== "string") return false;
        if (widokEdytora.state.selection.ranges.every((zakres) => zakres.empty)) return false;
        zdarzenie.preventDefault();
        widokEdytora.dispatch(widokEdytora.state.replaceSelection(zdarzenie.data), { scrollIntoView: true, userEvent: "input.type" });
        return true;
      },
    }),
    przedzialJezyka.of(jezyk ? JEZYKI[jezyk].wsparcie() : []),
    przedzialZawijania.of(zawijanie ? EditorView.lineWrapping : []),
    motyw,
    EditorView.updateListener.of((zmiana) => {
      if (zmiana.docChanged) sprawdzZmiane();
      if (zmiana.docChanged || zmiana.selectionSet || zmiana.transactions.length) odswiezStan();
    }),
  ];

  // Edytor leży w cieniu DOM: jego style trafiają do arkuszy konstruowanych, których polityka treści strony (style-src ze skrótem) nie blokuje.
  const cien = miejsce.attachShadow({ mode: "open" });
  const wnetrze = document.createElement("div");
  cien.appendChild(wnetrze);
  const widok = new EditorView({
    root: cien,
    parent: wnetrze,
    state: EditorState.create({ doc: poczatkowa, extensions: rozszerzenia }),
  });

  function ustawZawijanie(wlaczone) {
    zawijanie = !!wlaczone;
    widok.dispatch({ effects: przedzialZawijania.reconfigure(zawijanie ? EditorView.lineWrapping : []) });
    przyciskZawijania.setAttribute("aria-pressed", zawijanie ? "true" : "false");
    przyciskZawijania.classList.toggle("editor-wlaczony", zawijanie);
    zapiszZawijanie(zawijanie);
  }
  ustawZawijanie(zawijanie);
  odswiezStan();

  return {
    tresc: () => widok.state.sliceDoc(),
    separator: () => separator,
    czyZmieniony: () => widok.state.sliceDoc() !== zapisana,
    oznaczZapisane(tekst) {
      zapisana = tekst === undefined ? widok.state.sliceDoc() : normalizuj(tekst);
      sprawdzZmiane();
    },
    ustawTresc(tekst) {
      zapisana = normalizuj(tekst);
      widok.dispatch({ changes: { from: 0, to: widok.state.doc.length, insert: zapisana } });
      sprawdzZmiane();
    },
    zastapTresc(tekst) {
      widok.dispatch({ changes: { from: 0, to: widok.state.doc.length, insert: normalizuj(tekst) } });
      sprawdzZmiane();
    },
    ustawNazwe(nowa) {
      jezyk = rozpoznajJezyk(nowa, widok.state.doc.toString());
      widok.dispatch({ effects: przedzialJezyka.reconfigure(jezyk ? JEZYKI[jezyk].wsparcie() : []) });
      odswiezStan();
    },
    jezyk: () => (jezyk && JEZYKI[jezyk] ? JEZYKI[jezyk].nazwa : null),
    fokus: () => widok.focus(),
    otworzSzukanie,
    otworzZamiane,
    przejdzDoWiersza: () => gotoLine(widok),
    cofnij: () => undo(widok),
    ponow: () => redo(widok),
    ustawZawijanie,
    element: korzen,
    zniszcz() {
      widok.destroy();
      korzen.remove();
    },
  };
}
