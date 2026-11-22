// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { ilosc, tablica } from "../../common/formatting.js";
import { wpisZarzadzania } from "../../common/management.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";

/* Uwierzytelnienia: ocena kafla z testu tokenów GitHub, ładowanie widoku z pakietu „obszary” (README). */
export function kluczTokenowGithub(serwer, test) { return serwer + "|tokeny-github" + (test ? "|test" : ""); }

export function ocenaObszaruUwierzytelnienia(ctx) {
  const w = wpisZarzadzania(kluczTokenowGithub(ctx.nazwa, true));
  const d = w.dane;
  if (!d || !d.sprawdzono) return { poziom: "neutralna", fakt: "Otwórz, aby sprawdzić tokeny" };
  const niewazne = tablica(d.tokeny).filter((t) => t.test && t.test.stan === "niewazny").length;
  if (niewazne) return { poziom: "krytyczne", fakt: ilosc(niewazne, "nieważny token GitHub", "nieważne tokeny GitHub", "nieważnych tokenów GitHub"), znacznik: { tekst: String(niewazne), poziom: "krytyczne", etykieta: ilosc(niewazne, "nieważny token", "nieważne tokeny", "nieważnych tokenów") } };
  return { poziom: "ok", fakt: "Tokeny GitHub ważne (" + tablica(d.tokeny).length + ")" };
}

export function trescUwierzytelnieniaLadowanie(ctx) { return trescObszaruZPakietu(ctx, "trescUwierzytelnienia", "Uwierzytelnienia", "uwierzytelnienia"); }
