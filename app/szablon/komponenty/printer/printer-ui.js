import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { resourceFreshness } from "../../wspolne/resource-model.js";
import { routeAddress } from "../../wspolne/route-registry.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { zParametrami } from "../../wspolne/trasy.js";
import { komunikat } from "../komunikat/komunikat.js";
import { miernik } from "../miernik/miernik.js";
import { plakietka } from "../plakietka/plakietka.js";
import { PRINTER_QUERY_CARDS } from "./printer-model.js";

/* ---------- Drukarka: drobne elementy widoków kart (bez własnych tabel i bloków: te dają klocki) ---------- */
export const PRINTER_STATE_TONES = { ok: "ok", info: "info", uwaga: "uwaga", krytyczne: "krytyczne", neutralna: "neutralna", neutralne: "neutralna" };

export function printerTone(tone) {
  return PRINTER_STATE_TONES[tone] || "neutralna";
}

/* Poziom materiału albo papieru: pasek z progiem i wartość liczbowa (kolor, słowo i kształt dają plakietka obok). */
export function printerLevel(level, label, threshold) {
  const percent = level.percent;
  return h("span", { klasa: "printer-poziom", klucz: "poziom|" + label },
    h("span", { klasa: "printer-poziom-pasek" }, miernik({ wartosc: percent === null ? NaN : percent, maks: 100, poziom: level.tone, progi: threshold ? [threshold] : [], gruby: true,
      etykieta: label + ": " + (percent === null ? "poziom nieznany" : percent + "%") })),
    h("span", { klasa: "printer-poziom-wartosc" }, percent === null ? "—" : percent + "%"));
}

export function printerBadge(level, text, hint) {
  return plakietka(printerTone(level), text, hint || null);
}

/* Sekcja z własnym zasobem: wskaźnik świeżości jest w nagłówku strony (`reference` to zasób, z którego pochodzi), a sekcja pokazuje własny tylko wtedy,
   gdy jej odczyt różni się od odczytu strony o więcej niż minutę albo się nie udał (wtedy jest przy nim „Spróbuj ponownie”). */
const PRINTER_FRESHNESS_DIFF_MS = 60000;

export function printerSection(options) {
  const resource = options.resource;
  const rest = Object.assign({}, options);
  delete rest.reference;
  if (!resource) return section(rest);
  const own = resourceFreshness(resource);
  const page = options.reference ? resourceFreshness(options.reference) : null;
  const differs = resource.state === "error" || !page || !Number.isFinite(own.at) || !Number.isFinite(page.at) || Math.abs(own.at - page.at) > PRINTER_FRESHNESS_DIFF_MS;
  if (differs) return section(rest);
  delete rest.resource;
  delete rest.resourceOptions;
  delete rest.render;
  return section(rest, resourceView(resource, Object.assign({ key: options.key }, options.resourceOptions, { render: options.render || (() => []) })));
}

/* Karta bez połączenia z usługą: jedyny komunikat, reszta karty się nie rysuje. */
export function printerOffline() {
  return [komunikat("info", "Drukarka jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")];
}

/* Adres karty: segment trasy (`#/drukarka/kopie`) albo, dla karty bez segmentu w rejestrze, `?karta=` na adresie głównym; `params` to stan widoku po „?”. */
export function printerCardAddress(card, params) {
  if (PRINTER_QUERY_CARDS.includes(card)) return zParametrami(routeAddress("printer"), Object.assign({}, params || {}, { karta: card }));
  return zParametrami(routeAddress("printer", {}, card), params || null);
}

/* Odczyt, którego usługa jeszcze nie ma: informacja, nie błąd. */
export function printerUnavailable(text) {
  return h("p", { klasa: "printer-niedostepne", klucz: "niedostepne|" + text.length, "data-stan": "niedostepne" }, ikona("info"), text);
}

/* Pole formularza w stylu klocka `form` (te same klasy), dla formularzy poza klockiem: wysyłanie pliku do druku. Opcje: id, label, control, hint, error, key. */
export function printerFormField(o) {
  const describedBy = [o.hint ? o.id + "-podpowiedz" : null, o.error ? o.id + "-blad" : null].filter(Boolean).join(" ") || null;
  return h("div", { klasa: "form-field", klucz: "pole|" + (o.key || o.id), "data-pole": o.key || o.id },
    h("label", { klasa: "form-label", for: o.id }, o.label),
    o.control(describedBy),
    o.hint ? h("p", { klasa: "form-hint", id: o.id + "-podpowiedz", klucz: "podpowiedz|" + o.id }, o.hint) : null,
    o.error ? h("p", { klasa: "form-error", id: o.id + "-blad", rola: "alert", klucz: "blad|" + o.id }, ikona("krytyczne"), h("span", null, o.error)) : null);
}

