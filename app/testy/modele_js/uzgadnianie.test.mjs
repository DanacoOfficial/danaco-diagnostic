// Uzgadnianie drzewa DOM (wspolne/uzgadnianie.js) na minimalnej atrapie DOM w Node: wartość pola i wybór listy ustawione przez program trafiają
// do istniejącego węzła (A07-01), pole z fokusem zostaje nietknięte, a dawne klucze atrybutów `h()` dają ostrzeżenie po włączeniu (A07-09).
import { test } from "node:test";
import assert from "node:assert/strict";

class Wezel {
  constructor(nodeType) { this.nodeType = nodeType; this.parentNode = null; }
}

class Tekst extends Wezel {
  constructor(tekst) { super(3); this.nodeName = "#text"; this.nodeValue = String(tekst); }
  get textContent() { return this.nodeValue; }
}

class Element extends Wezel {
  constructor(tag) {
    super(1);
    this.nodeName = tag.toUpperCase();
    this.namespaceURI = "http://www.w3.org/1999/xhtml";
    this._atrybuty = new Map();
    this.childNodes = [];
    this._value = "";
    this._selected = false;
    this.checked = false;
  }
  get attributes() { return Array.from(this._atrybuty, ([name, value]) => ({ name, value })); }
  getAttribute(n) { return this._atrybuty.has(n) ? this._atrybuty.get(n) : null; }
  setAttribute(n, v) { this._atrybuty.set(n, String(v)); }
  hasAttribute(n) { return this._atrybuty.has(n); }
  removeAttribute(n) { this._atrybuty.delete(n); }
  get type() { return this.getAttribute("type") || "text"; }
  appendChild(w) { this.insertBefore(w, null); return w; }
  insertBefore(w, przed) {
    if (w.parentNode) w.parentNode.removeChild(w);
    const i = przed ? this.childNodes.indexOf(przed) : -1;
    if (i === -1) this.childNodes.push(w); else this.childNodes.splice(i, 0, w);
    w.parentNode = this;
    return w;
  }
  removeChild(w) { const i = this.childNodes.indexOf(w); if (i !== -1) this.childNodes.splice(i, 1); w.parentNode = null; return w; }
  replaceChildren(...dzieci) { for (const d of [...this.childNodes]) this.removeChild(d); for (const d of dzieci) this.appendChild(d); }
  closest(selektor) { let w = this; while (w && w.nodeType === 1) { if (w.nodeName === selektor.toUpperCase()) return w; w = w.parentNode; } return null; }
  querySelector(selektor) { for (const d of this.childNodes) { if (d.nodeType !== 1) continue; if (d.nodeName === selektor.toUpperCase()) return d; const g = d.querySelector(selektor); if (g) return g; } return null; }
  get options() { return this.childNodes.filter((d) => d.nodeName === "OPTION"); }
  get textContent() { return this.childNodes.map((d) => d.textContent).join(""); }
  set textContent(t) { this.replaceChildren(new Tekst(t)); }
  // Jak w przeglądarce: wartość listy wyboru to wybrana opcja, a przypisanie wybiera opcję o tej wartości.
  get value() {
    if (this.nodeName === "SELECT") { const o = this.options.find((x) => x.selected); return o ? o.value : ""; }
    if (this.nodeName === "OPTION") return this.getAttribute("value") ?? this.textContent;
    return this._value;
  }
  set value(v) {
    if (this.nodeName === "SELECT") { for (const o of this.options) o._selected = o.value === String(v); return; }
    this._value = String(v);
  }
  get selected() { return this._selected; }
  set selected(v) {
    if (this.nodeName !== "OPTION") return;
    const lista = this.closest("select");
    if (v) { if (lista) for (const o of lista.options) o._selected = false; this._selected = true; return; }
    this._selected = false;
    // Lista bez wybranej opcji wybiera pierwszą (zachowanie przeglądarki dla <select> bez `multiple`).
    if (lista && !lista.options.some((o) => o._selected) && lista.options[0]) lista.options[0]._selected = true;
  }
}

const dokument = {
  activeElement: null,
  createElement: (tag) => { const el = new Element(tag); if (tag === "option") el._selected = false; return el; },
  createTextNode: (t) => new Tekst(t),
};
globalThis.document = dokument;
globalThis.Node = Wezel;

const { h, wlaczOstrzezeniaODawnychKluczach } = await import("../../szablon/wspolne/drzewo-dom.js");
const { uzgodnijZawartosc } = await import("../../szablon/wspolne/uzgadnianie.js");

const kontener = () => new Element("div");
const lista = (wybrana) => h("select", { klucz: "f|s|grupa" },
  h("option", { value: "wszystkie", selected: wybrana === "wszystkie" ? true : null, klucz: "o|w" }, "Wszystkie"),
  h("option", { value: "x", selected: wybrana === "x" ? true : null, klucz: "o|x" }, "X"));

test("programowe wyczyszczenie pola (jak „Wyczyść” w filtrach) dociera do istniejącego węzła", () => {
  dokument.activeElement = null;
  const k = kontener();
  k.appendChild(h("input", { type: "search", klucz: "f|szukaj", wartosc: "abc" }));
  const pole = k.querySelector("input");
  pole.value = "wpisane przez właściciela";
  uzgodnijZawartosc(k, [h("input", { type: "search", klucz: "f|szukaj", wartosc: "" })]);
  assert.equal(k.querySelector("input"), pole, "węzeł o tym samym kluczu nie jest podmieniany");
  assert.equal(pole.value, "");
});

test("pole, w którym właściciel pisze (fokus), zostaje nietknięte", () => {
  const k = kontener();
  k.appendChild(h("input", { type: "search", klucz: "f|szukaj", wartosc: "" }));
  const pole = k.querySelector("input");
  pole.value = "w trakcie pisania";
  dokument.activeElement = pole;
  uzgodnijZawartosc(k, [h("input", { type: "search", klucz: "f|szukaj", wartosc: "" })]);
  assert.equal(pole.value, "w trakcie pisania");
  dokument.activeElement = null;
});

test("pole bez klucza `wartosc` zachowuje to, co wpisał właściciel", () => {
  dokument.activeElement = null;
  const k = kontener();
  k.appendChild(h("input", { type: "text", klucz: "p" }));
  k.querySelector("input").value = "swobodne";
  uzgodnijZawartosc(k, [h("input", { type: "text", klucz: "p" })]);
  assert.equal(k.querySelector("input").value, "swobodne");
});

test("lista wyboru wraca do opcji wskazanej przez program (atrybut `selected`), bez podmiany węzła", () => {
  dokument.activeElement = null;
  const k = kontener();
  k.appendChild(lista("wszystkie"));
  const sel = k.querySelector("select");
  sel.value = "x";
  assert.equal(sel.value, "x");
  uzgodnijZawartosc(k, [lista("wszystkie")]);
  assert.equal(k.querySelector("select"), sel);
  assert.equal(sel.value, "wszystkie");
  uzgodnijZawartosc(k, [lista("x")]);
  assert.equal(sel.value, "x");
});

test("lista wyboru z fokusem nie zmienia wyboru pod ręką właściciela", () => {
  const k = kontener();
  k.appendChild(lista("wszystkie"));
  const sel = k.querySelector("select");
  sel.value = "x";
  dokument.activeElement = sel;
  uzgodnijZawartosc(k, [lista("wszystkie")]);
  assert.equal(sel.value, "x");
  dokument.activeElement = null;
});

test("pole wyboru (checkbox) i pole wieloliniowe są uzgadniane", () => {
  dokument.activeElement = null;
  const k = kontener();
  k.appendChild(h("input", { type: "checkbox", klucz: "c", checked: true }));
  k.appendChild(h("textarea", { klucz: "t", wartosc: "stary" }));
  k.querySelector("input").checked = false;
  uzgodnijZawartosc(k, [h("input", { type: "checkbox", klucz: "c", checked: true }), h("textarea", { klucz: "t", wartosc: "nowy" })]);
  assert.equal(k.querySelector("input").checked, true);
  assert.equal(k.querySelector("textarea").value, "nowy");
});

test("klucz `odwolanieOpisu` (i dawny `opisRef`) ustawia atrybut `data-opis-odwolanie`, a dawny `data-opis-ref` zostaje jako alias", () => {
  for (const klucz of ["odwolanieOpisu", "opisRef"]) {
    const el = h("th", { [klucz]: "kolumny.procesy.pid" });
    assert.equal(el.getAttribute("data-opis-odwolanie"), "kolumny.procesy.pid");
    assert.equal(el.getAttribute("data-opis-ref"), "kolumny.procesy.pid");
  }
});

test("dawne klucze `role`, `class`, `aria-label` działają, a po włączeniu ostrzeżeń trafiają do konsoli", () => {
  const ostrzezenia = [];
  const dawne = console.warn;
  console.warn = (t) => ostrzezenia.push(t);
  try {
    const bez = h("div", { role: "group" });
    assert.equal(bez.getAttribute("role"), "group");
    assert.equal(ostrzezenia.length, 0);
    wlaczOstrzezeniaODawnychKluczach(true);
    const el = h("div", { role: "group", class: "a", "aria-label": "b", rola: "region" });
    assert.equal(el.getAttribute("role"), "region");
    assert.equal(el.getAttribute("class"), "a");
    assert.equal(el.getAttribute("aria-label"), "b");
    assert.deepEqual(ostrzezenia.map((t) => /„([^”]+)” zapisz jako „([^”]+)”/.exec(t).slice(1)), [["role", "rola"], ["class", "klasa"], ["aria-label", "etykieta"]]);
    wlaczOstrzezeniaODawnychKluczach(false);
    h("div", { role: "group" });
    assert.equal(ostrzezenia.length, 3);
  } finally {
    console.warn = dawne;
  }
});

test("zbiór kluczy stanu strony `app` ze stale.js jest zamrożony (A07-14): nowe pole stanu wymaga świadomej zmiany listy", async () => {
  const { app } = await import("../../szablon/wspolne/stale.js");
  assert.deepEqual(Object.keys(app).sort(), [
    "adres", "adresySprawdzone", "biletResetu", "bladLogowania", "bladPolaczenia", "cyklTrwa", "dostep", "dziennik", "edycja", "formularze", "hasloZablokowane",
    "kopie", "kosz", "logowanie", "logowanieTrwa", "narysowanaTrasa", "nieudane", "nr", "odwiedziny", "ostatniSygnalAktywnosci", "ostatniaAktywnosc", "petla", "pliki",
    "poczta", "porzadek", "profil", "serwerUslugi", "serwery", "sesja", "stan", "stanZPliku", "stronySzczegoly", "telefon", "trasa", "tryb", "ui", "zadania", "zarzadzanie",
    "zrodloStanu",
  ]);
  assert.equal(app.poczta.cf, app.poczta.cloudflare, "dawny klucz `cf` wskazuje ten sam obiekt co `cloudflare` (alias do fali 3)");
});
