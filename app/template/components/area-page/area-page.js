// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { komunikat } from "../message/message.js";
import { panelObszarow } from "../areas/areas.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { plakietkaObszaru } from "../../common/for-areas.js";
import { PODWIDOKI_PAMIECI_NAZWY } from "../memory/memory.js";
import { bezpiecznie, obszarPoId, ocenyObszarow } from "../../common/areas-registry.js";
import { kontekstSerwera, uwagiOStanieSerwera } from "../../common/servers.js";

/* ---------- Strona obszaru ---------- */
export function widokObszar(t) {
  const ctx = kontekstSerwera(t.serwer);
  const o = obszarPoId(t.obszar);
  const oceny = ctx.st ? ocenyObszarow(ctx) : {};
  const oc = oceny[o.id];
  // Okruszki, karty Pamięci i ⟳ daje szkielet strony z rejestru tras.
  const wynik = ctx.st ? bezpiecznie(o.id, () => (o.id === "pamiec" ? o.tresc(ctx, t.podwidok) : o.tresc(ctx)), { statystyki: [], tresc: [komunikat("uwaga", "Nie udało się pokazać tego obszaru. Odśwież stronę. Jeśli problem wraca, zgłoś go administratorowi.")] })
    : { statystyki: [], tresc: [] };
  return {
    tytul: (o.id === "pamiec" && t.podwidok !== "grupy" ? PODWIDOKI_PAMIECI_NAZWY[t.podwidok] + " · " : "") + o.tytul + " · " + t.serwer,
    kicker: topicLabelOfState(t), h1: o.tytul, lead: o.lead, plakietka: oc ? plakietkaObszaru(oc) : null,
    panel: panelObszarow(t.serwer, o.id, oceny),
    statystyki: wynik.statystyki,
    tresc: [h("div", { klasa: "block", klucz: "uwagi" }, uwagiOStanieSerwera(ctx))].concat(ctx.st ? wynik.tresc : []),
  };
}
