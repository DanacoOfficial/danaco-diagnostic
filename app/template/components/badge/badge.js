// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, ikona } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { ETYKIETY_STOPNI, IKONY_POZIOMU } from "../../common/ratings.js";

export function plakietka(poziom, tekst, opis, klucz) {
  const p = IKONY_POZIOMU[poziom] ? poziom : "neutralna";
  return h("span", { klasa: ["badge", "badge-" + p], opis, klucz }, ikona(IKONY_POZIOMU[p]), tekst);
}

export function plakietkaOceny(poziom, klucz) {
  return plakietka(poziom, ETYKIETY_STOPNI[poziom] || "W normie", OPISY.stany.ocena[poziom] || OPISY.stany.ocena.ok, klucz);
}

export function brakDanych() {
  return h("span", { klasa: "brak", etykieta: "brak danych", opis: "Brak danych: usługa nie zdołała tego odczytać albo wartość nie dotyczy tej pozycji." }, "—");
}
