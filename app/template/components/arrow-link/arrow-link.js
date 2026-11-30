// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, ikona } from "../../common/dom-tree.js";

export function linkStrzalka(tekst, adres, klucz) {
  return h("a", { klasa: "arrow-link", href: adres, klucz: klucz || null }, tekst, ikona("strzalka"));
}
