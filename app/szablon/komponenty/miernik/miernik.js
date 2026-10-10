import { tablica, zakres } from "../../wspolne/formatowanie.js";
import { h, s } from "../../wspolne/drzewo-dom.js";

export function miernik(opcje) {
  const maks = opcje.maks === undefined ? 100 : opcje.maks;
  const udzial = maks > 0 && Number.isFinite(opcje.wartosc) ? zakres((opcje.wartosc / maks) * 100, 0, 100) : 0;
  const znaczniki = tablica(opcje.progi).filter((p) => Number.isFinite(p) && p > 0 && p < 100);
  const svg = s("svg", { viewBox: "0 0 100 10", preserveAspectRatio: "none", "aria-hidden": "true", focusable: "false" },
    s("rect", { class: "miernik-tor", x: 0, y: 0, width: 100, height: 10 }),
    s("rect", { class: "miernik-wyp-" + (opcje.poziom || "neutralne"), x: 0, y: 0, width: udzial.toFixed(2), height: 10 }),
    znaczniki.map((p) => s("line", { class: "miernik-prog", x1: p, x2: p, y1: 0, y2: 10 })));
  return h("span", { klasa: ["miernik", opcje.gruby && "miernik-gruby"], rola: "img", etykieta: opcje.etykieta || "miernik" }, svg);
}

export function poziomMiernika(poziom) {
  return poziom === "uwaga" || poziom === "krytyczne" ? poziom : "neutralne";
}
