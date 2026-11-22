// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { serviceConnected } from "../../common/service-connection.js";
import { ilosc, tablica } from "../../common/formatting.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { bladZOdpowiedzi, zadanieUslugi } from "../repair-window/repair-window.js";

/* Połączenia: wynik testu (POST /api/polaczenia/testuj), ocena kafla, ładowanie widoku z pakietu „obszary” (README). */
const LIMIT_TESTU_POLACZEN_MS = 70000;
const testyPolaczen = new Map();

export function wynikTestuPolaczen(serwer) {
  return testyPolaczen.get(serwer) || { dane: null, trwa: false, blad: null, pobrano: 0 };
}

export async function testujPolaczenia(serwer, wymus) {
  const w = wynikTestuPolaczen(serwer);
  if (w.trwa || (!wymus && w.pobrano) || !serviceConnected()) return;
  testyPolaczen.set(serwer, { ...w, trwa: true, blad: null });
  odswiezWidok();
  const r = await zadanieUslugi("/api/polaczenia/testuj", { serwer }, LIMIT_TESTU_POLACZEN_MS);
  const ok = r.siec && r.dane && r.dane.ok === true;
  testyPolaczen.set(serwer, { dane: ok ? r.dane : w.dane, trwa: false, blad: ok ? null : bladZOdpowiedzi(r).komunikat, pobrano: Date.now() });
  odswiezWidok();
}

export function ocenaObszaruPolaczenia(ctx) {
  const d = wynikTestuPolaczen(ctx.nazwa).dane;
  if (!d) return { poziom: "neutralna", fakt: "Otwórz, aby przetestować połączenia" };
  const zle = tablica(d.polaczenia).filter((p) => p && p.stan !== "ok");
  if (!zle.length) return { poziom: "ok", fakt: "Wszystkie połączenia działają (" + tablica(d.polaczenia).length + ")" };
  const poziom = zle.some((p) => p.stan === "blad") ? "krytyczne" : "uwaga";
  return { poziom, fakt: ilosc(zle.length, "połączenie nie działa", "połączenia nie działają", "połączeń nie działa"), znacznik: { tekst: String(zle.length), poziom, etykieta: ilosc(zle.length, "problem", "problemy", "problemów") } };
}

export function trescPolaczeniaLadowanie(ctx) { return trescObszaruZPakietu(ctx, "trescPolaczenia", "Połączenia", "polaczenia"); }
