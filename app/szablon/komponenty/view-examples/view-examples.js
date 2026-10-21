import { h } from "../../wspolne/drzewo-dom.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { createResource, bindResource, loadResource, goOffline, goOnline } from "../../wspolne/resource-model.js";
import { blok } from "../blok/blok.js";
import { resourceView } from "../resource-state/resource-state.js";

/* ---------- Widok przykładowy klocków widoków (etap B): jedna karta na klocek, w pakiecie na żądanie „examples” ----------
   Strona nie jest w menu: otwiera się z adresu #/wzorce (karty #/wzorce/<karta>) i służy do przeglądu klocków oraz do testów przeglądarkowych (selektory po `data-*`).
   Każda karta pokazuje klocek w użyciu, tak jak będą go stosować widoki w etapie C. */

function examplesButton(label, onclick, key, extra) {
  return h("button", Object.assign({ type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: key, onclick }, extra || {}), label);
}

function examplesNote(text) {
  return h("p", { klasa: "view-examples-note" }, text);
}

function examplesPause(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/* ----- Karta „Stany zasobu” (resource-state) ----- */
const EXAMPLE_SERVICES = [
  { name: "danaco-diagnostic.service", state: "działa" }, { name: "danaco-caddy.service", state: "działa" }, { name: "nexus-api.service", state: "zatrzymana" },
];
const exampleResource = bindResource(createResource({ source: "manual" }), () => examplesPause(500).then(() => EXAMPLE_SERVICES), { onChange: () => odswiezWidok() });

function exampleLoad(mode) {
  const options = { onChange: () => odswiezWidok(), force: true };
  if (mode === "error") return loadResource(exampleResource, () => examplesPause(400).then(() => { throw new Error("usługa nie odpowiada"); }), options);
  if (mode === "empty") return loadResource(exampleResource, () => examplesPause(400).then(() => []), options);
  return exampleResource.reload();
}

function exampleServiceList(data) {
  return h("ul", { klasa: "view-examples-list", klucz: "zasob|lista" }, data.map((item) => h("li", { klucz: "zasob|" + item.name }, h("strong", null, item.name), " — ", item.state)));
}

function exampleStaticResource(state) {
  const resource = createResource();
  resource.state = state;
  if (state === "refreshing" || state === "ready" || state === "offline") { resource.data = EXAMPLE_SERVICES.slice(0, 2); resource.fetchedAt = Date.now() - 4000; }
  if (state === "empty") resource.data = [];
  if (state === "error") { resource.data = EXAMPLE_SERVICES.slice(0, 2); resource.fetchedAt = Date.now() - 3 * 60 * 1000; resource.error = { message: "usługa nie odpowiada", code: null }; }
  return resource;
}

function exampleCardResource() {
  const options = {
    key: "demo", what: "listę usług", emptyWhat: "usług", height: 120, render: exampleServiceList,
    nextStep: { label: "Dodaj usługę", onclick: () => exampleLoad("ready") },
  };
  const states = [["loading", "Wczytywanie"], ["refreshing", "Odświeżanie"], ["ready", "Dane gotowe"], ["empty", "Brak danych"], ["error", "Błąd pobrania"], ["offline", "Brak połączenia"]];
  return [
    blok({ klucz: "zasob-zywy", tytul: "Zasób w użyciu", klasaTytulu: "k-tytul-karty", podtytul: "Jeden obiekt Resource i jeden render stanów; przyciski zmieniają jego stan tak, jak zrobi to pobranie danych." },
      h("div", { klasa: "view-examples-bar", klucz: "zasob|pasek" },
        examplesButton("Wczytaj", () => exampleLoad("ready"), "zasob|wczytaj", { "data-akcja": "demo-load" }),
        examplesButton("Wczytaj z błędem", () => exampleLoad("error"), "zasob|blad", { "data-akcja": "demo-error" }),
        examplesButton("Wczytaj pustą listę", () => exampleLoad("empty"), "zasob|pusta", { "data-akcja": "demo-empty" }),
        examplesButton("Brak połączenia", () => { goOffline(exampleResource); odswiezWidok(); }, "zasob|offline", { "data-akcja": "demo-offline" }),
        examplesButton("Połączenie wróciło", () => { goOnline(exampleResource); odswiezWidok(); }, "zasob|online", { "data-akcja": "demo-online" })),
      h("div", { klasa: "view-examples-frame", klucz: "zasob|ramka", "data-demo": "resource" }, resourceView(exampleResource, options))),
    blok({ klucz: "zasob-stany", tytul: "Wszystkie stany", klasaTytulu: "k-tytul-karty", podtytul: "Brak połączenia pokazuje tylko baner globalny, a odświeżanie zostawia stare dane na ekranie." },
      h("div", { klasa: "view-examples-grid", klucz: "zasob|siatka" }, states.map(([state, caption]) => h("section", { klasa: "view-examples-card", klucz: "zasob|stan|" + state, "data-example-state": state, "aria-label": caption },
        h("p", { klasa: "k-etykieta" }, caption), resourceView(exampleStaticResource(state), Object.assign({}, options, { key: "stan-" + state, onRetry: () => {} })))))),
  ];
}

const EXAMPLE_CARDS = { zasob: exampleCardResource };

export function viewExamplesView(t) {
  const card = t.karta && EXAMPLE_CARDS[t.karta] ? t.karta : "zasob";
  return {
    tytul: "Klocki widoków", kicker: "Wspólne klocki", h1: "Klocki widoków",
    lead: "Przykłady użycia wspólnych klocków widoków: jedna karta na klocek.",
    tresc: [h("div", { klasa: "view-examples", klucz: "wzorce|" + card, "data-example-card": card }, EXAMPLE_CARDS[card]())],
  };
}
