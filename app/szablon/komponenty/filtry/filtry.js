import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { zapiszMiejscePozniej } from "../../wspolne/historia-przegladarki.js";
import { rysujWidok } from "../../wspolne/rysowanie-widoku.js";

/* ---------- Filtry list ----------
   Ustawienia filtrów każdej listy zapamiętuje przeglądarka (localStorage), więc wracają także w nowej karcie i po ponownym wejściu (dotąd tylko w historii karty). */
const KLUCZ_PAMIECI_FILTROW = "danaco-diagnostic-filtry";
const MAKS_ZAPAMIETANYCH_FILTROW = 120;

function zapamietaneFiltry() {
  try {
    const w = JSON.parse(localStorage.getItem(KLUCZ_PAMIECI_FILTROW) || "{}");
    return w && typeof w === "object" && !Array.isArray(w) ? w : {};
  } catch (_) {
    return {};
  }
}

function zapamietajFiltr(klucz, f) {
  try {
    const w = zapamietaneFiltry();
    delete w[klucz];
    w[klucz] = f;
    const klucze = Object.keys(w);
    for (const k of klucze.slice(0, Math.max(0, klucze.length - MAKS_ZAPAMIETANYCH_FILTROW))) delete w[k];
    localStorage.setItem(KLUCZ_PAMIECI_FILTROW, JSON.stringify(w));
  } catch (_) {
    // Przeglądarka bez pamięci lokalnej: filtr działa do odświeżenia strony.
  }
}

export function filtrListy(klucz) {
  if (!app.ui.filtry[klucz]) {
    const z = zapamietaneFiltry()[klucz];
    const poprawne = z && typeof z === "object" ? Object.fromEntries(Object.entries(z).filter(([, v]) => typeof v === "string" && v.length <= 200)) : {};
    app.ui.filtry[klucz] = Object.assign({ grupa: "wszystkie", tekst: "" }, poprawne);
  }
  return app.ui.filtry[klucz];
}

export function zmienFiltr(klucz, listy, zmiana) {
  Object.assign(filtrListy(klucz), zmiana);
  zapamietajFiltr(klucz, filtrListy(klucz));
  for (const l of listy) delete app.ui.listy[l];
  zapiszMiejscePozniej();
  rysujWidok({ nowaStrona: false });
}

/* Dodatkowe wymiary filtra (np. projekt, ważność) mają własne pola w stanie filtra i własny rząd przycisków. */
export function wartoscWymiaru(f, pole) {
  return f[pole] || "wszystkie";
}

export function filtry(o) {
  const f = filtrListy(o.klucz);
  return h("div", { klasa: "filtry", klucz: o.klucz + "|filtry" },
    h("div", { klasa: "filtry-grupa-przyciskow", rola: "group", "aria-label": o.etykieta, klucz: o.klucz + "|grupy" }, o.grupy.map((g) => h("button", {
      type: "button", klucz: o.klucz + "|g|" + g.wartosc, "aria-pressed": f.grupa === g.wartosc ? "true" : "false", opis: g.opis || OPISY.przyciski.filtr,
      onclick: () => zmienFiltr(o.klucz, o.listy, { grupa: g.wartosc }),
    }, g.tekst + (Number.isFinite(g.liczba) ? " (" + g.liczba + ")" : "")))),
    (o.wymiary || []).map((w) => h("div", { klasa: "filtry-grupa-przyciskow", rola: "group", "aria-label": w.etykieta, klucz: o.klucz + "|w|" + w.pole }, w.opcje.map((op) => h("button", {
      type: "button", klucz: o.klucz + "|w|" + w.pole + "|" + op.wartosc, "aria-pressed": wartoscWymiaru(f, w.pole) === op.wartosc ? "true" : "false", opis: op.opis || OPISY.przyciski.filtr,
      onclick: () => zmienFiltr(o.klucz, o.listy, { [w.pole]: op.wartosc }),
    }, op.tekst + (Number.isFinite(op.liczba) ? " (" + op.liczba + ")" : ""))))),
    o.szukaj ? h("div", { klasa: "pole-szukaj-opakowanie", klucz: o.klucz + "|szukaj-opak" }, ikona("lupa"),
      h("input", {
        type: "search", klasa: "pole-szukaj", klucz: o.klucz + "|szukaj", placeholder: o.szukaj, "aria-label": o.szukaj, opis: OPISY.przyciski.szukaj,
        wartosc: f.tekst, autocomplete: "off",
        oninput: (e) => zmienFiltr(o.klucz, o.listy, { tekst: e.target.value }),
      })) : null);
}

export function pustyPoFiltrze(klucz, listy, tekst) {
  return [tekst + " ", h("button", {
    type: "button", klasa: "link-strzalka", opis: OPISY.przyciski.wyczyscFiltr,
    onclick: () => zmienFiltr(klucz, listy, { grupa: "wszystkie", tekst: "", projekt: "wszystkie", waznosc: "wszystkie" }),
  }, "Wyczyść filtr")];
}

export function pasujeDoTekstu(tekst, wzorzec) {
  return !wzorzec || String(tekst || "").toLowerCase().includes(wzorzec.trim().toLowerCase());
}
