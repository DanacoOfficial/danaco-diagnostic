// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { dodaj } from "./dom-tree.js";

/* ---------- Uzgadnianie drzewa (zachowuje fokus, przewijanie i podpowiedzi przy odświeżaniu) ---------- */
const WLASCIWOSCI_DO_KOPIOWANIA = ["onclick", "oninput", "onchange", "onkeydown", "onscroll", "onpointermove", "onpointerleave", "onfocus", "onblur", "ontoggle", "onsubmit", "ondragover", "ondragleave", "ondrop", "daneWykresu"];

const ATRYBUTY_ZACHOWANE = new Set(["aria-describedby"]);

function kluczWezla(w) {
  return w.nodeType === 1 ? w.getAttribute("data-klucz") : null;
}

function wezlyZgodne(a, b) {
  if (a.nodeType !== b.nodeType) return false;
  if (a.nodeType !== 1) return true;
  return a.nodeName === b.nodeName && a.namespaceURI === b.namespaceURI;
}

function uzgodnijAtrybuty(stary, nowy) {
  for (const a of Array.from(stary.attributes)) {
    if (!nowy.hasAttribute(a.name) && !ATRYBUTY_ZACHOWANE.has(a.name)) stary.removeAttribute(a.name);
  }
  for (const a of Array.from(nowy.attributes)) {
    if (stary.getAttribute(a.name) !== a.value) stary.setAttribute(a.name, a.value);
  }
}

function uzgodnijWezel(stary, nowy) {
  if (stary.nodeType !== 1) {
    if (stary.nodeValue !== nowy.nodeValue) stary.nodeValue = nowy.nodeValue;
    return;
  }
  uzgodnijAtrybuty(stary, nowy);
  for (const w of WLASCIWOSCI_DO_KOPIOWANIA) {
    if (stary[w] !== nowy[w]) stary[w] = nowy[w];
  }
  if (stary.nodeName === "INPUT" && stary.type === "checkbox") stary.checked = nowy.hasAttribute("checked");
  if (stary.nodeName === "INPUT" || stary.nodeName === "TEXTAREA" || stary.hasAttribute("data-bez-dzieci")) return;
  uzgodnijDzieci(stary, nowy);
}

function uzgodnijDzieci(stary, nowy) {
  const zKluczem = new Map();
  const bezKlucza = [];
  for (const w of Array.from(stary.childNodes)) {
    const k = kluczWezla(w);
    if (k !== null) zKluczem.set(k, w);
    else bezKlucza.push(w);
  }
  let kursor = 0;
  const wynik = [];
  const uzyte = new Set();
  for (const n of Array.from(nowy.childNodes)) {
    const k = kluczWezla(n);
    let s0 = null;
    if (k !== null) {
      s0 = zKluczem.get(k) || null;
      if (s0 && !wezlyZgodne(s0, n)) s0 = null;
      if (s0) zKluczem.delete(k);
    } else {
      while (kursor < bezKlucza.length) {
        const c = bezKlucza[kursor];
        kursor += 1;
        if (wezlyZgodne(c, n)) { s0 = c; break; }
      }
    }
    if (s0) {
      uzgodnijWezel(s0, n);
      wynik.push(s0);
      uzyte.add(s0);
    } else {
      wynik.push(n);
      uzyte.add(n);
    }
  }
  for (const w of Array.from(stary.childNodes)) {
    if (!uzyte.has(w)) stary.removeChild(w);
  }
  wynik.forEach((w, i) => {
    if (stary.childNodes[i] !== w) stary.insertBefore(w, stary.childNodes[i] || null);
  });
}

export function uzgodnijZawartosc(kontener, noweDzieci) {
  const tymczas = document.createElement("div");
  dodaj(tymczas, noweDzieci);
  uzgodnijDzieci(kontener, tymczas);
}
