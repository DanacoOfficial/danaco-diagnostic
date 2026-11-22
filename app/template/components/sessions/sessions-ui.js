// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { dataGodzina, wiekOd } from "../../common/formatting.js";

/* ---------- Wspólne drobiazgi strony „Sesje”: czas, wiek, odnośniki. Filtry, tabela, panel i okna dają klocki widoków. ---------- */
export function sessionsTime(iso) {
  const when = dataGodzina(iso);
  if (!when) return null;
  const age = wiekOd(iso);
  return age ? when + " (" + age + " temu)" : when;
}

export function sessionsAge(iso) {
  const age = wiekOd(iso);
  return age ? age + " temu" : null;
}

/* Przycisk-odnośnik w sekcji „Powiązane”; `key` trafia do `data-link`, po którym szukają go testy. */
export function sessionsLink(text, address, hint, key) {
  return h("a", { klasa: ["button", "button-maly", "button-obrys"], href: address, opis: hint || null, klucz: key || null, "data-link": key ? key.replace(/^link\|/, "") : null }, text);
}

export function sessionsTextLink(text, address, key) {
  return h("a", { klasa: "sessions-link", href: address, klucz: key || null }, text);
}
