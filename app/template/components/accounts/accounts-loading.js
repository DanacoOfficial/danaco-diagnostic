import { ilosc, tablica } from "../../common/formatting.js";
import { wpisZarzadzania } from "../../common/management.js";
import { ODCZYTY_OBSZAROW } from "../../common/management-registries.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";

/* Konta użytkowników serwera: odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu „obszary” (README); widok jest w `accounts.js`. */
ODCZYTY_OBSZAROW.konta = "konta";

export function daneKont(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|konta");
  return { w, d: w.dane, konta: w.dane ? tablica(w.dane.konta).filter((k) => k && typeof k.nazwa === "string") : [] };
}

export function ocenaObszaruKonta(ctx) {
  const { d, konta } = daneKont(ctx);
  if (!d) return { poziom: "neutralna", fakt: "Konta, grupy i klucze SSH" };
  const zablokowane = konta.filter((k) => k.zablokowane).length;
  return { poziom: "ok", fakt: ilosc(konta.length, "konto", "konta", "kont") + (zablokowane ? ", w tym " + zablokowane + " zablokowane" : "") };
}

export function trescKontaLadowanie(ctx) { return trescObszaruZPakietu(ctx, "trescKonta", "Konta", "konta"); }
