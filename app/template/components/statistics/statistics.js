// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, ikona } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";

function statystyka(x) {
  const wartosc = x.wartosc === null || x.wartosc === undefined || x.wartosc === "" ? "—" : x.wartosc;
  const zawartosc = [
    h("span", { klasa: ["k-liczba statistics-k-liczba", x.slowna && "statistics-slowna"] }, wartosc, x.jednostka ? h("small", null, " " + x.jednostka) : null),
    h("span", { klasa: "k-etykieta statistics-k-etykieta" }, x.etykieta),
    x.plakietka || null,
    x.kontekst ? h("span", { klasa: "k-maly" }, x.kontekst) : null,
    x.zmiana ? h("span", { klasa: "k-maly zmiana-okresu", opis: OPISY.odwiedziny.zmiana }, x.zmiana + " wobec poprzedniego okresu") : null,
  ];
  if (x.adres) {
    return h("a", {
      klasa: "statistics-statystyka statistics-statystyka-link", href: x.adres, klucz: "stat|" + x.etykieta, opis: x.opis || null,
      onclick: x.dziala ? (e) => { e.preventDefault(); x.dziala(); } : null,
    }, zawartosc, ikona("szewron-podwojny", "szewron statystyki-szewron"));
  }
  return h("div", { klasa: "statistics-statystyka", klucz: "stat|" + x.etykieta, opis: x.opis || null, tabindex: x.opis ? "-1" : null }, zawartosc);
}

export function statystyki(lista, etykieta) {
  if (!lista || !lista.length) return null;
  return h("section", { klasa: "statistics", "aria-label": etykieta || "Najważniejsze liczby", klucz: "statystyki", "data-przegladanie": "" }, lista.filter(Boolean).map(statystyka));
}
