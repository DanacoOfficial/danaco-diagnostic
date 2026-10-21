import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { LABELS } from "../../wspolne/labels.js";
import { wstecz } from "../../wspolne/historia-przegladarki.js";
import { freshnessIndicator } from "../freshness/freshness.js";
import { actionMenu } from "../action-menu/action-menu.js";
import { pageTabs } from "../page-tabs/page-tabs.js";

/* ---------- Szkielet strony: pasek nawigacji (Wstecz i okruszki), pasmo nagłówka, statystyki, bloki ----------
   Opis widoku `w` rozszerzają pola szkieletu (składa je `zlozWidok`, widoki bez zmian dostają wartości domyślne z rejestru tras):
   `shell.crumbs` (okruszki z rejestru: [{ label, address }]), `shell.back` (false albo { address }), `shell.freshness` (opis świeżości albo false),
   `shell.refresh` (funkcja albo false), `shell.tabs` (opis kart albo null), `w.actions` ({ main, more }); `main` to opis ({ id, label, onclick albo href, disabled, reason, opis, ikona })
   albo gotowy węzeł, `more` to pozycje menu „Więcej ▾” (akcje niszczące tylko tam, czerwone, przez okno potwierdzenia). */
function crumbs(list) {
  // Pulpit (jedyny poziom) nie potrzebuje okruszków: nie ma dokąd wracać.
  if (!list || list.length < 2) return null;
  return h("nav", { klasa: "naglowek-strony-okruszki", "aria-label": LABELS.breadcrumbs, klucz: "okruszki" },
    h("ol", null, list.map((o, i) => h("li", { klucz: "okruszek|" + i },
      i === list.length - 1 ? h("span", { "aria-current": "page" }, o.label) : h("a", { href: o.address }, o.label)))));
}

export function kartaSkrotu(wiersze, tytul) {
  const pozycje = wiersze.filter((w) => w && w[1] !== null && w[1] !== undefined && w[1] !== "");
  if (!pozycje.length) return null;
  return h("aside", { klasa: "naglowek-strony-skrot", "aria-label": tytul || "W skrócie", klucz: "skrot" },
    h("p", { klasa: "k-etykieta naglowek-strony-skrot-tytul" }, tytul || "W skrócie"),
    h("dl", null, pozycje.map((w) => h("div", { klucz: "skrot|" + w[0], opis: w[2] || null }, h("dt", null, w[0]), h("dd", null, w[1])))));
}

function backButton(back) {
  if (!back) return null;
  return h("a", {
    klasa: "naglowek-strony-wstecz", href: back.address, "data-akcja": "back", klucz: "wstecz", "aria-keyshortcuts": "Alt+ArrowLeft", opis: "Wraca do poprzedniej strony, a bez niej do strony nadrzędnej.",
    onclick: (event) => { if (event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) { event.preventDefault(); wstecz(); } },
  }, ikona("strzalka-wstecz"), LABELS.back);
}

/* Pasek nawigacji nad pasmem: [← Wstecz] i okruszki z rejestru tras; na telefonie przykleja się pod nagłówkiem programu (zawsze pod ręką po przewinięciu). */
export function navigationBar(shell) {
  const back = backButton(shell.back);
  const list = crumbs(shell.crumbs);
  if (!back && !list) return null;
  return h("div", { klasa: "naglowek-strony-pasek", klucz: "pasek-nawigacji" }, h("div", { klasa: "opakowanie naglowek-strony-pasek-wnetrze" }, back, list));
}

function mainAction(main) {
  if (!main) return null;
  if (main instanceof Node) return main;
  const content = [main.ikona ? ikona(main.ikona) : null, main.label];
  const attributes = { klasa: ["przycisk", main.variant || null], "data-akcja": main.id || "main", klucz: "akcja-glowna", opis: main.opis || null, "aria-disabled": main.disabled ? "true" : null };
  if (main.href && !main.disabled) return h("a", Object.assign(attributes, { href: main.href }), content);
  return h("button", Object.assign(attributes, { type: "button", onclick: () => { if (!main.disabled && main.onclick) main.onclick(); } }), content);
}

function actionsRow(w) {
  const actions = w.actions || {};
  const legacy = w.akcjePasma && w.akcjePasma.length ? w.akcjePasma : null;
  const main = mainAction(actions.main);
  const more = actionMenu({ label: LABELS.more, items: actions.more || [], key: "wiecej" });
  if (!legacy && !main && !more) return null;
  return h("div", { klasa: "naglowek-strony-akcje", klucz: "akcje" }, legacy ? h("div", { klasa: "naglowek-strony-akcje-pasma", klucz: "akcje-pasma" }, legacy) : null, main, more);
}

export function naglowekStrony(w, shell) {
  const sh = shell || {};
  const tytulKlasa = ["k-tytul-strony", w.h1Dlugi && "dlugi"];
  const freshness = sh.freshness === false || sh.freshness === undefined || sh.freshness === null ? null
    : freshnessIndicator(sh.freshness, sh.refresh === undefined ? undefined : sh.refresh);
  const lewa = h("div", { klasa: "naglowek-strony-lewa", klucz: "pasmo|lewa" },
    w.kicker ? h("p", { klasa: "k-kicker", klucz: "kicker" }, w.kicker) : null,
    h("div", { klasa: "naglowek-strony-tytul-wiersz", klucz: "tytul-wiersz" },
      h("div", { klasa: "naglowek-strony-tytul-blok", klucz: "tytul-blok" }, h("h1", { id: "tytul-widoku", klasa: tytulKlasa, tabindex: "-1" }, w.h1), w.plakietka || null),
      freshness),
    w.lead ? h("p", { klasa: "k-lead naglowek-strony-k-lead", klucz: "lead" }, w.lead) : null,
    actionsRow(w));
  // Karty na całą szerokość pasma (pod kartą „w skrócie”), żeby osiem kart Danaco Config mieściło się bez przewijania.
  return h("div", { klasa: ["naglowek-strony", w.znakWodny && "naglowek-strony-ze-znakiem"], klucz: "pasmo" },
    h("div", { klasa: ["opakowanie", "naglowek-strony-wnetrze", w.skrot && "naglowek-strony-z-karta"], klucz: "pasmo|wnetrze" }, lewa, w.skrot || null,
      sh.tabs ? h("div", { klasa: "naglowek-strony-karty", klucz: "karty" }, pageTabs(sh.tabs)) : null));
}
