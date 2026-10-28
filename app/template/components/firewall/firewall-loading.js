import { ilosc, tablica } from "../../common/formatting.js";
import { wpisZarzadzania } from "../../common/management.js";
import { ODCZYTY_OBSZAROW } from "../../common/management-registries.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";

/* Zapora UFW: odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu „obszary” (README); widok jest w `firewall.js`. */
ODCZYTY_OBSZAROW.zapora = "zapora";

export function daneZapory(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|zapora");
  return { w, d: w.dane, reguly: w.dane ? tablica(w.dane.reguly).filter((r) => r && typeof r.id === "string") : [] };
}

export function ocenaObszaruZapora(ctx) {
  const { d, reguly } = daneZapory(ctx);
  if (!d) return { poziom: "neutralna", fakt: "Reguły zapory UFW" };
  if (!d.aktywna) return { poziom: "uwaga", fakt: "Zapora jest wyłączona" };
  return { poziom: "ok", fakt: "Zapora włączona, " + ilosc(reguly.length, "reguła", "reguły", "reguł") };
}

export function trescZaporaLadowanie(ctx) { return trescObszaruZPakietu(ctx, "trescZapora", "Zapora", "zapora"); }
