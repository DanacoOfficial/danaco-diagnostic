// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h, ikona } from "../../common/dom-tree.js";
import { LABELS, MESSAGES } from "../../common/labels.js";
import { dataAge, hasData } from "../../common/resource-model.js";
import { komunikat } from "../message/message.js";

/* ---------- Render stanów zasobu (`Resource`, common/resource-model.js): jeden zestaw dla wszystkich widoków ----------
   - loading: szkielet bloku o docelowej wysokości (bez skoku układu) i tekst dla czytnika „Wczytuję <czego>…”;
   - refreshing: stare dane zostają, nad nimi cienki pasek postępu;
   - error: „Nie udało się pobrać <czego>: <powód>.” z przyciskiem „Spróbuj ponownie”; stare dane pokazane pod spodem z napisem „dane sprzed N min”;
   - empty: ikona + „Brak <czego>” i (gdy ma sens) przycisk następnego kroku;
   - offline i idle: komunikat ma tylko baner globalny, blok nie dodaje własnego tekstu (dane, jeśli są, zostają).
   Opcje: key (klucz rysowania), what (rzecz w dopełniaczu po „pobrać”, np. „listę usług”), emptyWhat (rzecz po „Brak”, np. „usług”), height (docelowa wysokość szkieletu w px),
   render (dane → węzły), nextStep ({ label, onclick }), onRetry (domyślnie `resource.reload`). Wysokość szkieletu idzie atrybutem `data-wysokosc` (polityka treści nie dopuszcza atrybutu `style`). */
const RESOURCE_HEIGHTS = [80, 120, 160, 240, 320, 480];

function snapResourceHeight(px) {
  const wanted = Number.isFinite(px) ? px : 120;
  return RESOURCE_HEIGHTS.find((height) => height >= wanted) || RESOURCE_HEIGHTS[RESOURCE_HEIGHTS.length - 1];
}

function resourceBody(resource, options) {
  return hasData(resource) && typeof options.render === "function" ? options.render(resource.data) : null;
}

function resourceSkeleton(options, key) {
  return h("div", { klasa: ["resource-state", "resource-state-loading"], klucz: key, rola: "status", "aria-busy": "true", "data-stan-zasobu": "loading", "data-wysokosc": String(snapResourceHeight(options.height)) },
    h("span", { klasa: "tylko-czytnik" }, MESSAGES.loading(options.what || "dane")),
    h("div", { klasa: "resource-state-skeleton", "aria-hidden": "true" },
      h("span", { klasa: "resource-state-bar" }), h("span", { klasa: "resource-state-bar" }), h("span", { klasa: "resource-state-bar" })));
}

function resourceError(resource, options, key) {
  const retry = options.onRetry || resource.reload;
  const age = hasData(resource) ? dataAge(resource) : null;
  const extra = [
    age ? h("p", { klasa: "resource-state-age", klucz: key + "|wiek" }, age) : null,
    retry ? h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "retry", klucz: key + "|ponow", opis: "Pobiera dane jeszcze raz. Niczego nie zmienia.", onclick: () => retry() }, LABELS.retry) : null,
  ];
  const message = komunikat("krytyczne", MESSAGES.loadFailed(options.what || "dane", resource.error ? resource.error.message : MESSAGES.noReason), extra);
  return [message, resourceBody(resource, options)];
}

function resourceEmpty(options, key) {
  const next = options.nextStep;
  return h("div", { klasa: "resource-state-blank", klucz: key + "|pusty" },
    ikona("info"), h("p", { klasa: "resource-state-blank-text" }, MESSAGES.empty(options.emptyWhat || options.what || "danych")),
    next ? h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "next-step", klucz: key + "|dalej", onclick: () => next.onclick() }, next.label) : null);
}

export function resourceView(resource, options) {
  const opts = options || {};
  const key = (opts.key || "zasob") + "|zasob";
  const state = resource.state;
  if (state === "loading") return resourceSkeleton(opts, key);
  if (state === "empty") return h("div", { klasa: ["resource-state", "resource-state-" + state], klucz: key, "data-stan-zasobu": state }, resourceEmpty(opts, key));
  const progress = state === "refreshing"
    ? h("div", { klasa: "resource-state-progress", rola: "progressbar", etykieta: "Odświeżanie", "aria-busy": "true", klucz: key + "|postep" }) : null;
  const content = state === "error" ? resourceError(resource, opts, key) : resourceBody(resource, opts);
  return h("div", { klasa: ["resource-state", "resource-state-" + state], klucz: key, "data-stan-zasobu": state, "aria-busy": state === "refreshing" ? "true" : null }, progress, content);
}
