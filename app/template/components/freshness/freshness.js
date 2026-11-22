// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { ms } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { describeFreshness } from "../../common/freshness-model.js";
import { FRESHNESS_STATES, LABELS } from "../../common/labels.js";
import { cyklTeraz } from "../../common/communication.js";

/* ---------- Świeżość odczytu i odświeżanie: stałe miejsce w prawym górnym rogu każdej strony ----------
   „kropka stanu · odczyt sprzed 8 s · ⟳”. Stan i format opisuje `common/freshness-model.js`; przycisk ma etykietę „Odśwież” (aria-label i dymek).
   Strona bez własnych danych pokazuje wiek stanu serwerów odświeżanego samoczynnie co 5 s; widok z odczytem na żądanie podaje własny opis (`w.freshness`). */
const REFRESH_HINT = "Pobiera najnowszy odczyt tej strony od nowa. Niczego nie zmienia.";

/* Opis świeżości stanu serwerów (domyślny dla stron bez własnego odczytu). */
export function sharedStateFreshness() {
  return { at: app.stan ? ms(app.stan.wygenerowano) : null, source: "auto", connected: app.tryb === "na-zywo" };
}

function defaultRefresh() {
  app.dziennik.pobrano = 0;
  cyklTeraz();
}

/* options: { at (ms), source ("auto" albo "manual"), connected, note (dopisek, np. „dane sprzed 3 min”), key (klucz rysowania; domyślnie „swiezosc”), action (wartość `data-akcja` przycisku; domyślnie „refresh” — tylko wskaźnik szkieletu strony,
   skrót `r` i test szkieletu szukają go po tej wartości, więc wskaźniki sekcji dają inną), onRefresh (funkcja albo false — bez przycisku). */
export function freshnessIndicator(options, onRefresh) {
  const info = describeFreshness(Object.assign({ now: Date.now() }, options), FRESHNESS_STATES);
  const handler = typeof onRefresh === "function" ? onRefresh : defaultRefresh;
  return h("div", { klasa: "freshness", klucz: options.key || "swiezosc", "data-stan-odczytu": info.state },
    h("span", { klasa: ["freshness-dot", "freshness-dot-" + info.state], "aria-hidden": "true" }),
    h("span", { klasa: "freshness-text" }, h("span", { klasa: "freshness-state" }, info.label + " · "), info.text, options.note ? " · " + options.note : ""),
    onRefresh === false ? null : h("button", {
      type: "button", klasa: "button-ikona freshness-refresh", "data-akcja": options.action || "refresh", etykieta: LABELS.refresh, opis: REFRESH_HINT, klucz: "odswiez",
      onclick: handler,
    }, ikona("odswiez")));
}
