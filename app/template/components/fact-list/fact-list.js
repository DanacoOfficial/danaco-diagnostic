// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { h } from "../../common/dom-tree.js";
import { brakDanych, plakietka } from "../badge/badge.js";
import { przyciskKopiuj } from "../button/button.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";

/* ---------- Wiersze faktów: etykieta + wartość + podpowiedź, stan, kopiowanie, link do szczegółu ----------
   `factRow(item)`: item = { id, label, value (tekst, liczba albo węzeł; puste daje „—”), hint (podpowiedź widoczna pod wartością), state: { level, text } (plakietka: kolor + słowo + kształt),
   copy (true: kopiuje wartość, albo tekst do skopiowania), href + linkLabel (link do szczegółu), mono (wartość pismem stałej szerokości), tooltip (dymek przy etykiecie) }.
   `factList({ key, items, label })` składa listę opisów `<dl>`. Zastępuje `fakty-wiersze`, `kartaSkrotu` i ręczne listy `dl`; stare komponenty współistnieją do przebudowy widoków na klocki. */
export function factRow(item) {
  const id = String(item.id === undefined ? item.label : item.id);
  const empty = item.value === null || item.value === undefined || item.value === "";
  const copyText = item.copy === true ? (empty ? null : String(item.value)) : (typeof item.copy === "string" ? item.copy : null);
  return h("div", { klasa: "fact-row", klucz: "fakt|" + id, "data-fact": id },
    h("dt", { klasa: "fact-label", opis: item.tooltip || null }, item.label),
    h("dd", { klasa: "fact-value" },
      h("span", { klasa: ["fact-text", item.mono && "mono fact-mono"], klucz: "tekst" }, empty ? brakDanych() : item.value),
      item.state ? plakietka(item.state.level, item.state.text, item.state.hint || null, "stan") : null,
      copyText ? przyciskKopiuj(copyText, "kopiuj", "Kopiuje wartość do schowka.", "Kopiuj: " + item.label) : null,
      item.href ? linkStrzalka(item.linkLabel || "Szczegóły", item.href, "szczegoly") : null,
      item.hint ? h("span", { klasa: "fact-hint", klucz: "podpowiedz" }, item.hint) : null));
}

export function factList(options) {
  return h("dl", { klasa: "fact-list", klucz: "fakty|" + options.key, "aria-label": options.label || null }, (options.items || []).map(factRow));
}
