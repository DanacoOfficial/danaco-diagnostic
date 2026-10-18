// Uzgadnianie drzewa DOM (wspolne/uzgadnianie.js) na minimalnej atrapie DOM w Node: wartość pola i wybór listy ustawione przez program trafiają
// do istniejącego węzła (A07-01), pole z fokusem zostaje nietknięte, a dawne klucze atrybutów `h()` dają ostrzeżenie po włączeniu (A07-09).
// Plik obejmuje też pozostałe moduły wspólne, które da się uruchomić w Node bez przeglądarki: formatowanie liczb, mnogich i dat (A07-04, A07-21, A07-22),
// stan strony `stale.js` (A07-14, A09-15) i klucz `etykieta` w `h()`.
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

test("klucz `etykieta` w `h()` ustawia atrybut `aria-label` (A07-09)", () => {
  assert.equal(h("div", { etykieta: "Aktywne filtry" }).getAttribute("aria-label"), "Aktywne filtry");
  assert.equal(h("div", { etykieta: null }).getAttribute("aria-label"), null);
});

const { dataGodzina, ilosc, liczba, mnoga, procent } = await import("../../szablon/wspolne/formatowanie.js");
const { app: stan, polaczonyZUsluga } = await import("../../szablon/wspolne/stale.js");

// Zmienia pola stanu strony na czas jednej próby i przywraca je, żeby próby nie wpływały na siebie.
function zeStanem(pola, proba) {
  const dawne = Object.fromEntries(Object.keys(pola).map((k) => [k, stan[k]]));
  Object.assign(stan, pola);
  try { return proba(); } finally { Object.assign(stan, dawne); }
}

test("liczba mnoga: pozycja/pozycje/pozycji, wynik/wyniki/wyników, urządzenie/urządzenia/urządzeń, kolejna/kolejne/kolejnych (A07-04)", () => {
  const pozycje = [1, 2, 4, 5, 12, 14, 22, 25, 112].map((n) => ilosc(n, "pozycja", "pozycje", "pozycji"));
  assert.deepEqual(pozycje, ["1 pozycja", "2 pozycje", "4 pozycje", "5 pozycji", "12 pozycji", "14 pozycji", "22 pozycje", "25 pozycji", "112 pozycji"]);
  assert.equal(ilosc(3, "wynik", "wyniki", "wyników"), "3 wyniki");
  assert.equal(ilosc(0, "urządzenie", "urządzenia", "urządzeń"), "0 urządzeń");
  assert.equal(ilosc(1, "kolejna", "kolejne", "kolejnych"), "1 kolejna");
  assert.equal(mnoga(2, "kolejna", "kolejne", "kolejnych"), "kolejne");
});

test("kolumny procentowe mają stałą liczbę miejsc po przecinku, gdy o to poprosić (A07-22)", () => {
  assert.equal(procent(12.5, 1, true), "12,5%");
  assert.equal(procent(13, 1, true), "13,0%");
  assert.equal(liczba(0.5, 2, true), "0,50");
  // Bez trzeciego argumentu zachowanie jest dawne: miejsca po przecinku tylko tam, gdzie są potrzebne.
  assert.equal(procent(13, 1), "13%");
  assert.equal(procent(12.5, 1), "12,5%");
  assert.equal(procent(NaN, 1, true), null);
});

test("`dataGodzina` poza trybem „na żywo” pokazuje datę bezwzględną, nigdy „dziś” ani „wczoraj” (D-38, A07-21)", () => {
  const teraz = Date.parse("2026-10-18T10:00:00Z");
  for (const tryb of ["z-pliku", "ladowanie", "brak"]) {
    const tekst = zeStanem({ tryb }, () => dataGodzina("2026-10-18T12:00:00Z", teraz));
    assert.doesNotMatch(tekst, /dziś|wczoraj|jutro/, tryb);
    assert.match(tekst, /18/);
    assert.match(tekst, /14:00/);
  }
});

test("`dataGodzina` w trybie „na żywo”: dziś, wczoraj i jutro liczone w dniach kalendarzowych także w dobach zmiany czasu (A07-21)", () => {
  zeStanem({ tryb: "na-zywo" }, () => {
    const zwykly = Date.parse("2026-06-10T10:00:00Z");
    assert.equal(dataGodzina("2026-06-10T12:00:00Z", zwykly), "dziś 14:00");
    assert.equal(dataGodzina("2026-06-09T12:00:00Z", zwykly), "wczoraj 14:00");
    assert.equal(dataGodzina("2026-06-11T12:00:00Z", zwykly), "jutro 14:00");
    // 25.10.2026: doba ma 25 godzin; „teraz” o 23:30 tego dnia, a wczoraj 24.10 o 12:00 (czas letni) — dawniej odjęcie 24 godzin dawało jeszcze 25.10.
    const dobaZimowa = Date.parse("2026-10-25T22:30:00Z");
    assert.equal(dataGodzina("2026-10-24T10:00:00Z", dobaZimowa), "wczoraj 12:00");
    // 28.03.2026 o 23:30 (czas zimowy), jutro 29.03 o 12:00 (po przejściu na letni) — dawniej dodanie 24 godzin dawało już 30.03.
    const dobaLetnia = Date.parse("2026-03-28T22:30:00Z");
    assert.equal(dataGodzina("2026-03-29T10:00:00Z", dobaLetnia), "jutro 12:00");
  });
});

test("`polaczonyZUsluga` jest prawdą tylko przy trybie „na żywo”, sesji i znanym adresie usługi (A09-15)", () => {
  const komplet = { tryb: "na-zywo", sesja: "klucz-sesji", adres: "http://127.0.0.1:8080" };
  assert.equal(zeStanem(komplet, () => polaczonyZUsluga()), true);
  for (const brak of [{ tryb: "z-pliku" }, { sesja: null }, { adres: null }]) {
    assert.equal(zeStanem({ ...komplet, ...brak }, () => polaczonyZUsluga()), false, JSON.stringify(brak));
  }
});
