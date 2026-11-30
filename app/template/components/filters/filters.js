// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h, ikona } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { zapiszMiejscePozniej } from "../../common/browser-history.js";
import { rysujWidok } from "../../common/view-rendering.js";

/* ---------- Filtry list: jeden zwarty pasek (szukaj + listy rozwijane z licznikami), znaczniki aktywnych filtrów z „×”, „Wyczyść” ----------
   Ustawienia każdej listy zapamiętuje przeglądarka (localStorage), więc po powrocie do widoku lista ma te same filtry. */
const KLUCZ_PAMIECI_FILTROW = "danaco-diagnostic-filtry";
const MAKS_ZAPAMIETANYCH_FILTROW = 120;

function wczytajZapamietane() {
  try {
    const w = JSON.parse(localStorage.getItem(KLUCZ_PAMIECI_FILTROW) || "{}");
    return w && typeof w === "object" && !Array.isArray(w) ? w : {};
  } catch (e) {
    return {};
  }
}

function zapamietajFiltr(klucz, f) {
  try {
    const w = wczytajZapamietane();
    delete w[klucz];
    w[klucz] = f;
    const klucze = Object.keys(w);
    for (const k of klucze.slice(0, Math.max(0, klucze.length - MAKS_ZAPAMIETANYCH_FILTROW))) delete w[k];
    localStorage.setItem(KLUCZ_PAMIECI_FILTROW, JSON.stringify(w));
  } catch (e) {
    // Przeglądarka bez pamięci lokalnej (tryb prywatny z blokadą): filtr działa do odświeżenia strony.
  }
}

export function filtrListy(klucz) {
  if (!app.ui.filtry[klucz]) {
    const z = wczytajZapamietane()[klucz];
    const poprawne = z && typeof z === "object" ? Object.fromEntries(Object.entries(z).filter(([, v]) => typeof v === "string" && v.length <= 200)) : {};
    app.ui.filtry[klucz] = Object.assign({ grupa: "wszystkie", tekst: "" }, poprawne);
  }
  return app.ui.filtry[klucz];
}

export function zmienFiltr(klucz, listy, zmiana) {
  const f = filtrListy(klucz);
  Object.assign(f, zmiana);
  zapamietajFiltr(klucz, f);
  for (const l of listy) delete app.ui.listy[l];
  zapiszMiejscePozniej();
  rysujWidok({ nowaStrona: false });
}

/* Wszystkie wymiary filtra wracają do „wszystkie”, a tekst szukania do pustego. */
export function wyczyscFiltr(klucz, listy) {
  const f = filtrListy(klucz);
  const zmiana = { grupa: "wszystkie", tekst: "" };
  for (const k of Object.keys(f)) if (k !== "tekst" && k !== "grupa") zmiana[k] = "wszystkie";
  zmienFiltr(klucz, listy, zmiana);
}

/* Dodatkowe wymiary filtra (np. projekt, ważność) mają własne pola w stanie filtra i własną listę w pasku. */
export function wartoscWymiaru(f, pole) {
  return f[pole] || "wszystkie";
}

const ETYKIETY_WYMIAROW = { projekt: "Projekt", waznosc: "Ważność", serwer: "Serwer", konto: "Konto", rodzaj: "Rodzaj", stan: "Stan" };

function krotkaEtykieta(w) {
  return w.krotka || ETYKIETY_WYMIAROW[w.pole] || String(w.etykieta || w.pole).replace(/^Filtr według /i, "");
}

function tekstOpcji(op) {
  return op.tekst + (Number.isFinite(op.liczba) ? " (" + op.liczba + ")" : "");
}

function listaWyboruFiltra(o, klucz, etykieta, opcje, wartosc, zmiana) {
  return h("label", { klasa: ["filters-pole", wartosc !== "wszystkie" && "filters-pole-aktywne"], klucz: o.klucz + "|l|" + klucz },
    h("span", { klasa: "filters-etykieta" }, etykieta),
    h("select", {
      klasa: "filters-lista", klucz: o.klucz + "|s|" + klucz, "aria-label": etykieta, opis: OPISY.przyciski.filtr,
      onchange: (e) => zmienFiltr(o.klucz, o.listy, zmiana(e.target.value)),
    }, opcje.map((op) => h("option", { value: op.wartosc, selected: op.wartosc === wartosc ? true : null, klucz: o.klucz + "|o|" + klucz + "|" + op.wartosc }, tekstOpcji(op)))));
}

function znacznikFiltra(o, klucz, tekst, zmiana) {
  return h("span", { klasa: "filters-znacznik", klucz: o.klucz + "|z|" + klucz },
    h("span", null, tekst),
    h("button", { type: "button", klasa: "filters-znacznik-usun", "aria-label": "Usuń filtr: " + tekst, opis: "Usuwa ten filtr; pozostałe zostają.", onclick: () => zmienFiltr(o.klucz, o.listy, zmiana) }, "×"));
}

export function filtry(o) {
  const f = filtrListy(o.klucz);
  const wymiary = o.wymiary || [];
  const etykietaGrup = o.etykietaKrotka || (!o.etykieta || /^Filtr/.test(o.etykieta) || o.etykieta.length > 22 ? "Pokaż" : o.etykieta);
  const aktywne = [];
  const grupa = o.grupy.find((g) => g.wartosc === f.grupa);
  if (f.grupa !== "wszystkie" && grupa) aktywne.push(znacznikFiltra(o, "grupa", etykietaGrup + ": " + grupa.tekst, { grupa: "wszystkie" }));
  for (const w of wymiary) {
    const v = wartoscWymiaru(f, w.pole);
    const op = w.opcje.find((x) => x.wartosc === v);
    if (v !== "wszystkie" && op) aktywne.push(znacznikFiltra(o, w.pole, krotkaEtykieta(w) + ": " + op.tekst, { [w.pole]: "wszystkie" }));
  }
  if (f.tekst) aktywne.push(znacznikFiltra(o, "tekst", "Szukane: „" + f.tekst + "”", { tekst: "" }));
  return h("div", { klasa: "filters", klucz: o.klucz + "|filtry", rola: "search", "aria-label": o.etykieta },
    h("div", { klasa: "filters-pasek", klucz: o.klucz + "|pasek" },
      o.szukaj ? h("div", { klasa: "field-szukaj-opakowanie filters-szukaj", klucz: o.klucz + "|szukaj-opak" }, ikona("lupa"),
        h("input", {
          type: "search", klasa: "field-szukaj", klucz: o.klucz + "|szukaj", placeholder: o.szukaj, "aria-label": o.szukaj, opis: OPISY.przyciski.szukaj,
          wartosc: f.tekst, autocomplete: "off",
          oninput: (e) => zmienFiltr(o.klucz, o.listy, { tekst: e.target.value }),
        })) : null,
      o.grupy.length > 1 ? listaWyboruFiltra(o, "grupa", etykietaGrup, o.grupy, f.grupa, (v) => ({ grupa: v })) : null,
      wymiary.map((w) => listaWyboruFiltra(o, w.pole, krotkaEtykieta(w), w.opcje, wartoscWymiaru(f, w.pole), (v) => ({ [w.pole]: v }))),
      aktywne.length ? h("button", { type: "button", klasa: "filters-wyczysc", klucz: o.klucz + "|wyczysc", opis: OPISY.przyciski.wyczyscFiltr, onclick: () => wyczyscFiltr(o.klucz, o.listy) }, "Wyczyść") : null),
    aktywne.length ? h("div", { klasa: "filters-aktywne", klucz: o.klucz + "|aktywne", "aria-label": "Aktywne filtry" }, aktywne) : null);
}

export function pasujeDoTekstu(tekst, wzorzec) {
  return !wzorzec || String(tekst || "").toLowerCase().includes(wzorzec.trim().toLowerCase());
}
