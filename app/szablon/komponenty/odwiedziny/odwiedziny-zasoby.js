import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { bindResource, createResource } from "../../wspolne/resource-model.js";
import { factList } from "../fact-list/fact-list.js";

/* ---------- Zasoby i metryki widoków z pakietów na żądanie (Strony, Witryny, Odwiedziny, Platformy, Sprzedaż) ----------
   `keyedResource(key, fetcher, options)`: jeden `Resource` (wspolne/resource-model.js) na klucz zapytania; pierwsze wejście i stary odczyt (`maxAgeMs`) uruchamiają pobranie po narysowaniu widoku
   (nie w trakcie rysowania), błąd nie jest ponawiany samoczynnie — robi to „Spróbuj ponownie”. Stare dane zostają na ekranie, dopóki nie przyjdą nowe.
   `metricsFacts(key, label, stats, klasa)`: metryki u góry strony jako `fact-list` (etykieta, wartość, kontekst i zmiana jako podpowiedź). */
const KEYED_RESOURCES = new Map();

export function viewConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

export function keyedResource(key, fetcher, options) {
  const opts = options || {};
  let resource = KEYED_RESOURCES.get(key);
  if (!resource) {
    resource = bindResource(createResource({ source: "manual" }), fetcher, { onChange: () => odswiezWidok() });
    KEYED_RESOURCES.set(key, resource);
    if (KEYED_RESOURCES.size > 40) KEYED_RESOURCES.delete(KEYED_RESOURCES.keys().next().value);
  }
  const settled = resource.state === "ready" || resource.state === "empty";
  const old = settled && resource.fetchedAt !== null && Date.now() - resource.fetchedAt > (opts.maxAgeMs || 60000);
  if (viewConnected() && !resource.scheduled && !resource.pending && (resource.state === "idle" || old)) {
    resource.scheduled = true;
    Promise.resolve().then(() => { resource.scheduled = false; resource.reload(); });
  }
  return resource;
}

export function metricsFacts(key, label, stats, klasa) {
  const items = (stats || []).filter(Boolean).map((stat) => ({
    id: stat.etykieta, label: stat.etykieta, value: stat.wartosc === null || stat.wartosc === undefined ? null : stat.wartosc + (stat.jednostka ? " " + stat.jednostka : ""),
    hint: [stat.kontekst, stat.zmiana].filter(Boolean).join(" · ") || null, tooltip: stat.opis || null, state: stat.stan || null,
  }));
  return h("div", { klasa: klasa, klucz: "metryki|" + key }, factList({ key, label, items }));
}
