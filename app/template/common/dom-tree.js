// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Budowanie drzewa DOM: dane wchodzą wyłącznie jako tekst ---------- */
const NS_SVG = "http://www.w3.org/2000/svg";

function ustawAtrybuty(el, atr) {
  if (!atr) return;
  for (const klucz of Object.keys(atr)) {
    const v = atr[klucz];
    if (v === null || v === undefined || v === false) continue;
    switch (klucz) {
      case "klasa": el.setAttribute("class", Array.isArray(v) ? v.filter(Boolean).join(" ") : v); break;
      case "opis": el.setAttribute("data-opis", v); break;
      case "opisRef": el.setAttribute("data-opis-ref", v); break;
      case "klucz": el.setAttribute("data-klucz", v); break;
      case "rola": el.setAttribute("role", v); break;
      case "etykieta": el.setAttribute("aria-label", v); break;
      case "tekst": el.textContent = v; break;
      case "wartosc": el.value = v; break;
      default:
        if (klucz.startsWith("on") && typeof v === "function") el[klucz] = v;
        else el.setAttribute(klucz, v === true ? "" : String(v));
    }
  }
}

export function dodaj(el, dzieci) {
  for (const d of dzieci) {
    if (d === null || d === undefined || d === false) continue;
    if (Array.isArray(d)) dodaj(el, d);
    else if (d instanceof Node) el.appendChild(d);
    else el.appendChild(document.createTextNode(String(d)));
  }
}

export function h(tag, atr, ...dzieci) {
  const el = document.createElement(tag);
  ustawAtrybuty(el, atr);
  dodaj(el, dzieci);
  return el;
}

export function s(tag, atr, ...dzieci) {
  const el = document.createElementNS(NS_SVG, tag);
  ustawAtrybuty(el, atr);
  dodaj(el, dzieci);
  return el;
}

export function ikona(nazwa, klasa) {
  const el = s("svg", { class: klasa ? "ikona " + klasa : "ikona", "aria-hidden": "true", focusable: "false" });
  el.appendChild(s("use", { href: "#i-" + nazwa }));
  return el;
}

export function id(nazwa) {
  return document.getElementById(nazwa);
}
