// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { zadanieJson } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { dataGodzina, wiekOd } from "../../common/formatting.js";
import { createResource, loadResource } from "../../common/resource-model.js";
import { serviceConnected } from "../../common/service-connection.js";
import { wylogujLokalnie } from "../login/login.js";
import { KOMUNIKATY_BLEDOW } from "../repair-window/repair-window.js";
import { plakietka } from "../badge/badge.js";
import { projectsApiClient } from "./projects-api.js";

/* ---------- Wspólne klocki stron „Projekty” i „Repozytoria”: odczyty jako `Resource` z pamięcią w karcie, plakietki, czas, odnośniki ----------
   Listę, filtry, tabele, sekcje i fakty rysują klocki widoków (`filter-list`, `data-table`, `section`, `fact-list`, `resource-state`).
   Pakiet na żądanie „projects”: moduły są sklejane w jeden skrypt, więc nazwy najwyższego poziomu mają przedrostek „projects”. */
export const PROJECTS_MAX_AGE_MS = 60000;

export function projectsResource() {
  return createResource({ source: "manual" });
}

export const projectsClient = projectsApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, limit: o.timeoutMs }).then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

/* Odczyt do zasobu: bez ponownego pobierania, dopóki dane są świeże (`maxAgeMs`), w trakcie pobierania i po błędzie (ponowienie tylko z `force`); wynik albo błąd zostaje w zasobie,
   a widok rysuje się od nowa po każdej zmianie stanu. */
export function projectsFetch(resource, call, force, maxAgeMs) {
  if (!serviceConnected()) return Promise.resolve(resource);
  const busy = resource.state === "loading" || resource.state === "refreshing";
  if (!force && (busy || resource.state === "error")) return resource.pending || Promise.resolve(resource);
  if (!force && resource.fetchedAt && (maxAgeMs === undefined || Date.now() - resource.fetchedAt < maxAgeMs)) return Promise.resolve(resource);
  return loadResource(resource, async () => {
    const result = await call();
    if (result.ok) return result.data;
    if (result.error && result.error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
    const error = new Error(result.error ? result.error.text : "");
    error.code = result.error ? result.error.code : null;
    throw error;
  }, { onChange: () => odswiezWidok(), force: true });
}

export function projectsBadge(level, text, hint, key) {
  return plakietka(level, text, hint, key);
}

export function projectsTime(iso) {
  const when = dataGodzina(iso);
  if (!when) return null;
  const age = wiekOd(iso);
  return age ? when + " (" + age + " temu)" : when;
}

export function projectsAge(iso) {
  const age = wiekOd(iso);
  return age ? age + " temu" : null;
}

/* Pozycje `fact-list` z par [etykieta, wartość, „mono”]; pozycje bez wartości `fact-list` pokazuje jako „—”, więc tu są pomijane. */
export function projectsFactItems(rows) {
  return rows.filter((r) => r && r[1] !== null && r[1] !== undefined && r[1] !== "").map((r) => ({ id: r[0], label: r[0], value: r[1], mono: r[2] === "mono" }));
}

export function projectsExternalLink(url, text, key) {
  return h("a", { klasa: "projects-link-zewnetrzny", href: url, target: "_blank", rel: "noopener noreferrer", klucz: key || null, opis: "Otwiera adres w nowej karcie przeglądarki.", "data-link": "external" }, text || url);
}

/* Przycisk-odnośnik w sekcji „Powiązane”; `key` (np. „link|repo”) trafia do `data-link`, po którym szukają go testy. */
export function projectsActionLink(text, address, hint, key, primary) {
  return h("a", { klasa: ["button", "button-maly", primary ? null : "button-obrys"], href: address, opis: hint || null, klucz: key || null, "data-link": key ? String(key).replace(/^link\|/, "") : null }, text);
}
