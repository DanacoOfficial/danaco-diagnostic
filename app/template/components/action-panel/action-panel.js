// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { tablica } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { ryzykoPlakietka } from "../../common/for-areas.js";

function ograniczeniaPanelu(lista) {
  const l = tablica(lista);
  return l.length ? h("ul", { klasa: "action-panel-ograniczenia", klucz: "ograniczenia" }, l.map((x) => h("li", { klucz: "ograniczenie|" + x.tekst }, h("strong", null, x.tekst + ": "), x.powod))) : null;
}

export function panelAkcji(o) {
  return h("section", { klasa: "action-panel", "aria-labelledby": "co-mozesz-zrobic", klucz: "panel-akcji" },
    h("h2", { klasa: "k-tytul-karty", id: "co-mozesz-zrobic" }, "Co możesz zrobić"),
    o.blokada
      ? h("div", { klasa: "action-panel-blokada" }, ikona("blokada"), h("div", null, h("p", null, o.blokada), o.zamiast ? h("p", { klasa: "k-maly" }, o.zamiast) : null, ograniczeniaPanelu(o.ograniczenia)))
      : [
        o.zdanie ? h("p", null, o.zdanie) : null,
        o.ryzyko ? h("p", { klasa: "badge-probki" }, ryzykoPlakietka(o.ryzyko.poziom), h("span", { klasa: "k-maly" }, o.ryzyko.powod)) : null,
        o.cofniecie ? h("p", { klasa: "k-maly" }, h("strong", null, "Czy da się cofnąć: "), o.cofniecie) : null,
        o.przycisk || null,
        o.przyciski ? h("div", { klasa: "action-panel-przyciski", klucz: "przyciski" }, o.przyciski) : null,
        o.blokadaNapraw ? h("p", { klasa: "message-uwaga-naprawy" }, ikona("blokada"), "Przycisk jest wyłączony: " + o.blokadaNapraw) : null,
        ograniczeniaPanelu(o.ograniczenia),
      ]);
}
