import { ilosc } from "../../wspolne/formatowanie.js";
import { wstepZarzadzania } from "../../wspolne/zarzadzanie.js";
import { ODCZYTY_OBSZAROW } from "../../wspolne/rejestry-zarzadzania.js";
import { trescObszaruZPakietu } from "../../wspolne/pakiet-na-zadanie.js";

/* Agenci i konta modelu: odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu „obszary” (README); widok jest w `agenci-modelu.js`. */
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
