// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { tablica } from "../../common/formatting.js";
import { wpisZarzadzania } from "../../common/management.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";

/* Automatyzacje: ocena kafla z odczytu synchronizacji konfiguracji, ładowanie widoku z pakietu „obszary” (README). */
export function kluczSynchronizacji(serwer) { return serwer + "|config-synchronizacja"; }

export function ocenaObszaruAutomatyzacje(ctx) {
  const d = wpisZarzadzania(kluczSynchronizacji(ctx.nazwa)).dane;
  if (!d) return { poziom: "neutralna", fakt: "Otwórz, aby sprawdzić synchronizację" };
  if (tablica(d.plan).length) return { poziom: "uwaga", fakt: "Konfiguracja do synchronizacji" };
  return tablica(d.przeszkody).length ? { poziom: "uwaga", fakt: "Synchronizacja konfiguracji wymaga decyzji" } : { poziom: "ok", fakt: "Konfiguracja zgodna z GitHubem" };
}

export function trescAutomatyzacjeLadowanie(ctx) { return trescObszaruZPakietu(ctx, "trescAutomatyzacje", "Automatyzacje", "automatyzacje"); }
