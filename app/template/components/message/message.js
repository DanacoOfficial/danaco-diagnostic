// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { tekstLub } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";

export function komunikat(poziom, tekst, dodatki) {
  return h("div", { klasa: ["message", poziom === "uwaga" ? null : poziom && "message-" + poziom], rola: poziom === "krytyczne" ? "alert" : null },
    ikona(poziom === "info" ? "info" : (poziom === "krytyczne" ? "krytyczne" : "uwaga")), h("div", null, h("p", null, tekst), dodatki || null));
}

export function pustyKomunikat(tekst, poziom) {
  return h("p", { klasa: "message-pusty" }, ikona(poziom || "ok"), tekst);
}

export function niedostepna(obiekt) {
  if (obiekt && typeof obiekt === "object" && obiekt.dostepne === false) {
    return komunikat("uwaga", "Nie udało się odczytać: " + tekstLub(obiekt.powod, "źródło danych nie odpowiada").replace(/\.$/, "") + ".");
  }
  return null;
}
