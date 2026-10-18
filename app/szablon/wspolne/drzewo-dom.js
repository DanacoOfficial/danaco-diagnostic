/* ---------- Budowanie drzewa DOM: dane wchodzą wyłącznie jako tekst ---------- */
const NS_SVG = "http://www.w3.org/2000/svg";

/* Dawne klucze atrybutów działają jak polskie (`rola`, `klasa`, `etykieta`); testy włączają ostrzeżenie, żeby nowe moduły pisały po polsku. */
const DAWNE_KLUCZE = { role: "rola", class: "klasa", "aria-label": "etykieta" };
let ostrzegajODawnychKluczach = false;

export function wlaczOstrzezeniaODawnychKluczach(wlacz) {
  ostrzegajODawnychKluczach = wlacz !== false;
}

function ustawAtrybuty(el, atr) {
  if (!atr) return;
  for (const klucz of Object.keys(atr)) {
    const v = atr[klucz];
    if (v === null || v === undefined || v === false) continue;
    switch (klucz) {
      case "klasa": el.setAttribute("class", Array.isArray(v) ? v.filter(Boolean).join(" ") : v); break;
      case "opis": el.setAttribute("data-opis", v); break;
      // Odwołanie do katalogu opisów (`OPISY`); `opisRef` to dawna nazwa klucza, a `data-opis-ref` dawna nazwa atrybutu (aliasy do fali 3):
      // atrybut w dawnej postaci czytają jeszcze scenariusze przeglądarkowe, które zmienia właściciel testów.
      case "odwolanieOpisu": case "opisRef": el.setAttribute("data-opis-odwolanie", v); el.setAttribute("data-opis-ref", v); break;
      case "klucz": el.setAttribute("data-klucz", v); break;
      case "rola": el.setAttribute("role", v); break;
      case "etykieta": el.setAttribute("aria-label", v); break;
      case "tekst": el.textContent = v; break;
      // Znacznik mówi uzgadnianiu, że wartość pola ustawia program i ma trafić także do istniejącego węzła (nie tylko do nowo zbudowanego).
      case "wartosc": el.value = v; el.wartoscUstawiona = true; break;
      default:
        if (ostrzegajODawnychKluczach && DAWNE_KLUCZE[klucz]) console.warn("h(): klucz „" + klucz + "” zapisz jako „" + DAWNE_KLUCZE[klucz] + "”.");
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
  const el = s("svg", { klasa: klasa ? "ikona " + klasa : "ikona", "aria-hidden": "true", focusable: "false" });
  el.appendChild(s("use", { href: "#i-" + nazwa }));
  return el;
}

export function id(nazwa) {
  return document.getElementById(nazwa);
}
