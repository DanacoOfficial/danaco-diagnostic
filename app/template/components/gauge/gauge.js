// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { tablica, zakres } from "../../common/formatting.js";
import { h, s } from "../../common/dom-tree.js";

export function miernik(opcje) {
  const maks = opcje.maks === undefined ? 100 : opcje.maks;
  const udzial = maks > 0 && Number.isFinite(opcje.wartosc) ? zakres((opcje.wartosc / maks) * 100, 0, 100) : 0;
  const znaczniki = tablica(opcje.progi).filter((p) => Number.isFinite(p) && p > 0 && p < 100);
  const svg = s("svg", { viewBox: "0 0 100 10", preserveAspectRatio: "none", "aria-hidden": "true", focusable: "false" },
    s("rect", { class: "gauge-tor", x: 0, y: 0, width: 100, height: 10 }),
    s("rect", { class: "gauge-wyp-" + (opcje.poziom || "neutralne"), x: 0, y: 0, width: udzial.toFixed(2), height: 10 }),
    znaczniki.map((p) => s("line", { class: "gauge-prog", x1: p, x2: p, y1: 0, y2: 10 })));
  return h("span", { klasa: ["gauge", opcje.gruby && "gauge-gruby"], rola: "img", etykieta: opcje.etykieta || "miernik" }, svg);
}

export function poziomMiernika(poziom) {
  return poziom === "uwaga" || poziom === "krytyczne" ? poziom : "neutralne";
}
