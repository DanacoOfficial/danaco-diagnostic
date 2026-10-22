import { h } from "../../wspolne/drzewo-dom.js";
import { komunikat } from "../komunikat/komunikat.js";
import { panelObszarow } from "../obszary/obszary.js";
import { topicLabelOfState } from "../../wspolne/route-registry.js";
import { plakietkaObszaru } from "../../wspolne/dla-obszarow.js";
import { PODWIDOKI_PAMIECI_NAZWY } from "../pamiec/pamiec.js";
import { bezpiecznie, obszarPoId, ocenyObszarow } from "../../wspolne/rejestr-obszarow.js";
import { kontekstSerwera, uwagiOStanieSerwera } from "../../wspolne/serwery.js";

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
    tresc: [h("div", { klasa: "blok", klucz: "uwagi" }, uwagiOStanieSerwera(ctx))].concat(ctx.st ? wynik.tresc : []),
  };
}
