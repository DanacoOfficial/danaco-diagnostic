// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";

export function blok(o, ...tresc) {
  const idNaglowka = o.klucz ? "blok-" + o.klucz.replace(/[^a-z0-9-]/gi, "-") : null;
  return h("section", { klasa: "block", klucz: "blok|" + o.klucz, "aria-labelledby": o.tytul ? idNaglowka : null },
    o.tytul || o.kicker || o.link || o.akcja ? h("div", { klasa: "block-naglowek" },
      h("div", null,
        o.kicker ? h("p", { klasa: "k-kicker" }, o.kicker) : null,
        o.tytul ? h(o.poziom || "h2", { klasa: o.klasaTytulu || "k-h2", id: idNaglowka, opis: o.opis || null }, o.tytul) : null,
        o.podtytul ? h("p", { klasa: "block-opis" }, o.podtytul) : null),
      o.link ? linkStrzalka(o.link.tekst, o.link.adres) : (o.akcja || null)) : null,
    tresc);
}
