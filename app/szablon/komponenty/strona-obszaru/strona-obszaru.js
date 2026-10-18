import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresPulpitu, adresSerwera } from "../../wspolne/trasy.js";
import { komunikat } from "../komunikat/komunikat.js";
import { panelObszarow } from "../obszary/obszary.js";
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
  const okr = [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: t.serwer, adres: adresSerwera(t.serwer) }];
  if (o.id === "pamiec" && t.podwidok !== "grupy") okr.push({ tekst: o.tytul, adres: adresObszaru(t.serwer, "pamiec") }, { tekst: PODWIDOKI_PAMIECI_NAZWY[t.podwidok] });
  else okr.push({ tekst: o.tytul });
  const wynik = ctx.st ? bezpiecznie(o.id, () => (o.id === "pamiec" ? o.tresc(ctx, t.podwidok) : o.tresc(ctx)), { statystyki: [], tresc: [komunikat("uwaga", "Nie udało się pokazać tego obszaru. Odśwież stronę. Jeśli problem wraca, sprawdź dziennik usługi.")] })
    : { statystyki: [], tresc: [] };
  return {
    tytul: (o.id === "pamiec" && t.podwidok !== "grupy" ? PODWIDOKI_PAMIECI_NAZWY[t.podwidok] + " · " : "") + o.tytul + " · " + t.serwer,
    okruszki: okr, nadtytul: t.serwer, h1: o.tytul, wstep: o.wstep, opisTytulu: OPISY.obszary[o.id] || null, plakietka: oc ? plakietkaObszaru(oc) : null,
    panel: panelObszarow(t.serwer, o.id, oceny),
    statystyki: wynik.statystyki,
    tresc: [h("div", { klasa: "blok", klucz: "uwagi" }, uwagiOStanieSerwera(ctx))].concat(ctx.st ? wynik.tresc : []),
  };
}
