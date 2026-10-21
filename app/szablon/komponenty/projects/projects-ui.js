import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { zmienParametryAdresu } from "../../wspolne/trasy.js";
import { dataGodzina, wiekOd } from "../../wspolne/formatowanie.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { KOMUNIKATY_BLEDOW } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { projectsApiClient } from "./projects-api.js";

/* ---------- Wspólne klocki stron „Projekty” i „Repozytoria”: odczyty z pamięcią w karcie, pasek filtrów ze stanem w adresie, plakietki, czas ----------
   Pakiet na żądanie „projects”: moduły są sklejane w jeden skrypt, więc nazwy najwyższego poziomu mają przedrostek „projects”. */
export const PROJECTS_MAX_AGE_MS = 60000;

export function projectsConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

export function projectsResource() {
  return { data: null, error: null, loading: false, fetchedAt: 0 };
}

export const projectsClient = projectsApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, limit: o.timeoutMs }).then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
});

/* Odczyt do zasobu: bez ponownego pobierania, dopóki dane są świeże (`maxAgeMs`); wynik albo błąd zostaje w zasobie, a widok rysuje się od nowa. */
export async function projectsFetch(resource, call, force, maxAgeMs, redraw) {
  if (resource.loading || !projectsConnected()) return;
  if (!force && resource.fetchedAt && (maxAgeMs === undefined || Date.now() - resource.fetchedAt < maxAgeMs)) return;
  resource.loading = true;
  const result = await call();
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) Object.assign(resource, { data: result.data, error: null });
  else {
    resource.error = result.error;
    if (result.error && result.error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  }
  (redraw || odswiezWidok)();
}

/* Do czasu pierwszego odczytu: komunikat o wczytywaniu albo błąd z przyciskiem „Spróbuj ponownie”; po odczycie `null`. */
export function projectsWaiting(resource, label, retry, key) {
  if (resource.data !== null) return null;
  if (resource.error) return bladPobierania(resource.error.text, retry, key + "|blad");
  return ladowanie("Wczytuję " + label + "…", key + "|ladowanie");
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

export function projectsQuery(t) {
  const p = t && t.parametry ? t.parametry : {};
  return { q: p.q || "", filtr: p.filtr || "", sort: p.sort || "" };
}

/* Zmiana stanu listy (szukany tekst, filtry, sortowanie) idzie do adresu bez nowego wpisu historii; pusta wartość usuwa parametr. */
export function projectsChangeQuery(patch) {
  zmienParametryAdresu(patch);
  odswiezWidok();
}

function projectsSelect(key, label, options, value, onChange) {
  return h("label", { klasa: ["filtry-pole", value !== "wszystkie" && value !== "nazwa" && "filtry-pole-aktywne"], klucz: key + "|l" },
    h("span", { klasa: "filtry-etykieta" }, label),
    h("select", { klasa: "filtry-lista", klucz: key + "|s", "aria-label": label, onchange: (e) => onChange(e.target.value) },
      options.map((o) => h("option", { value: o.wartosc, selected: o.wartosc === value ? true : null, klucz: key + "|o|" + o.wartosc }, o.tekst + (Number.isFinite(o.liczba) ? " (" + o.liczba + ")" : "")))));
}

/* Pasek filtrów: szukanie, lista stanu, lista serwera, sortowanie i znaczniki aktywnych filtrów; stan w `?q=`, `?filtr=` i `?sort=`.
   o: { key, search (podpowiedź pola), query ({ q, filtr, sort }), filter (rozbity filtr), options ({ stan, serwer }), sorts ([{ id, label }]), sort (aktywne), format (filtr → tekst), stateLabel }. */
export function projectsFilterBar(o) {
  const active = [];
  const stateOption = o.options.stan.find((x) => x.wartosc === o.filter.stan);
  const serverOption = o.options.serwer.find((x) => x.wartosc === o.filter.serwer);
  const chip = (key, text, patch) => h("span", { klasa: "filtry-znacznik", klucz: o.key + "|z|" + key },
    h("span", null, text),
    h("button", { type: "button", klasa: "filtry-znacznik-usun", "aria-label": "Usuń filtr: " + text, opis: "Usuwa ten filtr; pozostałe zostają.", onclick: () => projectsChangeQuery(patch) }, "×"));
  if (o.filter.stan !== "wszystkie" && stateOption) active.push(chip("stan", o.stateLabel + ": " + stateOption.tekst, { filtr: o.format({ stan: "wszystkie", serwer: o.filter.serwer }) }));
  if (o.filter.serwer !== "wszystkie" && serverOption) active.push(chip("serwer", "Serwer: " + serverOption.tekst, { filtr: o.format({ stan: o.filter.stan, serwer: "wszystkie" }) }));
  if (o.query.q) active.push(chip("tekst", "Szukane: „" + o.query.q + "”", { q: "" }));
  return h("div", { klasa: "filtry projects-filtry", klucz: o.key + "|filtry", rola: "search", "aria-label": "Filtry listy" },
    h("div", { klasa: "filtry-pasek", klucz: o.key + "|pasek" },
      h("div", { klasa: "pole-szukaj-opakowanie filtry-szukaj", klucz: o.key + "|szukaj-opak" }, ikona("lupa"),
        h("input", { type: "search", klasa: "pole-szukaj", klucz: o.key + "|szukaj", placeholder: o.search, "aria-label": o.search, wartosc: o.query.q, autocomplete: "off",
          oninput: (e) => projectsChangeQuery({ q: e.target.value }) })),
      projectsSelect(o.key + "|stan", o.stateLabel, o.options.stan, o.filter.stan, (v) => projectsChangeQuery({ filtr: o.format({ stan: v, serwer: o.filter.serwer }) })),
      projectsSelect(o.key + "|serwer", "Serwer", o.options.serwer, o.filter.serwer, (v) => projectsChangeQuery({ filtr: o.format({ stan: o.filter.stan, serwer: v }) })),
      projectsSelect(o.key + "|sort", "Sortuj", o.sorts.map((s) => ({ wartosc: s.id, tekst: s.label })), o.sort, (v) => projectsChangeQuery({ sort: v === "nazwa" ? "" : v })),
      active.length ? h("button", { type: "button", klasa: "filtry-wyczysc", klucz: o.key + "|wyczysc", opis: "Usuwa szukany tekst i wszystkie filtry listy.",
        onclick: () => projectsChangeQuery({ q: "", filtr: "" }) }, "Wyczyść") : null),
    active.length ? h("div", { klasa: "filtry-aktywne", klucz: o.key + "|aktywne", "aria-label": "Aktywne filtry" }, active) : null);
}

/* Lista faktów „etykieta — wartość” (`dl`), pozycje bez wartości są pomijane. */
export function projectsFacts(key, rows) {
  const filled = rows.filter((r) => r && r[1] !== null && r[1] !== undefined && r[1] !== "");
  return h("dl", { klasa: "projects-fakty", klucz: key }, filled.map((r) => h("div", { klucz: key + "|" + r[0] }, h("dt", null, r[0]), h("dd", { klasa: r[2] || null }, r[1]))));
}

export function projectsExternalLink(url, text, key) {
  return h("a", { klasa: "projects-link-zewnetrzny", href: url, target: "_blank", rel: "noopener noreferrer", klucz: key || null, opis: "Otwiera adres w nowej karcie przeglądarki." }, text || url);
}

export function projectsActionLink(text, address, hint, key, primary) {
  return h("a", { klasa: ["przycisk", "przycisk-maly", primary ? null : "przycisk-obrys"], href: address, opis: hint || null, klucz: key || null }, text);
}

export function projectsDisabledAction(text, reason, key) {
  return h("span", { klasa: "przycisk przycisk-maly przycisk-obrys projects-nieaktywny", "aria-disabled": "true", klucz: key || null, opis: reason, tabindex: "0" }, text);
}
