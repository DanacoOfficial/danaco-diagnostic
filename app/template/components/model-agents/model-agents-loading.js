// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { ilosc } from "../../common/formatting.js";
import { wstepZarzadzania } from "../../common/management.js";
import { ODCZYTY_OBSZAROW } from "../../common/management-registries.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";

/* Agenci i konta modelu: odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu „obszary” (README); widok jest w `model-agents.js`. */
export const ODCZYT_AGENTOW = "agenci-modelu";
ODCZYTY_OBSZAROW.agenci = ODCZYT_AGENTOW;

export function daneAgentow(ctx) {
  const { w, wstep } = wstepZarzadzania(ctx, ODCZYT_AGENTOW, { bezPolaczenia: "Agenci i konta modelu są dostępni, gdy strona ma połączenie z usługą diagnostyki.", ladowanie: "Pobieram agentów i konta modelu…" });
  return { w, wstep, d: w.dane };
}

export function ocenaObszaruAgenci(ctx) {
  const { d } = daneAgentow(ctx);
  if (!d) return { poziom: "neutralna", fakt: "Podagenci, konta modelu i sesje miejsc" };
  const p = d.podsumowanie || {};
  if (p.bez_procesu) return { poziom: "uwaga", fakt: ilosc(p.bez_procesu, "podagent bez procesu", "podagentów bez procesu", "podagentów bez procesu") };
  return { poziom: "ok", fakt: ilosc(p.pracuje || 0, "podagent pracuje", "podagenci pracują", "podagentów pracuje") };
}

export function trescAgenciLadowanie(ctx) { return trescObszaruZPakietu(ctx, "trescAgenci", "Agenci i konta modelu", "agenci"); }
