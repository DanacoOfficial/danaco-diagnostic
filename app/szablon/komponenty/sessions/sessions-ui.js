import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { zmienParametryAdresu } from "../../wspolne/trasy.js";
import { dataGodzina, wiekOd } from "../../wspolne/formatowanie.js";
import { SESSIONS_FILTER_KEYS, sessionsFormatFilter } from "./sessions-model.js";

/* ---------- Wspólne klocki strony „Sesje”: pasek filtrów ze stanem w adresie, lista faktów, czas, odnośniki ---------- */
export function sessionsQuery(t) {
  const p = t && t.parametry ? t.parametry : {};
  return { q: p.q || "", filtr: p.filtr || "", sort: p.sort || "", karta: p.karta || "", serwer: p.serwer || "" };
}

/* Zmiana stanu listy (szukany tekst, filtry, sortowanie) idzie do adresu bez nowego wpisu historii; pusta wartość usuwa parametr. */
export function sessionsChangeQuery(patch) {
  zmienParametryAdresu(patch);
  odswiezWidok();
}

function sessionsSelect(key, label, options, value, onChange) {
  return h("label", { klasa: ["filtry-pole", value !== "wszystkie" && value !== "aktywnosc" && "filtry-pole-aktywne"], klucz: key + "|l" },
    h("span", { klasa: "filtry-etykieta" }, label),
    h("select", { klasa: "filtry-lista", klucz: key + "|s", "aria-label": label, onchange: (e) => onChange(e.target.value) },
      options.map((o) => h("option", { value: o.wartosc, selected: o.wartosc === value ? true : null, klucz: key + "|o|" + o.wartosc }, o.tekst + (Number.isFinite(o.liczba) ? " (" + o.liczba + ")" : "")))));
}

const SESSIONS_FILTER_LABELS = { stan: "Stan", serwer: "Serwer", konto: "Konto", projekt: "Projekt", model: "Model" };

/* Pasek filtrów: szukanie, pięć list (stan, serwer, konto, projekt, model), sortowanie i znaczniki aktywnych filtrów; stan w `?q=`, `?filtr=` i `?sort=`.
   o: { key, search, query ({ q }), filter (rozbity filtr), options ({ stan, serwer, konto, projekt, model }), sorts, sort }. */
export function sessionsFilterBar(o) {
  const active = [];
  const chip = (key, text, patch) => h("span", { klasa: "filtry-znacznik", klucz: o.key + "|z|" + key },
    h("span", null, text),
    h("button", { type: "button", klasa: "filtry-znacznik-usun", "aria-label": "Usuń filtr: " + text, opis: "Usuwa ten filtr; pozostałe zostają.", onclick: () => sessionsChangeQuery(patch) }, "×"));
  for (const name of SESSIONS_FILTER_KEYS) {
    const option = o.options[name].find((x) => x.wartosc === o.filter[name]);
    if (o.filter[name] !== "wszystkie" && option) active.push(chip(name, SESSIONS_FILTER_LABELS[name] + ": " + option.tekst, { filtr: sessionsFormatFilter(Object.assign({}, o.filter, { [name]: "wszystkie" })) }));
  }
  if (o.query.q) active.push(chip("tekst", "Szukane: „" + o.query.q + "”", { q: "" }));
  return h("div", { klasa: "filtry sessions-filtry", klucz: o.key + "|filtry", rola: "search", "aria-label": "Filtry listy" },
    h("div", { klasa: "filtry-pasek", klucz: o.key + "|pasek" },
      h("div", { klasa: "pole-szukaj-opakowanie filtry-szukaj", klucz: o.key + "|szukaj-opak" }, ikona("lupa"),
        h("input", { type: "search", klasa: "pole-szukaj", klucz: o.key + "|szukaj", placeholder: o.search, "aria-label": o.search, wartosc: o.query.q, autocomplete: "off",
          oninput: (e) => sessionsChangeQuery({ q: e.target.value }) })),
      SESSIONS_FILTER_KEYS.map((name) => sessionsSelect(o.key + "|" + name, SESSIONS_FILTER_LABELS[name], o.options[name], o.filter[name],
        (value) => sessionsChangeQuery({ filtr: sessionsFormatFilter(Object.assign({}, o.filter, { [name]: value })) }))),
      sessionsSelect(o.key + "|sort", "Sortuj", o.sorts.map((s) => ({ wartosc: s.id, tekst: s.label })), o.sort, (value) => sessionsChangeQuery({ sort: value === "aktywnosc" ? "" : value })),
      active.length ? h("button", { type: "button", klasa: "filtry-wyczysc", klucz: o.key + "|wyczysc", opis: "Usuwa szukany tekst i wszystkie filtry listy.",
        onclick: () => sessionsChangeQuery({ q: "", filtr: "" }) }, "Wyczyść") : null),
    active.length ? h("div", { klasa: "filtry-aktywne", klucz: o.key + "|aktywne", "aria-label": "Aktywne filtry" }, active) : null);
}

/* Lista faktów „etykieta — wartość” (`dl`); pozycje bez wartości są pomijane, wartość może być węzłem (odnośnik). */
export function sessionsFacts(key, rows) {
  const filled = rows.filter((r) => r && r[1] !== null && r[1] !== undefined && r[1] !== "");
  return h("dl", { klasa: "sessions-fakty", klucz: key }, filled.map((r) => h("div", { klucz: key + "|" + r[0] }, h("dt", null, r[0]), h("dd", { klasa: r[2] || null }, r[1]))));
}

export function sessionsTime(iso) {
  const when = dataGodzina(iso);
  if (!when) return null;
  const age = wiekOd(iso);
  return age ? when + " (" + age + " temu)" : when;
}

export function sessionsAge(iso) {
  const age = wiekOd(iso);
  return age ? age + " temu" : null;
}

export function sessionsLink(text, address, hint, key, primary) {
  return h("a", { klasa: ["przycisk", "przycisk-maly", primary ? null : "przycisk-obrys"], href: address, opis: hint || null, klucz: key || null }, text);
}

export function sessionsTextLink(text, address, key) {
  return h("a", { klasa: "sessions-link", href: address, klucz: key || null }, text);
}
